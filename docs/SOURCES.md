# Sources and provenance

Everything was read **only from the original Japanese files**, opened read-only. No original file was modified.
Check your copies against these values before comparing results. With another version of the game, IDs and addresses
change. The tools identify each source explicitly (`--base=`, `--update=`, `--dlc=`… or environment variables).
They check the Title ID, product code, TMD version and content count of each source. A different hash is accepted
with a warning; a wrong Title ID is an error. `python -X utf8 tools/mm4.py sources` prints the result.

**Work only with files you obtained legally and keep locally. Nothing in this repository obtains, decrypts or
redistributes game content.**

| Source | Required | Identification |
|---|---|---|
| Japanese cartridge (`.3ds`/`.cci`, NCSD, decrypted) | **yes** | Title ID `00040000000AFD00`, product `CTR-P-AX4J`, sha256 `c815bff9d8a41bde58bd98a08c698ea0d7a573c06a59c0d8af1144b8ad5b697f` |
| Japanese Update 1.1 (CIA, decrypted) | optional | Title ID `0004000E000AFD00`, product `CTR-U-AX4J`, TMD version 1056, sha256 `01ae10fd86cfbdbe9f04b3bfaa4f58b5529f0346ad013d89fc43644d8c6a9c94` |
| DLC package (CIA, "patched", 532 contents) | optional | Title ID `0004008C000AFD00`, contents 0–531, sha256 `ead7ba42356285e318aa88a384cf167704a266520b6d0a06137a5943d4bf2bcf` |
| Complete official DLC (CIA, 711 contents) | optional | same Title ID, contents 0–710. Used only to read contents of the 532 package that are identical to it (below) |
| Extracted DLC RomFS (folder, one subfolder per index) | optional | **not trusted blindly**: checked content by content (below) |

Every run states which sources were **provided, analysed and absent**. The analysis of BASE alone, BASE + Update or
BASE + Update + DLC is valid, and reports never count a source that was not given (`fontes.json`, `resumo.json` →
`fontes`).

## Cartridge

| Partition | Contents | Read |
|---|---|---|
| 0, the game | RomFS with 8,168 files; ExeFS with `.code` (BLZ-compressed), `banner`, `icon` | all |
| 1, electronic manual (`CTR-P-CTAP`) | `Manual.bcma` (darc of LZ10-compressed darc packages with CLYT layouts) | all |
| 7, system update (`CTR-P-CTAP`) | 62 system CIAs (firmware) | listed by the inventory, **excluded** from the export: no game text |

This is why the inventory counts **9,470** files and the export reads **9,408**: 9,470 − 62 system CIAs. Both
include the ExeFS `icon` of DLC content 0 (version 1.0 missed it in both lists).

## Update 1.1

One NCCH (`.app` index 0 of the TMD). Its RomFS has 30 files (`.nut` scripts, 5 `.msg`, 4 `.nam`, `revision.dat`,
one menu icon…), plus a new `.code` and `icon`. **Rule:** a path present in 1.1 replaces the cartridge file. Export
rows of replaced cartridge files have `vale_no_jogo = substituido_pela_1.1`. Update 1.1 changes **13 texts**
(12 changed, 1 new) in those files; everything else in them is identical to the cartridge. See `mudancas_1_1.tsv`
and [REINSERTION.md](REINSERTION.md#5-base-update-11-and-dlc).

## DLC: what each number means

| Number | Meaning |
|---|---|
| **532** | contents in the TMD of the DLC package documented here (indices 0–531). In both packages, Content ID = TMD index |
| **711** | contents in the complete official DLC (0–710). Contents 532–710 exist only there; the export reads the 532 package, so it documents 532 |
| **711 catalogue entries** | `ContentInfoArchive_JPN_ja.bin` (in content 0) lists 711 items, because it is the same catalogue file in both packages. Entries ≠ contents present |
| **68** | contents stored as plain (no-crypto) NCCH: read directly |
| **464** | contents stored as fixed-key NCCH. The tools **do not decrypt** them |
| **440** of the 464 | header identical (bytes 0x100–0x188 and 0x190–0x200, which include the ExeFS/RomFS hashes) to the same index in the 711 package → read from that package, where they are plain |
| **24** of the 464 | header differs: the 532 package replaced their RomFS (indices 33–35, 42–50, 91, 139, 461–470) |
| **12** of those 24 | indices 91, 139 and 461–470: readable **only** from an extracted folder, accepted only if every file matches a manifest of names, sizes and SHA-256 |
| **12** of those 24 | indices 33–35 and 42–50: the manifest says their RomFS is **empty** (0 files) |

Every content gets a `modo` (mode) and a `fonte` (where it was read from) in `dlc_conteudos.json`:
`claro` (plain), `chave_fixa_igual_oficial`, `chave_fixa_romfs_substituido`. The provenance check per content is:
- `extracao_confere`: the extracted folder matches the direct reading exactly;
- `EXTRACAO_DIVERGE`: the folder differs → the folder is ignored for that content, and the run reports it;
- `extraido_verificado`: no direct reading is possible, but every file matches the manifest;
- `romfs_sem_arquivos_pelo_manifesto`: empty RomFS;
- otherwise the content is listed as **unavailable**, never guessed.

On our copies, the extracted folder (520 subfolders) matches the direct reading for all 508 contents that can be read
directly.

## Tools and versions

- Python 3.11+ (developed on 3.13), standard library only.
- Container readers (NCSD, NCCH, RomFS/IVFC, CIA/TMD, BLZ, LZ10, LZ11, darc) are in
  [`tools/mm4doc/conteiner.py`](../tools/mm4doc/conteiner.py), and the writers are in [`tools/mm4kit/`](../tools/mm4kit/).
  They were written for this work and **refuse encrypted content**: there is no decryption routine.
- The `.code` decompression was checked by hash against an executable proven in a playable build.
