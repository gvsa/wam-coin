// Copyright (c) 2026 The WAM Coin developers
// Distributed under the MIT software license, see COPYING.
//
// ===========================================================================
//  solo.h -- mine for yourself, against your own node
// ===========================================================================
//
//      wam-miner --solo --rpc 127.0.0.1:9554 -u <your address> -t 4
//
//  WHY THIS EXISTS
//
//  Until 19 September 2026 mining alone on this chain meant running the pool
//  software for one person: Redis, a native RandomX addon, node-gyp, and a
//  guide written for somebody serving other people. On Linux that is an
//  evening's work. On Windows it is not practical at all.
//
//  Meanwhile the project's own mining guide says -- correctly -- that a solo
//  miner helps this chain more than joining any pool does, because every solo
//  miner is a distinct finder and a pool is one finder however many people
//  stand behind it. Advice nobody can follow is not advice.
//
//  WHAT IT DOES AND DOES NOT DO
//
//  It replaces the pool, not the miner. The same workers hash the same jobs
//  through the same BuildHeader; only the source of work and the destination
//  of a solution change. There is no share difficulty here and nothing is
//  submitted until a hash meets the BLOCK target -- alone, a share is worth
//  nothing to anybody.
//
//  It polls rather than long-polls. getblocktemplate is cheap against a local
//  node, a stale template costs at most one block interval, and long-polling
//  would mean a second connection whose failure mode is silence.
// ===========================================================================

#pragma once

#include <cstdint>
#include <cstring>
#include <random>
#include <stdexcept>
#include <string>
#include <utility>

#include "rpc.h"
#include "solo_template.h"
#include "util.h"

namespace wam {

class SoloSession {
public:
    SoloSession(RpcClient& rpc, std::string address, NetAddressParams net,
                std::string signature)
        : m_rpc(rpc), m_address(std::move(address)), m_net(std::move(net)),
          m_signature(std::move(signature))
    {
        // extranonce1 is this session's own, the way a pool would assign one:
        // it separates two miners paying the same address from each other.
        std::random_device rd;
        for (int i = 0; i < 4; i++) m_extranonce1.push_back(uint8_t(rd()));
    }

    /** Called when a new template should be fetched. Returns false on error. */
    bool Refresh(std::string& error)
    {
        try {
            const json::Value t =
                m_rpc.Call("getblocktemplate", "[{\"rules\":[\"segwit\"]}]");
            SoloTemplate st = BuildSoloTemplate(t, m_address, m_net, m_signature,
                                                m_extranonce1, 4);
            // Whether the TIP moved and whether the WORK changed are two
            // questions. Asked through the static predicates below, so the
            // answers can be read back in a test without a node.
            const bool tipMoved = TipMoved(st, m_current);
            m_isNew = ShouldPublish(st, m_current, m_haveTemplate);

            // A NEW ID ONLY FOR NEW WORK. The node answers every poll whether
            // or not anything moved, and an unchanged template is the job the
            // workers already have -- with the body they already have, so that
            // an idle chain does not hold two copies of one block.
            if (m_isNew) {
                st.job.jobId = std::to_string(st.job.height) + "." +
                               std::to_string(++m_serial);
            } else {
                st.job.jobId = m_current.job.jobId;
                st.job.txs   = m_current.job.txs;
            }

            // cleanJobs is the tip question, because that is what it means to
            // a miner: throw away work in progress. A same-tip template is
            // better work, not different work, and the line main.cpp prints
            // reads "(new block)" off this flag.
            st.job.cleanJobs = tipMoved;

            m_current = std::move(st);
            m_haveTemplate = true;
            return true;
        } catch (const std::exception& e) {
            error = e.what();
            return false;
        }
    }

    /**
     * Has the chain tip moved under us?
     *
     * This is what cleanJobs means to a miner: throw away work in progress,
     * because the block it was for is gone.
     */
    static bool TipMoved(const SoloTemplate& fresh, const SoloTemplate& held)
    {
        return fresh.prevHashHex != held.prevHashHex ||
               fresh.job.height  != held.job.height;
    }

    /**
     * Should the workers be given this template?
     *
     * THE TIP MOVING AND THE WORK CHANGING ARE NOT THE SAME EVENT.
     *
     * Refresh used to publish on the tip test alone, so a template on the
     * SAME tip with a different transaction set was recorded, kept, and never
     * handed to anybody. The workers hashed a header the node had already
     * improved on, for up to a whole block.
     *
     * SameWork is the comparison that owns this question -- it was written
     * for the job-forgetting bug of 2026-09-26 and lists what makes work
     * different -- so this asks it rather than repeating any part of it.
     *
     * Reported by mpit, 10 December 2026.
     */
    static bool ShouldPublish(const SoloTemplate& fresh, const SoloTemplate& held,
                              bool haveTemplate)
    {
        return !haveTemplate || !SameWork(fresh, held);
    }

    bool HaveTemplate() const { return m_haveTemplate; }

    bool WasNew() const { return m_isNew; }
    const SoloTemplate& Current() const { return m_current; }

    /**
     * Build a block from the current template and ask the node whether it is
     * valid -- without hashing anything.
     *
     * getblocktemplate in proposal mode checks everything a block is judged
     * on EXCEPT its proof of work: the coinbase, the treasury output, the
     * witness commitment, the merkle root, the transactions, the height, the
     * timestamps. So it answers the question a solo miner actually has before
     * committing a machine to a chain for hours -- "when I do find a block,
     * will it be accepted?" -- in about a second, and separately from whether
     * the hashing works.
     *
     * A null answer means valid. Anything else is the node's own word for
     * what is wrong.
     */
    std::string Propose(std::string* blockHexOut = nullptr)
    {
        if (!m_haveTemplate) throw std::runtime_error("there is no template to check");

        const StratumJob& job = m_current.job;
        Bytes en2(size_t(job.extranonce2Size), 0);

        uint8_t header[80];
        BuildHeader(job, en2, header);
        WriteLE32(header + 76, 0);          // no proof of work is being claimed

        const Bytes coinbase = SerializeCoinbaseWithWitness(job, en2);
        const Bytes block    = SerializeBlock(header, coinbase, *job.txs);
        const std::string hex = ToHex(block);
        if (blockHexOut) *blockHexOut = hex;

        const json::Value r = m_rpc.Call(
            "getblocktemplate",
            "[{\"mode\":\"proposal\",\"rules\":[\"segwit\"],\"data\":\"" + hex + "\"}]");
        return r.IsNull() ? std::string() : r.AsString("rejected");
    }

    /**
     * Hand a solved block to the node.
     *
     * `job` is the job the worker actually hashed, which may be older than
     * the template held here if a new one arrived mid-hash. It carries
     * everything the block needs, its transactions included, so it is used
     * rather than m_current: a block built from a different template than the
     * one that was hashed has a body that does not match its own header.
     *
     * A JOB CARRIES ITS OWN TRANSACTIONS. THIS SESSION USED TO REMEMBER THEM
     * FOR IT, AND EVERY BOUND ON THAT MEMORY WAS WRONG IN ONE DIRECTION.
     *
     *   the last 8 jobs       26 September 2026: a miner solved height 7838
     *                         and this function refused to send it, because
     *                         the job he was hashing had scrolled out.
     *   4,096 jobs            13 November, Martam: a count is not a size, and
     *                         every entry held a whole block's transactions.
     *   256 MiB, oldest out   26 November, Radenlingga: the oldest is the one
     *                         being hashed. The loss of September again.
     *   256 MiB, but never    10 December, mpit: while the tip stands still
     *   a job for this tip    that is every job there is, so the bound could
     *                         not drop anything and memory grew until the
     *                         process died.
     *
     * The right bound was never a number. What has to be kept is what a worker
     * is holding, and only the worker knows what that is -- so the body is
     * shared with his copy of the job, and goes when the last copy does.
     * Nothing is looked up here, so nothing can be missing; and what is held
     * is the current template and whatever is still under a thread.
     *
     * `blockHexOut` receives the exact bytes sent, whatever the answer. A
     * rejected block is a solved block thrown away; keeping what was sent is
     * the difference between diagnosing it and guessing.
     */
    std::string Submit(const StratumJob& job, const Bytes& extranonce2,
                       uint32_t nonce, const uint8_t hashedHeader[80],
                       std::string* blockHexOut = nullptr)
    {
        if (!job.txs) {
            throw std::runtime_error(
                "job " + job.jobId + " carries no transactions, so it was not "
                "built from a node's template. The block is not sent rather "
                "than sent wrong.");
        }

        uint8_t header[80];
        BuildHeader(job, extranonce2, header);
        WriteLE32(header + 76, nonce);

        // The header is rebuilt here rather than carried, because the block
        // needs the coinbase rebuilt anyway and the two must agree. Rebuilding
        // is only safe if it reproduces the bytes the worker hashed, so that
        // is checked rather than assumed: if they differ, the proof of work
        // belongs to a header nobody will ever see, and the node will refuse
        // the block with a message about the hash being too high -- which
        // sends whoever reads it looking in entirely the wrong place.
        if (hashedHeader && std::memcmp(header, hashedHeader, 80) != 0) {
            throw std::runtime_error(
                "the block does not match the work. The eighty bytes that were "
                "hashed are\n    " + ToHex(hashedHeader, 80) +
                "\nand rebuilding them from the same job gave\n    " +
                ToHex(header, 80) +
                "\nThe block is not sent: its proof of work is for the first "
                "header and it carries the second.");
        }

        const Bytes coinbase = SerializeCoinbaseWithWitness(job, extranonce2);
        const Bytes block    = SerializeBlock(header, coinbase, *job.txs);
        const std::string hex = ToHex(block);
        if (blockHexOut) *blockHexOut = hex;

        const json::Value r = m_rpc.Call("submitblock", "[\"" + hex + "\"]");

        // submitblock answers null when the block is accepted and a reason
        // when it is not. Both arrive down the same channel, which is why the
        // null is checked rather than assumed.
        return r.IsNull() ? std::string() : r.AsString("rejected");
    }

private:
    RpcClient&        m_rpc;
    std::string       m_address;
    NetAddressParams  m_net;
    std::string       m_signature;
    Bytes             m_extranonce1;

    SoloTemplate m_current;
    bool         m_haveTemplate = false;
    bool         m_isNew        = false;

    uint64_t m_serial = 0;
};

}   // namespace wam
