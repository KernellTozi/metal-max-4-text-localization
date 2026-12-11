# Known issues and limits

| Issue | Effect | What to do |
|---|---|---|
| Width in pixels is measured (`check-width`), but the **window size** of each text type is not known to the kit | a line wider than the original's widest line is only a warning; it may still fit, or a shorter one may not | play and check; give `--max` for windows you measured |
| No accented Latin glyphs in the fonts | accented letters show as blanks/boxes | add glyphs first (`mm4.py font-add`, [FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md)) |
| Substitutions (names, numbers) print values only the game knows | `check-width` marks those lines as an estimate | leave room for the longest name |
| ETC1/ETC1A4 textures | decoded and exported, but a changed one is refused | encode with an external tool, then check it with `texture-export` |
| BPS/VCDIFF for the whole cartridge | the pure-Python encoder refuses files over 256 MiB | distribute the LayeredFS folder, or patch per file |
| `.nam` pools addressed by **u16** references (e.g. `itemlist.nam` is 63,193 of 65,536 bytes) | little room for texts longer than the Japanese | Latin text usually needs fewer bytes than Japanese (3 bytes per kana/kanji). Longer texts first reuse space freed by shorter ones |
| Executable u16 tables are found by a heuristic (strict, unambiguous, same in BASE and 1.1) | a missed table keeps pointing at the original string. Originals stay in the pool, so that place most likely shows the **old text**. This lowers the risk; it does not prove that a missed reference can never cause a fault (references of other kinds, such as computed ones, are not covered) | look for leftover Japanese and anything odd in gameplay; report the place |
| Executable strings with a reference to their middle (24 in BASE: the compiler shares their ending with another string) | the kit refuses **any** change to them, in place or moved, because the shared ending would change too | leave them as they are, or edit them by hand outside the kit, keeping the shared ending |
| Executable strings with **no** known reference | cannot grow; may or may not be used | translate in place if they matter ([LEFTOVERS.md](LEFTOVERS.md)) |
| `menu.text.txt` | in place only (the layout points by address) | keep each label within its original byte length |
| Re-exporting a translated `.nam` / `menu.text.txt` | NUL padding adds empty entries, so **pool indices** of later strings shift | compare translated builds by byte address (`deslocamento`), not by index |
| DLC contents stored as fixed-key NCCH | not readable without decryption, which the tools never do | provide the complete official DLC (identical contents are read from it), or an extracted folder that matches the manifest. A folder without a manifest is used but labelled `extraido_nao_verificado` |
| References computed at run time (executable) | no static scan can see them; a missed one would show the old text, or another string inside a repacked run | the kit moves a string only when every string of its run has a known pointer, and compares every other byte with the original |
| `.nut` scripts | not written by the kit | almost all strings are debug/internal |
| Speaker codes `$!?(KEY)` | the KEY must stay Japanese | translate the name in `xls/data/name_npc.arr` |
| Substitutions in another order | accepted with a warning; not proven in game | keep the original order when the language allows it |
| The kit's output was tested technically, not in gameplay, for this release | — | see [STATUS.md](STATUS.md) |
