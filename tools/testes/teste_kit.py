"""Testes do kit com arquivos SINTÉTICOS (nenhum dado do jogo): ida e volta de cada formato e casos-limite.

    python -X utf8 -B testes/teste_kit.py        → "tudo ok" e código 0; qualquer falha → código 1
"""
from __future__ import annotations
import io
import struct
import sys
import tempfile
import traceback
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mm4doc import formatos as F, conteiner as C   # noqa: E402
from mm4kit import codigos as K, texto as T, lz, ips, pack, manual as M, romfs as R, exe as E, traducao as TR   # noqa: E402
from mm4kit.texto import ErroMontagem   # noqa: E402

TESTES = []


def teste(f):
    TESTES.append(f)
    return f


def erro(fn, *a, contem='', **k):
    try:
        fn(*a, **k)
    except (ErroMontagem, ValueError) as e:
        assert contem in str(e), f'mensagem inesperada: {e}'
        return str(e)
    raise AssertionError(f'{fn.__name__} deveria falhar')


# ------------------------------------------------------------------ construtores sintéticos
def fazer_msg(falas: list[tuple[int, str]], nomes: list[str] | None = None, compartilhar=()):
    """falas = [(id, texto)]; compartilhar = [(id_novo, id_existente)] (mesmo texto)."""
    texto, off, tcrc = bytearray(), {}, []
    for i, t in falas:
        off[i] = len(texto); texto += t.encode('utf-8') + b'\0'; tcrc.append((i, off[i]))
    for novo, velho in compartilhar:
        tcrc.append((novo, off[velho]))
    secs = [(b'TCRC', b''.join(struct.pack('<II', *x) for x in tcrc)), (b'TEXT', bytes(texto))]
    if nomes is not None:
        pool, offs = bytearray(), []
        for n in nomes:
            offs.append(len(pool)); pool += n.encode('utf-8') + b'\0'
        npct = b''.join(struct.pack('<I', o) + bytes(28) for o in offs)
        secs += [(b'NPCT', npct), (b'NAME', bytes(pool))]
    return b''.join(struct.pack('<4sI', t, len(d)) + d for t, d in secs)


def fazer_pool(textos):
    b, offs = bytearray(), []
    for t in textos:
        offs.append(len(b)); b += t.encode('utf-8') + b'\0'
    return bytes(b), offs


def fazer_darc(arquivos: dict[str, bytes]) -> bytes:
    """darc plano (raiz + '.' + arquivos)."""
    nomes = ['', '.'] + list(arquivos)
    tab_nomes, pos = bytearray(), []
    for n in nomes:
        pos.append(len(tab_nomes)); tab_nomes += n.encode('utf-16le') + b'\0\0'
    n_ent = len(nomes)
    tab_len = n_ent * 12 + len(tab_nomes)
    dados = C.alinhar(0x1C + tab_len, 0x20)
    ent, corpo, p = [(1 << 24 | pos[0], 0, n_ent), (1 << 24 | pos[1], 0, n_ent)], bytearray(), dados
    for k, (n, d) in enumerate(arquivos.items()):
        p = C.alinhar(p, 0x20)
        corpo += b'\0' * (p - dados - len(corpo))
        ent.append((pos[k + 2], p, len(d))); corpo += d; p += len(d)
    cab = bytearray(b'darc' + struct.pack('<HHIIIII', 0xFEFF, 0x1C, 0x1000000, 0, 0x1C, tab_len, dados))
    out = cab + b''.join(struct.pack('<III', *e) for e in ent) + tab_nomes
    out += b'\0' * (dados - len(out)) + corpo
    struct.pack_into('<I', out, 0x0C, len(out))
    return bytes(out)


def fazer_txt1(nome: str, texto: str, cap: int | None = None) -> bytes:
    val = texto.encode('utf-16le') + b'\0\0'
    cap = cap or len(val)
    s = bytearray(0x74)
    s[0:4] = b'txt1'
    s[0x0C:0x0C + len(nome)] = nome.encode('ascii')
    struct.pack_into('<HH', s, 0x4C, cap, len(val))
    struct.pack_into('<I', s, 0x58, 0x74)
    s += val + b'\0' * (cap - len(val))
    s += b'\0' * (-len(s) % 4)
    struct.pack_into('<I', s, 4, len(s))
    return bytes(s)


def fazer_clyt(caixas: list[tuple[str, str, int | None]]) -> bytes:
    secs = [fazer_txt1(n, t, c) for n, t, c in caixas] + [b'pae1' + struct.pack('<I', 8)]
    cab = bytearray(b'CLYT' + struct.pack('<HHII', 0xFEFF, 0x14, 0x2020000, 0) + struct.pack('<I', len(secs)))
    out = cab + b''.join(secs)
    struct.pack_into('<I', out, 0x0C, len(out))
    return bytes(out)


def fazer_romfs(arquivos: dict[str, bytes]) -> bytes:
    """RomFS IVFC plana (só a raiz) com hashes válidos (refeitos por romfs.reconstruir)."""
    NADA = 0xFFFFFFFF
    dir_meta = struct.pack('<6I', 0, NADA, NADA, 0, NADA, 0)
    file_meta, dados, ini = bytearray(), bytearray(), []
    nomes = list(arquivos)
    for k, n in enumerate(nomes):
        d = arquivos[n]
        dados += b'\0' * (-len(dados) % 16)
        ini.append(len(file_meta))
        nb = n.encode('utf-16le')
        prox_placeholder = 0
        file_meta += struct.pack('<IIQQII', 0, prox_placeholder, len(dados), len(d), NADA, len(nb)) + nb + b'\0' * (-len(nb) % 4)
        dados += d
    for k in range(len(nomes)):
        struct.pack_into('<I', file_meta, ini[k] + 4, ini[k + 1] if k + 1 < len(nomes) else NADA)
    hash_d = struct.pack('<I', 0); hash_f = struct.pack('<I', 0)
    partes = [hash_d, dir_meta, hash_f, bytes(file_meta)]
    p, offs = 0x28, []
    for x in partes:
        offs.append((p, len(x))); p += len(x)
    p = C.alinhar(p, 16)
    cab = struct.pack('<10I', 0x28, *[v for o in offs for v in o], p)
    nivel3 = cab + b''.join(partes)
    nivel3 += b'\0' * (p - len(nivel3)) + dados
    ivfc = bytearray(b'IVFC' + struct.pack('<II', 0x10000, 0x20))
    for k in range(3):
        ivfc += struct.pack('<QQII', 0, len(nivel3) if k == 2 else 0x20, 12, 0)
    ivfc += b'\0' * (0x60 - len(ivfc))
    bruto = bytes(ivfc) + bytes(0x20) + b'\0' * (0x1000 - 0x80) + nivel3
    f = io.BytesIO()
    R.reconstruir(memoryview(bruto), 0, {}, f, 0)
    return f.getvalue()


# ------------------------------------------------------------------ códigos de controle
@teste
def codigos_conferencia():
    o = '$!?(ハンター)「やあ、$_Xt！」@w10\0$?s(はい,いいえ)%d個'
    assert not K.erros(o, '$!?(ハンター)"Olá, $_Xt!"@w10\0$?s(Sim,Não)%d unid.')
    assert K.erros(o, '$!?(Caçador)"Olá, $_Xt!"@w10\0$?s(Sim,Não)%d unid.'), 'falante traduzido deveria dar erro'
    assert K.erros(o, '$!?(ハンター)"Olá!"@w10\0$?s(Sim,Não)%d unid.'), 'substituição perdida deveria dar erro'
    assert K.erros(o, '$!?(ハンター)"Olá, $_Xt!"@w10$?s(Sim,Não)%d unid.'), 'página a menos deveria dar erro'
    assert K.erros(o, '$!?(ハンター)"Olá, $_Xt!"@w10\0$?s(Sim)%d unid.'), 'escolha com menos opções deveria dar erro'
    assert K.erros(o, '$!?(ハンター)"Olá, $_Xt! 100$"@w10\0$?s(Sim,Não)%d unid.'), '$ solto deveria dar erro'
    assert not K.erros('linha1\nlinha2', 'uma linha só'), 'quebra de linha é livre'
    assert not K.erros('', '')
    assert not K.erros('@', '@') and K.erros('A', 'A@'), '@ literal do original pode ficar; novo não'


# ------------------------------------------------------------------ .msg
@teste
def msg_ida_e_volta():
    b = fazer_msg([(0x11, 'こんにちは\0二ページ目'), (0x22, '$!?(ハンター)はい')], ['ハンター', 'メカニック'], [(0x33, 0x11)])
    assert T.Msg(b).montar() == b, 'identidade'
    falas, nomes, _ = F.ler_msg(b)
    assert [r.chave for r in falas] == ['00000011', '00000022', '00000033']
    # ID compartilhado com traduções diferentes → separa o grupo; acentos e UTF-8
    nb = T.Msg(b).montar({'00000011': 'Olá, ação\0Página dois', '00000033': 'Outra versão\0Página 2'},
                         {'NAME@0': 'Caçador'})
    f2, n2, _ = F.ler_msg(nb)
    d = {r.chave: r.texto for r in f2}
    assert d == {'00000011': 'Olá, ação\0Página dois', '00000022': '$!?(ハンター)はい', '00000033': 'Outra versão\0Página 2'}
    assert [r.texto for r in n2] == ['Caçador', 'メカニック']
    # mesmo texto nos dois IDs → continuam compartilhando
    nb = T.Msg(b).montar({'00000011': 'A\0B', '00000033': 'A\0B'})
    assert len({r.deslocamento for r in F.ler_msg(nb)[0] if r.chave in ('00000011', '00000033')}) == 1
    erro(T.Msg(b).montar, {'00000099': 'x'}, contem='desconhecidos')
    erro(T.Msg(b).montar, {'00000022': '$!?(Caçador)Sim'}, contem='')
    erro(T.Msg, b[:-3], contem='')


# ------------------------------------------------------------------ pools .nam + .arr / executável
@teste
def nam_no_lugar_e_redirecionado():
    pool, offs = fazer_pool(['剣', 'ナイフ', '盾'])
    arr = b''.join(struct.pack('<H', o) + bytes(10) for o in offs)        # passo 12, campo u16 em 0
    refs = [('arr', p, t, v) for p, t, v in T.referencias_tabela(arr, 12, [(0, 'H')], set(offs))]
    novo, patches = T.montar_pool(pool, {0: 'Espada', 1: 'Faca'}, refs)
    assert not patches.get('arr') or all(v >= len(pool) for _, v, _ in patches['arr'])
    arr2 = T.aplicar_campos(arr, patches.get('arr', []))
    lido = dict(T.pool(novo))
    assert [lido[struct.unpack_from('<H', arr2, r * 12)[0]] for r in range(3)] == ['Espada', 'Faca', '盾']
    # sem referência conhecida e maior que o original → erro
    erro(T.montar_pool, pool, {0: 'Espada longa'}, [], contem='sem referência')
    # limite de 16 bits (referência u16 não alcança além de 0xFFFF)
    erro(T.montar_pool, pool, {0: 'x' * 70000}, refs, contem='16 bits')
    # buraco deixado por um texto que encolheu é reaproveitado (antes do fim do pool)
    p2, o2 = fazer_pool(['長い長い長い名前', '短', 'x'])
    r2 = [('arr', k * 2, 'H', o) for k, o in enumerate(o2)]
    novo, patches = T.montar_pool(p2, {0: 'A', 1: 'Bbbbbbb'}, r2)
    alvo = dict((pos, v) for pos, v, _ in patches['arr'])[2]
    assert alvo < len(p2) and dict(T.pool(novo))[alvo] == 'Bbbbbbb' and dict(T.pool(novo))[o2[1]] == '短'
    # vazio e identidade
    assert T.montar_pool(pool, {}, refs) == (pool, {})


@teste
def tabelas_u16_achadas():
    pool, offs = fazer_pool([f'名前{i}' for i in range(20)])
    lixo = bytes(range(64))
    tab = b''.join(struct.pack('<HH', o, 7) for o in offs[1:])            # passo 4, 19 registros
    achadas = T.achar_tabelas_u16(lixo + tab + lixo, set(offs), minimo=8)
    assert (64, 4, 19) in achadas, achadas


@teste
def setu_menu_npc_staff():
    # SETU: u32 N, N ponteiros u32 (0 = vazio), textos
    tx = ['説明一', '', '説明三']
    corpo, ptr = bytearray(), []
    base = 8 + 4 * len(tx)
    for t in tx:
        if t:
            ptr.append(base + len(corpo)); corpo += t.encode() + b'\0'
        else:
            ptr.append(0)
    b = b'SETU' + struct.pack(f'<I{len(tx)}I', len(tx), *ptr) + bytes(corpo)
    assert T.montar_setu(b, {}) == b
    nb = T.montar_setu(b, {0: 'Descrição longa de verdade', 2: 'Três'})
    assert [r.texto for r in F.ler_setu(nb)] == ['Descrição longa de verdade', 'Três']
    erro(T.montar_setu, b, {1: 'x'}, contem='sem texto')
    # menu: só no lugar
    m, offs = fazer_pool(['はい', 'いいえ'])
    lido = dict(T.pool(T.montar_menu_texto(m, {0: 'Sim'})))   # no lugar: confere pelo endereço (o NUL extra vira entrada vazia)
    assert [lido[o] for o in offs] == ['Sim', 'いいえ']
    erro(T.montar_menu_texto, m, {0: 'Sim, com certeza'}, contem='')
    # name_npc: CRC do nome japonês continua sendo a chave
    nomes = ['ハンター', 'メカニック']
    pool, offs = fazer_pool(nomes)
    regs = sorted((zlib.crc32(n.encode()) & 0xFFFFFFFF, o, i) for i, (n, o) in enumerate(zip(nomes, offs)))
    npc = struct.pack('<I', len(regs)) + b''.join(struct.pack('<III', *r) for r in regs) + pool
    assert T.montar_name_npc(npc, {}) == npc
    k = f'{zlib.crc32("ハンター".encode()) & 0xFFFFFFFF:08X}'
    lidos = {r.chave: r.texto for r in F.ler_tabela_nomes_crc(T.montar_name_npc(npc, {k: 'Caçadora de recompensas'}))}
    assert lidos[k] == 'Caçadora de recompensas' and len(lidos) == 2
    # staff: u16 N, 5 × u16 absolutos; dois registros compartilham uma string e recebem traduções diferentes
    textos = ['プログラム', '山田', '']
    n = 2
    ini = 2 + n * 10
    pool, offs = fazer_pool(textos)
    o = [ini + x for x in offs]
    st = struct.pack('<H', n) + struct.pack('<5H', o[0], o[1], o[2], o[2], o[2]) + struct.pack('<5H', o[0], o[2], o[2], o[2], o[2]) + pool
    assert T.montar_staff(st, {}) == st
    nb = T.montar_staff(st, {'0.0': 'Programação', '1.0': 'Programa'})
    d = {r.chave: r.texto for r in F.ler_staff(nb)}
    assert d['0.0'] == 'Programação' and d['1.0'] == 'Programa' and d['0.1'] == '山田', d


@teste
def campos_fixos():
    smdh = bytearray(b'SMDH' + bytes(0x36C0 - 4))
    smdh[8:8 + 8] = 'メタル'.encode('utf-16le') + b'\0\0'
    nb = T.montar_smdh(bytes(smdh), {'japones.titulo_curto': 'Metal Max 4'})
    assert {r.chave: r.texto for r in F.ler_smdh(nb)}['japones.titulo_curto'] == 'Metal Max 4'
    erro(T.montar_smdh, bytes(smdh), {'japones.titulo_curto': 'x' * 65}, contem='')
    cat = bytearray(struct.pack('<II', 1, 0) + bytes(200))
    cat[8:8 + 9] = 'タイトル'.encode()[:9]
    cat = bytes(cat[:8]) + 'タイトル'.encode().ljust(64, b'\0') + '説明'.encode().ljust(128, b'\0') + bytes(8)
    nb = T.montar_catalogo(cat, {'0.titulo': 'Título', '0.descricao': 'Descrição'})
    assert [r.texto for r in F.ler_catalogo_dlc(nb)[0]] == ['Título', 'Descrição']
    erro(T.montar_catalogo, cat, {'0.titulo': 'x' * 64}, contem='')
    c = 'ハンター'.encode().ljust(30, b'\0') + bytes(28)
    assert F.ler_nome_fixo(T.montar_nome_fixo(c, {'nome': 'Caçador'}))[0].texto == 'Caçador'


# ------------------------------------------------------------------ compressão, IPS, pack
@teste
def compressao():
    dados = ('ação ' * 500 + 'メタルマックス' * 50).encode() + bytes(range(256))
    for comp, desc in ((lz.compress_lz10, C.lz10_descomprimir), (lz.compress_lz11, C.lz11_descomprimir)):
        z = comp(dados)
        assert desc(z) == dados and len(z) < len(dados)
        assert desc(comp(b'')) == b'' and desc(comp(b'a')) == b'a'
    orig = lz.compress_lz11(dados)
    assert C.lz11_descomprimir(lz.recomprimir_como(orig, b'novo' * 100)) == b'novo' * 100


@teste
def ips_ida_e_volta():
    a = bytes(range(256)) * 400
    b = bytearray(a); b[10:20] = b'x' * 10; b[5000:5003] = b'EOF'; b[-1] ^= 0xFF
    p = ips.criar(a, bytes(b))
    assert ips.aplicar(a, p) == bytes(b) and p.startswith(b'PATCH') and p.endswith(b'EOF')
    assert ips.aplicar(a, ips.criar(a, a)) == a


@teste
def pack_ida_e_volta():
    ents = [lz.compress_lz11(b'textura %d ' % k * 300) for k in range(3)]
    n = len(ents)
    cab = bytearray(struct.pack('<I', n) + bytes(12 * n)); p = C.alinhar(len(cab), 0x10)
    corpo = bytearray(b'\0' * (p - len(cab)))
    for k, e in enumerate(ents):
        struct.pack_into('<III', cab, 4 + 12 * k, 0x1000 + k, p, len(e)); corpo += e; p += len(e)
        corpo += b'\0' * (-p % 0x10); p = C.alinhar(p, 0x10)
    b = bytes(cab + corpo)
    assert pack.montar(b, {}) == b
    nb = pack.montar(b, {1: b'nova textura' * 50})
    crc, o, t = pack.ler(nb)[1]
    assert C.lz11_descomprimir(nb[o:o + t]) == b'nova textura' * 50 and crc == 0x1001
    c2, o2, t2 = pack.ler(nb)[2]
    assert nb[o2:o2 + t2] == ents[2]


# ------------------------------------------------------------------ manual (darc + CLYT)
@teste
def manual_ida_e_volta():
    lay = fazer_clyt([('T_Text_00', 'はじめに', None), ('T_Text_01', '操作方法', 32)])
    interno = fazer_darc({'blyt/Page_001.bclyt': lay})
    bcma = fazer_darc({'JPN_ja_large.arc': lz.compress_lz10(interno)})
    assert M.darc_montar(bcma, {}) == bcma
    assert {r.chave: r.texto for r in F.ler_manual(bcma)} == {
        'JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_00': 'はじめに', 'JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_01': '操作方法'}
    av = []
    nb = M.montar_manual(bcma, {'JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_00': 'Introdução muito mais longa',
                                'JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_01': 'Controles'}, av)
    d = {r.chave: r.texto for r in F.ler_manual(nb)}
    assert d['JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_00'] == 'Introdução muito mais longa'
    assert d['JPN_ja_large.arc/blyt/Page_001.bclyt#T_Text_01'] == 'Controles'
    assert len(av) == 1 and 'aumentado' in av[0]
    erro(M.montar_manual, bcma, {'JPN_ja_large.arc/blyt/Page_001.bclyt#Nao_existe': 'x'}, contem='desconhecidas')


# ------------------------------------------------------------------ RomFS (árvore IVFC)
@teste
def romfs_ida_e_volta():
    rf = fazer_romfs({'a.msg': b'A' * 5000, 'b.nam': b'B' * 100, 'c.bin': bytes(9000)})
    v = R.verificar(memoryview(rf), 0)
    assert v['ok'] and v['arquivos'] == 3
    f = io.BytesIO()
    R.reconstruir(memoryview(rf), 0, {'b.nam': b'novo conteudo maior ' * 400}, f, 0)
    nb = f.getvalue()
    assert R.verificar(memoryview(nb), 0)['ok']
    r = R.analisar(memoryview(nb), 0)
    lidos = {a['caminho']: nb[r['corpo'] + r['dados'] + a['off']:r['corpo'] + r['dados'] + a['off'] + a['tam']] for a in r['arquivos']}
    assert lidos == {'a.msg': b'A' * 5000, 'b.nam': b'novo conteudo maior ' * 400, 'c.bin': bytes(9000)}
    erro(R.reconstruir, memoryview(rf), 0, {'novo.bin': b'x'}, io.BytesIO(), 0, contem='não existem')
    ruim = bytearray(nb); ruim[r['corpo'] + 10] ^= 1
    assert not R.verificar(memoryview(bytes(ruim)), 0)['ok'], 'arquivo corrompido deveria falhar na verificação'


# ------------------------------------------------------------------ executável
def fazer_code():
    """.text de 0x40 bytes (uma instrução ADR para a string 3), strings, pool de ponteiros."""
    base = F.BASE_CODE
    code = bytearray(0x40)
    s = [('一番目', 0x40), ('二番目', 0x50), ('ADR専用', 0x60), ('参照なし', 0x70)]
    code += bytes(0x80 - len(code))
    for t, o in s:
        code[o:o + len(t.encode()) + 1] = t.encode() + b'\0'
    struct.pack_into('<I', code, 0, 0xE28F0000 | (0x60 - 8))          # ADD R0, PC, #0x58 → 0x60
    pool = struct.pack('<III', base + 0x40, base + 0x50, base + 0x40)  # dois ponteiros para a string 1
    return bytes(code + pool), s


@teste
def executavel():
    code, s = fazer_code()
    ex = E.Executavel(code, fim_texto=0x40)
    assert ex.refs(0x40) == (2, 0) and ex.refs(0x60) == (0, 1) and ex.refs(0x70) == (0, 0)
    # no lugar
    nb, rel = E.montar(code, {0x40: 'Um', 0x60: 'ADR', 0x70: 'Nada'}, ex=ex)
    assert rel['no_lugar'] == 3 and nb[0x40:0x43] == b'Um\0' and len(nb) == len(code)
    # maior: a sequência 1+2 (só ponteiros absolutos) é rearrumada e os 3 ponteiros reescritos
    nb, rel = E.montar(code, {0x40: 'Primeiro lugar', 0x50: 'Dois'}, ex=ex)
    p = struct.unpack_from('<III', nb, 0x80)
    assert rel['ponteiros_reescritos'] == 3 and p[0] == p[2]
    assert nb[p[0] - F.BASE_CODE:].split(b'\0')[0] == b'Primeiro lugar' and nb[p[1] - F.BASE_CODE:].split(b'\0')[0] == b'Dois'
    # ADR ou sem referência: não pode crescer
    erro(E.montar, code, {0x60: 'Só por ADR, longa'}, ex=ex, contem='não pode ser movida')
    erro(E.montar, code, {0x70: 'Sem referência, longa'}, ex=ex, contem='não pode ser movida')
    # IPS do executável
    assert ips.aplicar(code, ips.criar(code, nb)) == nb


# ------------------------------------------------------------------ leitura das traduções
@teste
def po_e_tsv():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'a.po').write_text('\n'.join([
            'msgid ""', 'msgstr ""', '"Content-Type: text/plain; charset=UTF-8\\n"', '"X-Origem: base\\n"',
            '"X-Arquivo: xls/npc/X.msg\\n"', '',
            'msgctxt "00000011"', 'msgid "こんにちは{END TEXTBOX}\\n"', '"二ページ目"', 'msgstr "Olá{END TEXTBOX}\\n"', '"Página 2"', '',
            '#, fuzzy', 'msgctxt "00000022"', 'msgid "はい"', 'msgstr "Sim"', '',
            'msgctxt "00000033"', 'msgid "<!empty>"', 'msgstr ""', '']), encoding='utf-8')
        (d / 'b.tsv').write_text('origem\tarquivo\tchave\ttraducao\toriginal\nupdate\texefs/.code\t0x000040\tUm\\nDois\t一\n',
                                 encoding='utf-8')
        es = TR.ler([d])
        assert [(e.origem, e.chave, e.traducao, e.original) for e in es] == [
            ('base', '00000011', 'Olá\0Página 2', 'こんにちは\0二ページ目'), ('update', '0x000040', 'Um\nDois', '一')]
        (d / 'c.tsv').write_text('origem\tarquivo\tchave\ttraducao\nupdate\texefs/.code\t0x000040\tOutra\n', encoding='utf-8')
        erro(TR.ler, [d], contem='duas traduções')


def main():
    falhas = 0
    for t in TESTES:
        try:
            t(); print(f'ok     {t.__name__}')
        except Exception:
            falhas += 1; print(f'FALHA  {t.__name__}'); traceback.print_exc()
    print('tudo ok' if not falhas else f'{falhas} falha(s)')
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
