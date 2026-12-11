# Known issues and limits

| Issue | Effect | What to do |
|---|---|---|
| The kit checks bytes and structure, not **pixels** | a line can overflow its window or box | play and check; keep lines short in menus. The fonts have proportional widths |
| No accented Latin glyphs in the fonts | accented letters show as blanks/boxes | add glyphs first ([FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md)) |
| `.nam` pools addressed by **u16** references (e.g. `itemlist.nam` is 63,193 of 65,536 bytes) | little room for texts longer than the Japanese | Latin text usually needs fewer bytes than Japanese (3 bytes per kana/kanji). Longer texts first reuse space freed by shorter ones |
| Executable u16 tables are found by a heuristic (strict, unambiguous, same in BASE and 1.1) | a missed table leaves the **old text** visible at that place (never a crash: originals stay in the pool) | look for leftover Japanese in gameplay; report the place |
| Executable strings with a reference to their middle (24 in BASE) | they can only be translated at the same byte length or shorter, without changing the shared suffix | keep the translation within the original bytes |
| Executable strings with **no** known reference | cannot grow; may or may not be used | translate in place if they matter ([LEFTOVERS.md](LEFTOVERS.md)) |
| `menu.text.txt` | in place only (the layout points by address) | keep each label within its original byte length |
| Re-exporting a translated `.nam` / `menu.text.txt` | NUL padding adds empty entries, so **pool indices** of later strings shift | compare translated builds by byte address (`deslocamento`), not by index |
| DLC contents stored as fixed-key NCCH | not readable without decryption, which the tools never do | provide the complete official DLC (identical contents are read from it), or an extracted folder that matches the manifest |
| `.nut` scripts | not written by the kit | almost all strings are debug/internal |
| Speaker codes `$!?(KEY)` | the KEY must stay Japanese | translate the name in `xls/data/name_npc.arr` |
| Substitutions in another order | accepted with a warning; not proven in game | keep the original order when the language allows it |
| The kit's output was tested technically, not in gameplay, for this release | — | see [STATUS.md](STATUS.md) |
