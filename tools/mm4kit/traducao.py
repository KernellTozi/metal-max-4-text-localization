"""Leitura das traduções (PO do passo 03 ou TSV) e conferência de proveniência.

Cada entrada traz origem ('base', 'update', 'base/manual', 'dlc/0000'…), arquivo, chave e a tradução; o PO traz
também o original (msgid) e o TSV pode trazer (coluna 'original'). Proveniência: se o original da entrada não for
igual ao texto atual daquela chave na fonte, a tradução foi feita para outra versão do arquivo → ERRO (a não ser com
aceitar_divergencia=True, que vira aviso). Entradas 'fuzzy' do PO são ignoradas.
Convenções do PO (iguais às do passo 03): NUL = "{END TEXTBOX}\\n"; texto vazio = "<!empty>".
"""
from __future__ import annotations
import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

NUL = '{END TEXTBOX}\n'
COLUNAS = {'origem': 'origem', 'origin': 'origem', 'arquivo': 'arquivo', 'file': 'arquivo', 'chave': 'chave',
           'key': 'chave', 'traducao': 'traducao', 'tradução': 'traducao', 'translation': 'traducao',
           'original': 'original', 'source': 'original'}


@dataclass
class Entrada:
    origem: str
    arquivo: str
    chave: str
    traducao: str
    original: str | None = None
    fonte: str = ''            # de onde veio (arquivo:linha)
    flags: set = field(default_factory=set)


def _unq(s: str) -> str:
    s = s.strip()
    if not (s.startswith('"') and s.endswith('"')):
        raise ValueError(f'string PO inválida: {s[:40]}')
    out, i, b = [], 0, s[1:-1]
    while i < len(b):
        if b[i] == '\\' and i + 1 < len(b):
            out.append({'n': '\n', 't': '\t', 'r': '\r', '"': '"', '\\': '\\'}.get(b[i + 1], '\\' + b[i + 1])); i += 2
        else:
            out.append(b[i]); i += 1
    return ''.join(out)


def _volta(t):
    t = t.replace(NUL, '\0')
    return '' if t == '<!empty>' else t


def ler_po(caminho: Path, todas=False) -> list[Entrada]:
    linhas = Path(caminho).read_text(encoding='utf-8-sig').splitlines()
    ents, cur, campo, flags, n0 = [], {}, None, set(), 0
    def fecha():
        if 'msgid' in cur:
            ents.append((dict(cur), set(flags), n0))
    for n, ln in enumerate(linhas + [''], 1):
        s = ln.strip()
        if not s:
            fecha(); cur, campo, flags = {}, None, set(); continue
        if s.startswith('#,'):
            flags |= {f.strip() for f in s[2:].split(',')}; continue
        if s.startswith('#'):
            continue
        m = re.match(r'(msgctxt|msgid|msgstr)\s+(".*")$', s)
        if m:
            if not cur: n0 = n
            campo = m.group(1); cur[campo] = _unq(m.group(2))
        elif s.startswith('"') and campo:
            cur[campo] += _unq(s)
    cab = next((e for e, _, _ in ents if e.get('msgid') == '' and 'msgctxt' not in e), None)
    meta = {}
    for l in (cab or {}).get('msgstr', '').split('\n'):
        if ':' in l:
            k, v = l.split(':', 1); meta[k.strip()] = v.strip()
    origem, arquivo = meta.get('X-Origem'), meta.get('X-Arquivo')
    if not origem or not arquivo:
        raise ValueError(f'{caminho}: cabeçalho sem X-Origem/X-Arquivo (use os .pot do passo 03)')
    out = []
    for e, fl, n in ents:
        if 'msgctxt' not in e:
            continue
        tr = _volta(e.get('msgstr', '')) if e.get('msgstr') else ''
        if not todas and (not tr or 'fuzzy' in fl):
            continue
        chave = e['msgctxt']
        if re.search(r'#\d+$', chave) and '.bclyt#' not in chave:
            raise ValueError(f'{caminho}:{n}: msgctxt {chave!r} marca uma chave repetida no mesmo arquivo; '
                             'a exportação não deve gerar isso (avise)')
        out.append(Entrada(origem, arquivo, chave, tr, _volta(e['msgid']), f'{Path(caminho).name}:{n}', fl))
    return out


def _desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}.get(m.group(1), '\\' + m.group(1)), t)


def ler_tsv(caminho: Path) -> list[Entrada]:
    """TSV com cabeçalho: origem, arquivo, chave, traducao [, original]. Escapes \\n \\r \\t \\0 \\\\ como na exportação."""
    with Path(caminho).open(encoding='utf-8-sig', newline='') as f:
        r = csv.reader(f, delimiter='\t')
        cab = [COLUNAS.get(c.strip().lower(), c.strip().lower()) for c in next(r)]
        falta = {'origem', 'arquivo', 'chave', 'traducao'} - set(cab)
        if falta:
            raise ValueError(f'{caminho}: faltam as colunas {sorted(falta)}')
        out = []
        for n, row in enumerate(r, 2):
            if not any(x.strip() for x in row):
                continue
            d = dict(zip(cab, row))
            if not d.get('traducao'):
                continue
            out.append(Entrada(d['origem'], d['arquivo'], d['chave'], _desesc(d['traducao']),
                               _desesc(d['original']) if d.get('original') else None, f'{Path(caminho).name}:{n}'))
        return out


def ler(caminhos) -> list[Entrada]:
    """Arquivos .po/.tsv ou pastas (recursivo). Chave repetida com traduções diferentes = erro."""
    arqs = []
    for c in caminhos:
        c = Path(c)
        arqs += sorted(p for p in c.rglob('*') if p.suffix in ('.po', '.tsv')) if c.is_dir() else [c]
    todas, vistos = [], {}
    for a in arqs:
        for e in (ler_po(a) if a.suffix == '.po' else ler_tsv(a)):
            k = (e.origem, e.arquivo, e.chave)
            if k in vistos and vistos[k].traducao != e.traducao:
                raise ValueError(f'{k}: duas traduções diferentes ({vistos[k].fonte} e {e.fonte})')
            if k not in vistos:
                vistos[k] = e; todas.append(e)
    return todas
