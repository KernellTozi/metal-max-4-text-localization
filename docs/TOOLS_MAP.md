# Tools map

What each tool does, what it needs and how far it was checked. Every tool is optional: use the ones that fit your
method. Python 3.11+, standard library only (Pillow is not needed). Validation levels: **synthetic** (automatic
tests on files the tests build), **real files** (also run by the maintainers on the original files), **gameplay**
(the method was seen working in the game), **maintainer** (a tool for regenerating this repository).

## Command line: `tools/mm4.py`

| Command | Input | Output | Modules | Level |
|---|---|---|---|---|
| `sources` | your cartridge, Update 1.1, DLC | identification, hashes, DLC readability per content | `mm4doc/fontes.py` | real files |
| `validate` | `.po`/`.tsv` + sources | report; exit code 1 on errors; writes nothing | `mm4kit/montar.py` and the writers | synthetic + real files |
| `build` | `.po`/`.tsv` + sources, `--out=` new folder, optional `--rom=` | LayeredFS per variant, DLC, extras, `relatorio.json`, optional cartridge | `mm4kit/*` | synthetic + real files + gameplay (method) |
| `check-code` | `.po`/`.tsv` with the original text | control-code errors; counts validated and ignored entries | `mm4kit/codigos.py` | synthetic + real files |
| `check-width` | a `.bcfnt` + `.po`/`.tsv` | width in pixels per line; missing glyphs | `mm4kit/fonte.py` | synthetic |
| `font-info`, `font-add` | a `.bcfnt` (+ a folder of PNGs) | font facts; a new font with glyphs added or redrawn | `mm4kit/fonte.py` | synthetic + real files |
| `texture-export`, `texture-import` | F3XT / BCLIM / CGFX file (+ PNG) | PNG; a new texture file of the same size and format | `mm4kit/textura.py`, `pica.py` | synthetic + real files |
| `ips-apply`, `patch-make`, `patch-apply` | original + modified file / patch | IPS, BPS, VCDIFF | `mm4kit/ips.py`, `patch.py` | synthetic (+ xdelta3 in CI) |

All commands refuse to overwrite an existing output and to write over an input.

## Documentation pipeline: `tools/01`–`09`

| Step | Does | Output (local, never published) | Level |
|---|---|---|---|
| `01_inventario.py` | lists every file of the sources | `saida/inventario/` | real files |
| `02_exportar_textos.py` | exports every text with its key; coverage proof by byte position | `saida/textos_jp/` | real files |
| `03_gerar_po.py` | `.pot` templates (and `--tecnico`) | `saida/locale/` | real files |
| `04_texto_em_imagem.py` | the list of textures with text | `saida/imagens/` | real files |
| `05_codigos_controle.py` | census of control codes; lines and characters per page in the original | `saida/textos_jp/codigos_controle.tsv`, `medidas.json` | real files |
| `06_montar_repositorio.py` | builds the public copy; `--auditar` checks what git would publish | `repositorio/` | maintainer |
| `07_verificacao_profunda.py` | opens packs and compressed blocks looking for missed text | `saida/verificacao/` | real files |
| `08_residuos_traducao.py` | classifies Japanese left in a translated build (an export of it in `saida/<name>/`) | `saida/<name>/residuos.tsv` | real files |
| `09_comparar_volumes.py` | compares character and byte volumes with a translation | `saida/<name>/volumes.json`, charts | real files |

Order: `01 → 02 → 03` for translators; `04`, `05`, `07` for research; `08`, `09` once you have a translated build.

## Libraries

| Package | What is inside |
|---|---|
| `tools/mm4doc/` | readers: sources (`fontes.py`), containers (NCSD, NCCH, CIA, RomFS, LZ, darc: `conteiner.py`), text formats (`formatos.py`), byte scan (`varredura.py`) |
| `tools/mm4kit/` | writers and checks: `codigos`, `traducao`, `texto`, `exe`, `ips`, `patch`, `lz`, `pack`, `manual`, `romfs`, `rom`, `fonte`, `textura`, `pica`, `png`, `montar` |

How to use each module on its own, with examples that the tests run: [MODULES.md](MODULES.md).
