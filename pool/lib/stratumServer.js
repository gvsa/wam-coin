'use strict';
// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  Stratum server
// ===========================================================================
//
//  Wire protocol: newline-delimited JSON-RPC over raw TCP.
//
//  Methods handled:
//      mining.subscribe              -> [[notifications], extranonce1, en2size]
//      mining.authorize              -> true/false
//      mining.submit                 -> true, or [code, message, null]
//      mining.extranonce.subscribe   -> true
//      mining.multi_version          -> true (ignored; some miners insist)
//
//  Notifications sent:
//      mining.set_difficulty
//      mining.notify                 (10th param carries the RandomX seed)
//      mining.set_seedhash           (WAM extension, sent on rotation)
//
//  Hostile-input posture: this port faces the open internet. Every socket is
//  bounded in buffer size, message rate, and time-to-authorize, and a single
//  malformed line closes the connection rather than being tolerated.

const net = require('net');
const tls = require('tls');
const fs = require('fs');
const EventEmitter = require('events');

const VarDiff = require('./varDiff');
const { validateAddress } = require('./util');
const { WORKED, UNKNOWN, RUBBISH } = require('./verifyQueue');

let connectionCounter = 0;

/**
 * Whose address this is, for everything that is counted against one.
 *
 * An IPv4 address is a customer or a building. An IPv6 one is neither: a
 * customer is handed a /64, and a tally kept on the whole address is a tally
 * he may walk away from eighteen quintillion times. No shipped config listens
 * on IPv6; an operator who does gets the same protection as one who does not.
 */
function customerOf(ip) {
    if (!ip.includes(':')) return ip;
    const [head, tail] = ip.split('%')[0].split('::');
    const front = head ? head.split(':') : [];
    const back = tail ? tail.split(':') : [];
    const gap = tail === undefined ? 0 : Math.max(0, 8 - front.length - back.length);
    return [...front, ...Array(gap).fill('0'), ...back].slice(0, 4).join(':') + '::/64';
}

/**
 * Is this a request a stratum client could have sent?
 *
 * The id comes back in every reply, so it is the sender's to choose and ours to
 * repeat. Miners send a small number and some proxies a short string; an id
 * that is a list, or a page of text, is neither, and answering it would return
 * sixteen kilobytes for every sixteen sent. See StratumClient.send().
 */
function isStratumMessage(m) {
    if (m === null || typeof m !== 'object' || Array.isArray(m)) return false;
    return m.id === undefined || m.id === null || typeof m.id === 'number'
        || (typeof m.id === 'string' && m.id.length <= 64);
}

class StratumClient extends EventEmitter {
    constructor(socket, server) {
        super();
        this.id = (++connectionCounter).toString(36);
        this.socket = socket;
        this.server = server;
        this.log = server.log;

        this.ip = socket.remoteAddress ? socket.remoteAddress.replace('::ffff:', '') : '?';
        this.customer = customerOf(this.ip);
        this.subscribed = false;
        this.authorized = false;
        this.workerName = null;
        this.userAgent = null;
        this.extranonce1 = server.jobManager.nextExtranonce1();
        this.varDiffState = server.varDiff.createState(server.config.startDifficulty || 1000);
        this.lastSeedHash = null;

        this.shares = { valid: 0, invalid: 0, deferred: 0 };
        // How much unread output this connection may owe before it is closed.
        // A job broadcast is a few hundred bytes and a reply less, so 256 KB
        // is hundreds of unread messages -- far past any delay a real miner's
        // kernel buffer would cause, and far short of what eight idle sockets
        // did to the heap. See send().
        this.sendLimit = server.config.sendLimitBytes || 262144;
        this.connectedAt = Date.now();
        this.lastActivity = Date.now();

        this._buffer = '';
        this._messageTimes = [];

        socket.setKeepAlive(true, 60000);
        socket.setNoDelay(true);
        socket.setEncoding('utf8');

        socket.on('data', (chunk) => this._onData(chunk));
        socket.on('error', (err) => this._onError(err));
        // The timer goes when the socket does. It was only ever cleared in
        // disconnect() and on a successful authorize, so a connection that
        // opened and closed on its own -- a port scanner, a miner whose
        // network dropped, anything that hangs up before authorizing -- left
        // a live 30-second timer holding this client, its socket and its
        // buffer. Bounded and small, and one per connection, from a stranger
        // who never authenticated. Found while writing the test above, where
        // it kept the process alive for thirty seconds after everything had
        // been shut down.
        socket.on('close', () => {
            clearTimeout(this._authTimer);
            this.emit('close');
        });

        // A connection that never authorizes is a scanner, not a miner.
        this._authTimer = setTimeout(() => {
            if (!this.authorized) {
                this.log.debug(`${this.ip} did not authorize within 30s; closing`);
                this.disconnect();
            }
        }, 30000);
    }

    // -----------------------------------------------------------------------

    _onData(chunk) {
        this.lastActivity = Date.now();
        this._buffer += chunk;

        // Cap the buffer: without this, a peer that never sends a newline can
        // grow our heap until the process dies.
        if (this._buffer.length > 16384) {
            this.log.warn(`${this.ip} sent an oversized line; closing`);
            return this.disconnect();
        }

        if (this._buffer.indexOf('\n') === -1) return;

        const lines = this._buffer.split('\n');
        this._buffer = lines.pop();          // keep the trailing partial line

        for (const line of lines) {
            const trimmed = line.trim();
            if (!trimmed) continue;

            if (!this._rateLimitOk()) {
                this.log.warn(`${this.ip} exceeded the message rate limit; closing`);
                return this.disconnect();
            }
            if (!this.server.mayTalk(this.customer)) return this.disconnect();

            let message;
            try {
                message = JSON.parse(trimmed);
            } catch { /* refused below, with everything else that is not one */ }
            if (!isStratumMessage(message)) {
                this.log.warn(`${this.ip} sent malformed JSON; closing`);
                return this.disconnect();
            }
            this._handle(message).catch((err) => {
                this.log.error(`handler error for ${this.label()}: ${err.message}`);
            });
        }
    }

    _rateLimitOk() {
        const now = Date.now();
        this._messageTimes.push(now);
        while (this._messageTimes.length && now - this._messageTimes[0] > 10000) {
            this._messageTimes.shift();
        }
        return this._messageTimes.length <= (this.server.config.maxMessagesPer10s || 240);
    }

    _onError(err) {
        // ECONNRESET is how miners disconnect; it is not worth a log line.
        if (err.code !== 'ECONNRESET' && err.code !== 'EPIPE') {
            this.log.debug(`socket error from ${this.label()}: ${err.message}`);
        }
    }

    // -----------------------------------------------------------------------

    async _handle(message) {
        const { id, method, params } = message;

        switch (method) {
        case 'mining.subscribe':
            return this._onSubscribe(id, params);
        case 'mining.authorize':
            return this._onAuthorize(id, params);
        case 'mining.submit':
            return this._onSubmit(id, params);
        case 'mining.extranonce.subscribe':
            return this.reply(id, true);
        case 'mining.multi_version':
            return this.reply(id, true);
        case 'mining.get_transactions':
            return this.reply(id, []);
        default: {
            // Named back to him so that he can see his typing error, and cut
            // short because it is his string: sixteen kilobytes of method name
            // was sixteen kilobytes of reply. See send().
            const name = typeof method === 'string' ? method.slice(0, 64) : typeof method;
            this.log.debug(`${this.label()} sent unknown method '${name}'`);
            return this.replyError(id, [20, `unknown method ${name}`, null]);
        }
        }
    }

    _onSubscribe(id, params) {
        this.userAgent = Array.isArray(params) && params[0] ? String(params[0]).slice(0, 64) : null;
        this.subscribed = true;

        const sid = this.id.padStart(8, '0');
        this.reply(id, [
            [['mining.set_difficulty', sid], ['mining.notify', sid]],
            this.extranonce1.toString('hex'),
            4                                   // extranonce2 size
        ]);

        this.log.debug(`${this.ip} subscribed (${this.userAgent || 'unknown miner'})`);
    }

    _onAuthorize(id, params) {
        const raw = Array.isArray(params) ? String(params[0] || '') : '';
        // Convention: "<payout address>.<worker label>"
        const [address, worker] = raw.split('.');

        const check = this.server.validateMinerAddress(address);
        if (!check.ok) {
            this.reply(id, false);
            // JSON.stringify, not the bare string: it quotes, it escapes, and
            // it is the one function in the language whose whole job is to
            // render an arbitrary string as text that cannot be mistaken for
            // anything around it. Logger will not let this become a second
            // line either; both are here because this is the call site a
            // stranger reaches without authenticating, and a defence that
            // exists in one place is a defence that moved there by accident.
            this.log.warn(`${this.ip} tried to authorize with an invalid address ` +
                          `${JSON.stringify(address.slice(0, 120))}: ${check.reason}`);
            return this.disconnect();
        }

        // A RIG NAME, AND NOTHING THAT IS NOT ONE.
        //
        // The label was sliced to 32 characters and otherwise taken as it
        // came. 32 characters is enough for a newline and a convincing
        // timestamp, and the label is written to the operator's log, to the
        // PPLNS window, to redis field names and to the dashboard. Logger now
        // refuses to let any of it become a second log line -- that is the
        // fix, and it is one layer.
        //
        // This is the other: a worker label names a machine, and a machine's
        // name is letters, digits, and the three separators people actually
        // use. Everything else is dropped rather than refused, because a
        // miner whose config has an accented rig name should mine, not be
        // disconnected and left guessing.
        // THE CANONICAL SPELLING, NOT THE ONE HE TYPED.
        //
        // Everything downstream of this line treats workerName as an
        // identity: the PPLNS window, the payout table, the balances hash,
        // the paid hash, the dashboard. validateAddress folded the address
        // once, there, and this is the only place its answer enters the pool.
        // See the comment on validateAddress in util.js for what two
        // spellings of one script did to a payment batch.
        this.address = check.canonical;
        const label = worker ? worker.replace(/[^A-Za-z0-9_-]/g, '').slice(0, 32) : '';
        this.workerName = label ? `${check.canonical}.${label}` : check.canonical;
        this.authorized = true;
        clearTimeout(this._authTimer);

        this.reply(id, true);
        // Two lines, not one: see label(). The pair lives at debug only.
        this.log.info(`connection ${this.id} authorized as ${this.workerName}`);
        this.log.debug(`connection ${this.id} is ${this.ip}`);

        this.sendDifficulty(this.varDiffState.difficulty);
        const job = this.server.jobManager.currentJob;
        if (job) this.sendJob(job, true);

        this.emit('authorized');
    }

    async _onSubmit(id, params) {
        if (!this.authorized) return this.replyError(id, [24, 'unauthorized worker', null]);
        if (!this.subscribed) return this.replyError(id, [25, 'not subscribed', null]);
        if (!Array.isArray(params) || params.length < 5) {
            return this.replyError(id, [20, 'malformed mining.submit', null]);
        }

        const [, jobId, extranonce2, nTime, nonce] = params;

        const result = await this.server.jobManager.processShare({
            jobId: String(jobId),
            extranonce1: this.extranonce1,
            extranonce2Hex: String(extranonce2),
            nTimeHex: String(nTime),
            nonceHex: String(nonce),
            workerName: this.workerName,
            difficulty: this.varDiffState.difficulty,
            ipAddress: this.customer,
            standing: this.server.standing(this.customer)
        });

        if (result.valid) {
            this.shares.valid++;
            this.server.strike(this.customer, 'valid');
            this.reply(id, true);

            const next = this.server.varDiff.onShare(this.varDiffState);
            if (next !== null) this.sendDifficulty(next);
        } else {
            this.replyError(id, result.error);

            // A SHARE WE ASKED HIM TO SEND AGAIN IS NOT A BAD SHARE.
            //
            // This branch is every answer that is not valid, and it counted
            // all of them. UNAVAILABLE and BUSY both say "please resubmit" in
            // their own text: the share was good, the pool could not take it,
            // and jobManager deliberately released the miner's claim so that
            // he can send it again. Fifty of those during a redis blip or a
            // RandomX saturation banned the address for ten minutes -- and a
            // legitimate farm behind one NAT with it.
            //
            // The saturation case was created by the fix for dang150296's
            // report: the in-flight bound answers BUSY, and BUSY went into
            // the counter that bans.
            //
            // Reported by Pixel, 16 December 2026.
            if (result.ourFault) {
                this.shares.deferred = (this.shares.deferred || 0) + 1;
                return;
            }

            this.shares.invalid++;

            // Persistent garbage is either a broken miner or an attacker, and
            // the tally is kept against the ADDRESS so that dropping the
            // socket does not clear it. See this.server.strikes.
            const tally = this.server.strike(this.customer, 'invalid');
            if (tally.invalid > 50 && tally.invalid > tally.valid * 4) {
                const closed = this.server.ban(this.customer);
                this.log.warn(`${this.label()} banned: ${tally.invalid} invalid ` +
                              `shares from this address; ${closed} connection(s) ` +
                              'closed');
                // The one place the pair is written at warn level, and the
                // reason is in label(): this connection is being banned, and
                // the operator cannot act on a ban they cannot locate.
                this.log.warn(`  connection ${this.id} was from ${this.ip}`);
            }
        }
    }

    // -----------------------------------------------------------------------
    // Outbound
    // -----------------------------------------------------------------------

    /**
     * Write one line to this client, or disconnect a client that will not
     * read it.
     *
     * A CLIENT THAT NEVER READS COSTS US MEMORY, NOT HIM.
     *
     * socket.write() returns false when the kernel buffer is full and node
     * starts queueing in OUR heap instead; nothing here looked. A connection
     * that completes the handshake with a valid payout address and then stops
     * reading its socket accumulates every reply and every job broadcast.
     * Pixel measured eight stopped clients taking writableLength to 6.62 MB
     * and still climbing, from one address, with no mining and no hostile
     * payload -- and the unknown-method reply echoes the method name back, so
     * a 16 KB method is a 16 KB reply, twenty-four a second, over as many
     * connections as the address is allowed.
     *
     * The answer is not a bigger buffer. A stratum client who is not reading
     * is not mining, so there is nothing to protect: past the bound the
     * connection is closed and the memory is released with it. A real miner
     * never reaches it -- the whole protocol is a few hundred bytes a job.
     *
     * Reported by Pixel, 16 December 2026.
     */
    send(obj) {
        if (this.socket.destroyed) return;
        try {
            this.socket.write(JSON.stringify(obj) + '\n');
        } catch (err) {
            this.log.debug(`write failed to ${this.label()}: ${err.message}`);
            return;
        }

        // Read AFTER the write, because the bound is about what is queued and
        // one line is never what breaches it.
        const queued = this.socket.writableLength || 0;
        if (queued > this.sendLimit) {
            this.log.warn(
                `${this.label()} is not reading its socket: ${queued} bytes ` +
                `queued, over the ${this.sendLimit}-byte bound. Disconnecting. ` +
                'A stratum client that is not reading is not mining, and the ' +
                'queue is in this process.');
            this.log.warn(`  connection ${this.id} was from ${this.ip}`);
            this.disconnect();
        }
    }

    reply(id, result)      { this.send({ id, result, error: null }); }
    replyError(id, error)  { this.send({ id, result: null, error }); }
    notify(method, params) { this.send({ id: null, method, params }); }

    sendDifficulty(difficulty) {
        this.varDiffState.difficulty = difficulty;
        this.notify('mining.set_difficulty', [difficulty]);
    }

    sendJob(job, cleanJobs) {
        const seedHex = job.seedHash ? job.seedHash.toString('hex') : null;

        // Tell the miner about a key change BEFORE the job that needs it,
        // so it can start rebuilding its dataset a beat earlier.
        if (seedHex && seedHex !== this.lastSeedHash) {
            this.notify('mining.set_seedhash', [seedHex, job.seedHeight, job.height]);
            this.lastSeedHash = seedHex;
        }

        this.notify('mining.notify', job.getJobParams(cleanJobs));
    }

    /**
     * How this connection is named in the log.
     *
     * THE LOG USED TO WRITE EVERY MINER'S IP NEXT TO THEIR PAYOUT ADDRESS.
     *
     * This returned `<address>.<rig>@<ip>` and seven log lines used it, one of
     * them at info on every single authorize. A pool's log file is kept for
     * months, shipped to whoever is helping debug something, and quoted in
     * support threads -- and with that line in it, the file is a table mapping
     * every miner's payout address to where they live. Nobody consented to
     * that by pointing a CPU at a stratum port, and the pool does not need it:
     * the rate limiter, the per-IP connection cap and the ban list all use
     * `this.ip` in memory, live, and none of them writes it down.
     *
     * So the two facts are separated. The log names a connection by its own
     * id, the id is tied to an IP once, at debug level, where an operator who
     * needs to trace one has it and an ordinary log does not.
     *
     * The ban path below is the deliberate exception: a connection being
     * banned for abuse is the one case where the operator has to see both, and
     * it says so in two lines rather than in every line.
     *
     * Reported 13 November 2026.
     */
    label() {
        return this.workerName ? `${this.workerName}#${this.id}` : this.ip;
    }

    disconnect() {
        clearTimeout(this._authTimer);
        try { this.socket.destroy(); } catch { /* already gone */ }
    }

    summary() {
        return {
            id: this.id,
            worker: this.workerName,
            ip: this.server.config.exposeMinerIps ? this.ip : null,
            userAgent: this.userAgent,
            difficulty: this.varDiffState.difficulty,
            validShares: this.shares.valid,
            invalidShares: this.shares.invalid,
            // Shares the POOL refused and asked for again -- a redis blip or
            // a saturated verification queue. They are not the miner's fault
            // and do not count toward a ban, so they are reported separately
            // rather than folded into either number. A rising figure here is
            // an operator's problem, not a miner's.
            deferredShares: this.shares.deferred,
            connectedFor: Math.round((Date.now() - this.connectedAt) / 1000)
        };
    }
}

// ===========================================================================

class StratumServer extends EventEmitter {
    constructor(jobManager, config, logger) {
        super();
        this.jobManager = jobManager;
        this.config = config;
        this.log = logger;

        this.clients = new Map();
        this.varDiff = new VarDiff(config.varDiff || {});
        this.bans = new Map();      // ip -> expiry timestamp
        // THE COUNTER THAT BANS WAS PER CONNECTION, AND A CONNECTION IS THE
        // ATTACKER'S TO END.
        //
        // shares.invalid lives on the client object, so fifty bad shares and
        // a reconnect started the tally at zero -- an attacker who counts to
        // forty-nine and drops the socket is never banned, and the ban
        // threshold is a number he chooses to stay under. The ban itself was
        // always by IP; only the counting was not.
        //
        // Reported by mpit, 10 December 2026; Pixel sent the same half on 16
        // December, which is the later of the two.
        //
        // An address enters this map when a share of its has been judged, and
        // not when it connects: a socket costs a stranger nothing, and a map
        // with an entry for each one is memory he decides the size of.
        //
        // customer -> { invalid, valid, since, lastValid }
        this.strikes = new Map();
        // customer -> { since, lines }, for mayTalk()
        this.talk = new Map();
        this.servers = [];

        jobManager.on('newJob', (job, isNewBlock) => this.broadcastJob(job, isNewBlock));
    }

    /**
     * Cap share difficulty against what a block currently costs.
     *
     * Without this the configured minDiff is an absolute number, and on a young
     * chain it can exceed the network difficulty -- at which point the easiest
     * share the pool will accept is harder than a block, no share is ever
     * submitted, and PPLNS has nothing to divide.
     */
    setNetworkDifficulty(d) {
        this.varDiff.setNetworkDifficulty(d);
    }

    listen() {
        const ports = this.config.ports || [{ port: 3333 }];

        for (const portCfg of ports) {
            // Plain stratum is not merely unencrypted -- it is unauthenticated.
            //
            // Anyone on the path between a miner and this pool can replace the
            // block template with their own. The miner then spends its
            // electricity on a job that pays a stranger, finds a block, and
            // sees nothing wrong: the pool never learns of it and the
            // dashboard shows a worker doing honest work. Miners connect to
            // this pool from Spain and the United States across the open
            // internet.
            //
            // The plain ports stay open. Turning them off would disconnect
            // every miner already here, and a pool that punishes people for
            // not upgrading loses them. This adds a port; it does not take
            // one away.
            let server;
            if (portCfg.tls) {
                let creds;
                try {
                    creds = {
                        cert: fs.readFileSync(portCfg.cert || this.config.tlsCert),
                        key: fs.readFileSync(portCfg.key || this.config.tlsKey),
                        // Stratum clients are miners, not browsers: no client
                        // certificates, and nothing below TLS 1.2.
                        minVersion: 'TLSv1.2',
                        honorCipherOrder: true,
                    };
                } catch (err) {
                    // Refusing to start beats listening in the clear on a port
                    // people were told is encrypted. A miner who connects to
                    // 3336 believes the wire is protected.
                    this.log.error(`stratum port ${portCfg.port} is configured for TLS but ` +
                                   `the certificate could not be read: ${err.message}`);
                    this.log.error('refusing to open it unencrypted -- fix the paths or ' +
                                   'remove "tls": true from that port');
                    process.exit(1);
                }
                server = tls.createServer(creds,
                    (socket) => this._onConnection(socket, portCfg));
                server.on('tlsClientError', (err, sock) => {
                    // Handshake failures are ordinary: port scanners, a plain
                    // miner pointed at the wrong port. Debug, not error.
                    this.log.debug(`tls handshake failed on ${portCfg.port} from ` +
                                   `${sock && sock.remoteAddress}: ${err.message}`);
                });
            } else {
                server = net.createServer((socket) => this._onConnection(socket, portCfg));
            }

            server.on('error', (err) => {
                this.log.error(`stratum port ${portCfg.port}: ${err.message}`);
                if (err.code === 'EADDRINUSE') process.exit(1);
            });

            server.listen(portCfg.port, this.config.bindAddress || '0.0.0.0', () => {
                this.log.info(`stratum listening on ${this.config.bindAddress || '0.0.0.0'}:` +
                              `${portCfg.port}${portCfg.tls ? ' (TLS)' : ''} (start diff ` +
                              `${portCfg.difficulty || this.config.startDifficulty || 1000})`);
            });

            this.servers.push(server);
        }

        // Rescue miners whose difficulty is too high to ever submit.
        this._idleTimer = setInterval(() => {
            for (const client of this.clients.values()) {
                if (!client.authorized) continue;
                const next = this.varDiff.onIdle(client.varDiffState);
                if (next !== null) client.sendDifficulty(next);
            }
        }, 30000);

        this._banTimer = setInterval(() => this.forget(), 60000);
    }

    /** Let go of what is only true for a while. */
    forget() {
        const now = Date.now();
        for (const [who, until] of this.bans) if (until < now) this.bans.delete(who);
        for (const [who, t] of this.talk) if (now - t.since > 10000) this.talk.delete(who);
        // A tally that never expires is a map of every address that ever
        // sent a bad share, kept for the life of the process. It is also
        // unfair: a miner with a broken rig last Tuesday is not the same
        // miner today. The window is the same length as a ban.
        //
        // Somebody who is still sending good shares starts the new tally with
        // one of them, or every ten minutes the pool's own miners would be
        // strangers to it.
        const window = this.config.strikeWindowMs
            || (this.config.banDurationMs || 600000);
        for (const [who, s] of this.strikes) {
            if (now - s.since <= window) continue;
            if (now - s.lastValid <= window) {
                this.strikes.set(who, { invalid: 0, valid: 1, since: now, lastValid: s.lastValid });
            } else {
                this.strikes.delete(who);
            }
        }
    }

    _onConnection(socket, portCfg) {
        const ip = socket.remoteAddress ? socket.remoteAddress.replace('::ffff:', '') : '?';
        const customer = customerOf(ip);

        const bannedUntil = this.bans.get(customer);
        if ((bannedUntil && bannedUntil > Date.now()) || !this.mayTalk(customer, 0)) {
            socket.destroy();
            return;
        }

        if (this.clients.size >= (this.config.maxConnections || 5000)) {
            this.log.warn(`connection limit reached; refusing ${ip}`);
            socket.destroy();
            return;
        }

        // A global cap alone is a denial of service with no cost to the
        // attacker. Authorising needs nothing but a valid WAM address, which is
        // free, and an authorised connection is exempt from the 30-second
        // timeout and never trips the invalid-share ban because it submits
        // nothing. One host opens five thousand connections, holds them, and
        // every real miner is refused.
        //
        // The cap has to allow a farm behind one NAT -- hundreds of rigs on one
        // address is ordinary -- so it is generous, and it is a limit on one
        // address rather than on everyone.
        const perIp = this.config.maxConnectionsPerIp || 128;
        let fromThisIp = 0;
        for (const c of this.clients.values()) {
            if (c.customer === customer && ++fromThisIp >= perIp) break;
        }
        if (fromThisIp >= perIp) {
            this.log.warn(`${ip} already holds ${fromThisIp} connections; refusing`);
            socket.destroy();
            return;
        }

        const client = new StratumClient(socket, this);
        if (portCfg.difficulty) {
            client.varDiffState = this.varDiff.createState(portCfg.difficulty);
        }

        this.clients.set(client.id, client);

        client.on('close', () => {
            this.clients.delete(client.id);
            if (client.authorized) {
                this.log.debug(`${client.label()} disconnected ` +
                               `(${client.shares.valid} valid / ${client.shares.invalid} invalid)`);
                this.emit('minerDisconnected', client.summary());
            }
        });

        client.on('authorized', () => this.emit('minerConnected', client.summary()));
    }

    broadcastJob(job, isNewBlock) {
        let sent = 0;
        for (const client of this.clients.values()) {
            if (!client.authorized) continue;
            client.sendJob(job, isNewBlock);
            sent++;
        }
        if (sent > 0) {
            this.log.debug(`broadcast job ${job.jobId} to ${sent} miners` +
                           (isNewBlock ? ' (new block)' : ''));
        }
    }

    /**
     * A miner authorizes with the address it wants to be paid at, so this is
     * the pool's only defence against paying out to a typo -- or to an address
     * on the wrong network, which would burn the payment.
     */
    validateMinerAddress(address) {
        // Accepts base58 (P2PKH/P2SH) and bech32/bech32m (P2WPKH/P2WSH/P2TR).
        // Rejecting segwit here would turn away most miners, since that is what
        // a default `getnewaddress` produces.
        const ok = validateAddress(address, this.config.netVersions);
        if (!ok.ok) return ok;

        // AN ADDRESS NOBODY MINING CAN SPEND FROM IS NOT A PAYOUT ADDRESS.
        //
        // Somebody authorized with the project's own treasury address and
        // mined into it for weeks. Measured on 19 November 2026: 372 payout
        // batches, 666.49347736 WAM, every satoshi of it paid by this pool
        // to an address whose key this project holds and they do not.
        //
        // Two explanations and the chain tells them apart for nobody. A
        // deliberate donation, or -- far likelier -- somebody who copied the
        // treasury address off wamcoin.org/security, where it is printed
        // beside the command for checking its balance, and took it for the
        // pool's address. On that reading they worked for weeks and were
        // paid nothing, and nothing anywhere told them.
        //
        // The pool cannot know whose an address is, and does not need to
        // here: it knows this one. Refusing it costs a donor one message
        // telling them how to donate properly, and saves the other person
        // every hour they would otherwise lose.
        // AND THE COMPARISON IS BETWEEN CANONICAL FORMS, NOT BETWEEN STRINGS.
        //
        // This was an exact string match --                  wam:quote-line
        //     reserved.includes(address)                      wam:quote-line
        // and an exact string match has the same hole that let one payee
        // hold two balances: a RESERVED BECH32 ADDRESS typed in upper case
        // is a different string and walks straight past the list that
        // exists to stop it.
        //
        // Said exactly: the one address this project reserves today,
        // WdMMqW1DcgWZ6HtyJuEMdce6QkKg4raGmE, is base58, whose case carries
        // its checksum -- the upper-case spelling of it is not an address at
        // all and was already refused one line above. So nothing was
        // bypassed in practice, and this is a latent hole, not an incident.
        // It is closed because the list is the operator's and the next entry
        // in it may be bech32, and because a guard that is correct only for
        // the data it happens to hold today is not a guard.
        //
        // A reserved entry that does not validate at all still blocks its
        // literal form rather than being silently dropped from the list.
        //
        // Found while fixing the balance-key fold, not reported.
        const reserved = this.config.reservedAddresses || [];
        const fold = (a) => {
            const r = validateAddress(a, this.config.netVersions);
            return r.ok ? r.canonical : a;
        };
        if (reserved.some((r) => fold(r) === ok.canonical)) {
            return {
                ok: false,
                reason: 'that is this project\'s treasury address, not a ' +
                        'payout address. Mining to it pays the project and ' +
                        'not you, and the key is not yours. Use an address ' +
                        'from your own wallet. If you meant to give to the ' +
                        'project, send coins to it directly -- do not mine ' +
                        'into it, because then nothing records that you did.'
            };
        }
        return ok;
    }

    /**
     * Record a share against an ADDRESS and return its running tally.
     *
     * The ratio is kept here as well as on the connection, because a ban
     * decided on one connection's numbers can be escaped by opening another.
     * `valid` is counted too: a farm that sends a thousand good shares and
     * sixty bad ones is a farm with one broken rig, and the ratio is what
     * tells it from an attacker.
     */
    strike(who, kind) {
        let s = this.strikes.get(who);
        if (!s) {
            s = { invalid: 0, valid: 0, since: Date.now(), lastValid: 0 };
            this.strikes.set(who, s);
        }
        s[kind]++;
        if (kind === 'valid') s.lastValid = Date.now();
        return s;
    }

    /**
     * What this address has shown so far, for the verification queue.
     *
     * A miner is somebody who sends more work than rubbish, so a look at a bad
     * share in the front row costs a good one, whoever is buying. The ratio
     * below it is the one a ban uses, and what it forgives is a rig finding
     * its feet: a stranger is not judged on his first few.
     */
    standing(who) {
        const s = this.strikes.get(who);
        if (!s) return UNKNOWN;
        if (s.valid > s.invalid) return WORKED;
        return s.invalid > 4 * (s.valid + 1) ? RUBBISH : UNKNOWN;
    }

    /**
     * May this address send another line?
     *
     * maxMessagesPer10s is counted on the connection, and a connection is the
     * sender's to end: 240 lines, hang up, dial again, and the count starts at
     * nothing. In the laboratory two hundred addresses had the pool read
     * thirty-five thousand lines a second that way, and refuse them one by one.
     *
     * So the address has a limit of its own, over all its connections and
     * through every reconnect. Whoever has shown work is allowed what all the
     * connections he may hold would be, which is what a farm behind one
     * address needs and no more. Asked with `lines` 0 it is the door asking
     * whether to let another connection in.
     */
    mayTalk(who, lines = 1) {
        const each = this.config.maxMessagesPer10s || 240;
        const limit = this.standing(who) === WORKED
            ? each * (this.config.maxConnectionsPerIp || 128)
            : this.config.maxMessagesPer10sPerAddress || each * 4;
        const now = Date.now();
        let t = this.talk.get(who);
        if (!t || now - t.since > 10000) {
            if (!lines) return true;
            this.talk.set(who, t = { since: now, lines: 0 });
        }
        t.lines += lines;
        if (lines && t.lines === limit + 1) {
            this.log.warn(`${who} sent more than ${limit} lines in ten seconds over all ` +
                          'its connections; not reading it until they are up');
        }
        return t.lines <= limit;
    }

    /**
     * Refuse this address for a while, and close what it already holds.
     *
     * `bans` is asked when a socket ARRIVES. So a ban stopped the next
     * connection and closed the one that tripped it, and every other
     * connection the address had open went on submitting for as long as it
     * stayed open -- up to maxConnectionsPerIp of them, under a ban.
     *
     * Reported by mpit, 10 December 2026, in the same sentence as the counter
     * that restarted with the socket: "other already-open connections from the
     * same IP are not dropped either".
     *
     * Returns how many were closed.
     */
    ban(who) {
        this.bans.set(who, Date.now() + (this.config.banDurationMs || 600000));
        // The tally has done its job; keeping it would ban the address again
        // the moment the ban lapses, on shares it already paid for.
        this.strikes.delete(who);

        let closed = 0;
        for (const client of this.clients.values()) {
            if (client.customer !== who) continue;
            client.disconnect();
            closed++;
        }
        return closed;
    }

    getConnectedMiners() {
        return [...this.clients.values()]
            .filter((c) => c.authorized)
            .map((c) => c.summary());
    }

    close() {
        clearInterval(this._idleTimer);
        clearInterval(this._banTimer);
        for (const client of this.clients.values()) client.disconnect();
        for (const server of this.servers) server.close();
    }
}

module.exports = StratumServer;
