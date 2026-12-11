# Reinsertion: putting a translation back into the game

Everything here is implemented in `tools/mm4kit/` and driven by `tools/mm4.py`. Each method was first proven
in a playable build of the Brazilian Portuguese translation. It was then rewritten here without any of that
project's files, fonts, art or mods. The status of each item is listed in [STATUS.md](STATUS.md).

```
translations (.po from 03_gerar_po.py, or .tsv)
   │  mm4.py validate     keys exist? original unchanged? control codes intact? sizes fit?
   ▼
mm4kit.montar           one VARIANT at a time: BASE (cartridge) and UPDATE_1_1 (cartridge + Update 1.1)
   │                    each file rebuilt by its own writer, then re-read by the documentation reader
   ▼
out/layeredfs/<VARIANT>/00040000000AFD00/romfs/…      translated files (Azahar/Citra "mods" layout)
out/layeredfs/<VARIANT>/00040000000AFD00/exefs/code.ips   executable patch (decompressed .code)
out/dlc/<index>/…  and  out/dlc/<index>.app               DLC files and the rebuilt content (when readable)
out/extras/…                                               electronic manual, HOME-menu title
out/relatorio.json                                         everything that was done and checked
optional --rom=new.3ds                                     a rebuilt cartridge (BASE variant)
```

## 1. Input: translations

- **`.po`** files made from the `.pot` templates (`03_gerar_po.py`). The header carries `X-Origem` (origin: `base`,
  `update`, `base/manual`, `dlc/0000`…) and `X-Arquivo` (path). `msgctxt` = key, `msgid` = Japanese original.
  `{END TEXTBOX}\n` = page break (NUL), `<!empty>` = empty text. Untranslated and `fuzzy` entries are ignored.
- **`.tsv`** with the header `origem  arquivo  chave  traducao  [original]`. The English names `origin`, `file`, `key`,
  `translation` and `source` are also accepted. Escapes: `\n \r \t \0 \\`.
- **Provenance:** if an entry carries the original text and it is not identical to the current text for that key, the
  translation was made for another version of the file. This is an **error**, unless you pass `--accept-changed-source`.
- The same key with two different translations is an error.

## 2. Validation rules (`mm4kit/codigos.py`)

| Rule | Level |
|---|---|
| Same number of pages (NUL) | error |
| Speaker codes `$!?(KEY)` / `$!!(KEY)`: same keys, same order, same page. **The key is never translated**: it is the Japanese name, whose CRC32 the game looks up in `name_npc.arr` | error |
| Choices `$WSA/$WSB[1](…)` and conditions `$?s/$?m/$?r(…)`: same commands, same number of arguments (the arguments themselves are translated) | error |
| Waits (`$WP` `$WV12` `@w30` `@k` …) and printf formats (`%d`, `%s` …): same sequence | error |
| Substitutions (`$_X`, `$np1`, `$BN` …): same multiset. Different order is only a warning (not proven safe) | error / warning |
| A `$` or `@` that does not form a known code (a typo). Literal ones already in the original, such as `@` in the credits, may stay | error |
| Line breaks: free inside a page | — |

All 60,046 original texts pass these rules against themselves, and none contains an unknown code.

## 3. Formats and write-back policy

| File | What changes | Policy | Limits |
|---|---|---|---|
| `xls/npc/**/*.msg` (TCRC/TEXT[/NPCT/NAME]) | dialogue by ID; speaker names | text section rebuilt. IDs that share a text are kept shared while their translations are equal, and split if they differ. NAME pool rebuilt and NPCT re-pointed | none found (32-bit offsets) |
| `xls/data/*.nam` (UTF-8 pool, **byte-addressed**) | names, messages, guide… | a text that fits goes **in place**, padded with NUL. A longer text is **appended** to the pool, and every *known* reference is redirected. References are taken from the paired `.arr` (verified layouts) and from u16 offset tables in the executable (§4). A longer text with no known reference → error | pool ≤ 64 KiB (u16 references) |
| `xls/setumei_*.set` (SETU) | descriptions | pool rebuilt, all u32 pointers rewritten | none |
| `menu/menu.text.txt` | 360 UI labels | **in place only** (`menu/menu.dat` points by byte address) | original byte length of each label |
| `xls/data/name_npc.arr` | NPC names shown for `$!?(KEY)` | pool rebuilt; CRC32 and index unchanged | none found |
| `xls/data/staff_list.arr` | credits | pool rebuilt; u16 absolute offsets rewritten; shared strings split when translations differ | file ≤ 64 KiB |
| `exefs/.code` | executable strings | see §4 | see §4 |
| `Manual.bcma` (darc → LZ10 darc → CLYT) | manual boxes (large and small versions) | `txt1` buffer grown when needed. Layout sections move (CLYT links them by index and order, not by address). Package recompressed with LZ10 | box size on screen is not changed |
| `exefs/icon` (SMDH) | HOME-menu title | fixed UTF-16 fields | 64 / 128 / 64 characters |
| `ContentInfoArchive_JPN_ja.bin` | DLC catalogue | fixed UTF-8 fields | title 64 B, description 128 B |
| DLC `cN.bin` / `tN.bin` | DLC character/vehicle names | fixed UTF-8 fields | 30 B; second `tN` field 32 B |
| `map/tex/pack`, `voice/pack` | packaged entries | entry replaced and recompressed with its original method; later entries move, alignment kept | — |
| LZ10 / LZ11 | compressed files | recompressed with the original method (optimal parse) | — |

Every rebuilt file is **read back** with the same reader that exported it, and every key must give the expected text.
Pools padded in place (`.nam`, `menu.text.txt`) are checked **by byte address**: the extra NUL creates an empty entry,
so the pool index of later strings shifts. Speaker names are checked in pool order. One mismatch blocks the whole build.

## 4. The executable (`exefs/.code`, BASE and 1.1 separately)

The decompressed `.code` is loaded at `0x00100000`. Section sizes come from the ExHeader (`.text` ends at
`0x245AAC` in BASE and `0x2462E8` in 1.1). The two versions have the same strings at **different addresses**: every
variant is computed from its own `.code`. A BASE translation is reused for 1.1 only when the same text appears
exactly once in the 1.1 `.code`.

A string can be referenced by:
- an **absolute pointer**: an aligned 32-bit word equal to its virtual address (literal pools), anywhere in the file;
- a **PC-relative address** (`ADD/SUB Rd, PC, #imm`): searched only inside `.text`, and only as ARM code.
  The game is ARM code (2,800 ARM `BX LR`, 1 Thumb), so the Thumb `ADR` pattern only matched by chance inside UTF-8
  text and is not used.

Policy (nothing is moved without proof that every known reference will follow it):
1. A translation that fits in the original bytes is written **in place** and padded with NUL. It is blocked if another
   reference points *inside* the string (a suffix shared by the compiler).
2. A longer translation: the run of neighbouring strings (separated only by NUL/alignment) is **repacked**. This
   needs every string in the run to have at least one absolute pointer, no PC-relative reference and no reference to
   its middle. Alignment is kept, every pointer is rewritten, and the total size of the run does not change.
3. Otherwise → error: shorten the text.

Measured on BASE: 1,226 of 1,250 exported strings can be replaced by a text of the same byte length or shorter. 24 have
a reference to their middle. A Latin-script translation usually needs **fewer bytes** than the Japanese (3 bytes per
kana/kanji), so in practice most strings fit in place.

Output: `exefs/code.ips` (IPS against the decompressed `.code`, same size). For a rebuilt cartridge the `.code` is
stored decompressed: the ExHeader compression flag is cleared and its hash recomputed.

**Executable u16 tables that point into `.nam` pools.** Several tables in the executable's data hold u16 offsets
into a `.nam` pool (skills, system messages, battle messages, titles…). They are found automatically with a strict test:
- at least 8 records in a row, every one landing on a string start;
- distinct values ≥ 80 % of the records, which excludes runs like `01 00 01 00…` that "point" at offset 1 of any pool;
- the table must match **only one** pool.

The same tables appear in BASE and in 1.1, about 0x1004 bytes later, which is independent evidence that they are real.
Each table used is listed in `relatorio.json`. If a reference is missed, nothing breaks: the original string stays where
it was (texts are only appended), so that one place would still show the old text. Look for it in gameplay.

## 5. BASE, Update 1.1 and DLC

- **Precedence**: with Update 1.1 installed, every path present in the update replaces the cartridge file. There
  are 30 such RomFS files, plus `.code` and the icon. 25 of those RomFS files contain text: 5 `.msg`, 4 `.nam` and
  16 `.nut`. A translation of a cartridge file that 1.1 replaces is **not complete** for players who installed the
  update.
- **Sharing**: a `base` entry is copied to the same key of the 1.1 file when the 1.1 original text is identical. When it
  differs (the update changed 12 texts and added 1), the key is listed under `divergentes` and needs its own
  `update` entry.
- **Variants** are written separately (`layeredfs/BASE`, `layeredfs/UPDATE_1_1`). A player uses the one that matches
  their installation.
- **DLC**: each content (`dlc/<index>`) is independent. The `.app` is rebuilt only from a content that can be read
  without decryption (see [SOURCES.md](SOURCES.md)). Otherwise only the translated files are written.

## 6. Rebuilding containers

- **RomFS (IVFC)**: files are replaced (size may change) in their original order with 16-byte alignment. Directory
  and file metadata are kept, with only offset and size changed. The level-2, level-1 and master hashes are recomputed,
  as are the NCCH header fields and superblock hashes. Adding new files is not supported.
- **Cartridge (`--rom`)**: partition 0 is rebuilt (ExeFS + RomFS). Partitions 1 (manual) and 7 (system update) are
  copied and moved if needed. The file size and the declared cartridge capacity do not change. The whole IVFC tree
  and both superblocks are verified after writing. Only cartridges and contents **without encryption** are accepted:
  the kit contains no cryptography.
- **DLC content (`.app`)**: same RomFS rebuild. The ExeFS icon is replaced in place (same size) with its hashes.

## 7. What is not covered by the kit (see [ROADMAP.md](ROADMAP.md))

- Fonts (BCFNT: adding glyphs, widths) and textures (F3XT/CGFX) are documented in [FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md);
  the kit does not edit them yet.
- `.nut` scripts: their strings are almost all debug/internal. Translating them is not supported.
- Videos (MOFLEX): see [AUDIOVISUAL.md](AUDIOVISUAL.md).
- Line width on screen: the kit checks bytes and structure, not pixels. Check long lines in the game.
