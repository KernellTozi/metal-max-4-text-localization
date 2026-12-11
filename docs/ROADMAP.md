# Roadmap

Done in 2.0.0: see [CHANGELOG.md](../CHANGELOG.md). Next, in order of value for a new translation:

1. **Fonts**: a `mm4kit` module to inspect BCFNT (CMAP/CWDH/TGLP) and to add glyphs from images the user provides.
2. **Textures**: F3XT direct formats (RGBA8/RGB8/RGBA4) to PNG and back, using `mm4kit/png.py`. Later ETC1/ETC1A4.
3. **Width check**: measure each translated line with the font widths (CWDH) and warn about overflow per window type.
4. **Executable u16 tables**: confirm each automatically found table in gameplay, and record the confirmed list per version.
5. **Distribution**: a cartridge-level patch (BPS/xdelta) from the rebuilt `.3ds`, and a Luma3DS folder layout option.
6. **RomFS**: adding new files (not needed so far).
7. **Videos**: a separate module, once the method has been tested on a console ([AUDIOVISUAL.md](AUDIOVISUAL.md)).
8. **Shared core** with the Metal Max 2 Reloaded toolkit (LZ, PNG, PO/TSV reading and validation are already the same
   code). Extract it when a third game needs it.
