"""Fontes (BCFNT) e texturas (F3XT, BCLIM, CGFX) com arquivos sintéticos: nenhum arquivo do jogo é necessário.

python -X utf8 -B testes/teste_fontes_texturas.py
"""
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mm4kit import fonte as FT, textura as TX, pica, lz  # noqa: E402

CEL_L, CEL_A, COLS, LINS, FL, FA = 7, 9, 4, 3, 32, 32


def _morton(x, y):
    return sum((((x >> b) & 1) << (2 * b)) | (((y >> b) & 1) << (2 * b + 1)) for b in range(3))


def desenho(g):
    """Bitmap de teste do glifo g (níveis múltiplos de 17, para sobreviver ao A4)."""
    return bytes(((x * 3 + y * 5 + g * 7) % 16) * 17 if (x + y + g) % 3 else 0 for y in range(CEL_A) for x in range(CEL_L))


def fazer_fonte(ultima_varredura=True, folhas=1, formato=11):
    """CFNT v3 mínimo: CMAP direta A-C -> 0-2, tabela '0'-'1' -> [3, sem glifo], varredura ('!' -> 4)."""
    bpp = 4 if formato == 11 else 8
    tam_folha = FL * FA * bpp // 8
    tglp, ini_folhas = 0x34, 0x80
    fim_folhas = ini_folhas + tam_folha * folhas
    folha = bytearray(tam_folha * folhas)
    for g in range(5):
        alfa = desenho(g)
        sh, cel = divmod(g, COLS * LINS)
        lin, col = divmod(cel, COLS)
        for y in range(CEL_A):
            for x in range(CEL_L):
                X, Y = x + 1 + col * (CEL_L + 1), y + 1 + lin * (CEL_A + 1)
                px = ((Y // 8) * (FL // 8) + X // 8) * 64 + _morton(X & 7, Y & 7)
                if bpp == 8:
                    folha[sh * tam_folha + px] = alfa[y * CEL_L + x]
                else:
                    o, s = sh * tam_folha + px // 2, 4 * (px % 2)
                    folha[o] |= (alfa[y * CEL_L + x] // 17) << s
    secoes = []
    cwdh = fim_folhas
    larg = b''.join(struct.pack('<bBB', 0, 5, 6 + g) for g in range(5))
    cwdh_b = struct.pack('<4sIHHI', b'CWDH', 16 + 16, 0, 4, 0) + larg + bytes(1)
    c1 = cwdh + len(cwdh_b)
    c1_b = struct.pack('<4sIHHHHI', b'CMAP', 24, 0x41, 0x43, 0, 0, 0) + struct.pack('<HH', 0, 0)
    c2 = c1 + len(c1_b)
    c2_b = struct.pack('<4sIHHHHI', b'CMAP', 24, 0x30, 0x31, 1, 0, 0) + struct.pack('<HH', 3, 0xFFFF)
    c3 = c2 + len(c2_b)
    if ultima_varredura:
        c3_b = struct.pack('<4sIHHHHIH', b'CMAP', 28, 0, 0xFFFF, 2, 0, 0, 1) + struct.pack('<HH', 0x21, 4) + bytes(2)
    else:
        c3_b = struct.pack('<4sIHHHHI', b'CMAP', 24, 0x21, 0x21, 0, 0, 0) + struct.pack('<HH', 4, 0)
    # ligar a cadeia CMAP
    c1_b = c1_b[:16] + struct.pack('<I', c2 + 8) + c1_b[20:]
    c2_b = c2_b[:16] + struct.pack('<I', c3 + 8) + c2_b[20:]
    corpo_fim = c3 + len(c3_b)
    finf = struct.pack('<4sIBBHbBBBIIIBBBB', b'FINF', 0x20, 1, 12, 0, 0, 5, 7, 1, tglp + 8, cwdh + 8, c1 + 8,
                       12, 8, 9, 0)
    tglp_b = struct.pack('<4sIBBBBIHHHHHHI', b'TGLP', fim_folhas - tglp, CEL_L, CEL_A, 8, CEL_L, tam_folha, folhas,
                         formato, COLS, LINS, FL, FA, ini_folhas)
    cab = struct.pack('<4sHHBBBBIHH', b'CFNT', 0xFEFF, 0x14, 0, 0, 0, 3, corpo_fim, 5, 0)
    d = bytearray(cab + finf + tglp_b)
    d += bytes(ini_folhas - len(d)) + folha + cwdh_b + c1_b + c2_b + c3_b
    assert len(d) == corpo_fim
    return bytes(d)


class Fontes(unittest.TestCase):
    def test_leitura_e_glifos(self):
        f = FT.Fonte(fazer_fonte())
        self.assertEqual(f.caracteres(), '!0ABC')
        self.assertEqual(f.mapa[ord('0')], 3)
        self.assertNotIn(ord('1'), f.mapa)          # 0xFFFF na tabela = sem glifo
        for ch, g in (('A', 0), ('C', 2), ('!', 4)):
            gl = f.glifo(ch)
            self.assertEqual((gl.indice, gl.alfa), (g, desenho(g)))
            self.assertEqual((gl.esquerda, gl.largura, gl.avanco), (0, 5, 6 + g))

    def test_medidas(self):
        f = FT.Fonte(fazer_fonte())
        self.assertEqual(f.medir('AB'), 6 + 7)
        self.assertEqual(f.avanco('Z'), (6, False))   # ausente: largura do glifo alternativo (0)
        self.assertEqual(f.largura_linhas('AB\nC'), [13, 8])
        self.assertEqual(f.faltando('ABZ\n'), ['Z'])
        w = FT.larguras_texto(f, 'A$_0B\nC$?s(AA,B)!$WP')
        self.assertEqual(w['linhas'], [13, 8 + 12 + 10])
        self.assertEqual(w['com_substituicao'], [0])
        w = FT.larguras_texto(f, '$WSA(AB,C)')
        self.assertEqual(w['linhas'], [13, 8])

    def test_acrescentar_com_folhas_novas(self):
        orig = fazer_fonte()
        f = FT.Fonte(orig)
        chars = 'áéíóúÁÉÍÓÚçÇãõ'                  # 14 > 12 por folha: 2 folhas novas
        novos = {c: FT.NovoGlifo(desenho(10 + i), 0, None, None) for i, c in enumerate(chars)}
        out, mapa = f.acrescentar(novos)
        f2 = FT.Fonte(out)
        self.assertEqual(f2.folhas, 3)
        self.assertEqual(sorted(mapa.values()), list(range(12, 12 + len(chars))))
        for c, g in f.mapa.items():
            self.assertEqual(f2.mapa[c], g)
            self.assertEqual(f2.glifo(g).alfa, f.glifo(g).alfa)
        for i, c in enumerate(sorted(chars)):
            self.assertEqual(f2.glifo(c).alfa, desenho(10 + chars.index(c)))
        self.assertEqual(f2.blocos, f.blocos + 1)
        self.assertEqual(f2.faixas[-1][:3], (0, 0xFFFF, 2))
        self.assertEqual(len(f2.secoes_cwdh), 2)

    def test_acrescentar_sem_varredura_final_e_recusas(self):
        f = FT.Fonte(fazer_fonte(ultima_varredura=False))
        out, mapa = f.acrescentar({'é': FT.NovoGlifo(desenho(9), 0, 5, 6)})
        f2 = FT.Fonte(out)
        self.assertEqual(f2.faixas[-1][:3], (0xE9, 0xE9, 2))
        self.assertEqual(f2.glifo('é').alfa, desenho(9))
        self.assertEqual(f2.blocos, f.blocos + 2)
        with self.assertRaisesRegex(FT.ErroFonte, 'faixa'):
            f.acrescentar({'1': FT.NovoGlifo(desenho(1))})   # '1' está na faixa da CMAP de tabela
        with self.assertRaisesRegex(FT.ErroFonte, 'já existem'):
            f.acrescentar({'A': FT.NovoGlifo(desenho(1))})
        with self.assertRaisesRegex(FT.ErroFonte, 'célula'):
            f.acrescentar({'é': FT.NovoGlifo(bytes(10))})
        with self.assertRaisesRegex(FT.ErroFonte, 'métricas'):
            f.acrescentar({'é': FT.NovoGlifo(desenho(1), 0, CEL_L + 1, 9)})

    def test_redesenhar_e_a4(self):
        orig = fazer_fonte()
        f = FT.Fonte(orig)
        meio = bytes(range(0, 63))                 # níveis que não são múltiplos de 17
        out = f.redesenhar({'B': FT.NovoGlifo(meio, 1, 6, 7)})
        self.assertEqual(len(out), len(orig))
        f2 = FT.Fonte(out)
        self.assertEqual(f2.glifo('B').alfa, f.quantizado(meio))
        self.assertEqual(f2.larguras[1], (1, 6, 7))
        self.assertEqual(f2.glifo('A').alfa, f.glifo('A').alfa)
        with self.assertRaisesRegex(FT.ErroFonte, 'acrescentar'):
            f.redesenhar({'é': FT.NovoGlifo(meio)})

    def test_a8_e_png(self):
        f = FT.Fonte(fazer_fonte(formato=8))
        self.assertEqual(f.glifo('C').alfa, desenho(2))
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'g.png'
            FT.glifo_png(f, 'C', p)
            n = FT.novo_glifo_png(f, p)
            self.assertEqual(n.alfa, desenho(2))
            out, _ = f.acrescentar({'ç': n})
            self.assertEqual(FT.Fonte(out).glifo('ç').alfa, desenho(2))

    def test_arquivos_ruins(self):
        b = fazer_fonte()
        for ruim, msg in ((b[:-4], 'tamanho'), (b[:11] + b'\x04' + b[12:], 'versão'), (b'XXXX' + b[4:], 'BCFNT'),
                          (b[:0x34 + 18] + b'\x05\x00' + b[0x34 + 20:], 'formato de folha')):
            with self.assertRaisesRegex(FT.ErroFonte, msg):
                FT.Fonte(ruim)


def rgba_quantizado(fmt, w, h, seed=3):
    r = random.Random(seed)
    px = bytes(r.randrange(256) for _ in range(w * h * 4))
    return pica.decode(fmt, pica.encode(fmt, px, w, h), w, h)


def fazer_f3xt(fmt=4, w=16, h=8, extra=b'\x01\x02\x03', comprimir=False):
    px = pica.encode(fmt, rgba_quantizado(fmt, w, h), w, h)
    d = b'F3XT' + struct.pack('<I6HI', 1, fmt, 0, w - 3, h - 1, w, h, 32) + b'\xAA' * 8 + px + extra
    return lz.compress_lz11(d) if comprimir else d


def fazer_bclim(fmt_clim, w, h, dados):
    rod = struct.pack('<4sHHIIHH', b'CLIM', 0xFEFF, 0x14, 0x02020000, len(dados) + 0x28, 1, 0)
    rod += struct.pack('<4sIHHI', b'imag', 0x10, w, h, fmt_clim) + struct.pack('<I', len(dados))
    return dados + rod


def fazer_cgfx(w=16, h=16, fmt=3, mips=2):
    """CGFX com uma ImageTexture (TXOB) e um mipmap."""
    lv0 = pica.encode(fmt, rgba_quantizado(fmt, w, h), w, h)
    lv1 = pica.encode(fmt, rgba_quantizado(fmt, w // 2, h // 2, 5), w // 2, h // 2)
    d = bytearray(0x200)
    d[0:4] = b'CGFX'
    struct.pack_into('<HHIII', d, 4, 0xFEFF, 0x14, 0x05000000, 0, 2)
    data = 0x14
    d[data:data + 4] = b'DATA'
    dic, obj, img, nome, px = 0xA0, 0x100, 0x180, 0x1A0, 0x200
    struct.pack_into('<I', d, data + 8 + 8, 1)                       # seção 1: 1 textura
    struct.pack_into('<I', d, data + 12 + 8, dic - (data + 12 + 8))  # ponteiro relativo
    d[dic:dic + 4] = b'DICT'
    struct.pack_into('<I', d, dic + 8, 1)
    e = dic + 0x1C
    struct.pack_into('<I', d, e + 8, nome - (e + 8))
    struct.pack_into('<I', d, e + 12, obj - (e + 12))
    struct.pack_into('<I', d, obj, 0x20000011)
    d[obj + 4:obj + 8] = b'TXOB'
    struct.pack_into('<8I', d, obj + 0x18, h, w, 0, 0, mips, 0, 0, fmt)
    struct.pack_into('<I', d, obj + 0x38, img - (obj + 0x38))
    struct.pack_into('<3I', d, img, h, w, len(lv0) + len(lv1))
    struct.pack_into('<I', d, img + 12, px - (img + 12))
    d[nome:nome + 6] = b'tex_a\0'
    d += lv0 + lv1 + b'\xEE' * 4
    struct.pack_into('<I', d, 12, len(d))
    return bytes(d)


class Texturas(unittest.TestCase):
    def test_f3xt_trocar_preserva_o_resto(self):
        for comprimir in (False, True):
            raw = fazer_f3xt(comprimir=comprimir)
            t = TX.abrir(raw)
            self.assertIsInstance(t, TX.F3XT)
            self.assertEqual((t.larg_arm, t.alt_arm, t.comprimido), (16, 8, comprimir))
            self.assertEqual(t.trocar(t.rgba()), raw)                  # sem mudança: arquivo idêntico
            novo = rgba_quantizado(4, 16, 8, seed=9)
            out = t.trocar(novo)
            t2 = TX.F3XT(out)
            self.assertEqual(t2.rgba(), novo)
            self.assertEqual(t2.dados[:32], t.dados[:32])
            self.assertEqual(t2.dados[-3:], b'\x01\x02\x03')
            with self.assertRaisesRegex(TX.ErroTextura, 'precisa de 16x8'):
                t.trocar(novo[:-4])

    def test_bclim_direto_e_etc1(self):
        dados = pica.encode(3, rgba_quantizado(3, 16, 16), 16, 16)
        t = TX.abrir(fazer_bclim(5, 12, 10, dados))              # 5 = RGB565 no BCLIM
        self.assertEqual((t.tipo, pica.name(t.formato), t.larg_arm, t.alt_arm), ('BCLIM', 'RGB565', 16, 16))
        novo = rgba_quantizado(3, 16, 16, seed=4)
        self.assertEqual(TX.BCLIM(t.trocar(novo)).rgba(), novo)
        etc = bytes(random.Random(2).randrange(256) for _ in range(32))   # 8x8 ETC1 = 4 blocos de 8 bytes
        raw = fazer_bclim(10, 8, 8, etc)
        t = TX.abrir(raw)
        self.assertEqual(pica.name(t.formato), 'ETC1')
        px = t.rgba()
        self.assertEqual(t.trocar(px), raw)
        mudado = bytearray(px)
        mudado[0] ^= 0xFF
        with self.assertRaisesRegex(pica.ErroCodificacao, 'ETC1'):
            t.trocar(bytes(mudado))
        with self.assertRaisesRegex(TX.ErroTextura, 'inconsistentes'):
            TX.BCLIM(raw[:-0x28] + b'\0' + raw[-0x28:])

    def test_cgfx_nivel0_e_mipmap(self):
        raw = fazer_cgfx()
        c = TX.abrir(raw)
        self.assertEqual(list(c.texturas), ['tex_a'])
        t = c.texturas['tex_a']
        self.assertEqual((t.largura, t.altura, t.mipmaps, pica.name(t.formato)), (16, 16, 2, 'RGB565'))
        self.assertEqual(c.trocar('tex_a', t.rgba()), raw)
        novo = rgba_quantizado(3, 16, 16, seed=8)
        out = c.trocar('tex_a', novo)
        self.assertEqual(len(out), len(raw))
        t2 = TX.CGFX(out).texturas['tex_a']
        self.assertEqual(t2.rgba(), novo)
        n0 = pica.data_size(3, 16, 16)
        lv1 = pica.decode(3, out, 8, 8, t2.ofs + n0)
        esperado = pica.decode(3, pica.encode(3, TX.reduzir(novo, 16, 16), 8, 8), 8, 8)
        self.assertEqual(lv1, esperado)
        self.assertEqual(out[-4:], b'\xEE' * 4)
        with self.assertRaisesRegex(TX.ErroTextura, 'não existe'):
            c.trocar('outra', novo)

    def test_png_ida_e_volta(self):
        t = TX.abrir(fazer_f3xt(fmt=0, w=8, h=16))
        with tempfile.TemporaryDirectory() as d:
            for virar in (False, True):
                p = Path(d) / f'{virar}.png'
                TX.para_png(t, p, virar=virar)
                self.assertEqual(TX.de_png(t, p, virar=virar), t.rgba())
            with self.assertRaisesRegex(TX.ErroTextura, 'mesmo tamanho'):
                TX.de_png(TX.abrir(fazer_f3xt(fmt=0, w=16, h=8)), Path(d) / 'False.png')

    def test_formatos_diretos_ida_e_volta(self):
        for fmt in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
            px = rgba_quantizado(fmt, 8, 8, seed=fmt)
            self.assertEqual(pica.decode(fmt, pica.encode(fmt, px, 8, 8), 8, 8), px, pica.name(fmt))
        with self.assertRaises(pica.ErroCodificacao):
            pica.encode(12, bytes(256), 8, 8)


class LinhaDeComando(unittest.TestCase):
    def rodar(self, *args):
        import contextlib
        import io
        import mm4
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                rc = mm4.main([str(a) for a in args])
            except SystemExit as e:
                rc = e.code
        return rc, buf.getvalue()

    def test_fonte_largura_textura_patch(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / 'f.bcfnt').write_bytes(fazer_fonte())
            f = FT.Fonte(fazer_fonte())
            (t / 'png').mkdir()
            FT.glifo_png(f, 'A', t / 'png' / 'U+00E9.png')     # 'é' novo, com o desenho do A
            FT.glifo_png(f, 'C', t / 'png' / 'U+0042.png')     # 'B' redesenhado com o desenho do C
            (t / 'm.tsv').write_text('codigo\tesquerda\tlargura\tavanco\nU+00E9\t0\t5\t9\n', encoding='utf-8')
            rc, out = self.rodar('font-add', t / 'f.bcfnt', t / 'png', t / 'g.bcfnt', f'--metrics={t / "m.tsv"}')
            self.assertEqual(rc, 0, out)
            g = FT.Fonte((t / 'g.bcfnt').read_bytes())
            self.assertEqual((g.glifo('é').alfa, g.larguras[g.mapa[0xE9]]), (desenho(0), (0, 5, 9)))
            self.assertEqual(g.glifo('B').alfa, desenho(2))
            rc, out = self.rodar('font-add', t / 'f.bcfnt', t / 'png', t / 'g.bcfnt')
            self.assertIn('já existe', str(out) + str(rc))
            (t / 'tr.tsv').write_text('origem\tarquivo\tchave\toriginal\ttraducao\n'
                                      'base\ta.msg\t1\tAB\tAé\nbase\ta.msg\t2\tA\tAAAAAAAA\nbase\ta.msg\t3\tA\tZ\n',
                                      encoding='utf-8')
            rc, out = self.rodar('check-width', t / 'g.bcfnt', t / 'tr.tsv', '--max=40')
            self.assertEqual(rc, 1, out)
            self.assertIn('#2: linha com 48 px, limite 40', out)
            self.assertIn('#3: caractere(s) sem glifo nesta fonte: Z', out)
            self.assertIn('aviso base/a.msg#1: linha com 15 px; a mais larga do original tem 14', out)
            self.assertIn('2 erro(s), 1 aviso(s)', out)
            (t / 'a.tex').write_bytes(fazer_f3xt(fmt=0, w=8, h=8))
            self.assertEqual(self.rodar('texture-export', t / 'a.tex', t / 'a.png')[0], 0)
            self.assertEqual(self.rodar('texture-import', t / 'a.tex', t / 'a.png', t / 'b.tex')[0], 0)
            self.assertEqual((t / 'b.tex').read_bytes(), (t / 'a.tex').read_bytes())
            (t / 'c.bcres').write_bytes(fazer_cgfx())
            self.assertEqual(self.rodar('texture-export', t / 'c.bcres', t / 'c.png', '--name=tex_a')[0], 0)
            rc, out = self.rodar('texture-export', t / 'c.bcres', t / 'd.png', '--name=x')
            self.assertIn('não existe', str(rc))
            for ext in ('bps', 'vcdiff'):
                self.assertEqual(self.rodar('patch-make', t / 'f.bcfnt', t / 'g.bcfnt', t / f'p.{ext}')[0], 0)
                self.assertEqual(self.rodar('patch-apply', t / 'f.bcfnt', t / f'p.{ext}', t / f'h.{ext}')[0], 0)
                self.assertEqual((t / f'h.{ext}').read_bytes(), (t / 'g.bcfnt').read_bytes())
            rc, _ = self.rodar('patch-make', t / 'f.bcfnt', t / 'g.bcfnt', t / 'f.bcfnt')
            self.assertIn('já existe', str(rc))


if __name__ == '__main__':
    unittest.main(verbosity=1)
