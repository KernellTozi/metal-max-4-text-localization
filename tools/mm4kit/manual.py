"""Manual eletrônico (Manual.bcma): darc → pacotes .arc (darc comprimido em LZ10) → layouts CLYT (.bclyt) → caixas txt1.

Chave de cada texto (igual à exportação): '<pacote>/<pasta>/<layout>.bclyt#<nome da caixa>'
(ex.: 'JPN_ja_large.arc/blyt/Page_001_large_0.bclyt#T_Text_00'). As versões 'large' e 'small' do manual têm
layouts próprios: traduza as duas.

Texto UTF-16LE. Cada caixa tem um buffer (campo de 16 bits em txt1+0x4C, em bytes, com o NUL). Se a tradução não
couber, a seção txt1 é reescrita com buffer maior e as seções seguintes do layout andam (no CLYT, as seções se
referem umas às outras por índice e pela ordem, não por endereço). O tamanho total do layout é corrigido.
O que NÃO é feito: mudar o tamanho da caixa na tela (largura/altura do painel). Texto longo pode sair da caixa;
confira no jogo.
"""
from __future__ import annotations
import struct

from mm4doc import conteiner as C
from . import lz
from .texto import ErroMontagem, exigir, conferir_texto


def darc_ler(b: bytes):
    """(cabeçalho, entradas [(nome, é_pasta, a, z)], nomes brutos, {índice: (deslocamento, bytes)})."""
    exigir(b[:4] == b'darc', 'não é darc')
    tab, tablen, dados = struct.unpack_from('<III', b, 0x10)
    n = C.u32(b, tab + 8)
    ent = [struct.unpack_from('<III', b, tab + i * 12) for i in range(n)]
    arquivos = {i: (a, b[a:a + z]) for i, (cn, a, z) in enumerate(ent) if not cn >> 24}
    return tab, tablen, dados, ent, arquivos


def darc_montar(b: bytes, novos: dict[str, bytes]) -> bytes:
    """Troca arquivos de um darc pelo caminho (como em conteiner.darc_arquivos, sem prefixo). Mantém a ordem, a
    tabela e o alinhamento de cada arquivo; arquivos sem mudança e na mesma posição ficam idênticos."""
    tab, tablen, dados, ent, arquivos = darc_ler(b)
    caminhos = _caminhos(b, tab, ent)
    exigir(set(novos) <= set(caminhos.values()), f'darc: caminhos desconhecidos {sorted(set(novos) - set(caminhos.values()))[:3]}')
    por_cam = {c: i for i, c in caminhos.items()}
    ordem = sorted(arquivos, key=lambda i: arquivos[i][0])
    out = bytearray(b[:arquivos[ordem[0]][0]]) if ordem else bytearray(b)
    for i in ordem:
        a, conteudo = arquivos[i]
        novo = novos.get(caminhos[i], conteudo)
        alin = 1
        while alin < 0x80 and a % (alin * 2) == 0:
            alin *= 2
        out += b'\0' * (-len(out) % alin)
        cn, _, _ = ent[i]
        struct.pack_into('<III', out, tab + i * 12, cn, len(out), len(novo))
        out += novo
    fim_orig = max((a + len(c) for a, c in arquivos.values()), default=len(b))
    out += b[fim_orig:]   # preenchimento final do original
    struct.pack_into('<I', out, 0x0C, len(out))
    return bytes(out)


def _caminhos(b, tab, ent):
    n = len(ent)
    nomes0 = tab + n * 12

    def nome(o):
        s = nomes0 + o; e = s
        while b[e:e + 2] != b'\0\0':
            e += 2
        return b[s:e].decode('utf-16le')
    out, pilha = {}, []
    for i, (cn, a, z) in enumerate(ent):
        while pilha and i >= pilha[-1][0]:
            pilha.pop()
        nm = nome(cn & 0xFFFFFF)
        if cn >> 24:
            pilha.append((z, nm)); continue
        out[i] = ('/'.join(x for _, x in pilha if x not in ('', '.')) + '/' + nm).lstrip('/')
    return out


def clyt_montar(f: bytes, edits: dict[str, str], onde='CLYT', avisos=None) -> bytes:
    """edits = {nome da caixa: texto}."""
    exigir(f[:4] == b'CLYT', f'{onde}: não é CLYT')
    hs = struct.unpack_from('<H', f, 6)[0]; ns = struct.unpack_from('<I', f, 0x10)[0]
    out, p, feitos = bytearray(f[:hs]), hs, set()
    for _ in range(ns):
        mg, sz = struct.unpack_from('<4sI', f, p)
        s = bytearray(f[p:p + sz])
        if mg == b'txt1':
            nome = s[0x0C:0x24].split(b'\0')[0].decode('ascii', 'replace')
            if nome in edits:
                cap, n = struct.unpack_from('<HH', s, 0x4C)
                off = struct.unpack_from('<I', s, 0x58)[0]
                orig = s[off:off + n].decode('utf-16le').rstrip('\0')
                exigir(off + n <= len(s), f'{onde}#{nome}: texto fora da seção')
                conferir_texto(orig, edits[nome], f'{onde}#{nome}', avisos)
                val = edits[nome].encode('utf-16le') + b'\0\0'
                exigir(len(val) <= 0xFFFF, f'{onde}#{nome}: texto longo demais')
                if len(val) <= cap and off + cap <= len(s):
                    s[off:off + cap] = val + b'\0' * (cap - len(val))
                    struct.pack_into('<H', s, 0x4E, len(val))
                else:   # buffer maior: o texto é o último bloco da seção (conferido)
                    exigir(off + max(cap, n) <= len(s) and not any(s[off + max(cap, n):].rstrip(b'\0')),
                           f'{onde}#{nome}: há dados depois do texto na seção txt1; não dá para crescer')
                    s = s[:off] + val
                    s += b'\0' * (-len(s) % 4)
                    struct.pack_into('<HH', s, 0x4C, len(val), len(val))
                    struct.pack_into('<I', s, 4, len(s))
                    if avisos is not None:
                        avisos.append(f'{onde}#{nome}: buffer da caixa aumentado de {cap} para {len(val)} bytes')
                feitos.add(nome)
        out += s
        p += sz
    out += f[p:]
    exigir(feitos == set(edits), f'{onde}: caixas desconhecidas {sorted(set(edits) - feitos)[:5]}')
    struct.pack_into('<I', out, 0x0C, len(out))
    return bytes(out)


def montar_manual(bcma: bytes, edits: dict[str, str], avisos=None) -> bytes:
    """edits = {chave da exportação: texto}. Reconstrói só os pacotes .arc com caixas alteradas (recomprimidos em LZ10)."""
    por_layout = {}
    for k, t in edits.items():
        exigir('#' in k, f'manual: chave sem #: {k}')
        lay, caixa = k.rsplit('#', 1)
        pac, _, dentro = lay.partition('/')
        por_layout.setdefault(pac, {}).setdefault(dentro, {})[caixa] = t
    tab, _, _, ent, arquivos = darc_ler(bcma)
    caminhos = _caminhos(bcma, tab, ent)
    novos_pac = {}
    for pac, lays in por_layout.items():
        i = next((i for i, c in caminhos.items() if c == pac), None)
        exigir(i is not None, f'manual: pacote {pac} não existe')
        bruto = arquivos[i][1]
        d = C.lz10_descomprimir(bruto) if bruto[:1] == b'\x10' else None
        interno = d or bruto
        t2, _, _, e2, a2 = darc_ler(interno)
        cam2 = _caminhos(interno, t2, e2)
        novos = {}
        for lay, caixas in lays.items():
            j = next((j for j, c in cam2.items() if c == lay), None)
            exigir(j is not None, f'manual: layout {pac}/{lay} não existe')
            novos[lay] = clyt_montar(a2[j][1], caixas, f'manual {pac}/{lay}', avisos)
        novo_int = darc_montar(interno, novos)
        novos_pac[pac] = lz.compress_lz10(novo_int) if d else novo_int
    return darc_montar(bcma, novos_pac) if novos_pac else bcma
