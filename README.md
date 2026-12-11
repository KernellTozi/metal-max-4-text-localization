# Metal Max 4: Gekkou no Diva — text documentation and translation toolkit (Japanese)

[![tests](https://github.com/KernellTozi/metal-max-4-text-localization/actions/workflows/tests.yml/badge.svg)](https://github.com/KernellTozi/metal-max-4-text-localization/actions/workflows/tests.yml)

A technical map of the text in *Metal Max 4: Gekkou no Diva* (Nintendo 3DS, KADOKAWA GAMES, 2013), extracted from
the original Japanese release (cartridge, Update 1.1 and DLC): every text our readers and scans found, with the
proof described below. It comes with the tools to go all the way back:

**your copy → identify → extract → export (.pot) → translate → validate → reinsert → rebuild → LayeredFS / cartridge**

## What this repository is, and is not

- A **technical reference**: formats, control codes, where each text lives, limits, and how each claim was checked.
- An **optional toolkit**: modules you can use one by one in your own method (control-code checks, PO/TSV reading,
  text-format writers, executable strings, fonts, textures, widths, patches, containers). The pipeline above is one
  way to use them, not a requirement. [Tools map](docs/TOOLS_MAP.md) · [Using the modules](docs/MODULES.md).
- **Not** a translation, a tutorial, a machine-translation system or a GUI. It does not tell you how to translate.

It exists to help fans translate the game into **any language**, in the spirit of what **Metal Dreamers** did for
Metal Max 3. It was produced while making the Brazilian Portuguese fan translation. The toolkit is independent of
that translation: it contains none of its texts, fonts, art or mods.

> **This repository contains neither the game nor its text.** It holds documentation, tools and a text map (IDs,
> addresses, sizes, codes, hashes). The tools regenerate the Japanese text from **your own legally obtained copy**,
> and contain no decryption.

Start here: **[QUICKSTART.md](QUICKSTART.md)**. What works and how well it was tested: **[docs/STATUS.md](docs/STATUS.md)**.

---

## Contents

| Folder / file | What is in it |
|---|---|
| [`QUICKSTART.md`](QUICKSTART.md) | From your cartridge to a translated build, in 5 commands |
| [`docs/`](docs/) | [Tools map](docs/TOOLS_MAP.md) · [Using the modules](docs/MODULES.md) · [File formats](docs/FILE_FORMATS.md) · [Control codes](docs/CONTROL_CODES.md) · [Translation guide](docs/TRANSLATION_GUIDE.md) · [Reinsertion](docs/REINSERTION.md) · [Sources and DLC provenance](docs/SOURCES.md) · [What each number counts](docs/NUMBERS.md) · [Leftover check](docs/LEFTOVERS.md) · [Fonts and graphics](docs/FONTS_AND_GRAPHICS.md) · [Text in images](docs/TEXT_IN_IMAGES.md) · [Videos](docs/AUDIOVISUAL.md) · [Status](docs/STATUS.md) · [Known issues](docs/KNOWN_ISSUES.md) · [Roadmap](docs/ROADMAP.md) · [Volume comparison](docs/COMPARISON.md) · [Data dictionary](docs/DATA_DICTIONARY.md) |
| [`tools/`](tools/) | `mm4.py` (command line), `mm4doc/` (readers), `mm4kit/` (writers, fonts, textures, patches, build), `01`–`09` (documentation pipeline), `testes/` (tests, run on Windows and Linux by GitHub Actions). Python 3.11+, standard library only |
| [`data/`](data/) | Map of all texts **without the text** (file, key, offset, bytes, pages, codes, script label, hash), file inventory, coverage proof, control-code census, size budgets |
| [`TESTING.md`](TESTING.md) · [`CHANGELOG.md`](CHANGELOG.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`AGENTS.md`](AGENTS.md) | how it was tested, what changed, how to contribute |

### What is *not* included, and how to get it

To respect KADOKAWA's rights, the Japanese text itself is not published. Running the tools on your own copy (a few
minutes) creates it in `saida/`:

| Not included | What it is | Created by |
|---|---|---|
| `saida/textos_jp/todos.tsv` + one TSV per category | Every text, with its key, offset and notes | `02_exportar_textos.py` |
| `saida/locale/ja_JP/**/*.pot` | gettext templates for Poedit/Weblate: 488 files, 53,786 translation tasks | `03_gerar_po.py` |
| `saida/locale_tecnico/` | `.nut` literals, internal lists and scan candidates (10,521), for research | `03_gerar_po.py --tecnico` |
| `saida/textos_jp/mudancas_1_1.tsv` | Text-by-text changes made by Update 1.1 | `02_exportar_textos.py` |

Every row of [`data/mapa_de_textos.tsv`](data/mapa_de_textos.tsv) carries a `sha1_texto` hash (SHA-1 of the unescaped
text, first 12 hex digits), so you can confirm that your export matches ours line by line.

## The numbers

![Japanese characters per category](docs/img/jp_por_categoria.svg)

| Category | Records | Japanese characters | Where |
|---|---:|---:|---|
| Dialogue | 28,741 IDs (26,721 + 2,020 in the 5 cartridge files replaced by 1.1) | 696,993 | `xls/npc/**/*.msg` |
| Speaker names | 617 | 1,461 | `NAME` section of `.msg` |
| Name lists and system messages | 18,738 | 167,707 | `xls/data/*.nam`: items, enemies, skills, battle, guide, Wanted, maps, system, titles… |
| Descriptions | 2,737 | 103,076 | `xls/setumei_*.set` |
| Menu labels | 360 | 1,557 | `menu/menu.text.txt` |
| NPC names | 40 | 132 | `xls/data/name_npc.arr` (looked up by CRC32) |
| Staff credits | 617 | 4,040 | `xls/data/staff_list.arr` |
| Electronic manual | 4,128 boxes | 42,886 | `Manual.bcma` (CLYT layouts, UTF-16) |
| Executable strings | 2,500 (1,250 cartridge + 1,250 in 1.1) | 12,376 | `exefs/.code` |
| HOME menu title | 18 | 98 | SMDH: cartridge, 1.1 and DLC |
| DLC catalogue | 1,422 (711 titles + 711 descriptions) | 10,268 | `ContentInfoArchive_JPN_ja.bin` |
| DLC character/vehicle names | 128 | 570 | `cN.bin`, `tN.bin` |
| Script literals (mostly debug) | 2,797 | 27,021 | `.nut` (Squirrel bytecode) |
| Internal development lists | 1,408 | 15,627 | `namelist.txt` |
| Text in images | 100 textures with Japanese (+58 with other text) | — | [docs/TEXT_IN_IMAGES.md](docs/TEXT_IN_IMAGES.md) |

- **64,251 texts** in 9,408 files read; **57,724** count in the game once Update 1.1 replaces its files; **45,858** of
  them are unique. What each number means: [docs/NUMBERS.md](docs/NUMBERS.md).
- **Update 1.1** replaces 30 RomFS files, the `.code` and the icon, and changes 13 texts (12 changed, 1 new) in 5 `.msg`
  and 4 `.nam` files.
- **Script labels:** 27,738 recovered through CRC32.
- **Control codes:** 100 distinct forms, 12,581 occurrences ([docs/CONTROL_CODES.md](docs/CONTROL_CODES.md)).

A European-language translation needs roughly **twice the characters** of the Japanese, but **fewer bytes**, because
Japanese uses 3 bytes per character in UTF-8. Screen width, not file size, is the real constraint
([docs/COMPARISON.md](docs/COMPARISON.md)).

## How we checked that nothing was left out

1. **Every file** of the three sources was listed (9,470 files) and scanned byte by byte for UTF-8, UTF-16LE and
   Shift-JIS text, also inside LZ10, LZ11 and BLZ compression.
2. Every format that holds text has its own reader, which follows the file's structure (IDs, pointers, tables)
   instead of guessing.
3. **Proof by position:** every Japanese character found by the raw scan must lie inside the byte range of an
   exported record. Result: **0 characters outside**, in 5,835 files with Japanese ([`data/cobertura.tsv`](data/cobertura.tsv)).
   The manual is checked by an independent UTF-16 scan of each layout. Files without a reader (models, textures,
   audio) produced 56 text-like fragments, reviewed as noise and kept as candidates, never counted as texts.
4. A deeper pass (`07_verificacao_profunda.py`) opened every entry of `map/tex/pack` (6,879) and `voice/pack` (6,434),
   searched for compressed blocks inside 2,059 other files, and searched the executable in other encodings. Nothing new.
5. Text drawn in images has no bytes to find, so all 9,774 textures were inspected visually.

What this proves: no Japanese text found by these scans is outside an exported record. What it cannot prove: text in
an encoding or compression none of the scans knows, or text built at run time. None is known; if you find one,
please report it.

## Putting a translation back

```powershell
python -X utf8 -B tools/mm4.py validate my_translation\                      # nothing written; exit code 1 on errors
python -X utf8 -B tools/mm4.py build my_translation\ --out=build_001 [--rom=build_001.3ds]
```

Each file is rebuilt by its own writer, re-read by the same reader that exported it, and delivered only if every
check passes: the build happens in a temporary folder, and on any failure nothing is delivered. BASE and Update 1.1
are built separately, with the game's precedence. Details, limits and policies: [docs/REINSERTION.md](docs/REINSERTION.md).
Fonts, widths in pixels, textures and patches: `mm4.py font-add`, `check-width`, `texture-import`, `patch-make`.

## The five things translators miss most

1. **NPC names** come from `xls/data/name_npc.arr`, not from the dialogue. `$!?(key)` / `$!!(key)` only hold a lookup
   key, which must stay Japanese.
2. **Shop names, bags, item commands, stat labels, tank names, paint colours and creation styles** are strings inside
   the executable, not in any data file.
3. **Choices** (`$WSB(…,…)`) are displayed text inside a control code: translate the options, keep their number.
4. **The fonts have no accented letters**: add glyphs before testing (`mm4.py font-add`, [docs/FONTS_AND_GRAPHICS.md](docs/FONTS_AND_GRAPHICS.md)).
5. With Update 1.1 installed, the game uses the **update's** `.code`, scripts and 9 text files: build both variants.

## License

| Part | License |
|---|---|
| Code and tools (`tools/`, including `tools/mm4kit/`, `tools/mm4doc/` and `tools/testes/`) | [MIT](LICENSE) |
| Documentation (`*.md`, `docs/`) and research data (`data/`) | [CC BY 4.0](docs/LICENSE-DOCS.md) |

**These licenses cover only the work written for this project.** *Metal Max 4* and everything in it (program, text,
graphics, fonts, videos, music) belong to KADOKAWA / Enterbrain and their licensors. Nothing here grants any right
over that material. Third-party tools mentioned in the docs (emulators, FFmpeg, MoflexTool, Whisper, fonts) have
their own licenses and are not distributed here.

## Credits and legal

- Created and maintained by **Kernell Tozi**, during the Metal Max 4 Brazilian Portuguese fan translation.
- Written with AI assistance: **Claude Code** (Anthropic), **Codex** and **ChatGPT** (OpenAI) helped with research,
  code, tests and documentation, under the maintainer's direction and review. Every claim marked as validated was
  checked by tests or by the maintainer; gameplay was checked only by people.
- Inspiration and `.pot` conventions (`{END TEXTBOX}`, `<!empty>`): the *mm3-script* repository by **Metal Dreamers**.
- *Metal Max* is a trademark of KADOKAWA / Enterbrain. This is a non-commercial fan work with no affiliation with the
  rights holders. No game data, text or assets are distributed here.
