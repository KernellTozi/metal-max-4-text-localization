# Metal Max 4: Gekkou no Diva — complete text documentation (Japanese)

A technical map of **every piece of text** in *Metal Max 4: Gekkou no Diva* (Nintendo 3DS, KADOKAWA GAMES, 2013), extracted byte by byte from the original Japanese release: cartridge, Update 1.1 and DLC.

It exists to help fans translate the game into **any language**, in the spirit of what **Metal Dreamers** did for Metal Max 3. Everything the game can show is located here — dialogue, menus, HUD, tutorials and guide, items, enemies, skills, shops, credits, the electronic manual, the HOME menu title and the DLC catalogue — with the key that finds each text in its file, the file formats, the control codes and the size limits you need to put a translation back.

It was produced while making the Brazilian Portuguese fan translation, and includes the tools we use to check our own build for leftovers.

> **This repository does not contain the game, and it does not contain the game's text.** It holds documentation, tools and a text map (IDs, addresses, sizes, codes, hashes). The tools regenerate the Japanese text from **your own legally obtained copy**.

---

## Contents

| Folder | What is in it |
|---|---|
| [`docs/`](docs/) | [File formats](docs/FILE_FORMATS.md) · [Control codes](docs/CONTROL_CODES.md) · [Translation guide](docs/TRANSLATION_GUIDE.md) · [Text in images](docs/TEXT_IN_IMAGES.md) · [Volume comparison](docs/COMPARISON.md) · [Sources and hashes](docs/SOURCES.md) · [Data dictionary](docs/DATA_DICTIONARY.md) |
| [`tools/`](tools/) | Python readers (standard library only) that redo the whole extraction from the originals, export gettext templates and check a translated build for leftover Japanese |
| [`data/`](data/) | Map of all 64,161 texts **without the text** (file, key, offset, bytes, pages, codes, script label, hash), inventory of the 9,469 files, coverage proof, control-code census, size budgets |

### What is *not* included, and how to get it

To respect KADOKAWA's rights, the Japanese text itself is not published. Running the tools on your own copy (a few minutes) creates it in `saida/`:

| Not included | What it is | Created by |
|---|---|---|
| `saida/textos_jp/todos.tsv` + one TSV per category | Every text, with its key, offset and notes | `02_exportar_textos.py` |
| `saida/locale/ja_JP/**/*.pot` | gettext templates ready for Poedit/Weblate (920 files, 64,161 entries) | `03_gerar_po.py` |
| `saida/textos_jp/mudancas_1_1.tsv` | Text-by-text changes made by Update 1.1 | `02_exportar_textos.py` |
| Transcriptions of the 100 textures with Japanese | The words drawn in each texture | listed in `data/texturas_com_texto.tsv`; transcribe from the texture itself |

Every row of [`data/mapa_de_textos.tsv`](data/mapa_de_textos.tsv) carries a `sha1_texto` hash (SHA-1 of the unescaped text, first 12 hex digits), so you can confirm that your export matches ours line by line.

The tools and data use Portuguese names (`dialogos`, `chave`, `arquivo`…); [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) translates every one.

## The numbers

![Japanese characters per category](docs/img/jp_por_categoria.svg)

| Category | Texts | Japanese characters | Where |
|---|---:|---:|---|
| Dialogue | 28,741 IDs (26,721 cartridge + 2,020 in the 5 files replaced by 1.1) | 696,993 | `xls/npc/**/*.msg` |
| Speaker names | 617 | 1,461 | `NAME` section of `.msg` |
| Name lists and system messages | 18,738 | 167,707 | `xls/data/*.nam`: items, enemies, skills, battle, guide, Wanted, maps, system, titles… |
| Descriptions | 2,737 | 103,076 | `xls/setumei_*.set`: items and skills |
| Menu labels | 360 | 1,557 | `menu/menu.text.txt` |
| NPC names | 40 | 132 | `xls/data/name_npc.arr` (looked up by CRC32) |
| Staff credits | 617 | 4,040 | `xls/data/staff_list.arr` |
| Electronic manual | 4,128 boxes | 42,886 | `Manual.bcma` (CLYT layouts, UTF-16) |
| Executable strings | 2,416 | 11,702 | `exefs/.code`, cartridge and 1.1 |
| HOME menu title | 12 | 64 | SMDH (Japanese and English) |
| DLC catalogue | 1,422 (711 titles + 711 descriptions) | 10,268 | `ContentInfoArchive_JPN_ja.bin` |
| DLC character/vehicle names | 128 | 570 | `cN.bin`, `tN.bin` |
| Script literals (mostly debug) | 2,797 | 27,021 | `.nut` (Squirrel bytecode) |
| Internal development lists | 1,408 | 15,627 | `namelist.txt` |
| Text in images | 100 textures with Japanese (+58 with other text) | — | [docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md) |

- **Total:** 64,161 texts in 9,407 files read (cartridge, manual, Update 1.1 and the 532 DLC contents).
- **Script labels:** 27,738 recovered through CRC32; 18,476 of the 26,721 dialogue IDs get the name of the script label that calls them.
- **Update 1.1:** changes 13 texts (12 changed, 1 new) in 5 `.msg` and 4 `.nam` files.
- **Control codes:** 100 distinct forms, 12,581 occurrences.

### How big is a translation?

![Displayed characters per category, Japanese vs. Brazilian Portuguese](docs/img/volume_por_categoria.svg)

A European-language translation needs roughly **twice the characters** of the Japanese (about 1.4 million characters of dialogue in Portuguese), but **fewer bytes**, because Japanese uses 3 bytes per character in UTF-8. Screen width, not file size, is the real constraint. Details in [docs/COMPARISON.md](docs/COMPARISON.md).

## How we know nothing was left out

1. **Every file** of the three sources was listed (9,469 files) and scanned byte by byte — also inside LZ10, LZ11 and BLZ compression — for UTF-8, UTF-16LE and Shift-JIS text.
2. Every format that holds text has its own reader, which follows the file's structure (IDs, pointers, tables) instead of guessing.
3. For every file, the Japanese characters found by the raw scan were compared with those exported by the readers ([`data/cobertura.tsv`](data/cobertura.tsv)). Result: **no file has Japanese text outside the export.**
   - Files without a reader (models, textures, video, audio) produced 56 text-like fragments. All were reviewed: pixel and video patterns such as 枚\n枚\n… and repeated ヰグ.
   - UTF-16 in those binaries only produces noise (8.1 million false fragments), so it is searched only where the game really uses it: the SMDH and the manual.
   - No game text uses Shift-JIS.
4. A second, deeper pass (`tools/07_verificacao_profunda.py`) opened **every entry** of `map/tex/pack` (6,879, all decompressed) and `voice/pack` (6,434), searched for compressed blocks embedded in the middle of 2,059 other files, and searched the executable for UTF-16 and Shift-JIS strings. It found nothing new: only the manual pages already exported, and audio/pixel noise.
5. Text drawn in images has no bytes to find, so all 9,774 textures were inspected visually ([docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md)).

## Quick start

Requirements: Python 3.11+ and decrypted dumps of your own copy (check them against [docs/SOURCES.md](docs/SOURCES.md)).

```powershell
$env:MM4_ROM_JP    = 'D:\path\Metal Max 4 - Gekkou no Diva (Japan).3ds'
$env:MM4_UPDATE_JP = 'D:\path\Update v1.1 Decrypted.cia'
$env:MM4_DLC_ARCHIVE = 'D:\path\DLC Decrypted.cia'
python -X utf8 -B tools/01_inventario.py          # inventory and raw scan
python -X utf8 -B tools/02_exportar_textos.py     # all texts -> saida/textos_jp/
python -X utf8 -B tools/03_gerar_po.py            # gettext templates -> saida/locale/ja_JP/
python -X utf8 -B tools/05_codigos_controle.py    # control-code census and size budgets
```

Then follow the [translation guide](docs/TRANSLATION_GUIDE.md): what to translate first, the `.po` workflow, fonts, how to write each format back, and how to check your build for leftovers.

| Script | Purpose |
|---|---|
| `01_inventario.py` | Lists every file of the three sources; raw scan for Japanese text |
| `02_exportar_textos.py` | Exports every text by format. Pass a folder to export a translated build instead |
| `03_gerar_po.py` | One `.pot` per game resource (`msgctxt` = key, `msgid` = Japanese) |
| `04_texto_em_imagem.py` | Builds the textures-with-text table from a visual classification |
| `05_codigos_controle.py` | Control-code census and per-category size budgets |
| `06_montar_repositorio.py` | Splits the public documentation from the text package (maintainers) |
| `07_verificacao_profunda.py` | Deep pass: package entries, embedded compressed blocks, other encodings |
| `08_residuos_traducao.py` | Lists every Japanese leftover in a translated build, classified by visibility |
| `09_comparar_volumes.py` | Compares text volume original vs. translation and draws the charts |

## The five things translators miss most

From our own experience (details in [the guide](docs/TRANSLATION_GUIDE.md#7-lessons-from-the-brazilian-portuguese-translation)):

1. **NPC names** come from `xls/data/name_npc.arr`, not from the dialogue. `$!?(key)` / `$!!(key)` only hold a lookup key.
2. **Shop names, bags, item commands, stat labels, tank names, paint colours and creation styles** are strings inside the executable, not in any data file.
3. **Choices** (`$WSB(はい,いいえ)`) are displayed text inside a control code — translate them.
4. **Titles/nicknames** live in their own small files (`sysword_toorina*.nam`).
5. With Update 1.1 installed, the game uses the **update's** `.code` and scripts — patch those.

## Credits and legal

- Research and tools: the Metal Max 4 Brazilian Portuguese fan-translation project.
- Inspiration and `.pot` conventions (`{END TEXTBOX}`, `<!empty>`): the *mm3-script* repository by **Metal Dreamers**.
- *Metal Max* is a trademark of KADOKAWA / Enterbrain. This is a non-commercial fan work with no affiliation with the rights holders. No game data, text or assets are distributed here.
