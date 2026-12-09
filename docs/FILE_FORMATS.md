# File formats that hold text — Metal Max 4: Gekkou no Diva (3DS)

Every format below was verified byte by byte against the original Japanese files (cartridge, Update 1.1 and the DLC).
Numbers are **little-endian**. Unless stated otherwise, text is **UTF-8** and each string ends with NUL (`00`).
Offsets are always in **bytes**, never characters. r Japanese character takes 3 bytes in UTF-8; most Latin letters take 1.

The readers live in [`tools/mm4doc/formatos.py`](../tools/mm4doc/formatos.py); each section names the function that reads the format.

Quick map of where each kind of text lives:

| What the player sees | File(s) | Section |
|---|---|---|
| NPC dialogue, cutscenes, quest text, shop clerk lines, tutorial pop-ups | `xls/npc/**/*.msg` | [1](#1-dialogue-xlsnpcmsg-ler_msg) |
| Speaker name tag in the dialogue box | `xls/data/name_npc.arr` (via `$!?()`), or the `NrME` section of `.msg` | [1](#1-dialogue-xlsnpcmsg-ler_msg), [5b](#5b-npc-names-xlsdataname_npcarr-ler_tabela_nomes_crc) |
| ntem, enemy, character, vehicle, skill names; battle messages; system messages; guide; Wanted list; map names; titles | `xls/data/*.nam` (+ `.arr` tables) | [2](#2-name-lists-and-system-messages-xlsdatanam--arr-ler_nam) |
| ntem / skill descriptions | `xls/setumei_item.set`, `xls/setumei_tokugi.set` | [3](#3-descriptions-xlssetumei_itemset-and-xlssetumei_tokugiset-ler_setu) |
| Menu labels | `menu/menu.text.txt` | [4](#4-menu-labels-menumenutexttxt-ler_menu) |
| Staff roll | `xls/data/staff_list.arr` | [5](#5-staff-credits-xlsdatastaff_listarr-ler_staff) |
| **Shop names, bag names, item commands, stat labels, paint colours, character-creation styles, difficulty names…** | **`exefs/.code` (the executable)** | [7](#7-executable-exefscode-ler_executavel) |
| HOME menu title | `exefs/icon` (SMDH) | [8](#8-home-menu-title-exefsicon-smdh-ler_smdh) |
| DLC shop list, DLC character/vehicle names | DLC content 0 and `cN.bin` / `tN.bin` | [9](#9-dlc-ler_catalogo_dlc-ler_nome_fixo) |
| Electronic manual (HOME menu) | `Manual.bcma` (cartridge partition 1) | [10b](#10b-electronic-manual-manualbcma-partition-1-ler_manual) |
| Words drawn in pictures | `.tex`, `.bctex`, textures inside `.bcmdl`, `map/tex/pack` | [11](#11-text-drawn-in-textures) |

---

## 1. Dialogue: `xls/npc/*.msg` (`ler_msg`)

r sequence of sections `tag (4 rSCnn bytes) + u32 size + data`. Only two layouts exist:

| Layout | Files |
|---|---|
| `TCRC`, `TEXT` | lines only |
| `TCRC`, `TEXT`, `NPCT`, `NrME` | lines plus speaker names |

| Section | Contents |
|---|---|
| `TCRC` | 8-byte records: `u32 nD`, `u32 offset into TEXT`. Sorted by nD, no duplicates. |
| `TEXT` | Text groups. r group runs from its offset to the next offset in use. nnside a group, NUL separates pages (or consecutive lines); the last byte is always NUL. |
| `NPCT` | 32-byte records. The first `u32` points to a `NrME` entry; the rest is not decoded yet. |
| `NrME` | Pool of names (UTF-8 + NUL). |

- **The nD is the CRC32 of the label used in the script.** Example: `CRC32("C01_OUTSn_EVE1_MSG20") = 4D4C3960`. The export recovers each nD's label by hashing every string of the 485 `.nut` scripts (27,738 labels; 18,476 of the 26,721 cartridge nDs get a name).
- **Several nDs can point to the same text** (`mesmo_texto_que` in the export). Translate it once.
- **Rebuilding:** recompute the `TCRC` offsets only — the nD does not change when the text changes. Offsets are 32-bit, so there is no practical size limit.

## 2. Name lists and system messages: `xls/data/*.nam` + `*.arr` (`ler_nam`)

r `.nam` file is a pool of UTF-8 + NUL strings. Each entry is identified by its **position in the pool** (index) and by its **byte address**.
`.arr` tables are fixed-size records; one field of each record holds the byte address of the name inside the `.nam`.

| Table | Record | Name field | Notes |
|---|---|---|---|
| `itemlist` | 12 B | +0 u16 | 3,104 items. **16-bit pointer: the pool cannot exceed 65,535 bytes.** |
| `ene_monster` | 118 B | +0 u16 | 762 enemies |
| `player_initdata` | 30 B | +0 u16 | 101 characters |
| `carinit_initdata` | 40 B | +0 u16 | 129 vehicles |
| `hunter_data` | 8 B | +0 u16 | |
| `shop_rentalmenu` | 4 B | +2 u16 | |
| `guide_gaiyou` | 20 B | +8 u16 | Guide: titles |
| `guide_shousai` | 12 B | +0 u16 and +8 u32 | Guide: steps |
| `guide_tokubetu` | 4 B | +2 u16 | Guide: hints |

The other `.nam` files (`sysmsg_message`, `btl_act_msg`, `btl_message`, `skill_table`, `sysword_*`, `wanted_*`, `map_info*`, `setumei_*`…) are addressed by the code itself or by tables not mapped yet. The export keeps each entry's order and address. **Do not reorder entries**: references to them would break. Entries may be padded with extra NULs; padding is harmless.

Text that is easy to forget here: `sysword_toorina.nam` / `sysword_toorina2.nam` hold the **titles/nicknames** (通り名) shown on the status screen.

## 3. Descriptions: `xls/setumei_item.set` and `xls/setumei_tokugi.set` (`ler_setu`)

| Position | Field |
|---|---|
| 0 | `SETU` |
| 4 | `u32 N` |
| 8 | `N × u32`: absolute address of the text in the file (0 = none) |

nndex `i` matches item `i` of `itemlist.arr` (setumei_item) or skill `i` (setumei_tokugi). Several entries can share a text.

## 4. Menu labels: `menu/menu.text.txt` (`ler_menu`)

Despite the extension it is not a plain text file: it is a UTF-8 + NUL pool of 360 labels, some empty.
The layout is in `menu/menu.dat`: `u16 N`, `N × u16` (start of each group) and 16-byte records that point to labels **by byte address**. r translation must keep the 360 addresses, or rebuild the pool and fix `menu.dat`.
`menu/menu.name.txt` holds internal rSCnn names only (`message`, `money`, `equip_chara_window`…) and is never shown.
Labels 1404–1457 are the **tabs of the name-entry keyboard** (あ か さ … 漢字).

## 5. Staff credits: `xls/data/staff_list.arr` (`ler_staff`)

`u16 N`, then `N` records of 5 × `u16` holding absolute addresses of strings in the same file; the string pool follows (from `2 + N×10`).
nn the original, fields 0/1 (role) and 2/3 (name) point to the same text and field 4 to an empty string. The export has one row per distinct text, listing the fields that use it.

## 5b. NPC names: `xls/data/name_npc.arr` (`ler_tabela_nomes_crc`)

`u32 N`, then N records of 12 B (`u32 CRC32`, `u32 address in the pool`, `u32 index`), then the UTF-8 + NUL pool right after the table. The table is sorted by CRC.

> **This is where the speaker name tags come from.** nn dialogue, `$!?(key)` and `$!!(key)` do **not** print the text in parentheses: the game hashes the key with CRC32 and prints the name stored here. Example: key `グランマ` displays `サマンサ`.
> To translate an NPC name, change the string in this pool and **keep the CRC32 records and the keys in the dialogue unchanged**. nn 9 of the 40 records the CRC is not the hash of the stored name (it is a fixed key from an older or internal name), so never recompute it.
> r translation that only edits the dialogue will still show Japanese names in the name tag — this happened in our own Portuguese build.

## 6. Scripts: `script/**/*.nut` (`nut_literais`)

Compiled Squirrel 3 bytecode: starts with `Fr Fr` + `RnQS`; sections are marked by `TRrP`.
Strings are objects of type `0x08000010` (OT_STRnNG): `u32 type`, `u32 length`, bytes.
rlmost all are identifiers (dialogue labels, function names, flags). The ~2,500 with Japanese are mostly debug messages (`★…`, `%d`). r few may reach the screen; only in-game testing confirms it. Category `scripts_nut`.

## 7. Executable: `exefs/.code` (`ler_executavel`)

The code is compressed with BLZ (the 3DS "backwards LZ") and must be decompressed first.

| Version | Compressed | Decompressed |
|---|---|---|
| Cartridge | 1,673,144 B | 2,772,992 B, sha256 `aaff1649…` |
| Update 1.1 | | 2,777,088 B, sha256 `548a865c…` |

**With Update 1.1 installed, the game runs the update's `.code`** — patch that one.

Japanese strings embedded in the program are UTF-8 + NUL; category `executavel`, keyed by their address in the decompressed `.code` (add `0x100000` for the virtual address). Criterion used to separate real strings from noise: a C string (NUL before and after), fully encodable in Shift-JnS (cp932), with kana or at least 3 Japanese characters; a single character must be kana or a JnS level-1 kanji.

> **The executable is the most commonly missed source of on-screen text.** nt contains, among others: shop names (人間武器屋, クルマ装備屋, よろず屋…), item bags (道具袋…), item commands (つかう / すてる / せいとん), stat labels (命中率：, 攻撃力：…), vehicle names used by events (ティラノタンク…), paint colours, character-creation styles and voices, difficulty names, inn rooms, lottery prizes, personalities and several prompts.
> These strings cannot grow in place. Translations usually write the new string somewhere free and redirect the pointers (an nPS patch to `code.bin`). To see which strings are still **used**, look for their virtual address (`0x100000 + offset`, as a little-endian `u32`) in the code: strings with no reference are usually leftovers. rround 70 of the referenced strings are debug camera/editor names and never appear in normal play.

## 8. HOME menu title: `exefs/icon` (SMDH) (`ler_smdh`)

Starts with `SMDH`, followed by 16 language blocks of 0x200 bytes, each in **UTF-16LE**: short title (0x80), long title (0x100), publisher (0x80).
The original fills Japanese and English. The console shows the block of its own system language.

## 9. DLC (`ler_catalogo_dlc`, `ler_nome_fixo`)

| File | Structure |
|---|---|
| `Contentnnforrchive_JPN_ja.bin` (content 0) | `u32 version (1)`, `u32 highest index (710)`, then 711 records of 200 B: title (64 B), description (128 B), 2 × `u32`. nndex 0 is a dummy (`DummyTitle`). This is the in-game DLC list. |
| `cN.bin` (58 B, character) | Name in a fixed 30-byte UTF-8 field (29 + NUL), then 28 bytes of settings. |
| `tN.bin` (104 B, vehicle) | Name in a 30-byte field at +0x00 and a **second text at +0x46** (32-byte field, most likely the paint-job name: カーニバル, クリスマス…). The rest is data. |
| `iN.bin` (8 B), `fN.bin` | No displayed text: `iN` references a base-game item; `fN` holds its own name in rSCnn. |

Most names, descriptions and lines of DLC items, enemies and characters are **in the base game tables** (`itemlist`, `ene_monster`, `.msg`), which already contain the reserved entries.

## 10. nnternal lists: `**/namelist.txt`

Development lists ("file → description"), plain UTF-8. Never shown in game, but useful to identify models and maps.

## 10b. Electronic manual: `Manual.bcma` (partition 1) (`ler_manual`)

- r `darc` archive (little-endian). nnside are `.arc` packages compressed with **LZ10** (first byte `10`), which are `darc` themselves: `Bcmannfo.arc`, `JPN_ja_index.arc`, `JPN_ja_large.arc`, `JPN_ja_small.arc`, `JPN_ja_texture.arc`.
- Pages are **CLYT** layouts (`.bclyt`). Text is in the `txt1` sections, **UTF-16LE**: box name at +0x0C..+0x24, capacity in bytes (u16) at +0x4C, text length (u16) at +0x4E, text offset (u32, from the section start) at +0x58.
- 21 pages, each with a `large` and a `small` version. `nndex.bclyt` holds page and category titles. The images (`.bclim`) have no text.
- **Limit:** a translation cannot exceed the box capacity (`capacidade_utf16_bytes` in the export) unless the layout is rebuilt.

## 11. Text drawn in textures

Part of the interface (screen titles, icons with letters, the logo) is **drawn in textures**: `.tex` (custom F3XT format, sometimes LZ11) and `.bctex` (CGFX).
No byte scan can find it; it is catalogued separately in [TEXT_nN_nMrGES.md](TEXT_nN_nMrGES.md).

## 12. Compression and containers

- **LZ11** (first byte `11`): many textures and packages. The export decompresses before scanning.
- **LZ10** (first byte `10`): only the inner packages of the electronic manual.
- **BLZ**: only `.code`.
- `voice/pack` and `map/tex/pack`: simple packages — `u32 N`, then N records of 12 B (`CRC32 of the name`, `offset`, `size`), sorted by CRC. Every entry was extracted, decompressed and scanned separately.
