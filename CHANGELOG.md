# Changelog

## 2.1.1 — 2026-12-11 — corrections after review

A short corrective release; no new features. It closes the intensive development phase of this repository.

### Fixed
- **Publication audit and the git index** (`tools/06_montar_repositorio.py`): the list of files came from git, but
  their content was read from the working folder only. A file staged with forbidden content (Japanese text, a local
  path) and then cleaned only on disk passed the audit, and so did a staged file deleted from disk; the next commit
  would have published the staged bytes. The audit now also checks the bytes stored in the git index, and reports
  them as `(no índice do git…)`. Regression test: `e10_auditoria_le_o_indice_do_git`.
- **Docs**: [KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md), [REINSERTION.md](docs/REINSERTION.md) and
  [MODULES.md](docs/MODULES.md) no longer promise that a missed `.nam` reference can never crash the game: keeping
  the original strings in the pool lowers the risk, and gameplay is the check. Executable strings with a reference
  to their middle are described as the writer treats them: any change is refused. The pixel-width notes in
  QUICKSTART, FONTS_AND_GRAPHICS and CONTROL_CODES now point to `check-width`, and REINSERTION says that it also
  fails on characters the font lacks.

## 2.1.0 — 2026-12-11 — audit fixes, fonts, textures, patches, CI

This version follows an external audit of 2.0.1. Each point was confirmed in the code with a test that failed before
the fix. The repository is now described as a technical reference plus an optional toolkit.

### Fixed
- **Control codes** are parsed as a tree: each branch of a condition or choice is checked with what it holds
  (substitutions, waits, printf, speakers, nested codes, unknown markers). `$?s(Olá $_0,Olá $_1)` → `$?s(Olá,Olá)`
  is now an error, and so is moving a substitution to another branch. Speakers, choices and waits keep their order on
  each page.
- **Cartridge check**: a failed `rom.verificar` blocked nothing. Now `ok` must be true, or nothing is delivered and the
  exit code is 1.
- **Delivery** is all or nothing: build in a temporary folder, verify, write the report, then move the folder and the
  cartridge into place. Refused: an existing cartridge, a cartridge inside the output folder or equal to a source. No
  partial output and no success report after a failure.
- **SMDH**: the translated HOME-menu title now goes into the rebuilt cartridge (it was only in `extras/`), and every
  ExeFS member hash is verified.
- **Sources and DLC**: a source given explicitly that does not exist is an error; a DLC manifest that names another
  source is an error; contents read from a folder without a manifest are labelled `extraido_nao_verificado`; the DLC
  statistics are computed after the contents were read (they could be empty before).
- **Empty texts**: untranslated, fuzzy and `<!empty>` are counted apart; `<!empty>` is refused in formats that cannot
  hold an empty text. TSV: UTF-16, line breaks inside quoted cells, line numbers in errors.
- **check-code** says how many entries it validated and ignored, and why; with none validated it exits 1.
- **IPS**: strict reader (header, `EOF`, truncation, RLE, offsets, data after `EOF`, expected size); the writer never
  starts a record at `0x454F46` and splits at 65,535 bytes.
- **`--variants`**: only `BASE` and `UPDATE_1_1`; unknown names, an empty list and `UPDATE_1_1` without the update are
  errors; the report says whether the choice was automatic.
- **Executable**: before writing, a pointer word inside another changed region, inside referenced text, or inside a
  protected u16 table field is an error; after writing, every byte outside the changed areas is compared.
- **Publication audit** follows git: tracked (also when `.gitignore` names them), staged and untracked files;
  extensions in any case; fonts, backups, keys and credentials by name. It lists, and never deletes.

### Added
- `mm4kit/fonte.py` + `mm4.py font-info`, `font-add`: BCFNT reading, glyph export, redraw, adding glyphs in new sheets
  (indices never move), read back and compared. Glyphs come from the user.
- `mm4.py check-width`: width in pixels per line from the font's CWDH, skipping control codes.
- `mm4kit/textura.py`, `mm4kit/pica.py` + `mm4.py texture-export`, `texture-import`: F3XT, BCLIM, CGFX; every PICA200
  format decoded, direct formats encoded; ETC1 decode only.
- `mm4kit/patch.py` + `mm4.py patch-make`, `patch-apply`: BPS and VCDIFF per file (the module of the Metal Max 2
  Reloaded toolkit, same author and license, copied with its tests).
- Optional provenance by hash (`source_sha256`, `X-Source-SHA256`, `.source.json`).
- Tests: `teste_consolidacao.py`, `teste_fontes_texturas.py`, `teste_patches.py`, `teste_repositorio.py`; GitHub
  Actions on Windows and Linux.
- Docs: [TOOLS_MAP.md](docs/TOOLS_MAP.md), [MODULES.md](docs/MODULES.md) (examples run by the tests), purpose
  statement, credits (maintainer and AI assistance), and the limits of the coverage proof stated.

### Not changed
- Everything that worked in 2.0.1 still works the same way: the full real build gives the same results.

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
