# Text in images and audio

A byte scan cannot find text that is **drawn in pixels** or **spoken**. Both are documented here.

## Textures with text

All **9,774 textures** of the base game and the DLC were inspected visually, through contact sheets. This includes F3XT textures (`.tex`), CGFX (`.bctex`), textures embedded in `.bcmdl` models and those inside `map/tex/pack`. Each texture got a class:

| Class | Textures | Meaning |
|---|---:|---|
| `jp_confirmado` | 100 | Readable, translatable Japanese |
| `outro_idioma` | 48 | Latin letters or digits only (`MAP`, `CAMERA`, `G`…) |
| `decorativo` | 5 | Illegible or decorative text (newspaper, blurred poster) |
| `fonte` | 5 | Glyph sheets of the `.bcfnt` fonts |
| `visto_sem_traducao` | 8,320 | Checked, nothing to translate: digits, logos, proper names, ornaments |
| `sem_texto` | 1,296 | No text |

The list of textures with text (file, texture, class and the menu screens where it appears) is in [`data/texturas_com_texto.tsv`](../data/texturas_com_texto.tsv).

### Where the Japanese in images is

- **Menu (`menu/iconNNN.tex`, 78 textures):**
  - buttons and tabs (items, equipment, status, dog…);
  - status panels (LV, HP, strength, "manliness"…);
  - weapon range labels (single enemy, small fan, piercing…);
  - terminal system panels (power control, orbital elevator…);
  - confirmation plates (OK, back, end…);
  - legal notice (icon176);
  - town names on the illustrated maps (icon601–614).
- **Maps (`map/tex/pack`):** signs and posters, and the firework letters of area V05.
- **Battle:** effects with words (out of ammo, empty, alarm…) and one scenery sign.
- **Title:** the *Metal Max / Gekkou no Diva* logo (EVENT/EVE11 and menu/icon098).

### Formats

- **F3XT (`.tex`):** custom header, sometimes LZ11-compressed, with RGBA8, RGB8, RGBA4 or ETC1 sheets.
- **CGFX:** `TXOB` textures inside `.bcmdl` and `.bctex`.
- **`map/tex/pack`:** CRC32-of-name index, then offset and size.

To change the text, redraw the texture keeping its dimensions and pixel format (`mm4.py texture-export` /
`texture-import`; see [FONTS_AND_GRAPHICS.md](FONTS_AND_GRAPHICS.md)).

## Fonts

The 5 fonts (`font_main`, `font_main14`, `font_dmenu`, `font_wtd`, `sr`; all `.bcfnt` CFNT) only contain the Japanese and ASCII glyphs the game needs. A translation with accents or another script must add glyphs and their CMAP mappings.

## Videos and voices

- The 20 `movie/*.moflex` videos (Mobiclip) have no written text or embedded subtitles. Speech is **audio**.
- Voiced dialogue is in `voice/pack` (6,434 CWAV) and, for the DLC, 438 BCWAV. Voice names in `voice/voice_message.nam` link each clip to its event.
- Audio transcription is outside this catalogue, which covers text stored in the game.
