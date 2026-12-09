# Sources and provenance

The documentation was taken **only from the original Japanese files**, opened read-only. No game file was modified.
Check your copies against these hashes before comparing results: with another version of the game, IDs and addresses change.

| Source | File | Identification |
|---|---|---|
| Japanese cartridge | `Metal Max 4 - Gekkou no Diva (Japan).3ds` (1 GiB, NCSD) | product `CTR-P-AX4J`, TitleID `00040000000AFD00`, sha256 `c815bff9d8a41bde58bd98a08c698ea0d7a573c06a59c0d8af1144b8ad5b697f` |
| Japanese Update 1.1 | decrypted CIA, TitleID `0004000E000AFD00`, TMD version 1056 | sha256 `01ae10fd86cfbdbe9f04b3bfaa4f58b5529f0346ad013d89fc43644d8c6a9c94`, md5 `8888CC1DDDA2031EDDCD0FF14051F5FB` |
| DLC (Internet Archive dump) | `Metal Max 4 - Gekkou no Diva Patched DLC Decrypted.cia`, 532 contents | sha256 `ead7ba42356285e318aa88a384cf167704a266520b6d0a06137a5943d4bf2bcf`, md5 `E8170ACA3C459BC505F85BD6A54665D3` |

## What was read from each

### Cartridge

| Partition | Contents | Read |
|---|---|---|
| 0, the game | RomFS with 8,168 files; ExeFS with `.code`, `banner`, `icon` | all |
| 1, electronic manual | `Manual.bcma` (`darc` archive with the pages) | all |
| 7, system update | Nintendo firmware | **excluded**: not game text |

### Update 1.1

RomFS with 30 files (`.nut` scripts, `revision.dat`, one menu icon…) and a new `.code`.

**Rule:** when a path exists in 1.1, it replaces the cartridge's. In the export those cartridge rows have `vale_no_jogo = substituido_pela_1.1` ("replaced by 1.1"). Update 1.1 changes **13 texts** (12 changed, 1 new) in 5 `.msg` and 4 `.nam` files.

### DLC

- 532 contents, identified by their **TMD index** (`dlc/0000` … `dlc/0531`).
- Content 0 holds the catalogue (`ContentInfoArchive_JPN_ja.bin`) and the icons.
- 68 contents are plain (unencrypted) NCCH. The other 464 use fixed-key NCCH; their RomFS was taken from an extraction of the same CIA prepared beforehand (the tools accept it through `MM4_DLC_EXTRAIDA`). For 440 of them the header — including the ExeFS and RomFS hashes, which are in clear text — is identical to the same content ID in the complete official DLC (711 contents). In the other 24 (indices 33–35, 42–50, 91, 139 and 461–470) the Archive patch replaced the RomFS.
- 12 contents have an empty RomFS.

## Tools and versions

- Python 3.13, standard library only. No third-party program was run.
- Container readers (NCSD, NCCH, RomFS/IVFC, CIA/TMD, BLZ, LZ10, LZ11, darc) are in [`tools/mm4doc/conteiner.py`](../tools/mm4doc/conteiner.py). They were written for this work and **refuse encrypted content**: there is no decryption routine. Use decrypted dumps of your own copy.
- The `.code` decompression was checked by hash against the executable used by our translation project (`aaff1649…`).
