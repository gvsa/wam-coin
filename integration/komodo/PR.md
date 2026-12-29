WAM: add an electrum server

Adds `wamcoin.vslabs.co.in` to `electrums/WAM`, run by Jeeves. Nothing is removed: our own two, `electrum.wamcoin.org` and `electrum2.wamcoin.org`, are offline for the moment and will be back under the same names, so please keep their entries.

With this one and `wam.zcd.lol`, WAM has two working servers again, run by two different people. Measured on 2026-12-26 at 17:11 UTC, certificates verified:

| | wam.zcd.lol | wamcoin.vslabs.co.in |
|---|---|---|
| software | ElectrumX 2.0.0 | ElectrumX 2.0.1 |
| height over SSL, port 50002 | 70330 | 70330 |
| height over WSS, port 50004 | 70330 | 70330 |
| certificate until | 2027-01-31 | 2027-03-25 |

Both give the genesis `d8d3debea987b62a0934c3980d62bffbb6e16aa797d19891d4fcc9b9fb11d7e9`. Our own node was at 70330 at the same time.
