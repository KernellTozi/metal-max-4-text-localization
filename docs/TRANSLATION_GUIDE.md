# Translation guide

A practical path from the Japanese original to a translated, playable build, with the traps we hit while making the Brazilian Portuguese translation.

## 0. What you need

- Your own **decrypted** dumps: the Japanese cartridge (`.3ds`), Update 1.1 (CIA) and, optionally, the DLC. Check them against [SOURCES.md](SOURCES.md).
- Python 3.11+ (standard library only).
- A gettext editor (Poedit, Weblate, Lokalize…) or a spreadsheet, and a hex editor for the executable work.
- An emulator with LayeredFS/mod support (or a console with Luma3DS) to test.

## 1. Extract everything

```powershell
$env:MM4_ROM_JP      = 'D:\path\Metal Max 4 - Gekkou no Diva (Japan).3ds'
$env:MM4_UPDATE_JP   = 'D:\path\Update v1.1 Decrypted.cia'
$env:MM4_DLC_ARCHIVE = 'D:\path\Patched DLC Decrypted.cia'
$env:MM4_DLC_OFICIAL = 'D:\path\(DLC) Decrypted.cia'        # optional, only for the provenance check
$env:MM4_DLC_EXTRAIDA = 'D:\path\dlc_archive\romfs'         # optional: DLC RomFS already extracted per content index
python -X utf8 -B tools/01_inventario.py          # inventory of every file + byte scan
python -X utf8 -B tools/02_exportar_textos.py     # every text, by format
python -X utf8 -B tools/03_gerar_po.py            # one .pot per resource
python -X utf8 -B tools/05_codigos_controle.py    # control-code census and size budgets
python -X utf8 -B tools/07_verificacao_profunda.py # optional: scan inside packages and embedded compressed blocks
```

Output goes to `saida/` ("output"). The most useful files:

| File | What it is |
|---|---|
| `saida/textos_jp/todos.tsv` | One row per text, all categories ([column meanings](DATA_DICTIONARY.md)) |
| `saida/textos_jp/<category>.tsv` | Same, split by category |
| `saida/locale/ja_JP/<origin>/<path>.pot` | gettext templates, one per game resource |
| `saida/textos_jp/mudancas_1_1.tsv` | What Update 1.1 changed |
| `saida/textos_jp/cobertura.tsv` | Coverage proof, file by file |

## 2. Decide what to translate (and in which order)

Displayed text in the original, by volume (characters, control codes removed):

| Priority | Category | Entries | Notes |
|---|---|---:|---|
| 1 | Dialogue (`.msg`) | 26,679 | 366 files. Biggest job by far. |
| 1 | Name lists and system messages (`.nam`) | 15,735 | Items, enemies, skills, battle, system, guide, Wanted, maps, titles. |
| 1 | Descriptions (`.set`) | 2,736 | Item and skill descriptions. |
| 1 | **Executable strings** (`.code`) | ~160 in normal play | Shops, bags, item commands, stats, colours, styles… Needs code patching. |
| 1 | **NPC names** (`name_npc.arr`) | 40 | Speaker tags. Tiny but visible everywhere. |
| 1 | Menu labels, speaker names | 359 + 238 | |
| 2 | DLC catalogue and names | 1,422 + 128 | Only if you ship the DLC. |
| 2 | Text in textures | 100 textures | Redraw. See [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md). |
| 3 | Electronic manual | 4,120 boxes | HOME menu manual; fixed box capacities. |
| 3 | Staff credits, HOME title | 608 + 6 | Credits are mostly proper names. |
| — | Script literals, `namelist.txt`, test files | | Debug / internal. Not shown in normal play. |

Entries you can skip safely: files `xls/npc/T00/T00_TEST*.msg`, messages starting with `◆◆ダミー` (dummy), and entries containing `予備` (spare), `デバッグ` (debug), `削除` (deleted), `説明文不要` (no description needed).

## 3. Translate

Open the `.pot` for each resource in your editor and save a `.po` per language (`locale/<lang>/<origin>/<path>.po`), the same convention used by the Metal Dreamers *mm3-script* project:

- `msgctxt`: the key that locates the text (the `.msg` ID, the pool index or the `.set` index);
- `msgid`: the Japanese original;
- `#.` comments: the script label that calls the line, IDs sharing the same text, byte capacity, other notes;
- `{END TEXTBOX}\n` marks a NUL (page break): keep the count.

Rules that matter (details in [CONTROL_CODES.md](CONTROL_CODES.md)):

1. Keep every control code. Translate the options inside `$WSA(…)`/`$WSB(…)` and both words of `$?s(…,…)`.
2. **Do not translate the keys inside `$!?(…)` / `$!!(…)`**. Translate the names in `xls/data/name_npc.arr` instead.
3. Respect the window: 3 lines per page, about 17 full-width characters per line in the original. Latin letters are narrower in the game font, so more fit per line, but the exact count depends on the glyph widths — measure in game.
4. Text that is in two places must match: some shop names exist both in `.msg` speaker names and in the executable; skill names appear in `btl_act_msg.nam` and `skill_table.nam`.

## 4. Fonts

The fonts contain only the glyphs the Japanese game needs (kana, kanji, ASCII). Add the accented letters (or your script) to `font_main`, `font_main14`, `font_dmenu`, `font_wtd` and `sr` (`.bcfnt`), including their CMAP entries. Without this, accented letters show as blanks.

## 5. Rebuild the files

| Format | How to write it back |
|---|---|
| `.msg` | Rewrite `TEXT`, recompute the `TCRC` offsets. IDs never change. |
| `.nam` with `.arr` | Rebuild the pool and update the address field of each `.arr` record. `itemlist` uses 16-bit addresses: the pool must stay ≤ 65,535 bytes. |
| `.nam` without `.arr` | Keep the order of entries. If the code addresses them by index only, the pool can grow; test. |
| `.set` | Rebuild the text area and the absolute address table. |
| `menu.text.txt` | Keep the 360 byte addresses, or rebuild the pool and fix `menu.dat`. |
| `name_npc.arr` | Rewrite the pool and the address field; keep the CRC32 column untouched. |
| `.code` | Put new strings in free space and redirect each pointer (`0x100000 + offset`). Ship as an IPS for `code.bin`. Patch the **Update 1.1** `.code` if the update is installed. |
| `Manual.bcma` | Edit the `txt1` sections within each box capacity, recompress LZ10, rebuild the `darc`. |

Ship the files with LayeredFS (`luma/titles/00040000000AFD00/romfs/…` plus `code.ips`) — no need to rebuild the ROM.

## 6. Check what is still Japanese

After building, export your translation with the **same tools** and list every leftover:

```powershell
# a folder with the built game: <name>.3ds + update/00000000.app + dlc/content/00000000/<index>.app (as installed by the emulator)
python -X utf8 -B tools/02_exportar_textos.py D:\path\my_build textos_mybuild
python -X utf8 -B tools/08_residuos_traducao.py textos_mybuild                 # every entry that still has kana/kanji, classified
python -X utf8 -B tools/09_comparar_volumes.py textos_mybuild "My language"   # volume per category + SVG charts
```

`08` sorts leftovers into **visible**, **probably visible** and **internal** (test, debug, spare entries), with the reason for each. For executable strings, also check that the code still references them (see [FILE_FORMATS.md §7](FILE_FORMATS.md#7-executable-exefscode-ler_executavel)); a string that was moved leaves an unused Japanese copy behind.

## 7. Lessons from the Brazilian Portuguese translation

When we ran step 6 on our own release (v1.0.8), after many months of work and play-testing, it still found visible Japanese in places that a dialogue-centred workflow does not see:

| Where | What was left | Why it was missed |
|---|---|---|
| `name_npc.arr` | 35 of 40 NPC names → 381 speaker tags in 223 dialogue entries | The dialogue was translated, but the names come from this table through `$!?(key)` |
| `.code` (executable) | ~160 strings still in use: shop names, bags, item commands, stat labels, tank names, paint colours, styles, difficulty names | They are not in any data file |
| `sysword_toorina*.nam` | 166 titles/nicknames | Small file, easy to overlook |
| `menu.text.txt` | Name-entry keyboard tabs | Look like single characters |
| `.msg` | Two system lines (tank magazine, dog returning home) | Inside `COMMON.msg`, among thousands of lines |
| `Manual.bcma` | The whole electronic manual | Outside the game proper |

Run the leftover check early and often — it takes minutes.
