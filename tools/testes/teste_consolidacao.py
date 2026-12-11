"""Testes de regressão da auditoria da 2.0.1 (MM4-E01 a E10 e segurança do executável), com arquivos SINTÉTICOS:
um cartucho NCSD mínimo, um CIA de DLC mínimo, traduções PO/TSV de exemplo. Nenhum dado do jogo.

    python -X utf8 -B testes/teste_consolidacao.py        → "tudo ok" e código 0; qualquer falha → código 1
"""
from __future__ import annotations
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

from mm4doc import formatos as F, conteiner as C, fontes as FO   # noqa: E402
from mm4kit import codigos as K, texto as T, ips, exe as E, traducao as TR, montar as MO, rom as ROM   # noqa: E402
from mm4kit.texto import ErroMontagem   # noqa: E402
from teste_kit import fazer_msg, fazer_romfs, fazer_code, erro   # noqa: E402

TESTES = []
MID = 0x200


def teste(f):
    TESTES.append(f)
    return f


def sha(b):
    return hashlib.sha256(b).digest()


def al(x, a):
    return (x + a - 1) // a * a


# ------------------------------------------------------------------ construtores sintéticos
def fazer_smdh(titulo='テスト'):
    b = bytearray(0x36C0)
    b[:4] = b'SMDH'
    for k in range(12):
        t = titulo.encode('utf-16le')
        b[8 + k * 0x200:8 + k * 0x200 + len(t)] = t
    return bytes(b)


def fazer_ncch(romfs: bytes | None, exefs_membros=None, title_id=0x00040000000AFD00, produto=b'CTR-P-AX4J',
               cifrado=False):
    """NCCH sem cifra: cabeçalho, ExHeader (0x400 + 0x400), ExeFS (opcional) e RomFS (opcional)."""
    h = bytearray(MID)
    h[0x100:0x104] = b'NCCH'
    struct.pack_into('<Q', h, 0x118, title_id)
    struct.pack_into('<Q', h, 0x108, title_id)
    h[0x150:0x150 + len(produto)] = produto
    h[0x18F] = 0 if cifrado else 4
    corpo = bytearray()
    exh = b''
    if exefs_membros:
        exh = bytearray(0x800)
        struct.pack_into('<I', exh, 0x18, 0x40)
        struct.pack_into('<I', h, 0x180, 0x400)
        h[0x160:0x180] = sha(bytes(exh[:0x400]))
    corpo += exh
    if exefs_membros:
        hdr, dados = bytearray(MID), bytearray()
        for k, (n, d) in enumerate(exefs_membros):
            struct.pack_into('<8sII', hdr, k * 16, n.encode(), len(dados), len(d))
            hdr[0x1E0 - k * 32:0x200 - k * 32] = sha(d)
            dados += d
            dados += b'\0' * (-len(dados) % MID)
        exefs = bytes(hdr + dados)
        off = MID + len(corpo)
        struct.pack_into('<III', h, 0x1A0, off // MID, len(exefs) // MID, 1)
        h[0x1C0:0x1E0] = sha(exefs[:MID])
        corpo += exefs
    if romfs is not None:
        ini = al(MID + len(corpo), 0x1000)
        corpo += b'\0' * (ini - MID - len(corpo))
        rf = romfs + b'\0' * (-len(romfs) % MID)
        struct.pack_into('<III', h, 0x1B0, ini // MID, len(rf) // MID, 1)
        h[0x1E0:0x200] = sha(rf[:MID])
        corpo += rf
    total = MID + len(corpo)
    struct.pack_into('<I', h, 0x104, total // MID)
    return bytes(h + corpo)


def fazer_cartucho(romfs_arqs: dict, code: bytes, icon: bytes) -> bytes:
    p0 = fazer_ncch(fazer_romfs(romfs_arqs), [('.code', code), ('icon', icon)])
    ini = 0x4000
    cab = bytearray(ini)
    cab[0x100:0x104] = b'NCSD'
    struct.pack_into('<II', cab, 0x120, ini // MID, len(p0) // MID)
    fim = ini + len(p0)
    struct.pack_into('<Q', cab, 0x300, fim)
    capacidade = al(fim + 0x100000, 0x100000)
    struct.pack_into('<I', cab, 0x104, capacidade // MID)
    return bytes(cab) + p0 + b'\xff' * (capacidade - fim)


def fazer_cia(conteudos: list[tuple[int, int, bytes]], title_id=0x0004008C000AFD00) -> bytes:
    """conteudos = [(índice, content id, NCCH)]. TMD com assinatura RSA-2048 (0x10004) vazia."""
    def a64(b): return b + b'\0' * (-len(b) % 64)
    tam_sig = 0x100 + 0x3C
    th = bytearray(0xC4 + 64 * 36)
    struct.pack_into('>Q', th, 0x4C, title_id)
    struct.pack_into('>H', th, 0x9C, 1)
    struct.pack_into('>H', th, 0x9E, len(conteudos))
    regs = b''.join(struct.pack('>IHHQ', cid, idx, 0, len(n)) + bytes(32) for idx, cid, n in conteudos)
    tmd = struct.pack('>I', 0x10004) + bytes(tam_sig) + bytes(th) + regs
    cab = bytearray(0x2020)
    struct.pack_into('<IHHIIII', cab, 0, 0x2020, 0, 0, 0x40, 0x40, len(tmd), 0)
    out = a64(bytes(cab)) + a64(bytes(0x40)) + a64(bytes(0x40)) + a64(tmd)
    for _, _, n in conteudos:
        out += a64(n)
    return out


@contextlib.contextmanager
def pasta():
    d = Path(tempfile.mkdtemp(prefix='mm4_teste_'))
    velho = dict(FO.PADRAO)
    FO.PADRAO.update({k: (f'MM4_TESTE_SEM_{k}', d / 'nao_existe' / k) for k in FO.PADRAO})   # nada da máquina
    vars_ = {v for v, _ in velho.values()}
    salvas = {v: os.environ.pop(v) for v in vars_ if v in os.environ}
    try:
        yield d
    finally:
        FO.PADRAO.clear(); FO.PADRAO.update(velho)
        os.environ.update(salvas)
        shutil.rmtree(d, ignore_errors=True)


def cenario(d: Path):
    """Cartucho sintético com um .msg, um .code qualquer e um SMDH; uma tradução TSV dos dois."""
    msg = fazer_msg([(0x11, 'こんにちは'), (0x22, 'さようなら')])
    code, _ = fazer_code()
    cart = d / 'base.3ds'
    cart.write_bytes(fazer_cartucho({'a.msg': msg, 'b.bin': bytes(64)}, code, fazer_smdh()))
    tsv = d / 'trad.tsv'
    tsv.write_text('origem\tarquivo\tchave\ttraducao\toriginal\n'
                   'base\ta.msg\t00000011\tOlá\tこんにちは\n'
                   'base\texefs/icon\tjapones.titulo_curto\tTítulo novo\tテスト\n', encoding='utf-8')
    return cart, tsv


def fontes_de(*args):
    return FO.Fontes([*args, '--sem-update', '--sem-dlc'] if not any(a.startswith(('--update=', '--dlc=')) for a in args)
                     else list(args), conferir_hash=False)


# ------------------------------------------------------------------ MM4-E01 códigos de controle
@teste
def e01_variaveis_dentro_de_condicoes():
    assert K.erros('$?s(Olá $_0,Olá $_1)', '$?s(Olá,Olá)'), 'variáveis removidas de dentro dos ramos'
    assert K.erros('$?s($_0,$_1)', '$?s($_1,$_0)'), 'variáveis trocadas de ramo'
    assert K.erros('$?s(a $_0,b) fim', '$_0 $?s(a,b) fim'), 'variável tirada do ramo'
    assert K.erros('$?s(a $?r(x,y),b)', '$?s(a,b $?r(x,y))'), 'condição aninhada trocada de ramo'
    assert not K.erros('$?s(Olá $_0,Olá $_1)', '$?s($_0 olá,$_1 olá)'), 'palavras podem mudar dentro do ramo'
    assert not K.erros('$_0 e $_1', '$_1 e $_0'), 'fora de condição a ordem continua livre (aviso)'


@teste
def e01_paginas_esperas_escolhas():
    assert K.erros('A $_0\0B', 'A\0B $_0'), 'substituição mudou de página'
    assert K.erros('A@w30\0B', 'A\0B@w30'), 'espera mudou de página'
    assert K.erros('$WP$WSB(Sim,Não)', '$WSB(Sim,Não)$WP'), 'escolha e janela trocaram de ordem'
    assert K.erros('$WSB(Sim,Não)', '$WSB(Sim $X,Não)'), 'marcador desconhecido dentro de argumento'
    assert K.erros('$!?(太郎)Oi', '$!?(Taro)Oi'), 'a chave do falante não se traduz'
    assert K.erros('%d de %s', '%s de %d'), 'printf em outra ordem'
    assert not K.erros('$WSB(Sim,Não)', '$WSB(Claro,Nunca)')
    assert not K.erros('Linha 1\nLinha 2@w30\0Página 2', 'Linha 1 Linha 2@w30\0Página\ndois')


@teste
def e01_arvore_e_soltos():
    cs = K.analisar('$?s(a $_0,b $?r(x $_1,y))')
    assert len(cs) == 1 and cs[0].tipo == 'condicao' and cs[0].argumentos() == 2
    assert [c.texto for c in K.todos(cs)] == ['$?s(a $_0,b $?r(x $_1,y))', '$_0', '$?r(x $_1,y)', '$_1']
    assert K.soltos('$WSB(a $Q,b)') == ['$Q,b)']


# ------------------------------------------------------------------ MM4-E02/E03/E04 montagem e cartucho
@teste
def e04_smdh_no_cartucho():
    with pasta() as d:
        cart, tsv = cenario(d)
        fs = fontes_de(f'--base={cart}')
        rel = MO.montar(fs, TR.ler([tsv]), d / 'saida', variantes=('BASE',), rom=d / 'novo.3ds')
        assert rel['rom']['conferencia']['ok'] and rel['rom']['conferencia']['icon_confere']
        with (d / 'novo.3ds').open('rb') as f:
            import mmap
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            p0 = C.particoes_ncsd(mm)[0]
            ic = next(a for a in p0.exefs if a.caminho == 'exefs/icon')
            titulos = {r.chave: r.texto for r in F.ler_smdh(bytes(mm[ic.deslocamento:ic.deslocamento + ic.tamanho]))}
            mm.close()
        assert titulos['japones.titulo_curto'] == 'Título novo'
        assert (d / 'saida' / 'relatorio.json').exists() and json.loads((d / 'saida/relatorio.json').read_text(encoding='utf-8'))['status'] == 'ok'
        assert cart.read_bytes()[:0x100] is not None


@teste
def e02_conferencia_falha_bloqueia():
    with pasta() as d:
        cart, tsv = cenario(d)
        fs = fontes_de(f'--base={cart}')
        velho = ROM.verificar
        ROM.verificar = lambda *a, **k: dict(velho(*a, **k), ok=False)
        try:
            erro(MO.montar, fs, TR.ler([tsv]), d / 'saida', variantes=('BASE',), rom=d / 'novo.3ds', contem='conferência')
        finally:
            ROM.verificar = velho
        assert not (d / 'novo.3ds').exists() and not (d / 'saida').exists(), 'nada pode ser entregue'
        assert not [p for p in d.iterdir() if p.name.startswith('.mm4_')], 'temporários removidos'


@teste
def e03_saidas_seguras():
    with pasta() as d:
        cart, tsv = cenario(d)
        fs = fontes_de(f'--base={cart}')
        ents = TR.ler([tsv])
        (d / 'ja_existe.3ds').write_bytes(b'x')
        erro(MO.montar, fs, ents, d / 's1', variantes=('BASE',), rom=d / 'ja_existe.3ds', contem='já existe')
        erro(MO.montar, fs, ents, d / 's2', variantes=('BASE',), rom=cart, contem='já existe')
        erro(MO.montar, fs, ents, d / 's3', variantes=('BASE',), rom=d / 's3' / 'x.3ds', contem='dentro da pasta')
        assert not (d / 's1').exists() and not (d / 's2').exists() and not (d / 's3').exists()
        # falha depois de montar a ROM (ao gravar o relatório): nada fica
        velho = MO._gravar_relatorio
        def quebra(*a, **k): raise OSError('disco cheio (simulado)')
        MO._gravar_relatorio = quebra
        try:
            try:
                MO.montar(fs, ents, d / 's4', variantes=('BASE',), rom=d / 's4.3ds')
                raise AssertionError('deveria falhar')
            except OSError:
                pass
        finally:
            MO._gravar_relatorio = velho
        assert not (d / 's4').exists() and not (d / 's4.3ds').exists()
        assert not [p for p in d.iterdir() if p.name.startswith('.mm4_')]
        # a ROM aparece no destino durante a montagem: nada é publicado
        velho_r = ROM.reconstruir
        def corrida(origem, destino, *a, **k):
            r = velho_r(origem, destino, *a, **k)
            (d / 's5.3ds').write_bytes(b'outro programa')
            return r
        ROM.reconstruir = corrida
        try:
            erro(MO.montar, fs, ents, d / 's5', variantes=('BASE',), rom=d / 's5.3ds', contem='apareceu')
        finally:
            ROM.reconstruir = velho_r
        assert (d / 's5.3ds').read_bytes() == b'outro programa' and not (d / 's5').exists()


# ------------------------------------------------------------------ MM4-E09 variantes
@teste
def e09_variantes():
    with pasta() as d:
        cart, tsv = cenario(d)
        fs = fontes_de(f'--base={cart}')
        ents = TR.ler([tsv])
        rel = MO.montar(fs, ents, d / 'x', so_conferir=True)
        assert list(rel['por_variante']) == ['BASE'] and rel['variantes']['automatica']
        erro(MO.montar, fs, ents, d / 'x', variantes=('UPDATE_1_1',), so_conferir=True, contem='Update 1.1')
        erro(MO.montar, fs, ents, d / 'x', variantes=('BASE', 'UPDATE_1_2'), so_conferir=True, contem='desconhecida')
        erro(MO.montar, fs, ents, d / 'x', variantes=(), so_conferir=True, contem='nenhuma variante')
        assert MO.variantes_pedidas('base, update_1_1') == ('BASE', 'UPDATE_1_1')


# ------------------------------------------------------------------ MM4-E05 fontes e DLC
@teste
def e05_fontes_explicitas_e_dlc():
    with pasta() as d:
        cart, tsv = cenario(d)
        try:
            FO.Fontes([f'--base={cart}', f'--update={d / "nao_tem.cia"}', '--sem-dlc'], conferir_hash=False)
            raise AssertionError('fonte pedida e inexistente deveria ser erro')
        except SystemExit as e:
            assert 'update' in str(e)
        try:
            FO.Fontes([f'--base={cart}', '--sem-update', f'--dlc-extraida={d / "nada"}'], conferir_hash=False)
            raise AssertionError('pasta extraída pedida e inexistente deveria ser erro')
        except SystemExit as e:
            assert 'dlc_extraida' in str(e)
        # DLC: conteúdo 0 legível, 1 cifrado sem cópia legível (indisponível), 2 cifrado com pasta extraída sem manifesto
        legivel = fazer_ncch(fazer_romfs({'c1.bin': bytes(58)}), title_id=0x0004008C000AFD00, produto=b'CTR-M-AX4J')
        cifrado = fazer_ncch(fazer_romfs({'c2.bin': bytes(58)}), title_id=0x0004008C000AFD00, produto=b'CTR-M-AX4J', cifrado=True)
        cia = d / 'dlc.cia'
        cia.write_bytes(fazer_cia([(0, 0x10, legivel), (1, 0x11, cifrado), (2, 0x12, cifrado)]))
        ext = d / 'dlc_ext'
        (ext / '0002').mkdir(parents=True)
        (ext / '0002' / 't9.bin').write_bytes(bytes(58))
        fs = FO.Fontes([f'--base={cart}', '--sem-update', f'--dlc={cia}', f'--dlc-extraida={ext}'], conferir_hash=False)
        rel = MO.montar(fs, TR.ler([tsv]), d / 'x', variantes=('BASE',), so_conferir=True)
        dl = rel['fontes']['dlc']
        assert [x['indice'] for x in dl['indisponiveis']] == [1], dl
        assert dl['leitura_por_conteudo'] == {'0': 'claro', '2': 'extraido_nao_verificado'}, dl
        assert any('não verificad' in a.lower() for a in rel['avisos']), rel['avisos']
        # manifesto de outra DLC: recusado
        man = d / 'man.json'
        man.write_text(json.dumps(dict(title_id='0004008C000AFFFF', conteudos=[])), encoding='utf-8')
        try:
            FO.Fontes([f'--base={cart}', '--sem-update', f'--dlc={cia}', f'--dlc-extraida={ext}', f'--dlc-manifesto={man}'],
                      conferir_hash=False).resumo_fontes()
            raise AssertionError('manifesto de outra fonte deveria ser erro')
        except SystemExit as e:
            assert 'manifesto' in str(e)


# ------------------------------------------------------------------ MM4-E06 / E07 importação e check-code
@teste
def e06_vazias_e_tsv():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'a.po').write_text('\n'.join([
            'msgid ""', 'msgstr ""', '"X-Origem: base\\n"', '"X-Arquivo: xls/npc/X.msg\\n"', '',
            'msgctxt "00000011"', 'msgid "はい"', 'msgstr "<!empty>"', '',
            'msgctxt "00000022"', 'msgid "いいえ"', 'msgstr ""', '',
            '#, fuzzy', 'msgctxt "00000033"', 'msgid "うん"', 'msgstr "Sim"', '']), encoding='utf-8')
        est = {}
        es = TR.ler([d / 'a.po'], estatisticas=est)
        assert [(e.chave, e.traducao, 'vazio_intencional' in e.flags) for e in es] == [('00000011', '', True)]
        est = {k: v for k, v in est.items() if not k.startswith('_')}
        assert est == dict(lidas=3, traduzidas=1, nao_traduzidas=1, fuzzy=1, vazias_intencionais=1), est
        (d / 'b.tsv').write_text('origin\tfile\tkey\ttranslation\toriginal\n'
                                 'base\tx.msg\t1\t<!empty>\tは\n'
                                 'base\tx.msg\t2\t"linha 1\nlinha 2"\tは\n'
                                 'base\tx.msg\t3\t\tは\n', encoding='utf-16')
        est = {}
        es = TR.ler([d / 'b.tsv'], estatisticas=est)
        assert [(e.chave, e.traducao) for e in es] == [('1', ''), ('2', 'linha 1\nlinha 2')], es
        assert est['nao_traduzidas'] == 1 and est['vazias_intencionais'] == 1
        (d / 'c.tsv').write_text('origem\tarquivo\tchave\ttraducao\nbase\tx.msg\t1\tA\nbase\tx.msg\t1\tB\n', encoding='utf-8')
        erro(TR.ler, [d / 'c.tsv'], contem='duas traduções')
        (d / 'e.tsv').write_text('origem\tarquivo\ttraducao\nbase\tx.msg\tA\n', encoding='utf-8')
        erro(TR.ler, [d / 'e.tsv'], contem='colunas')


@teste
def e06_vazia_recusada_onde_nao_cabe():
    with pasta() as d:
        cart, _ = cenario(d)
        tsv = d / 'v.tsv'
        tsv.write_text('origem\tarquivo\tchave\ttraducao\nbase\texefs/icon\tjapones.titulo_curto\t<!empty>\n', encoding='utf-8')
        rel = MO.montar(fontes_de(f'--base={cart}'), TR.ler([tsv]), d / 'x', variantes=('BASE',), so_conferir=True)
        assert any('vazia' in e for e in rel['erros']), rel['erros']


@teste
def e07_check_code_conta_o_que_validou():
    import mm4
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'sem_original.tsv').write_text('origem\tarquivo\tchave\ttraducao\nbase\tx.msg\t1\tOi\n', encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = mm4.main(['check-code', str(d / 'sem_original.tsv')])
        assert rc == 1 and '0 validada' in out.getvalue() and 'sem texto original' in out.getvalue(), out.getvalue()
        (d / 'ok.tsv').write_text('origem\tarquivo\tchave\ttraducao\toriginal\nbase\tx.msg\t1\tOi $_0\tやあ $_0\n'
                                  'base\tx.msg\t2\tOi\t\n', encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = mm4.main(['check-code', str(d / 'ok.tsv')])
        assert rc == 0 and '1 validada' in out.getvalue() and '1 ignorada' in out.getvalue(), out.getvalue()


@teste
def e07_proveniencia_opcional():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        p = d / 't.tsv'
        p.write_text('origem\tarquivo\tchave\ttraducao\nbase\tx.msg\t1\tOi\n', encoding='utf-8')
        assert TR.proveniencia(p) == {}
        p.with_name('t.tsv.source.json').write_text(json.dumps({'base': 'ab' * 32}), encoding='utf-8')
        assert TR.proveniencia(p) == {'base': 'ab' * 32}
        q = d / 'u.tsv'
        q.write_text('origem\tarquivo\tchave\ttraducao\tsource_sha256\nbase\tx.msg\t1\tOi\t' + 'cd' * 32 + '\n', encoding='utf-8')
        assert TR.proveniencia(q) == {'base': 'cd' * 32}


# ------------------------------------------------------------------ MM4-E08 IPS
@teste
def e08_ips_robusto():
    orig = bytes(range(256)) * 4
    novo = bytearray(orig); novo[10:20] = b'X' * 10
    p = ips.criar(orig, bytes(novo))
    assert ips.aplicar(orig, p, tamanho=len(orig)) == bytes(novo)
    erro(ips.aplicar, orig, b'PATCX' + p[5:], contem='cabeçalho')
    erro(ips.aplicar, orig, p[:-3], contem='EOF')
    erro(ips.aplicar, orig, p[:9], contem='truncad')
    erro(ips.aplicar, orig, b'PATCH' + b'\x00\x00\x10' + b'\x00\x00' + b'\x00', contem='RLE')
    erro(ips.aplicar, orig, b'PATCH' + b'\x00\x00\x10' + b'\x00\x00' + b'\x00\x00\x41' + b'EOF', contem='RLE')
    erro(ips.aplicar, orig, b'PATCH' + b'\x00\x10\x00' + b'\x00\x04' + b'ABCD' + b'EOF', contem='fora')
    erro(ips.aplicar, orig, p, tamanho=len(orig) + 1, contem='tamanho')
    erro(ips.aplicar, orig, p + b'lixo', contem='depois do EOF')
    # registro maior que 65.535 bytes é dividido; nada começa em 0x454F46
    grande = bytes(0x454F46 + 0x20000)
    alvo = bytearray(grande); alvo[0x454F40:0x454F40 + 0x18000] = b'\x01' * 0x18000
    pp = ips.criar(grande, bytes(alvo))
    regs = ips.registros(pp)
    assert all(t <= 0xFFFF for _, t in regs) and all(o != 0x454F46 for o, _ in regs)
    assert ips.aplicar(grande, pp, tamanho=len(grande)) == bytes(alvo)
    erro(ips.criar, orig, orig + b'x', contem='tamanho')


# ------------------------------------------------------------------ segurança do executável
def code_coincidente():
    """A0 (0x314230) e A (0x314243) formam uma sequência movível; o endereço de A (0x00414243) tem os bytes 'CBA\\0',
    que são também a string B (0x314300, alinhada): a palavra de B "aponta" para A."""
    base = F.BASE_CODE
    code = bytearray(0x314320)
    code[0x314230:0x314243] = b'abcdefghijklmnopqr\0'
    code[0x314243:0x314248] = b'AAAA\0'
    code[0x314300:0x314304] = b'CBA\0'
    assert struct.unpack_from('<I', code, 0x314300)[0] == base + 0x314243
    struct.pack_into('<III', code, 0x314310, base + 0x314230, base + 0x314243, base + 0x314300)
    return bytes(code)


@teste
def exe_ponteiro_dentro_de_texto_ou_regiao_modificada():
    code = code_coincidente()
    ex = E.Executavel(code, fim_texto=0x40)
    assert len(ex.pos_abs[F.BASE_CODE + 0x314243]) == 2
    edits = {0x314230: 'ab', 0x314243: 'AAAAAAA'}
    erro(E.montar, code, {**edits, 0x314300: 'XYZ'}, ex=ex, contem='dentro')   # B também muda no lugar
    erro(E.montar, code, edits, ex=ex, contem='dentro')                              # B intacta: é texto, não ponteiro


@teste
def exe_campos_protegidos_e_bytes_fora():
    code, _ = fazer_code()
    ex = E.Executavel(code, fim_texto=0x40)
    erro(E.montar, code, {0x40: 'Primeiro lugar', 0x50: 'Dois'}, ex=ex, protegidos={0x44}, contem='tabela')
    nb, rel = E.montar(code, {0x40: 'Primeiro lugar', 0x50: 'Dois'}, ex=ex)
    assert rel['bytes_fora_conferidos']


# ------------------------------------------------------------------ MM4-E10 auditoria de publicação
def modulo_06():
    spec = importlib.util.spec_from_file_location('montar_repo', AQUI.parent / '06_montar_repositorio.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@teste
def e10_auditoria_segue_o_git():
    if not shutil.which('git'):
        print('       (git ausente: pulado)'); return
    m = modulo_06()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'README.md').write_text('ok\n', encoding='utf-8')
        (d / '.gitignore').write_text((AQUI.parent.parent / 'repositorio' / '.gitignore').read_text(encoding='utf-8')
                                      if (AQUI.parent.parent / 'repositorio' / '.gitignore').exists()
                                      else (AQUI.parent.parent / '.gitignore').read_text(encoding='utf-8'), encoding='utf-8')
        git = ['git', '-C', str(d), '-c', 'user.name=t', '-c', 'user.email=t@example.com']
        subprocess.run(['git', 'init', '-q', str(d)], check=True)
        (d / 'rastreado.sav').write_bytes(b'save')
        (d / 'FONTE.TTF').write_bytes(b'fonte')   # extensão em maiúsculas, rastreada à força
        (d / 'credentials.json').write_text('{}', encoding='utf-8')
        subprocess.run(git + ['add', '-f', 'rastreado.sav', 'FONTE.TTF', 'credentials.json', 'README.md', '.gitignore'],
                       check=True)
        subprocess.run(git + ['commit', '-qm', 'x'], check=True)
        (d / 'saida').mkdir(); (d / 'saida' / 'a.txt').write_text('ignorado', encoding='utf-8')
        (d / 'novo.bctex').write_bytes(b'x')   # não rastreado e bloqueado pelo .gitignore: não vai
        erros = m.auditar(d)
        assert any('rastreado.sav' in e for e in erros), erros
        assert any('FONTE.TTF' in e for e in erros), erros
        assert any('credentials.json' in e for e in erros), erros
        assert not any('saida/a.txt' in e for e in erros), erros


@teste
def e10_auditoria_le_o_indice_do_git():
    """O que vai para o commit são os bytes do ÍNDICE, não os do disco: preparar conteúdo proibido e depois limpar só a
    cópia local não pode passar; nem um arquivo preparado e apagado do disco."""
    if not shutil.which('git'):
        print('       (git ausente: pulado)'); return
    m = modulo_06()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        gi = AQUI.parent.parent / 'repositorio' / '.gitignore'
        (d / '.gitignore').write_text((gi if gi.exists() else AQUI.parent.parent / '.gitignore').read_text(encoding='utf-8'),
                                      encoding='utf-8')
        (d / 'README.md').write_text('ok\n', encoding='utf-8')
        git = ['git', '-C', str(d), '-c', 'user.name=t', '-c', 'user.email=t@example.com']
        subprocess.run(['git', 'init', '-q', str(d)], check=True)
        subprocess.run(git + ['add', 'README.md', '.gitignore'], check=True)
        subprocess.run(git + ['commit', '-qm', 'x'], check=True)
        assert m.auditar(d) == [], m.auditar(d)
        proibido = 'texto ' + 'あいうえおかきくけこ' * 8 + '\nC:\\Users\\fulano\\jogo\n'
        (d / 'notas.md').write_text(proibido, encoding='utf-8')
        (d / 'apagado.md').write_text(proibido, encoding='utf-8')
        subprocess.run(git + ['add', 'notas.md', 'apagado.md'], check=True)
        (d / 'notas.md').write_text('limpo\n', encoding='utf-8')   # só o disco foi limpo; o índice não
        (d / 'apagado.md').unlink()                                # preparado e apagado do disco
        erros = m.auditar(d)
        assert any('notas.md' in e and 'índice' in e for e in erros), erros
        assert any('apagado.md' in e and 'índice' in e for e in erros), erros
        subprocess.run(git + ['add', '-A'], check=True)            # índice atualizado com o disco limpo
        assert m.auditar(d) == [], m.auditar(d)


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
