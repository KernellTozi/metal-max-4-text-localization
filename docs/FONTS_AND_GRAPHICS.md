# Fonts and graphics

Status: **implemented and technically validated** since 2.1.0 (`mm4kit/fonte.py`, `mm4kit/textura.py`,
`mm4kit/pica.py`; examples in [MODULES.md](MODULES.md)). The method was confirmed in gameplay in the Brazilian
Portuguese build; the kit's own output was tested technically. Bring your **own** glyphs and art. This repository ships
none (not ours, and not the game's).

```powershell
python -X utf8 -B tools/mm4.py font-info romfs\font_main.bcfnt                 # what the font has and lacks
python -X utf8 -B tools/mm4.py font-add romfs\font_main.bcfnt my_glyphs\ new\font_main.bcfnt --metrics=widths.tsv
python -X utf8 -B tools/mm4.py check-width new\font_main.bcfnt my_translation\ [--max=300]
python -X utf8 -B tools/mm4.py texture-export title.tex title.png
python -X utf8 -B tools/mm4.py texture-import title.tex title_translated.png new\title.tex
```

`font-add` takes one PNG per character, the size of a cell, named by its code (`U+00E1.png`). Transparency is the
ink; a PNG without transparency is read by brightness (white = ink). New characters are added in new sheets; a
character that already exists is redrawn in place. The new font is read back and compared before it is written.
Put the new font in the LayeredFS `romfs/` folder of your build, or rebuild the cartridge with it.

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
- Widths are proportional (CWDH), so a line that fits in Japanese by character count may not fit in Latin text.
  `check-width` measures every line in pixels with the font's own widths and compares it with the original; the size
  of each window is not known to the kit, so check in the game.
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
| F3XT (`.tex`, inside `.arc` and `map/tex/pack`) | UI, title, menus | 24-byte header + texture in 8×8 Morton tiles. Every direct format is writable; ETC1/ETC1A4 decode only |
| BCLIM (inside `.arc`, manual) | layouts, manual screenshots | texture + 0x28-byte footer; its own format numbering, converted by the kit |
| CGFX (`.bcres`, `.bctex`) | 3D scenes | textures inside the CGFX dictionary; mipmaps rebuilt by 2×2 average |
| `map/tex/pack` | 6,879 map/HUD textures | entries addressed by CRC32 of the name; each LZ-compressed. `mm4kit/pack.py` replaces entries |

Rules that kept the Brazilian Portuguese art consistent:
- keep the original size and format of each texture. A different size needs the layout (CLYT/BCLYT) changed too;
- keep the original lettering style where possible. Re-draw names that do not fit as pixel lettering instead of
  squeezing a vector font;
- translate every texture with text in the same pass, so menus do not mix languages.

## The electronic manual

Text is in the CLYT layouts and is handled by the kit ([REINSERTION.md](REINSERTION.md)). Its images (screenshots with
Japanese UI) are BCLIM textures inside the same `.arc` packages: `texture-export`/`texture-import` work on them once
extracted; putting them back into the package is up to you (`mm4kit/manual.py` has the darc reader and writer).
