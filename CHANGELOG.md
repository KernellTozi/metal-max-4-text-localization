# Changelog

## 2.0.1 — 2026-12-11 — license

### Added
- `LICENSE` (MIT) for the code and tools, and [docs/LICENSE-DOCS.md](docs/LICENSE-DOCS.md) (CC BY 4.0) for the
  documentation and research data. The game and its contents are not covered. Until 2.0.0 the license was undefined.

## 2.0.0 — 2026-12-11 — from documentation to a translation toolkit

This version follows an external audit of 1.0. Each point was checked against the code and the data before changing
anything. The evidence class of each feature is in [docs/STATUS.md](docs/STATUS.md).

### Added
- **Reinsertion kit** `tools/mm4kit/` + one command line `tools/mm4.py`
  (`sources`, `validate`, `build`, `check-code`, `ips-apply`). See [docs/REINSERTION.md](docs/REINSERTION.md).
  - Inputs: `.po`/`.tsv`, with a provenance check (the original text must still match).
  - Validation of control codes: speakers, choices, conditions, waits, substitutions, pages, stray `$`/`@`.
  - Writers for every text format: `.msg`, `.nam` (in place / freed space / append + reference redirect from `.arr`
    and executable tables), `.set`, `menu.text.txt`, `name_npc.arr`, `staff_list.arr`, executable strings (in
    place or run repacking, IPS), electronic manual (darc/CLYT/LZ10), SMDH, DLC catalogue and names.
  - Containers: LZ10/LZ11 compression, `map/tex/pack`, RomFS IVFC rebuild, DLC `.app` rebuild, cartridge rebuild.
    No cryptography.
  - Variants: BASE and UPDATE_1_1 with the game's precedence. BASE translations are reused for 1.1 when the original
    is identical; divergent keys are reported. LayeredFS output per variant.
  - Every rebuilt file is read back by the documentation reader before anything is written.
- **Tests**: `tools/testes/teste_kit.py` (synthetic, no game data) and the local results in [TESTING.md](TESTING.md).
- **Docs**: QUICKSTART, AGENTS, CONTRIBUTING, TESTING, and in `docs/`: REINSERTION, STATUS, NUMBERS, LEFTOVERS,
  KNOWN_ISSUES, ROADMAP, FONTS_AND_GRAPHICS, AUDIOVISUAL.
- `.gitignore`, blocking game files, tool outputs, translations, saves and keys.

### Changed
- **Sources are explicit** (`--base=`, `--update=`, `--dlc=`, `--dlc-oficial=`, `--dlc-extraida=`,
  `--dlc-manifesto=`, `--sem-update`, `--sem-dlc`, or environment variables). Title ID, product, TMD version and
  content count are checked. `.app` files are matched to TMD index and Content ID. Every report says which sources were
  provided, analysed and absent. BASE alone is a valid run.
- **DLC provenance**: each of the 532 contents gets a mode and a source. The extracted folder is checked content by
  content, and is never trusted blindly. Unreadable contents are listed as unavailable ([docs/SOURCES.md](docs/SOURCES.md)).
- **Coverage proof by byte position**: Japanese characters found by the raw scan must fall *inside* an exported
  record's byte range, not only match in count. Result: 0 outside, in 5,835 files. The manual is checked by an
  independent UTF-16 scan of each layout. Shared texts are not counted twice.
- `03_gerar_po.py`: by default only translation tasks (53,786 entries). `--tecnico` writes `.nut` literals, internal
  lists and scan candidates separately (10,521).
- `08_residuos_traducao.py` rewritten: 7 classes with reasons. `$!?(KEY)` is checked against the translated NPC
  name of that CRC. Executable references include PC-relative addresses. `.nut` literals are classified one by one.
  An empty run succeeds.
- `06_montar_repositorio.py`: the publication rules live outside the published code. The audit exits with code 1 on
  any problem. It checks only what git would publish (it follows `.gitignore`, so your own `saida/` is not a false
  alarm), and it checks that `.gitignore` blocks every forbidden extension and output folder.
- `validate` and `build` list **every** problem in one pass (one line per text), not only the first one.
- Executable reader: strings aligned right after ARM code are now read (+84 strings: 42 per version). PC-relative
  references are searched only in `.text` and only as ARM. Thumb matches were noise.
- Numbers explained in [docs/NUMBERS.md](docs/NUMBERS.md): 9,470 vs 9,408 files (the inventory now lists the DLC content 0 icon); 64,307 records = 64,251 texts + 56
  scan candidates; 57,724 records that count in the game; 45,858 unique texts.

### Fixed
- `docs/FILE_FORMATS.md` was corrupted in 1.0: every `A` was replaced by `r` and every `I` by `n` (`NrME`,
  `Shift-JnS`…). Restored from the last good version. No other file was affected.
- The published copy of `06` had its own sanitization rules blanked (the rules sanitized themselves).
- A private folder name leaked in a docstring of 1.0. The new audit blocks it.
- `01` crashed without the DLC; `08` crashed on an empty build.
- `01` missed the ExeFS icon of DLC content 0 (inventory 9,469 → 9,470).
