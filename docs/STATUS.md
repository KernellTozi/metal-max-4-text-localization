# Status of each feature

Evidence classes, from weakest to strongest:

- **Documented**: the format and the method are described.
- **Partial**: implemented with known gaps.
- **Implemented**: code exists in this repository.
- **Technically validated**: automatic tests pass, on synthetic files (`tools/testes/`) and on the original files
  (identity round trip, read back, hash trees).
- **Confirmed in gameplay**: the same method ran in a playable build and was checked on screen.
- **Pending**: not done.

"Confirmed in gameplay" refers to the method as used in the Brazilian Portuguese build. That build used the
project's own tools. The kit here is a clean rewrite and was tested only technically. Its output was not loaded in
the game for this release.

| Feature | Status | Evidence |
|---|---|---|
| Source identification (Title ID, product, TMD version, hashes, content count) | Technically validated | `mm4.py sources`; wrong Title ID rejected |
| DLC provenance (plain / fixed-key identical / replaced RomFS / empty; extracted folder checked) | Technically validated | 68 / 440 / 24 (12 by manifest, 12 empty); 508 of 508 directly readable contents match the extracted folder |
| Export of all texts with keys, coverage proof by byte position | Technically validated | 0 Japanese characters outside the records in 5,835 files |
| `.pot` export (tasks only) + technical export | Implemented | 53,786 / 10,521 entries |
| PO / TSV import with provenance check | Technically validated | synthetic tests |
| Control-code validation | Technically validated | 60,046 originals pass; synthetic error cases |
| `.msg` writer (shared IDs split, NAME/NPCT) | Technically validated · method confirmed in gameplay | 405/405 files identical on identity round trip |
| `.nam` writer (in place / freed space / append + reference redirect) | Technically validated · method confirmed in gameplay | 40/40 identical; references from `.arr` and executable tables |
| `.set`, `menu.text.txt`, `name_npc.arr`, `staff_list.arr` | Technically validated · method confirmed in gameplay | identical on identity round trip |
| Executable strings (in place, repack runs with absolute pointers, IPS) | Technically validated · method confirmed in gameplay | 1,226/1,250 BASE strings replaceable at equal or smaller size |
| Executable u16 tables into `.nam` pools (automatic detection) | Technically validated | same tables found in BASE and 1.1; not yet confirmed one by one in gameplay |
| Electronic manual (darc, CLYT `txt1`, buffer growth, LZ10) | Technically validated | 614 boxes ×2 length re-read correctly |
| SMDH, DLC catalogue, `cN`/`tN` | Technically validated | identity round trip; fixed-field limits |
| LZ10 / LZ11 compression, `map/tex/pack` | Technically validated | round trip on synthetic and real data |
| RomFS IVFC rebuild, DLC `.app` rebuild | Technically validated | full hash tree verified |
| Cartridge rebuild (`--rom`) | Technically validated · method confirmed in gameplay | rebuilt in about 3 s; hash trees and superblocks verified; test cartridge deleted |
| Full build of every text format at once (synthetic translation, BASE and 1.1) | Technically validated | 38,047 entries; every blocked text listed in one pass; 46,652 keys and 7,603 references re-read; see [TESTING.md](../TESTING.md) |
| BASE / Update 1.1 precedence and sharing | Technically validated | 1,566 keys shared; 55 differences reported |
| LayeredFS output per variant | Technically validated | 371 RomFS files + `code.ips` per variant in the full build; layout used by Azahar/Citra and Luma3DS |
| Leftover classification (`08`) | Technically validated | 7 classes; empty run succeeds |
| Fonts (adding accented glyphs) | Documented · method confirmed in gameplay | [FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md) |
| Textures (F3XT/CGFX editing) | Documented · method confirmed in gameplay | [FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md) |
| Videos (subtitles) | Documented · emulator only | [AUDIOVISUAL.md](AUDIOVISUAL.md) |
| `.nut` script strings | Pending | almost all debug/internal |
| Adding new files to the RomFS | Pending | not needed so far |
| Distribution patches for a whole cartridge (xdelta/BPS) | Pending | use LayeredFS output or a third-party patch tool on the rebuilt `.3ds` |
