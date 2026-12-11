# Using the modules on their own

Every module in `tools/mm4kit/` and `tools/mm4doc/` can be imported without the rest of the pipeline. Python 3.11+,
standard library only. Put `tools/` on `sys.path` and import what you need. The `python` blocks below are run by the
tests (`tools/testes/teste_repositorio.py`), so they work as written. `text` blocks need your own game files.

Validation levels used below: **synthetic** = automatic tests on files built by the tests; **real files** = also run
on the original files by the maintainers (identity round trip, read back); **gameplay** = the method was seen
working in the game. See [STATUS.md](STATUS.md).

```python
import sys
sys.path.insert(0, 'tools')          # or the absolute path of tools/
```

## Control codes: `mm4kit/codigos.py`

Checks that a translation keeps the control codes of the original: pages, speakers, choices, conditions and the
codes inside each branch, waits, substitutions, printf, stray `$`/`@`. Input: two strings. Output: a list of
`Problema(nivel, mensagem)`, where `nivel` is `erro` (blocks the build) or `aviso`. No dependencies.
Level: synthetic + real files (60,046 originals pass against themselves).

```python
from mm4kit import codigos as K
print(K.erros('$?s(こんにちは $_0,やあ $_1)', '$?s(Olá $_0,Oi $_1)'))      # [] = fine
probs = K.conferir('$?s(こんにちは $_0,やあ $_1)', '$?s(Olá,Oi)')
assert any(p.nivel == 'erro' for p in probs)                              # the branches lost their names
assert K.erros('$WSB(はい,いいえ)', '$WSB(Sim)')                          # one option lost
```

Limits: it cannot know what a substitution prints, nor whether text fits on screen.

## Translations in: `mm4kit/traducao.py`

Reads `.po` and `.tsv` (UTF-8 or UTF-16, CRLF inside quoted cells) into `Entrada(origem, arquivo, chave, traducao,
original)`. Fuzzy and untranslated entries are left out; `<!empty>` is an intentional empty translation. The same
key twice is an error. `estatisticas` counts read, translated, intentionally empty, untranslated and fuzzy entries.
Optional provenance: a `source_sha256` column or a `.source.json` sidecar (`proveniencia()`). Level: synthetic.

```python
import tempfile
from pathlib import Path
from mm4kit import traducao as TR
with tempfile.TemporaryDirectory() as t:
    p = Path(t) / 'demo.tsv'
    p.write_text('origem\tarquivo\tchave\toriginal\ttraducao\n'
                 'base\tmenu.text.txt\t0\tはい\tSim\n'
                 'base\tmenu.text.txt\t1\tいいえ\t<!empty>\n'
                 'base\tmenu.text.txt\t2\tもどる\t\n', encoding='utf-8')
    est = {}
    ents = TR.ler([p], estatisticas=est)
    assert [e.traducao for e in ents] == ['Sim', '']
    assert (est['traduzidas'], est['vazias_intencionais'], est['nao_traduzidas']) == (2, 1, 1)
```

## Text formats: `mm4kit/texto.py`

One writer per format, each taking the original bytes and `{key: text}` and returning new bytes (or raising
`ErroMontagem` with the reason): `.nam`/`menu.text.txt` pools (`montar_pool`, `montar_menu_texto`), `.set`
(`montar_setu`), `name_npc.arr`, `staff_list.arr`, SMDH, DLC catalogue and fixed name fields, `.msg` (`Msg`).
Level: synthetic + real files + gameplay (method).

```python
from mm4kit import texto as T
pool = 'はい\0いいえ\0'.encode('utf-8')
novo = T.montar_menu_texto(pool, {0: 'Sim', 1: 'Não'})
assert len(novo) == len(pool)                     # in place: every other string keeps its address
assert [t for _, t in T.pool(novo) if t] == ['Sim', 'Não']   # the NUL padding reads as empty entries
try:
    T.montar_menu_texto(pool, {0: 'Sim, com certeza absoluta'})   # longer than the slot
except T.ErroMontagem as e:
    print('refused:', e)
```

`montar_pool` also handles longer texts in `.nam` pools: it reuses space freed by shorter texts, appends, and
returns the reference fields (from `.arr` files and executable tables) that must point to the new place. Limits:
16-bit reach of the reference fields; a reference nobody found keeps pointing at the original string, which stays
in the pool, so it most likely shows the old text (lower risk, not a proof).

## Executable strings: `mm4kit/exe.py`

Finds the strings of `exefs/.code` (`Executavel`), changes them in place or lays out a run of strings again with
their absolute pointers rewritten (`montar`). Before writing it checks: pointer words inside other changed regions,
words inside referenced text, protected u16 table fields, references to the middle of a string; after writing it
reads every pointer back and compares every byte outside the allowed areas. Output is the new `.code` and a report;
`ips.criar` turns it into `code.ips`. Level: synthetic + real files + gameplay (method).

```text
from mm4kit import exe as E
ex = E.Executavel(code)                       # code = decompressed exefs/.code of your copy
novo, rel = E.montar(code, {0x314230: 'Loja'}, ex=ex)
```

Limits: references computed at run time are invisible to any static scan. A string with no known reference can only
be changed in place. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

## Patches: `mm4kit/ips.py` and `mm4kit/patch.py`

`ips`: strict reader (header, `EOF`, truncated records, incomplete RLE, offsets beyond the file, data after `EOF`)
and a writer that never starts a record at offset `0x454F46` and splits records at 65,535 bytes. `patch`: BPS and
VCDIFF (RFC 3284, the xdelta3 format), pure Python, each encoder checked by applying its own patch; the tests also
decode with separate decoders and, on Linux CI, with `xdelta3`. Level: synthetic (+ xdelta3 in CI).

```python
from mm4kit import ips, patch
a, b = bytes(range(256)) * 4, bytearray(bytes(range(256)) * 4)
b[100:104] = b'MM4!'
assert ips.aplicar(a, ips.criar(a, bytes(b)), tamanho=len(a)) == b
assert patch.apply_bps(a, patch.make_bps(a, bytes(b))) == b
assert patch.apply_vcdiff(a, patch.make_vcdiff(a, bytes(b))) == b
```

Use them per file (a LayeredFS file, the `.code`). A patch for the whole 1 GiB cartridge is beyond the pure-Python
encoder (`mm4.py patch-make` refuses files over 256 MiB unless `--force`).

## Fonts: `mm4kit/fonte.py`

BCFNT (CFNT version 3, A4 or A8 sheets): metrics, CMAP (direct, table, scan), CWDH widths, glyph bitmaps. Measure
text in pixels (`medir`, `larguras_texto`, which skips control codes and marks lines with substitutions), redraw a
glyph (`redesenhar`) or add characters (`acrescentar`). New glyphs go to new sheets, so no existing index moves; the
result is read back and compared (old map, old widths, old sheets byte for byte, new pixels). Glyphs come from you:
a bitmap the size of a cell or a PNG (`novo_glifo_png`). Level: synthetic + real files (the five fonts) + gameplay
(the method, in the Brazilian Portuguese build).

```python
import sys
sys.path.insert(0, 'tools/testes')
from teste_fontes_texturas import fazer_fonte     # a tiny synthetic font, so this example runs anywhere
from mm4kit import fonte as FT
f = FT.Fonte(fazer_fonte())
print(f.info()['celula'], f.caracteres())         # [7, 9] !0ABC
print(f.medir('AB'), FT.larguras_texto(f, 'A$_0B\nC')['linhas'])
a = f.glifo('A')
novo, mapa = f.acrescentar({'á': FT.NovoGlifo(a.alfa, a.esquerda, a.largura, a.avanco)})
assert FT.Fonte(novo).glifo('á').alfa == a.alfa
```

Limits: sheet formats other than A4/A8 are refused; a new code point may not fall inside the range of another CMAP
(the game stops at the first range that holds the code). It does not draw letters for you.

## Textures: `mm4kit/textura.py` and `mm4kit/pica.py`

F3XT (`.tex`), BCLIM and CGFX (`.bcres`, `.bctex`), compressed with LZ11 or not. `abrir()` detects the type;
`rgba()` decodes; `trocar(rgba)` writes new pixels of the same size and format, keeps every other byte, recompresses
like the original, rebuilds CGFX mipmaps by 2×2 averaging, and reads the result back. `para_png`/`de_png` with an
optional vertical flip. `pica.py` decodes every PICA200 format, including ETC1/ETC1A4, and encodes the direct ones.
ETC1 is decode-only: a changed ETC1 block is refused (`ErroCodificacao`). `map/tex/pack` entries: `mm4kit/pack.py`.
Level: synthetic + real files (decode/encode identity on a sample of the game's textures) + gameplay (method).

```python
from mm4kit import textura as TX
from teste_fontes_texturas import fazer_f3xt       # synthetic F3XT (RGBA4, 16x8)
t = TX.abrir(fazer_f3xt())
print(t.info()['formato'], t.larg_arm, t.alt_arm)  # RGBA4 16 8
px = bytearray(t.rgba())
px[0:4] = bytes((255, 0, 0, 255))
novo = t.trocar(bytes(px))                         # checked by reading it back
assert TX.abrir(novo).rgba()[:4] == bytes((255, 0, 0, 255))
```

Limits: same size and format only (a bigger image also needs the layout changed); no ETC1 encoder.

## Containers: `lz.py`, `pack.py`, `manual.py`, `romfs.py`, `rom.py`

LZ10/LZ11 compression (decompression is in `mm4doc/conteiner.py`); `map/tex/pack` entries; the electronic manual
(darc, CLYT, LZ10); RomFS IVFC rebuild with the full hash tree; cartridge rebuild with the ExeFS (`.code`, SMDH) and
RomFS replaced and every hash checked (`rom.verificar(...)['ok']`). No cryptography: encrypted content is refused.
Level: synthetic + real files.

```python
from mm4kit import lz
from mm4doc import conteiner as C
dados = b'Metal Max 4 ' * 50
assert C.lz11_descomprimir(lz.compress_lz11(dados)) == dados
assert C.lz10_descomprimir(lz.compress_lz10(dados)) == dados
```

## Sources and the build: `mm4doc/fontes.py`, `mm4kit/montar.py`

`Fontes` identifies your cartridge, Update 1.1 and DLC (Title ID, product, version, hashes). A source given
explicitly that does not exist is an error; a DLC manifest from another source is an error; DLC contents read from a
folder without a manifest are labelled `extraido_nao_verificado`. `montar.montar()` builds BASE and UPDATE_1_1 into
a temporary folder, checks everything, and only then delivers the folder, the report and the optional cartridge
(nothing is left behind on failure). This is the pipeline behind `mm4.py validate/build`; see
[REINSERTION.md](REINSERTION.md).

```text
from mm4doc.fontes import Fontes
from mm4kit import montar as MO, traducao as TR
rel = MO.montar(Fontes(['--base=D:/mm4.3ds', '--sem-dlc']), TR.ler(['po/']), Path('build_001'), so_conferir=True)
```
