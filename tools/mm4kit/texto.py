"""Reconstrução dos formatos de texto do MM4 a partir das traduções, preservando chaves, ponteiros e estrutura.

Generaliza os reconstrutores usados na tradução PT-BR (provados em jogo) e os leitores da documentação.
Todas as funções recebem os bytes originais e um dicionário {chave: texto traduzido} com as chaves da exportação
(02_exportar_textos.py) e devolvem bytes novos. Erro = exceção ErroMontagem (nada é gravado pela metade).

Política por formato (ver docs/REINSERTION.md):
- .msg            reconstrução completa (TCRC/TEXT/NPCT/NAME são internos ao arquivo). IDs que compartilham um texto
                  podem receber traduções diferentes: o grupo é separado e cada ID passa a apontar para o seu texto.
- .nam (pool)     endereçado por byte. Texto que cabe no espaço original: no lugar, completado com NUL. Texto maior:
                  acrescentado no fim do pool e TODAS as referências conhecidas são redirecionadas (tabelas .arr,
                  tabelas no executável); sem referência conhecida = erro (encurte). Ponteiros de 16 bits: pool ≤ 64 KiB.
                  O texto original continua no lugar, então referências desconhecidas não quebram.
- .set (SETU)     reconstrução completa (a tabela de ponteiros de 32 bits é interna ao arquivo).
- name_npc.arr    reconstrução completa do pool (endereço relativo de 32 bits); CRC32 e índices preservados.
- staff_list.arr  reconstrução completa do pool (endereços absolutos de 16 bits); campos compartilhados preservados.
- menu.text.txt   só no lugar (menu.dat aponta por endereço e seus campos não estão todos decifrados).
- catálogo/cN/tN/SMDH  campos de tamanho fixo: erro se não couber.
"""
from __future__ import annotations
import struct
import zlib

from . import codigos as K


class ErroMontagem(ValueError):
    pass


def exigir(cond, msg):
    if not cond:
        raise ErroMontagem(msg)


def conferir_texto(original: str, novo: str, onde: str, avisos: list | None = None, **kw):
    for p in K.conferir(original, novo, **kw):
        if p.nivel == 'erro':
            raise ErroMontagem(f'{onde}: {p.mensagem}')
        if avisos is not None:
            avisos.append(f'{onde}: {p.mensagem}')
    return novo.encode('utf-8')


def pool(b: bytes) -> list[tuple[int, str]]:
    exigir(not b or b.endswith(b'\0'), 'pool sem o NUL final')
    out, i = [], 0
    while i < len(b):
        j = b.index(0, i)
        out.append((i, b[i:j].decode('utf-8')))
        i = j + 1
    return out


# ---------------------------------------------------------------- .msg
class Msg:
    ESQUEMAS = [(b'TCRC', b'TEXT'), (b'TCRC', b'TEXT', b'NPCT', b'NAME')]

    def __init__(self, b: bytes):
        self.partes, i = {}, 0
        while i < len(b):
            exigir(i + 8 <= len(b), 'MSG: cabeçalho de seção truncado')
            tag, tam = struct.unpack_from('<4sI', b, i)
            exigir(tag not in self.partes and i + 8 + tam <= len(b), 'MSG: seção repetida ou truncada')
            self.partes[tag] = b[i + 8:i + 8 + tam]
            i += 8 + tam
        exigir(tuple(self.partes) in self.ESQUEMAS, f'MSG: layout desconhecido {list(self.partes)}')
        exigir(len(self.partes[b'TCRC']) % 8 == 0, 'MSG: TCRC com tamanho inválido')
        self.refs = list(struct.iter_unpack('<II', self.partes[b'TCRC']))   # [(id, offset)] na ordem do arquivo
        t = self.partes[b'TEXT']
        offs = sorted({o for _, o in self.refs})
        self.grupos = {}
        for a, z in zip(offs, offs[1:] + [len(t)]):
            exigir(t[a:z].endswith(b'\0'), f'MSG: grupo em {a} sem NUL')
            self.grupos[a] = t[a:z - 1].decode('utf-8')
        self.nomes = dict(pool(self.partes.get(b'NAME', b'')))
        np_ = self.partes.get(b'NPCT', b'')
        exigir(len(np_) % 32 == 0, 'MSG: NPCT com tamanho inválido')
        self.npct = [struct.unpack_from('<I', np_, k)[0] for k in range(0, len(np_), 32)]
        exigir(set(self.npct) <= set(self.nomes), 'MSG: NPCT aponta fora do pool NAME')

    def montar(self, edits: dict[str, str] | None = None, nomes: dict[str, str] | None = None, avisos=None) -> bytes:
        """edits: {'%08X' id: texto}; nomes: {'NAME@<offset>': texto}."""
        edits, nomes = edits or {}, nomes or {}
        ids = {f'{i:08X}': o for i, o in self.refs}
        exigir(set(edits) <= set(ids), f'MSG: IDs desconhecidos {sorted(set(edits) - set(ids))[:5]}')
        # texto final de cada ID; IDs de um mesmo grupo com textos diferentes viram grupos separados
        destino = {}
        for i, o in self.refs:
            k = f'{i:08X}'
            novo = edits.get(k, self.grupos[o])
            if k in edits:
                conferir_texto(self.grupos[o], novo, f'MSG {k}', avisos)
            destino[k] = novo
        t = self.partes[b'TEXT']
        texto = bytearray(t[:min(self.grupos, default=len(t))])   # prefixo antes do 1º grupo (normalmente vazio)
        onde = {}
        for o in sorted(self.grupos):
            for i, oo in self.refs:
                if oo != o:
                    continue
                val = destino[f'{i:08X}'].encode('utf-8')
                if (o, val) not in onde:
                    onde[(o, val)] = len(texto)
                    texto += val + b'\0'
        tcrc = b''.join(struct.pack('<II', i, onde[(o, destino[f'{i:08X}'].encode('utf-8'))]) for i, o in self.refs)
        partes = dict(self.partes)
        partes.update({b'TCRC': tcrc, b'TEXT': bytes(texto)})
        if nomes:
            chaves = {f'NAME@{o}': o for o in self.nomes}
            exigir(set(nomes) <= set(chaves), f'MSG: nomes desconhecidos {sorted(set(nomes) - set(chaves))[:5]}')
            novo_pool, novo_off = bytearray(), {}
            for o, nome in self.nomes.items():
                val = nomes.get(f'NAME@{o}', nome)
                if f'NAME@{o}' in nomes:
                    conferir_texto(nome, val, f'MSG NAME@{o}', avisos)
                novo_off[o] = len(novo_pool)
                novo_pool += val.encode('utf-8') + b'\0'
            rec = bytearray(partes[b'NPCT'])
            for k, o in enumerate(self.npct):
                struct.pack_into('<I', rec, k * 32, novo_off[o])
            partes.update({b'NAME': bytes(novo_pool), b'NPCT': bytes(rec)})
        return b''.join(struct.pack('<4sI', tag, len(p)) + p for tag, p in partes.items())


# ---------------------------------------------------------------- pools .nam endereçados por byte
def referencias_tabela(tabela: bytes, passo: int, campos: list[tuple[int, str]], offsets: set[int]):
    """[(posição do campo na tabela, tipo, valor)] para os campos que apontam para um início de string do pool."""
    out = []
    exigir(len(tabela) % passo == 0, 'tabela .arr com tamanho que não é múltiplo do registro')
    for r in range(len(tabela) // passo):
        for pos, tipo in campos:
            p = r * passo + pos
            v = struct.unpack_from('<' + tipo, tabela, p)[0]
            if v in offsets:
                out.append((p, tipo, v))
    return out


def achar_tabelas_u16(codigo: bytes, offsets: set[int], minimo=8, passos=range(2, 65, 2)):
    """Tabelas de deslocamentos de 16 bits (num executável ou outro arquivo) que apontam para o pool:
    sequências de pelo menos `minimo` registros seguidos, com passo fixo, cujo campo cai sempre num início de string
    (≠ 0). Devolve [(início, passo, quantidade)]. A chance de acaso é desprezível (ver docs/REINSERTION.md)."""
    alvo = offsets - {0}
    if not alvo:
        return []
    n = len(codigo) // 2
    vals = struct.unpack_from(f'<{n}H', codigo)
    ok = bytearray(1 if v in alvo else 0 for v in vals)
    achadas, usadas = [], set()
    for passo in passos:
        h = passo // 2
        for ini in range(n):
            if not ok[ini] or ini in usadas or (ini - h >= 0 and ok[ini - h]):
                continue
            k = ini
            while k < n and ok[k]:
                k += h
            q = (k - ini) // h
            if q >= minimo:
                achadas.append((ini * 2, passo, q))
                usadas.update(range(ini, k, h))
    return achadas


def tabelas_u16_fortes(dados: bytes, offsets: set[int], minimo=8, base=0):
    """achar_tabelas_u16 com critério forte contra coincidências (ex.: uma sequência 01 00 01 00… "aponta" para a
    string no endereço 1 de qualquer pool): valores distintos ≥ `minimo` e ≥ 80% dos registros. Devolve
    [(início + base, passo, quantidade, distintos)]."""
    out = []
    for ini, passo, q in achar_tabelas_u16(dados, offsets, minimo=minimo):
        vals = {struct.unpack_from('<H', dados, ini + k * passo)[0] for k in range(q)}
        if len(vals) >= minimo and len(vals) >= 0.8 * q:
            out.append((ini + base, passo, q, len(vals)))
    return out


def montar_pool(b: bytes, edits: dict[int, str], referencias: list[tuple[str, int, str, int]] | None = None,
                onde='pool', avisos=None, limite=None):
    """Pool .nam endereçado por byte. edits = {índice: texto}.
    referencias = [(id do arquivo que contém a referência, posição, tipo 'H'|'I', valor)] para TODAS as referências
    conhecidas a strings deste pool (de .arr e do executável). Devolve (novo pool, {id: [(posição, novo valor, tipo)]}).
    1. Tradução que cabe: no lugar, completada com NUL (o início de todas as outras strings não muda).
    2. Maior: vai para um buraco deixado pelas que encolheram (o menor que servir) ou para o fim do pool, e as
       referências conhecidas são redirecionadas. A string original FICA onde estava: uma referência que não foi achada
       continua apontando para ela e provavelmente mostra o texto antigo (reduz o risco; não é prova).
    Cada referência é conferida pelo seu tipo: u16 só alcança até 0xFFFF (por isso os buracos abaixo de 64 KiB são
    preferidos para strings com referência u16). `limite` é ignorado (mantido por compatibilidade)."""
    ent = pool(b)
    exigir(set(edits) <= set(range(len(ent))), f'{onde}: índices desconhecidos {sorted(set(edits) - set(range(len(ent))))[:5]}')
    novo = bytearray(b)
    buracos, grandes = [], {}
    for i, txt in sorted(edits.items()):
        o, orig = ent[i]
        val = conferir_texto(orig, txt, f'{onde}#{i}', avisos)
        cabe = len(orig.encode('utf-8'))
        if len(val) <= cabe:
            novo[o:o + cabe + 1] = val + b'\0' * (cabe + 1 - len(val))
            if cabe - len(val) >= 2:
                buracos.append([o + len(val) + 1, o + cabe + 1])   # [início, fim) livres depois do NUL
        else:
            grandes[o] = (i, val)
    patches = {}
    if not grandes:
        return bytes(novo), patches
    refs = referencias or []
    por_alvo = {}
    for arq, pos, tipo, v in refs:
        por_alvo.setdefault(v, []).append((arq, pos, tipo))
    sem = [i for o, (i, _) in grandes.items() if o not in por_alvo]
    exigir(not sem, f'{onde}: {len(sem)} texto(s) maiores que o original sem referência conhecida '
                    f'(índices {sorted(sem)[:8]}): encurte para caber no lugar')
    destino, sem_espaco = {}, []
    for o, (i, val) in sorted(grandes.items(), key=lambda x: -len(x[1][1])):
        teto = 0x10000 if any(t == 'H' for _, _, t in por_alvo[o]) else 1 << 32
        precisa = len(val) + 1
        cand = [k for k, (a, z) in enumerate(buracos) if z - a >= precisa and a + precisa <= teto]
        if cand:
            k = min(cand, key=lambda k: buracos[k][1] - buracos[k][0])
            a = buracos[k][0]
            novo[a:a + precisa] = val + b'\0'
            buracos[k][0] += precisa
        else:
            a = len(novo)
            if a + precisa > teto:
                sem_espaco.append(f'{onde}#{i}: não há espaço ao alcance de referências de 16 bits '
                                  f'(pool com {len(novo)} bytes; encurte este texto ou outros do mesmo arquivo)')
                continue
            novo += val + b'\0'
        destino[o] = a
    if sem_espaco:
        raise ErroMontagem('\n'.join(sem_espaco))
    for o, a in destino.items():
        for arq, pos, tipo in por_alvo[o]:
            patches.setdefault(arq, []).append((pos, a, tipo))
    if avisos is not None:
        avisos.append(f'{onde}: {len(destino)} texto(s) maiores realocados '
                      f'({sum(1 for a in destino.values() if a < len(b))} em espaço liberado, o resto no fim)')
    return bytes(novo), patches


def aplicar_campos(b: bytes, mudancas: list[tuple[int, int, str]]) -> bytes:
    out = bytearray(b)
    for pos, v, tipo in mudancas:
        exigir(v < (1 << (16 if tipo == 'H' else 32)), f'valor {v} não cabe no campo de {tipo}')
        struct.pack_into('<' + tipo, out, pos, v)
    return bytes(out)


# ---------------------------------------------------------------- .set (SETU)
def montar_setu(b: bytes, edits: dict[int, str], onde='setu', avisos=None) -> bytes:
    exigir(b[:4] == b'SETU', f'{onde}: sem assinatura SETU')
    n = struct.unpack_from('<I', b, 4)[0]
    fim_tab = 8 + 4 * n
    ptr = struct.unpack_from(f'<{n}I', b, 8)
    textos = {}
    ant = fim_tab
    for o in sorted(set(ptr) - {0}):
        exigir(ant <= o < len(b), f'{onde}: ponteiros sobrepostos')
        e = b.index(0, o)
        textos[o] = b[o:e].decode('utf-8')
        ant = e + 1
    por_off = {}
    for i, txt in edits.items():
        exigir(0 <= i < n and ptr[i], f'{onde}: índice {i} sem texto')
        o = ptr[i]
        exigir(por_off.get(o, txt) == txt, f'{onde}: índices que compartilham o texto em {o} com traduções diferentes')
        por_off[o] = conferir_texto(textos[o], txt, f'{onde}#{i}', avisos)
    out = bytearray(b[:fim_tab]); ant = fim_tab; novo = {0: 0}
    for o, orig in textos.items():
        out += b[ant:o]
        novo[o] = len(out)
        out += por_off.get(o, orig.encode('utf-8')) + b'\0'
        ant = o + len(orig.encode('utf-8')) + 1
    out += b[ant:]
    for i, o in enumerate(ptr):
        struct.pack_into('<I', out, 8 + 4 * i, novo[o])
    return bytes(out)


# ---------------------------------------------------------------- xls/data/name_npc.arr
def montar_name_npc(b: bytes, edits: dict[str, str], onde='name_npc.arr', avisos=None) -> bytes:
    """edits = {'%08X' CRC32 do nome original: nome exibido}. O CRC e o índice não mudam (o jogo procura pelo CRC do
    argumento de $!?()/$!!(), que continua em japonês)."""
    n = struct.unpack_from('<I', b, 0)[0]
    base = 4 + n * 12
    regs = [struct.unpack_from('<III', b, 4 + i * 12) for i in range(n)]
    chaves = {f'{c:08X}' for c, _, _ in regs}
    exigir(set(edits) <= chaves, f'{onde}: CRCs desconhecidos {sorted(set(edits) - chaves)[:5]}')
    textos = dict(pool(b[base:]))   # o pool inteiro, na ordem, inclusive o que nenhum registro aponta
    exigir({o for _, o, _ in regs} <= set(textos), f'{onde}: registro aponta para o meio de uma string')
    novo_pool, novo_off = bytearray(), {}
    for o, orig in textos.items():
        cs = [f'{c:08X}' for c, oo, _ in regs if oo == o]
        trad = {edits[c] for c in cs if c in edits}
        exigir(len(trad) <= 1, f'{onde}: CRCs {cs} compartilham o nome e receberam traduções diferentes')
        val = conferir_texto(orig, trad.pop(), f'{onde} {cs[0]}', avisos) if trad else orig.encode('utf-8')
        novo_off[o] = len(novo_pool)
        novo_pool += val + b'\0'
    out = bytearray(b[:base])
    for i, (c, o, idx) in enumerate(regs):
        struct.pack_into('<III', out, 4 + i * 12, c, novo_off[o], idx)
    return bytes(out + novo_pool)


# ---------------------------------------------------------------- xls/data/staff_list.arr
def montar_staff(b: bytes, edits: dict[str, str], onde='staff_list.arr', avisos=None) -> bytes:
    """edits = {'registro.campo': texto} (chave da exportação: um registro por string distinta dentro de cada linha).
    Campos que apontam para a mesma string continuam juntos enquanto a tradução for a mesma; se dois registros
    compartilham uma string e recebem traduções diferentes, cada um ganha a sua cópia. Endereços de 16 bits."""
    n = struct.unpack_from('<H', b, 0)[0]
    ini = 2 + n * 10
    campos = [list(struct.unpack_from('<5H', b, 2 + r * 10)) for r in range(n)]
    textos = {}
    for r in range(n):
        for c, o in enumerate(campos[r]):
            exigir(ini <= o < len(b), f'{onde}: registro {r} campo {c} fora do pool')
            textos.setdefault(o, b[o:b.index(0, o)].decode('utf-8'))
    valor = {}   # (registro, campo) -> bytes
    usados = set()
    for r in range(n):
        grupo = {}
        for c, o in enumerate(campos[r]):
            grupo.setdefault(o, c)
        for c, o in enumerate(campos[r]):
            k = f'{r}.{grupo[o]}'
            if k in edits:
                valor[(r, c)] = conferir_texto(textos[o], edits[k], f'{onde} {k}', avisos); usados.add(k)
            else:
                valor[(r, c)] = textos[o].encode('utf-8')
    exigir(usados == set(edits), f'{onde}: chaves desconhecidas {sorted(set(edits) - usados)[:5]}')
    out, onde_val = bytearray(b[:ini]), {}
    for o in sorted(textos):   # ordem original; cópias extras logo depois da original
        for r in range(n):
            for c, oo in enumerate(campos[r]):
                if oo == o and (o, valor[(r, c)]) not in onde_val:
                    onde_val[(o, valor[(r, c)])] = len(out)
                    out += valor[(r, c)] + b'\0'
    exigir(len(out) <= 0x10000, f'{onde}: passaria de 64 KiB (endereços de 16 bits)')
    for r in range(n):
        struct.pack_into('<5H', out, 2 + r * 10, *(onde_val[(o, valor[(r, c)])] for c, o in enumerate(campos[r])))
    return bytes(out)


# ---------------------------------------------------------------- menu/menu.text.txt (só no lugar)
def montar_menu_texto(b: bytes, edits: dict[int, str], onde='menu.text.txt', avisos=None) -> bytes:
    novo, patches = montar_pool(b, edits, [], onde, avisos)
    exigir(not patches and len(novo) == len(b), f'{onde}: texto maior que o original (menu.dat aponta por endereço)')
    return novo


# ---------------------------------------------------------------- campos fixos
def _campo(out, pos, cap, txt, orig, onde, avisos, enc='utf-8'):
    val = conferir_texto(orig, txt, onde, avisos).decode('utf-8').encode(enc)
    term = 2 if enc == 'utf-16le' else 1
    exigir(len(val) + term <= cap, f'{onde}: {len(val)} bytes; o campo tem {cap} (com o terminador)')
    out[pos:pos + cap] = val + b'\0' * (cap - len(val))


def montar_catalogo(b: bytes, edits: dict[str, str], onde='ContentInfoArchive', avisos=None) -> bytes:
    """ContentInfoArchive_<região>.bin: registros de 200 B (título 64 + descrição 128 + 2 × u32 preservados)."""
    _, maior = struct.unpack_from('<II', b, 0)
    out = bytearray(b)
    for k, txt in edits.items():
        i, campo = k.split('.')
        i = int(i)
        exigir(0 <= i <= maior and campo in ('titulo', 'descricao'), f'{onde}: chave {k}')
        pos, cap = 8 + i * 200 + (0 if campo == 'titulo' else 64), 64 if campo == 'titulo' else 128
        orig = b[pos:pos + cap].split(b'\0', 1)[0].decode('utf-8')
        _campo(out, pos, cap, txt, orig, f'{onde} {k}', avisos)
    return bytes(out)


def montar_nome_fixo(b: bytes, edits: dict[str, str], onde='cN/tN.bin', avisos=None) -> bytes:
    out = bytearray(b)
    for k, txt in edits.items():
        exigir(k in ('nome', 'nome2_pintura') and (k == 'nome' or len(b) == 104), f'{onde}: chave {k}')
        pos, cap = (0, 30) if k == 'nome' else (0x46, 32)
        orig = b[pos:pos + cap].split(b'\0', 1)[0].decode('utf-8')
        _campo(out, pos, cap, txt, orig, f'{onde} {k}', avisos)
    return bytes(out)


SMDH_IDIOMAS = ['japones', 'ingles', 'frances', 'alemao', 'italiano', 'espanhol', 'chines_simpl', 'coreano',
                'holandes', 'portugues', 'russo', 'chines_trad']


def montar_smdh(b: bytes, edits: dict[str, str], onde='SMDH', avisos=None) -> bytes:
    """Título no menu HOME. Chave 'idioma.campo' (campo: titulo_curto 0x80, titulo_longo 0x100, editora 0x80 bytes).
    O console mostra o campo do idioma do sistema; para um console japonês, traduza 'japones.*'."""
    exigir(b[:4] == b'SMDH', f'{onde}: sem assinatura SMDH')
    out = bytearray(b)
    for k, txt in edits.items():
        idioma, campo = k.split('.')
        rel, cap = {'titulo_curto': (0, 0x80), 'titulo_longo': (0x80, 0x100), 'editora': (0x180, 0x80)}[campo]
        pos = 8 + SMDH_IDIOMAS.index(idioma) * 0x200 + rel
        orig = b[pos:pos + cap].decode('utf-16le').split('\0', 1)[0]
        _campo(out, pos, cap, txt, orig, f'{onde} {k}', avisos, 'utf-16le')
    return bytes(out)


def crc32(t: str) -> str:
    return f'{zlib.crc32(t.encode("utf-8")) & 0xFFFFFFFF:08X}'
