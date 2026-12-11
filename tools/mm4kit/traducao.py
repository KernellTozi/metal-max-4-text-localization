"""Leitura das traduções (PO do passo 03 ou TSV) e conferência de proveniência.

Cada entrada traz origem ('base', 'update', 'base/manual', 'dlc/0000'…), arquivo, chave e a tradução; o PO traz
também o original (msgid) e o TSV pode trazer (coluna 'original'). Proveniência: se o original da entrada não for
igual ao texto atual daquela chave na fonte, a tradução foi feita para outra versão do arquivo → ERRO (a não ser com
aceitar_divergencia=True, que vira aviso). Entradas 'fuzzy' do PO são ignoradas.
Convenções do PO (iguais às do passo 03): NUL = "{END TEXTBOX}\\n"; texto vazio = "<!empty>".

Cada entrada lida cai em um destes casos (contados em `estatisticas`, nada é descartado em silêncio):
- não traduzida: msgstr vazio, ou célula `traducao` vazia no TSV → ignorada;
- fuzzy (PO) → ignorada;
- vazia de propósito: msgstr ou célula igual a `<!empty>` → entra como texto vazio (flag 'vazio_intencional'); a
  montagem recusa onde o formato não aceita texto vazio;
- inválida: string PO malformada, chave repetida com traduções diferentes, colunas faltando → erro.
TSV: UTF-8 (com ou sem BOM) ou UTF-16 com BOM (o que planilhas salvam); células com quebra de linha real entre
aspas; escapes \\n \\r \\t \\0 \\\\; cabeçalho em português ou inglês (origin, file, key, translation, source).

Proveniência OPCIONAL (`proveniencia`): o SHA-256 da fonte para a qual a tradução foi feita, por origem. PO: o
cabeçalho X-Source-SHA256 (vale para a X-Origem do arquivo). TSV: uma coluna `source_sha256` ou um arquivo ao lado
`<nome>.tsv.source.json` com {"base": "...", "update": "...", "dlc": "..."}. Nada disso é obrigatório: sem
proveniência a montagem diz "não verificável" e confere só o texto original de cada entrada.
"""
from __future__ import annotations
import codecs
import csv
import io
import json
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


VAZIO = '<!empty>'


def _volta(t):
    t = t.replace(NUL, '\0')
    return '' if t == VAZIO else t


def _conta(est, chave, n=1):
    if est is not None:
        est[chave] = est.get(chave, 0) + n


def ler_po(caminho: Path, todas=False, estatisticas=None) -> list[Entrada]:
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
        bruto = e.get('msgstr', '')
        vazio = bruto.replace(NUL, '\0') == VAZIO
        tr = _volta(bruto) if bruto else ''
        _conta(estatisticas, 'lidas')
        if not todas:
            if 'fuzzy' in fl:
                _conta(estatisticas, 'fuzzy'); continue
            if not bruto:
                _conta(estatisticas, 'nao_traduzidas'); continue
        if vazio:
            fl = set(fl) | {'vazio_intencional'}
            _conta(estatisticas, 'vazias_intencionais')
        _conta(estatisticas, 'traduzidas')
        chave = e['msgctxt']
        if re.search(r'#\d+$', chave) and '.bclyt#' not in chave:
            raise ValueError(f'{caminho}:{n}: msgctxt {chave!r} marca uma chave repetida no mesmo arquivo; '
                             'a exportação não deve gerar isso (avise)')
        out.append(Entrada(origem, arquivo, chave, tr, _volta(e['msgid']), f'{Path(caminho).name}:{n}', fl))
    return out


def _desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}.get(m.group(1), '\\' + m.group(1)), t)


def _texto_tsv(caminho: Path) -> str:
    b = Path(caminho).read_bytes()
    if b.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return b.decode('utf-16')
    return b.decode('utf-8-sig')


def ler_tsv(caminho: Path, estatisticas=None) -> list[Entrada]:
    """TSV com cabeçalho: origem, arquivo, chave, traducao [, original] [, source_sha256]. Escapes \\n \\r \\t \\0 \\\\
    como na exportação; `<!empty>` = vazio de propósito; célula vazia = não traduzida."""
    r = csv.reader(io.StringIO(_texto_tsv(caminho), newline=''), delimiter='\t')
    cab = [COLUNAS.get(c.strip().lower(), c.strip().lower()) for c in next(r)]
    falta = {'origem', 'arquivo', 'chave', 'traducao'} - set(cab)
    if falta:
        raise ValueError(f'{caminho}: faltam as colunas {sorted(falta)} (cabeçalho lido: {cab})')
    out = []
    for n, row in enumerate(r, 2):
        if not any(x.strip() for x in row):
            continue
        d = dict(zip(cab, row))
        _conta(estatisticas, 'lidas')
        if not d.get('traducao'):
            _conta(estatisticas, 'nao_traduzidas'); continue
        fl = set()
        if d['traducao'] == VAZIO:
            fl.add('vazio_intencional'); _conta(estatisticas, 'vazias_intencionais')
        _conta(estatisticas, 'traduzidas')
        # quebra de linha REAL dentro de uma célula entre aspas: planilhas gravam \r\n; vira \n (use \\r\\n escrito
        # por extenso para manter um \r\n do original)
        out.append(Entrada(d['origem'], d['arquivo'], d['chave'], '' if fl else _desesc(d['traducao'].replace('\r\n', '\n')),
                           _desesc(d['original']) if d.get('original') else None, f'{Path(caminho).name}:{n}', fl))
    return out


COL_PROV = ('source_sha256', 'x-source-sha256', 'rom_sha256')


def proveniencia(caminho: Path) -> dict:
    """{origem ou fonte: SHA-256} declarado por um .po (X-Source-SHA256) ou .tsv (coluna/arquivo .source.json).
    Vazio = não declarado (não é erro)."""
    caminho = Path(caminho)
    out = {}
    lado = caminho.with_name(caminho.name + '.source.json')
    if lado.is_file():
        out.update({k: str(v).lower() for k, v in json.loads(lado.read_text(encoding='utf-8')).items()})
    if caminho.suffix == '.tsv':
        r = list(csv.reader(io.StringIO(_texto_tsv(caminho), newline=''), delimiter='\t'))
        if r:
            cab = [c.strip().lower() for c in r[0]]
            col = next((cab.index(c) for c in COL_PROV if c in cab), None)
            io_ = cab.index('origem') if 'origem' in cab else cab.index('origin') if 'origin' in cab else None
            if col is not None:
                for row in r[1:]:
                    if len(row) > col and row[col].strip():
                        k = row[io_] if io_ is not None and len(row) > io_ else 'base'
                        v = row[col].strip().lower()
                        if out.get(k, v) != v:
                            raise ValueError(f'{caminho}: duas proveniências diferentes para {k}')
                        out[k] = v
    elif caminho.suffix == '.po':
        cab = caminho.read_text(encoding='utf-8-sig').split('\n\n', 1)[0]
        m = re.search(r'X-Source-SHA256:\s*([0-9a-fA-F]{64})', cab)
        o = re.search(r'X-Origem:\s*([^\\"]+)', cab)
        if m:
            out[(o.group(1).strip() if o else 'base')] = m.group(1).lower()
    return out


def ler(caminhos, estatisticas=None) -> list[Entrada]:
    """Arquivos .po/.tsv ou pastas (recursivo). Chave repetida com traduções diferentes = erro.
    estatisticas (dict, opcional) recebe as contagens e a proveniência declarada de cada arquivo."""
    arqs = []
    for c in caminhos:
        c = Path(c)
        arqs += sorted(p for p in c.rglob('*') if p.suffix in ('.po', '.tsv')) if c.is_dir() else [c]
    todas, vistos = [], {}
    prov = {}
    for a in arqs:
        prov[str(a)] = proveniencia(a)
        for e in (ler_po(a, estatisticas=estatisticas) if a.suffix == '.po' else ler_tsv(a, estatisticas=estatisticas)):
            k = (e.origem, e.arquivo, e.chave)
            if k in vistos and vistos[k].traducao != e.traducao:
                raise ValueError(f'{k}: duas traduções diferentes ({vistos[k].fonte} e {e.fonte})')
            if k not in vistos:
                vistos[k] = e; todas.append(e)
    if estatisticas is not None:
        estatisticas['_proveniencia'] = prov
    return todas
