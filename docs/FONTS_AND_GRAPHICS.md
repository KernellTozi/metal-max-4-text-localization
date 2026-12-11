# Fonts and graphics

Status: **documented**. The kit does not edit fonts or textures yet ([ROADMAP.md](ROADMAP.md)). This page lists
what a translation must change and the facts needed to do it. Bring your **own** font and art. This repository ships
none (not ours, and not the game's).

## Fonts (`*.bcfnt` at the RomFS root, CFNT version 3)

| File | Used for | Cell | Line height | Sheets × size | Glyphs | ASCII | Latin accents |
|---|---|---|---|---|---:|---:|---|
| `font_main.bcfnt` | dialogue and most UI | 16×17 | 17 | 37 × 256×128 | 3,783 | 95 | **none** |
| `font_main14.bcfnt` | smaller UI text (likely) | 14×14 | 14 | 946 × 32×32 | 3,783 | 95 | **none** |
| `font_dmenu.bcfnt` | dense menus (likely) | 10×9 | 9 | 55 × 256×32 | 3,783 | 95 | **none** |
| `font_wtd.bcfnt` | WANTED posters (digits/symbols) | 17×16 | 19 | 12 × 64×64 | 106 | 8 | none |
| `sr.bcfnt` | special symbols / large numerals (likely) | 16×16 | 17 | 11 × 128×128 | 539 | 6 | none |

All five use sheet format 11 (A4, 4-bit alpha, 8×8 Morton-ordered tiles), encoding 1 (UTF-16 code points in CMAP).

- **No accented Latin letter exists in any font.** Any language that uses `á ç ñ ü …` must add glyphs: a TGLP
  sheet cell (the image), a CWDH width entry (left, glyph width, advance) and a CMAP mapping (code point → glyph
  index). The CMAP has ranges with direct, table or scan mapping. Adding a scan entry or a new sheet is the least
  invasive way.
- Widths are proportional (CWDH), so a line that fits in Japanese by character count may not fit in Latin text. Check
  in the game: the kit checks bytes, not pixels.
- `font_wtd` and `sr` only hold the characters the game draws with them. Translating WANTED posters or large
  numerals may need new glyphs there too.
- A method proven in the Brazilian Portuguese build:
  1. take the base letter from the font itself, and add the diacritic drawn in the same 4-bit alpha style;
  2. use a typeface you are allowed to use only where no base glyph exists;
  3. append **whole new sheets** after the last one, so existing glyph indices never move;
  4. extend the final full-range *scan* CMAP with the new code points, and add CWDH entries;
  5. move the sections that follow the sheets, and fix their offsets.

  The font file grows. The game accepts that through LayeredFS and in a rebuilt RomFS.

## Textures with text

9,774 textures were inspected. 100 contain Japanese and 58 contain other text: see [TEXT_IN_IMAGES.md](TEXT_IN_IMAGES.md)
and `data/texturas_com_texto.tsv`.

| Container | Where | Notes |
|---|---|---|
| F3XT (`.f3xt`, inside `.arc`/`.bcres` and `map/tex/pack`) | UI, title, menus | header + raw texture. Directly writable formats: 0 RGBA8, 1 RGB8, 4 RGBA4, in 8×8 Morton tiles. ETC1/ETC1A4 need an encoder |
| CGFX (`.bcres`) | 3D scenes | textures inside the CGFX dictionary |
| `map/tex/pack` | 6,879 map/HUD textures | entries addressed by CRC32 of the name; each LZ-compressed. `mm4kit/pack.py` replaces entries |

Rules that kept the Brazilian Portuguese art consistent:
- keep the original size and format of each texture. A different size needs the layout (CLYT/BCLYT) changed too;
- keep the original lettering style where possible. Re-draw names that do not fit as pixel lettering instead of
  squeezing a vector font;
- translate every texture with text in the same pass, so menus do not mix languages.

## The electronic manual

Text is in the CLYT layouts and is handled by the kit ([REINSERTION.md](REINSERTION.md)). Its images (screenshots with
Japanese UI) are BCLIM textures inside the same `.arc` packages. They are not edited by the kit.
