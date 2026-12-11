# Data dictionary

The tools were written by a Brazilian team, so file, column and category names are in Portuguese. This page translates them.

## Files in `data/`

| File | Contents |
|---|---|
| `mapa_de_textos.tsv` | **Text map**: one row per text, **without the text** (see columns below). 64,161 rows. |
| `inventario_arquivos.tsv` | **File inventory**: all 9,470 files read, with size, signature, compression and scan counts. |
| `cobertura.tsv` | **Coverage**: for each file, Japanese characters found by the raw byte scan vs. exported by the format readers. |
| `codigos_controle.tsv` | **Control-code census**: form, family, occurrences, entries, categories, example references. |
| `medidas.json` | **Measurements**: max/mode/p99 of lines per page and characters per line, by category. |
| `resumo.json` | **Summary** of the export. |
| `texturas_com_texto.tsv` | **Textures with text**: file, texture, class, screens. |
| `comparacao_volumes.json` | Volume per category, Japanese original vs. our PT-BR v1.0.8 (counts only). |

## Columns

| Column | Meaning |
|---|---|
| `categoria` | category (table below) |
| `origem` | origin: `base` (cartridge), `base/manual` (electronic manual), `update` (Update 1.1), `dlc/NNNN` (DLC content by TMD index) |
| `arquivo` | file path inside RomFS/ExeFS |
| `chave` | key: `.msg` ID (hex CRC32), pool index, `.set` index, address in `.code`, manual box (`layout#box`), DLC `index.titulo/descricao` |
| `deslocamento` | byte offset of the text in the (decompressed) file |
| `vale_no_jogo` | "counts in game": `sim` (yes) or `substituido_pela_1.1` (replaced by Update 1.1 — translate the update row instead) |
| `texto` | the text (only in the text package / your own export). Escapes: `\n`, `\0` (NUL), `\t`, `\r`, `\\` |
| `info` | JSON with extra data: `rotulo` (script label), `mesmo_texto_que` (IDs sharing this text), `capacidade_utf16_bytes` (manual box capacity), `campos` (credits fields)… |
| `bytes_utf8` | size of the text in UTF-8 bytes |
| `paginas` | pages (NUL-separated parts) |
| `linhas_max` | most lines in one page |
| `codigos` | control codes used (arguments shortened to `(…)`) |
| `rotulo_script` | script label whose CRC32 is the ID |
| `mesmo_texto_que` | other IDs with the same text |
| `sha1_texto` | first 12 hex digits of SHA-1 of the text after unescaping (to check your copy without publishing the text) |

## Categories

| `categoria` | English |
|---|---|
| `dialogos` | dialogue (`.msg`) |
| `nomes_falantes` | speaker names (`.msg` NAME section) |
| `tabelas_nam` | name lists and system messages (`.nam`) |
| `descricoes_set` | descriptions (`.set`) |
| `menu_interface` | menu labels |
| `nomes_npc` | NPC names (`name_npc.arr`) |
| `creditos` | staff credits |
| `manual_eletronico` | electronic manual |
| `executavel` | executable strings |
| `smdh_titulo` | HOME menu title |
| `dlc_catalogo` | DLC catalogue |
| `dlc_nomes` | DLC character/vehicle names |
| `scripts_nut` | script literals |
| `listas_internas` | internal development lists |
| `varredura_candidatos` | raw-scan candidates in files with no reader (all reviewed: noise) |

## Leftover classes (tool `08`)

| `visibilidade` | Meaning |
|---|---|
| `visivel` | visible in game |
| `provavel` | probably visible — confirm in game |
| `interno` | internal: test, debug, spare entry, dev list or binary noise |
