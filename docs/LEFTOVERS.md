# Checking a translated build for leftover Japanese

`tools/08_residuos_traducao.py` exports a translated build (`02_exportar_textos.py --montagem=<folder>`) and lists
every record that still contains Japanese. Each record is placed in **one** class, with the reason. An empty result
is a valid result: the output files are still written, with headers only.

```powershell
python -X utf8 -B tools/02_exportar_textos.py --montagem=D:\my_build --saida=textos_traducao   # -> saida/textos_traducao/
python -X utf8 -B tools/08_residuos_traducao.py textos_traducao [--preservar=keep.tsv]   # folder name inside saida/
```

`--montagem` expects a folder with exactly one `.3ds`/`.cci` (or `--rom=`), and optionally `update/` and `dlc/`
folders with the TMD and `.app` files, as an emulator installs them.

| Class | Meaning | What to do |
|---|---|---|
| `visivel` | The player sees it: dialogue, speaker names, menu labels, items, descriptions, manual, catalogue… | translate |
| `potencialmente_visivel` | A displayable format, but its use on screen is not proven (an executable string referenced by code; a script literal that is not a label) | translate, or confirm it never shows |
| `confirmar_em_gameplay` | A test, reserve or debug entry (a pattern such as ダミー/テスト/予備 in a short name, or a test file). It may never appear, but only the game can confirm | check in the game, then list it with `--preservar` |
| `antiga_sem_referencia` | Executable string with **no** known reference (no absolute pointer, no PC-relative address). A missing pointer is **not** proof that a string is unused: the address can be computed in other ways | low priority. Do not assume it is dead |
| `chave_interna` | Not displayed text: the `KEY` of `$!?(KEY)`/`$!!(KEY)` (the Japanese name the game looks up by CRC32), script labels, file names | **must stay Japanese** |
| `preservado_intencionalmente` | Listed in your `--preservar` TSV (columns `origem`, `arquivo`, `chave`) | nothing |
| `ruido_binario` | Bytes that only look like text (pixel, audio or video data) | nothing |

Notes:
- `$!?(KEY)` arguments are internal keys. The name shown to the player comes from `xls/data/name_npc.arr`, looked up
  by the CRC32 of `KEY`. So the check is: is the **entry for that CRC** translated? If it is, the Japanese key in the
  dialogue is correct and is not reported as visible.
- `.nut` script literals are classified one by one, not as a block: labels (recovered by CRC32) are internal keys,
  and the other literals go to `potencialmente_visivel`.
- References in the executable include absolute pointers **and** computed (PC-relative) addresses
  ([REINSERTION.md §4](REINSERTION.md#4-the-executable-exefscode-base-and-11-separately)).
