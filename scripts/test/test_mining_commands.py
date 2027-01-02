#!/usr/bin/env python3
# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
"""check_mining_commands.py is shown pages that are right and pages that are wrong.

    python3 scripts/test/test_mining_commands.py

The wrong ones include the two that stood in this repository from its first
public commit until 31 December 2026, word for word.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_mining_commands as check  # noqa: E402

RIGHT = {
    "the guide's command":
        "./wam-miner -o stratum+ssl://pool.wamcoin.org:3336 -u YOUR_ADDRESS -t 4\n",
    "the same on Windows":
        ".\\wam-miner.exe -o stratum+ssl://pool.wamcoin.org:3336 -u YOUR_ADDRESS -t 4\n",
    "as a page of the site carries it":
        "<pre><code>./wam-miner -o stratum+ssl://pool.wamcoin.org:3336 -u A.rig1 -t 4</code></pre>\n",
    "an address written with angle brackets":
        "wam-miner -o stratum+tcp://127.0.0.1:3333 -u <your WAM address>.livingroom\n",
    "a service, one option on each line":
        "ExecStart=/opt/wam-current-bin/wam-miner \\\n    -o stratum+tcp://127.0.0.1:3333 \\\n"
        "    -u twam1qexample.server \\\n    -t 4 \\\n    --no-colour\n\nRestart=always\n",
    "the pool's own page, in JavaScript":
        "    `./wam-miner -o ${scheme}://${host}:${chosen.port} -u YOUR_ADDRESS.rig1 -t 4`);\n",
    "a sentence about the scheme, which is no command":
        "`stratum+ssl://` encrypts the connection, or use `stratum+tcp://pool.wamcoin.org:3333`\n",
    "another program told to write to a file":
        "curl -o wam.tar.gz https://wamcoin.org/downloads/v0.1.18/wam.tar.gz\n",
    "a quotation, marked as one":
        "    xmrig -a rx/wam -o stratum+tcp://pool.example.org:3333   # wam:quote-line\n",
}

WRONG = {
    "the README, 9 August to 31 December 2026": (
        "xmrig -a rx/wam -o stratum+tcp://pool.example.org:3333 -u W....rig1 -p x\n",  # wam:quote-line
        "xmrig"),
    "the pool's page over the same months": (
        "    `xmrig -a rx/wam -o ${scheme}://${host}:${chosen.port} \\\\\\n` +\n"        # wam:quote-line
        "    `      -u YOUR_W_ADDRESS.rig1 -p x --keepalive`);\n",
        "xmrig"),
    "an option our miner does not take": (
        "./wam-miner -o stratum+tcp://pool.wamcoin.org:3333 -u A --keepalive\n",
        "--keepalive"),
    "the same option on the next line of a service": (
        "ExecStart=/usr/bin/wam-miner \\\n    -o stratum+tcp://127.0.0.1:3333 \\\n    --donate-level 1\n",
        "--donate-level"),
    "a miner named by its long option": (
        "cpuminer -a randomx --url stratum+tcp://pool.wamcoin.org:3333 -u A\n",
        "cpuminer"),
}


def main():
    options = check.miner_options()
    bad = 0
    if not {"-o", "--url", "-u", "-t", "--no-colour"} <= options:
        print(f"  FAIL  the miner's own options were not read from its source: {sorted(options)}")
        bad += 1
    for name, text in RIGHT.items():
        said = check.faults(text, options)
        print(f"  {'ok  ' if not said else 'FAIL'}  accepted: {name}")
        if said:
            print(f"        {said}")
            bad += 1
    for name, (text, word) in WRONG.items():
        said = check.faults(text, options)
        good = len(said) == 1 and word in said[0][1]
        print(f"  {'ok  ' if good else 'FAIL'}  refused:  {name}")
        if not good:
            print(f"        expected one fault that names {word}, got {said}")
            bad += 1
    print(f"\n  {len(RIGHT) + len(WRONG)} texts, {bad} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
