# Quick start: from your cartridge to a translated build

You need Python 3.11+ (standard library only) and **decrypted** dumps of your own copy. Check them against
[docs/SOURCES.md](docs/SOURCES.md). Commands are shown for PowerShell; on other shells use `export VAR=…`.

```powershell
# 0. tell the tools where your files are (only the cartridge is required)
$env:MM4_ROM_JP      = 'D:\mm4\Metal Max 4 - Gekkou no Diva (Japan).3ds'
$env:MM4_UPDATE_JP   = 'D:\mm4\Update v1.1 Decrypted.cia'      # optional
$env:MM4_DLC_ARCHIVE = 'D:\mm4\DLC Decrypted.cia'              # optional
cd tools
python -X utf8 -B mm4.py sources              # what was found, what is missing, any warning

# 1. export the Japanese text and the translation templates
python -X utf8 -B 02_exportar_textos.py       # -> ../saida/textos_jp/
python -X utf8 -B 03_gerar_po.py              # -> ../saida/locale/ja_JP/**/*.pot

# 2. translate: copy the .pot files to .po (one per resource) and fill msgstr in Poedit/Weblate/…

# 3. check everything, without writing anything
python -X utf8 -B mm4.py validate ..\translation\

# 4. build
python -X utf8 -B mm4.py build ..\translation\ --out=..\build_001
python -X utf8 -B mm4.py build ..\translation\ --out=..\build_002 --rom=..\build_002.3ds   # optional cartridge
```

Use the output:
- Emulator (Azahar/Citra): copy `build_001/layeredfs/UPDATE_1_1/00040000000AFD00` (or `BASE`, if you play without the
  update) to the emulator's `load/mods/` folder.
- Console (Luma3DS, game patching enabled): copy `romfs/` to `luma/titles/00040000000AFD00/romfs/`, and copy
  `exefs/code.ips` to `luma/titles/00040000000AFD00/code.ips` (Luma reads it at the title folder root).
- `build_001/relatorio.json` lists every file, every redirected reference, every check, and the BASE keys that need
  their own translation for 1.1 (`divergentes`).

Then play, and look at long lines, names and menus. `mm4.py check-width` measures lines in pixels with the font's
widths, but only the game shows each window's real size ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)). To find
what is still in Japanese:

```powershell
python -X utf8 -B 02_exportar_textos.py --montagem=D:\my_build_folder --saida=textos_traducao
python -X utf8 -B 08_residuos_traducao.py textos_traducao
```

More: [docs/TRANSLATION_GUIDE.md](docs/TRANSLATION_GUIDE.md) (what to translate first and the traps), and
[docs/REINSERTION.md](docs/REINSERTION.md) (what the build does to each file).
