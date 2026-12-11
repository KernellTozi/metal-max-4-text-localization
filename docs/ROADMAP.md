# Roadmap

Done in 2.0.0 and 2.1.0: see [CHANGELOG.md](../CHANGELOG.md). Fonts (BCFNT), textures (F3XT/BCLIM/CGFX), the width
check and per-file BPS/VCDIFF patches were added in 2.1.0. Next, in order of value for a new translation:

1. **Window sizes**: measure the real limit of each text type in the game and give `check-width` a table of them.
2. **ETC1 encoder**: only if a translation needs to change ETC1 textures; until then, an external encoder.
3. **Executable u16 tables**: confirm each automatically found table in gameplay, and record the confirmed list per version.
4. **Distribution**: a Luma3DS folder layout option; a cartridge-level patch needs a faster encoder than pure Python.
6. **RomFS**: adding new files (not needed so far).
7. **Videos**: a separate module, once the method has been tested on a console ([AUDIOVISUAL.md](AUDIOVISUAL.md)).
8. **Shared core** with the Metal Max 2 Reloaded toolkit (LZ, PNG, PO/TSV reading and validation are already the same
   code). Extract it when a third game needs it.
