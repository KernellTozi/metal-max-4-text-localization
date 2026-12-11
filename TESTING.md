# Testing

## 1. Synthetic tests (no game files needed)

```powershell
python -X utf8 -B tools/testes/teste_kit.py                # 13 tests: formats, codes, executable, IPS
python -X utf8 -B tools/testes/teste_consolidacao.py       # 17 tests: one or more per fix of 2.1.0 and 2.1.1
python -X utf8 -B tools/testes/teste_fontes_texturas.py    # 13 tests: fonts, widths, textures, commands
python -X utf8 -B tools/testes/teste_patches.py            # 6 tests: BPS and VCDIFF with separate decoders
python -X utf8 -B tools/testes/teste_repositorio.py        # 3 tests: links, MODULES.md examples, publication audit
```

Each prints its result and exits 1 on any failure. GitHub Actions runs all of them on Windows and Linux, with
Python 3.11 and 3.13; the Linux job also applies every VCDIFF patch with `xdelta3`.

`teste_consolidacao.py` covers the 2.1.0 fixes, each with a test that failed before the fix:
- control codes inside each branch (`$?s(Olá $_0,Olá $_1)` → `$?s(Olá,Olá)` is an error), per-page order;
- a failed cartridge check blocks delivery; the translated SMDH goes into the cartridge with its ExeFS hash;
- outputs: existing ROM, ROM inside the output folder, ROM equal to a source, a report that cannot be written, a ROM
  that appears during the build — nothing is delivered, nothing is left behind;
- sources: an explicit source that does not exist, a DLC manifest from another source, contents read from a folder
  without a manifest labelled as not verified;
- empty / untranslated / fuzzy / `<!empty>` counted apart; `<!empty>` refused where the format cannot hold it;
  UTF-16 TSV, line breaks inside cells, duplicate keys, missing columns;
- `check-code` reports validated and ignored entries and fails when none was validated; optional provenance by hash;
- IPS: bad header, missing `EOF`, truncated records, incomplete RLE, offsets past the file, wrong file size,
  records at `0x454F46`, the 65,535-byte limit;
- variants: automatic, explicit, unknown, update asked for but not given;
- executable: a pointer inside another changed region or inside referenced text, protected u16 fields, every byte
  outside the changed areas compared;
- publication audit: files tracked by git despite `.gitignore`, upper-case extensions, keys and credentials;
  content staged in the git index but changed or deleted on disk (2.1.1).

The older list (formats and containers in `teste_kit.py`):

They build every format from scratch and test round trips and edge cases:
- `.msg` with pages, accents, shared IDs (split or kept), speaker names; corrupt (truncated) file;
- `.nam` + `.arr`: in place, freed space reused, append with redirect, no known reference (error), 16-bit reach (error);
- u16 table detection; SETU with an empty slot; `menu.text.txt` in place; `name_npc.arr` CRC keys; `staff_list.arr`
  shared strings;
- SMDH, DLC catalogue and name fields at and beyond their limits;
- LZ10/LZ11 (including empty and 1-byte input), IPS (with the `EOF` marker inside the data), `pack`;
- manual: darc → LZ10 darc → CLYT, box buffer growth, unknown box (error);
- RomFS: rebuild with a bigger file, hash tree verification, adding a file (error), corruption detected;
- executable: absolute pointers vs PC-relative references, in-place change, repacking a run, blocked cases, IPS;
- `.po` (multi-line, fuzzy, `{END TEXTBOX}`, `<!empty>`) and `.tsv`; the same key translated twice (error);
- control codes: speaker key translated, substitution lost, page lost, choice argument lost, stray `$`/`@` (errors).

## 2. Tests on your own files (local only)

These need the original files, and their results are not published. The maintainers ran them for 2.0.0, and again
for 2.1.0 where the code changed:

| 2.1.0 test | Result |
|---|---|
| Control-code checker on the 60,046 original texts against themselves | 0 errors (3 texts have codes inside branches) |
| Full build with the synthetic translation, written into a copy of the cartridge, with every new check | same 808 problems in the first pass, 407 keys removed, then 0 errors; 47 s; status `ok`; IVFC tree, superblocks, every ExeFS member hash, 371 changed files, `.code` and the translated SMDH verified; test cartridge deleted |
| Fonts: the five fonts read, accented letters added (copies of base glyphs), read back | all five: map, widths and old sheets unchanged, new glyphs exact; `font_main14` (946 sheets of 32×32) grew to 949; the Brazilian Portuguese font made with the project's own tool (40 sheets, 3,818 glyphs) read by `fonte.py` |
| Textures: a random sample of F3XT, BCLIM, CGFX and `map/tex/pack` entries (up to 256×256) | 202 textures in RGBA8, RGB8, RGBA4, RGBA5551, RGB565, L8, ETC1 and ETC1A4: decode → encode identical for every direct format, unchanged `trocar` gives the same file for all; 0 failures. 17 larger ones skipped for time (pure-Python decoder) |

The 2.0.0 tests:

| Test | Result |
|---|---|
| Identity round trip: every `.msg`, `.nam`, `.set`, `menu.text.txt`, `name_npc.arr`, `staff_list.arr`, SMDH, catalogue and `cN/tN` file rebuilt with its own text | 405 + 40 + 2 + 1 + 1 + 1 + 3 + 1 + 67 files **byte-identical**; manual: same texts after LZ10 recompression |
| Executable: every BASE string replaced by a text of the same byte length or shorter | 1,226 / 1,250 accepted; 24 blocked (reference to the middle) |
| Manual: 614 boxes of the large version at twice the length | all re-read correctly; the other boxes unchanged |
| `map/tex/pack`: entry replaced and recompressed | re-read identical; the other 6,878 entries byte-identical |
| DLC content 0: catalogue changed, `.app` rebuilt | hash tree and superblock valid; the other 196 files identical |
| Cartridge rebuilt with a changed `name_npc.arr` and `.code` | about 3 s; IVFC tree, both superblocks, changed files and partitions verified; re-exported names correct |
| Full build with a synthetic translation of every format (38,047 entries: all executable, `.nam`, `.set`, menu, NPC, staff, SMDH, manual and catalogue keys, plus 8,796 dialogue IDs), BASE and 1.1 | first `validate`: 808 problems listed **in one pass** (texts longer than the room they have: `itemlist.nam` past its 16-bit reach, `sysmsg_message.nam` entries with no known reference, executable strings with a reference to their middle). Those 407 keys removed → 0 errors. Build: 53 s; 371 RomFS files and `code.ips` per variant; 46,652 keys and 7,603 references re-read in BASE (46,653 in 1.1); 1,225 / 1,172 executable strings re-read; DLC content 0 rebuilt; 55 BASE→1.1 differences reported, not guessed |
| Same build written into a copy of the cartridge (`--rom`) | IVFC tree, both superblocks, 371 changed files, `.code` and the three partitions verified; test ROM deleted |
| Clean room: a fresh copy of this repository, only the commands of [QUICKSTART.md](QUICKSTART.md), sources given by environment variables | synthetic tests ok; `sources` with all sources and with `--sem-update --sem-dlc`; export: 9,408 files, 64,307 records, 0 Japanese outside the records; `.pot`: 53,786 entries in 488 files; the 64,251 `sha1_texto` of `data/mapa_de_textos.tsv` all match; `validate` and `build` of a small TSV (menu, `.set`, `.nam`, NPC, dialogue, manual, executable): 0 errors, LayeredFS for both variants; second build into the same folder refused; changed original refused; BASE-only build ok; publication audit ok with the user's `saida/` present; 286 s for the whole run |

A *synthetic translation* replaces only the readable parts of each text by Latin filler, keeps every control code,
and mixes shorter and longer texts. It is a structural test, not a translation.

## 3. In the game

Only a person playing can confirm line width, fonts, which strings appear, and that nothing hangs. The maintainers
of this repository do not run the game automatically. See [docs/STATUS.md](docs/STATUS.md) for what was confirmed
in gameplay.
