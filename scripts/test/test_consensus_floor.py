#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""consensus_floor.py sees every rule move, and nothing else.

Each number, string, word and constant that a shared network is set to is
changed by itself, and so is each definition of src/wam/wam-params.h. The
fingerprint has to change with it, unless the setting is in the list below of
what decides no block. A setting that is in neither place fails here: somebody
has to say which it is.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import consensus_floor as floor  # noqa: E402

CHAIN = (ROOT / floor.CHAINPARAMS).read_text(encoding="utf-8")
PARAMS = (ROOT / floor.PARAMS).read_text(encoding="utf-8")
NO_RULE = {"consensus.nMinimumChainWork", "vSeeds", "vFixedSeeds", "nPruneAfterHeight", "m_assumed_blockchain_size",
           "m_assumed_chain_state_size", "chainTxData", "fDefaultConsistencyChecks", "m_is_mockable_chain"}
NO_RULE_IN_PARAMS = {"WAM_BIP44_COIN_TYPE", "WAM_DECIMALS", "WAM_REGTEST_GENESIS_TIME", "WAM_REGTEST_P2P_PORT",
                     "WAM_MAINNET_RPC_PORT", "WAM_TESTNET_RPC_PORT", "WAM_REGTEST_RPC_PORT"}
SAME = floor.fingerprint_text(CHAIN, PARAMS)
bad, seen = [], 0


def ask(what, want, chain=CHAIN, params=PARAMS):
    global seen
    seen += 1
    if (floor.fingerprint_text(chain, params) != SAME) != want:
        bad.append(f"{what}: {'not seen' if want else 'called a rule'}")


def put(text, old, new, after=""):
    at = text.index(old, text.index(after))
    return text[:at] + new + text[at + len(old):]


# Every definition, found by its name and not by the pattern under test.
names = re.findall(r"^static constexpr [\w ]+\*? +(WAM_\w+)(?:\[\w+\])? *=", PARAMS, re.M)
assert len(names) >= 32, f"only {len(names)} definitions were found in {floor.PARAMS}"
for name in names:
    m = re.search(rf"^static constexpr [^;]*?\b{name}\b[^=;]*=\s*(?:\{{[^0-9;]*?|\"?)([0-9A-Za-z])", PARAMS, re.M)
    at = m.start(1)
    ask(name, name not in NO_RULE_IN_PARAMS,
        params=PARAMS[:at] + ("7" if PARAMS[at] != "7" else "6") + PARAMS[at + 1:])

# Every value in the constructors, line by line: a setting begins at eight
# spaces, and what is deeper belongs to the one above it.
network, setting, values, offset = "", "", 0, 0
for line in CHAIN.splitlines(keepends=True):
    opened = re.match(r"class (\w+)", line)
    network = opened.group(1) if opened else "" if line.startswith("}") else network
    begins = re.match(r" {8}(?:assert\()?([\w.]+)", line)
    setting = begins.group(1) if begins else setting
    code = re.sub(r"/\*.*?\*/|//.*", lambda m: " " * len(m.group(0)), line)
    if network in ("CMainParams", "CTestNetParams", "CRegTestParams") and line.startswith(" " * 8):
        for m in re.finditer(r'(?<=")[\w.]+(?=")|\b\d\w*|\b(?:true|false|WAM_\w+|NEVER_ACTIVE|ALWAYS_ACTIVE|NO_TIMEOUT)\b', code):
            old, a, b = m.group(0), offset + m.start(), offset + m.end()
            new = {"true": "false", "false": "true"}.get(old, old[:-1] + ("7" if old[-1] != "7" else "6"))
            rule = network != "CRegTestParams" and not any(setting == n or setting.startswith(n + ".") for n in NO_RULE)
            values += rule
            ask(f"{network} {setting}: {old} -> {new}", rule, chain=CHAIN[:a] + new + CHAIN[b:])
    offset += len(line)
assert values >= 110, f"only {values} values were found in {floor.CHAINPARAMS}"

# What a release may add one day, and what it may do to the text alone.
MAIN = "class CMainParams"
ask("a new checkpoint", True, chain=put(CHAIN, "{0, consensus.hashGenesisBlock},",
                                        '{0, consensus.hashGenesisBlock}, {90000, uint256S("0x7")},', MAIN))
ask("a setting nobody has heard of", True, chain=put(CHAIN, "bech32_hrp =", "m_new_rule = 7; bech32_hrp =", MAIN))
ask("a rule turned on for mainnet that regtest has on", True,
    chain=put(CHAIN, "consensus.enforce_BIP94 = false", "consensus.enforce_BIP94 = true", MAIN))
ask("comments", False, params=PARAMS + "\n// static constexpr int WAM_COIN = 7;\n/* const int A = 7; */\n",
    chain=put(CHAIN, "bech32_hrp =", "// see src/*.h\n// consensus.powLimit = 7;\n/* m_new_rule = 7; */ bech32_hrp =", MAIN))
ask("the genesis block without its labels", False, chain=re.sub(r"/\*n?\w+=\*/", "", CHAIN))
ask("other spacing", False, params=PARAMS.replace(" = ", "  =\n  "),
    chain="".join(line if re.search(r'//|\*|"', line) else re.sub(r"(?<=[=,(;{]) *(?=\S)", "\n      ", line)
                  for line in CHAIN.splitlines(keepends=True)))
if floor.fingerprint_text(CHAIN, "") is not None or floor.fingerprint_text("", PARAMS) is not None:
    bad.append("a file with no rule in it was read as one")

for b in bad:
    print(f"  FAIL  {b}")
if bad:
    sys.exit(1)
print(f"  ok    {seen} changes, each by itself: every rule is seen and nothing else is")
