#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""A computer that dies in the middle of a reorganisation must not cost the wallet.

WHAT HAPPENS

Two blocks are found at one height and one of them loses. The wallet is told,
and writes what it was told to its own file at once: the losing block's reward
is abandoned, the payments in it are unconfirmed again. The chain state is
written far more rarely, at a clean shutdown and otherwise about once a day.
A power cut between the two leaves a wallet that has heard of the
reorganisation beside a chain that has not.

On the next start the node is back on the block that lost. In every release up
to v0.1.18, two things followed:

    * The wallet believed it had read that block, so it did not read it again.
      If the block stayed in the chain after all, its reward and its payments
      were missing from the balance, and nothing said so. Closing and opening
      the wallet did not help; rescanblockchain did.

    * If the block was taken off a second time, which is what usually follows,
      the wallet was asked to call unconfirmed a reward it already called
      abandoned. An assertion in wallet.cpp stopped the node, and stopped it
      again on every start, because the disk said the same thing every time.

It takes a miner, a lost race and a hard stop. Two blocks competed for one
height on this chain twenty-two times in the thirty days before this was
written, and a laptop restarts itself for updates.

WHAT THIS FILE HOLDS DOWN

    1. After the crash the block is read again: its reward and the payment in
       it are counted.
    2. The block is taken off a second time and the node goes on.
    3. A wallet that an older release left in that state survives the same,
       also when its owner had given the payment up by hand in between, and
       rescanblockchain puts its balance right.

One node, regtest, no peers.
"""

import platform
import sqlite3

from test_framework.blocktools import COINBASE_MATURITY
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, assert_greater_than

# The record in which a wallet notes how far it has read the chain. This is the
# key as it stands in the file: the length of the name, then the name.
HOW_FAR = b"\x12bestblock_nomerkle"


class WamWalletCrashTest(BitcoinTestFramework):
    def add_options(self, parser):
        self.add_wallet_options(parser, legacy=False)

    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()
        self.skip_if_no_sqlite()

    # -- helpers -----------------------------------------------------------

    def mine(self):
        return self.nodes[0].get_wallet_rpc("mine")

    def balance(self):
        """What the owner reads: spendable, on its way, and not mature yet."""
        b = self.mine().getbalances()["mine"]
        return b["trusted"], b["untrusted_pending"], b["immature"]

    def take_off(self, block, *, when):
        """Take a block off the chain, and wait until the wallet was told."""
        node = self.nodes[0]
        try:
            node.invalidateblock(block)
            node.syncwithvalidationinterfacequeue()
            node.getblockcount()
        except OSError:
            node.process.wait(timeout=60)
            node.stderr.seek(0)
            said = node.stderr.read().decode("utf-8", "replace").strip()
            raise AssertionError(f"the node stopped {when}: {said}")

    def power_cut(self):
        """No shutdown: nothing is flushed and nobody is told."""
        node = self.nodes[0]
        node.process.kill()
        node.wait_until_stopped(
            expected_ret_code=1 if platform.system() == "Windows" else -9)

    def start_on(self, block):
        """Start again. The chain on the disk has not heard of any of it."""
        self.start_node(0)
        assert_equal(self.nodes[0].getbestblockhash(), block)

    def wallet_file(self):
        return self.nodes[0].wallets_path / "mine" / self.wallet_data_filename

    def read_how_far(self):
        db = sqlite3.connect(self.wallet_file())
        row = db.execute("SELECT value FROM main WHERE key = ?", (HOW_FAR,)).fetchone()
        db.close()
        assert row is not None, "the wallet file has no note of how far it has read"
        return row[0]

    def write_how_far(self, note):
        db = sqlite3.connect(self.wallet_file())
        changed = db.execute("UPDATE main SET value = ? WHERE key = ?", (note, HOW_FAR)).rowcount
        db.commit()
        db.close()
        assert_equal(changed, 1)

    # -- the test ----------------------------------------------------------

    def run_test(self):
        node = self.nodes[0]

        self.log.info("a chain, and somebody on it with coins to pay with")
        self.generate(node, COINBASE_MATURITY + 1, sync_fun=self.no_op)
        somebody = node.get_wallet_rpc(self.default_wallet_name)
        node.createwallet(wallet_name="mine", load_on_startup=True)

        self.log.info("a block that pays this wallet its reward, and carries a payment to it")
        paid = somebody.sendtoaddress(self.mine().getnewaddress(), 10)
        self.generatetoaddress(node, 1, self.mine().getnewaddress(), sync_fun=self.no_op)
        block = node.getbestblockhash()
        assert paid in node.getblock(block)["tx"]

        self.log.info("a clean stop: on the disk, chain and wallet agree")
        self.stop_node(0)
        read_the_block = self.read_how_far()
        self.start_on(block)
        whole = self.balance()
        assert_equal(whole[:2], (10, 0))
        assert_greater_than(whole[2], 0)

        self.log.info("1. the block loses its race and the power goes; then it is read again")
        self.take_off(block, when="when the block was taken off once")
        assert_equal(self.balance()[2], 0)
        self.power_cut()
        self.start_on(block)
        assert_equal(self.balance(), whole)

        self.log.info("2. the block is taken off a second time, and the node goes on")
        self.take_off(block, when="when the block was taken off a second time")
        assert_equal(self.balance()[2], 0)

        self.log.info("3. the same wallet as an older release would have left it")
        self.power_cut()
        self.write_how_far(read_the_block)
        self.start_on(block)
        # This is what the older release showed, so the state is the real one:
        # the block is in the chain and the wallet counts nothing of it.
        assert_equal(self.balance(), (0, 0, 0))

        self.log.info("   the payment is given up by hand, and the block is taken off again")
        self.mine().abandontransaction(paid)
        self.take_off(block, when="on a wallet from an older release")

        self.log.info("   and a rescan puts the balance right")
        self.power_cut()
        self.write_how_far(read_the_block)
        self.start_on(block)
        assert_equal(self.balance(), (0, 0, 0))
        self.mine().rescanblockchain()
        assert_equal(self.balance(), whole)


if __name__ == "__main__":
    WamWalletCrashTest(__file__).main()
