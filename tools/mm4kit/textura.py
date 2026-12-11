"""Texturas do Metal Max 4: F3XT (interface), BCLIM (manual e layouts), CGFX (.bcres/.bctex). Exportar e reinserir.

Tudo trabalha com RGBA na ORIENTAÇÃO ARMAZENADA e no tamanho armazenado (múltiplos de 8; no BCLIM, potência de 2).
PNG: para_png()/de_png(); virar=True inverte na vertical (use o mesmo valor nos dois sentidos).

Reinserção (trocar): mesmo tamanho e mesmo formato da original; só os bytes de pixels mudam (cabeçalho, bytes extras e
o resto do CGFX ficam iguais); compressão LZ refeita como a original. Depois de montar, o arquivo novo é lido de
novo e os pixels são comparados com o esperado (conferência). ETC1/ETC1A4 só exportam (ver pica.py).

Formatos (ids do PICA200 em pica.FORMATS). F3XT: cabeçalho de 24 bytes próprio do jogo. BCLIM: dados + rodapé de 0x28
bytes (CLIM + imag + tamanho dos dados); o id de formato do BCLIM é outro e é convertido. CGFX: dicionários DATA/DICT,
objetos TXOB; ponteiros relativos à posição do campo; só texturas do tipo ImageTexture têm pixels no arquivo.
map/tex/pack (contêiner de muitas texturas por CRC32): ver pack.py.
"""
from __future__ import annotations

import struct

from mm4doc import conteiner as C
from . import lz, pica

# id de formato do BCLIM -> id do PICA200
CLIM_PARA_PICA = [7, 8, 9, 5, 6, 3, 1, 2, 4, 0, 12, 13, 10, 11]


class ErroTextura(ValueError):
    pass


def _exigir(cond, msg):
    if not cond:
        raise ErroTextura(msg)


def _desc(raw):
    if raw[:1] == b'\x11':
        d = C.lz11_descomprimir(raw)
        if d is not None:
            return d, True
    return raw, False


def _recomp(raw, comprimido, novo):
    return lz.recomprimir_como(raw, novo) if comprimido else novo


class _Base:
    tipo = ''

    def info(self):
        return dict(tipo=self.tipo, formato=pica.name(self.formato), formato_id=self.formato, largura=self.largura,
                    altura=self.altura, armazenada=[self.larg_arm, self.alt_arm], lz=self.comprimido,
                    reinserivel=self.formato not in (12, 13))

    def rgba(self):
        return pica.decode(self.formato, self.dados, self.larg_arm, self.alt_arm, self.ofs)

    def _novos_pixels(self, rgba):
        _exigir(len(rgba) == self.larg_arm * self.alt_arm * 4,
                f'imagem com {len(rgba)} bytes; esta textura precisa de {self.larg_arm}x{self.alt_arm} RGBA')
        n = pica.data_size(self.formato, self.larg_arm, self.alt_arm)
        velho = self.dados[self.ofs:self.ofs + n]
        return pica.encode_preserving(self.formato, bytes(rgba), self.rgba(), velho, self.larg_arm, self.alt_arm)

    def trocar(self, rgba) -> bytes:
        """Arquivo novo com estes pixels (RGBA armazenado). Conferido lendo de volta."""
        px = self._novos_pixels(rgba)
        d = self.dados[:self.ofs] + px + self.dados[self.ofs + len(px):]
        out = self.raw if d == self.dados else _recomp(self.raw, self.comprimido, d)
        conferir_troca(self, out, rgba)
        return out


class F3XT(_Base):
    """+0 'F3XT' +4 u32 versão +8 u16 formato +10 u16 flags +12/+14 largura/altura lógicas +16/+18 folha
    +20 u32 início dos pixels. Folha armazenada arredondada para múltiplos de 8."""
    tipo = 'F3XT'

    def __init__(self, raw):
        self.raw = bytes(raw)
        self.dados, self.comprimido = _desc(self.raw)
        d = self.dados
        _exigir(d[:4] == b'F3XT' and len(d) >= 24, 'não é F3XT')
        (self.versao, self.formato, self.flags, self.largura, self.altura, fl, fa,
         self.ofs) = struct.unpack_from('<I6HI', d, 4)
        _exigir(self.formato in pica.FORMATS, f'F3XT: formato {self.formato} desconhecido')
        self.larg_arm, self.alt_arm = (fl + 7) // 8 * 8, (fa + 7) // 8 * 8
        _exigir(self.ofs + pica.data_size(self.formato, self.larg_arm, self.alt_arm) <= len(d), 'F3XT cortado')


def _pot2(n):
    p = 8
    while p < n:
        p *= 2
    return p


class BCLIM(_Base):
    tipo = 'BCLIM'

    def __init__(self, raw):
        self.raw = bytes(raw)
        self.dados, self.comprimido = _desc(self.raw)
        d = self.dados
        _exigir(len(d) >= 0x28 and d[-0x28:-0x24] == b'CLIM' and d[-0x14:-0x10] == b'imag', 'não é BCLIM')
        _exigir(d[-0x24:-0x22] == b'\xff\xfe', 'BCLIM big-endian não suportado')
        tam_arq = struct.unpack_from('<I', d, len(d) - 0x28 + 12)[0]
        self.largura, self.altura, fmt = struct.unpack_from('<HHI', d, len(d) - 0x14 + 8)
        tam_dados = struct.unpack_from('<I', d, len(d) - 4)[0]
        _exigir(tam_arq == len(d) and tam_dados == len(d) - 0x28, 'BCLIM com tamanhos inconsistentes')
        _exigir(fmt < len(CLIM_PARA_PICA), f'BCLIM: formato {fmt} desconhecido')
        self.formato_clim, self.formato, self.ofs = fmt, CLIM_PARA_PICA[fmt], 0
        for la, al in ((_pot2(self.largura), _pot2(self.altura)),
                       ((self.largura + 7) // 8 * 8, (self.altura + 7) // 8 * 8)):
            if pica.data_size(self.formato, la, al) == tam_dados:
                self.larg_arm, self.alt_arm = la, al
                break
        else:
            raise ErroTextura(f'BCLIM {self.largura}x{self.altura}: {tam_dados} bytes não batem com o formato')


def _rel(d, o):
    v = struct.unpack_from('<I', d, o)[0]
    return o + v if v else 0


def _cstr(d, o):
    return d[o:d.index(b'\0', o)].decode('ascii', 'replace') if o else ''


class TexturaCGFX(_Base):
    tipo = 'CGFX'

    def __init__(self, cgfx, nome, obj):
        d = self.dados = cgfx.dados
        self.raw, self.comprimido, self.cgfx, self.nome, self.obj = cgfx.raw, cgfx.comprimido, cgfx, nome, obj
        self.classe = struct.unpack_from('<I', d, obj)[0]
        _exigir(d[obj + 4:obj + 8] == b'TXOB', f'{nome}: sem TXOB')
        self.altura, self.largura, _gf, _gt, self.mipmaps, _o, _l, self.formato = struct.unpack_from('<8I', d, obj + 0x18)
        self.larg_arm, self.alt_arm = self.largura, self.altura
        self.ofs = None
        if self.classe == 0x20000011:   # ImageTexture
            img = _rel(d, obj + 0x38)
            _ia, _il, self.tamanho = struct.unpack_from('<3I', d, img)
            self.ofs = _rel(d, img + 12)

    def info(self):
        return dict(super().info(), nome=self.nome, mipmaps=self.mipmaps, com_pixels=self.ofs is not None)

    def rgba(self):
        _exigir(self.ofs is not None, f'CGFX: {self.nome!r} é uma referência a textura externa (sem pixels aqui)')
        return super().rgba()

    def trocar(self, rgba) -> bytes:
        return self.cgfx.trocar(self.nome, rgba)


class CGFX:
    SECOES = 16

    def __init__(self, raw):
        self.raw = bytes(raw)
        self.dados, self.comprimido = _desc(self.raw)
        d = self.dados
        _exigir(d[:4] == b'CGFX', 'não é CGFX')
        tam_cab = struct.unpack_from('<H', d, 6)[0]
        _exigir(d[tam_cab:tam_cab + 4] == b'DATA', 'CGFX sem bloco DATA')
        dic = _rel(d, tam_cab + 12 + 8)   # seção 1 = texturas
        self.texturas = {}
        if dic and d[dic:dic + 4] == b'DICT':
            for k in range(struct.unpack_from('<I', d, dic + 8)[0]):
                e = dic + 0x1C + k * 0x10
                nome = _cstr(d, _rel(d, e + 8))
                self.texturas[nome] = TexturaCGFX(self, nome, _rel(d, e + 12))

    def trocar(self, nome, rgba) -> bytes:
        """Troca o nível 0 da textura `nome`; os mipmaps são refeitos por média 2x2 (formatos diretos)."""
        t = self.texturas.get(nome)
        _exigir(t is not None, f'CGFX: textura {nome!r} não existe')
        _exigir(t.ofs is not None, f'CGFX: {nome!r} é uma referência a textura externa (sem pixels aqui)')
        out = bytearray(self.dados)
        px = t._novos_pixels(rgba)
        out[t.ofs:t.ofs + len(px)] = px
        p, w, h, atual = t.ofs + len(px), t.largura, t.altura, bytes(rgba)
        mudou = px != self.dados[t.ofs:t.ofs + len(px)]
        for _ in range(1, t.mipmaps):
            if not mudou or w // 2 < 8 or h // 2 < 8:
                break
            atual, w, h = reduzir(atual, w, h), w // 2, h // 2
            n = pica.data_size(t.formato, w, h)
            velho = bytes(self.dados[p:p + n])
            enc = pica.encode_preserving(t.formato, atual, pica.decode(t.formato, velho, w, h), velho, w, h)
            out[p:p + n] = enc
            p += n
        out = bytes(out)
        res = self.raw if out == self.dados else _recomp(self.raw, self.comprimido, out)
        conferir_troca(t, res, rgba)
        return res


def reduzir(rgba, w, h):
    """Metade do tamanho, média de cada 2x2 (para mipmaps)."""
    out = bytearray(w // 2 * (h // 2) * 4)
    for y in range(h // 2):
        for x in range(w // 2):
            for c in range(4):
                s = sum(rgba[((2 * y + dy) * w + 2 * x + dx) * 4 + c] for dy in (0, 1) for dx in (0, 1))
                out[(y * (w // 2) + x) * 4 + c] = (s + 2) // 4
    return bytes(out)


def abrir(raw: bytes):
    """F3XT, BCLIM ou CGFX (comprimidos em LZ11 ou não)."""
    d, _ = _desc(bytes(raw))
    if d[:4] == b'F3XT':
        return F3XT(raw)
    if d[:4] == b'CGFX':
        return CGFX(raw)
    if len(d) >= 0x28 and d[-0x28:-0x24] == b'CLIM':
        return BCLIM(raw)
    raise ErroTextura('formato de textura não reconhecido (F3XT, BCLIM ou CGFX)')


def conferir_troca(tex, novo_arquivo: bytes, rgba):
    """Lê o arquivo novo e confere: pixels = o pedido depois da quantização do formato; tamanho e formato iguais."""
    if isinstance(tex, TexturaCGFX):
        t2 = CGFX(novo_arquivo).texturas[tex.nome]
    else:
        t2 = type(tex)(novo_arquivo)
    _exigir((t2.formato, t2.larg_arm, t2.alt_arm) == (tex.formato, tex.larg_arm, tex.alt_arm),
            'conferência: formato ou tamanho mudou')
    esperado = pica.decode(tex.formato, pica.encode(tex.formato, bytes(rgba), tex.larg_arm, tex.alt_arm),
                           tex.larg_arm, tex.alt_arm) if tex.formato not in (12, 13) else bytes(rgba)
    _exigir(t2.rgba() == esperado, 'conferência: os pixels lidos de volta não são os esperados')
    if not isinstance(tex, TexturaCGFX):
        n = pica.data_size(tex.formato, tex.larg_arm, tex.alt_arm)
        _exigir(t2.dados[:tex.ofs] == tex.dados[:tex.ofs] and t2.dados[tex.ofs + n:] == tex.dados[tex.ofs + n:],
                'conferência: bytes fora dos pixels mudaram')


def _virar(rgba, w, h):
    return b''.join(rgba[(h - 1 - y) * w * 4:(h - y) * w * 4] for y in range(h))


def para_png(tex, caminho, virar=False):
    from . import png
    px = tex.rgba()
    if virar:
        px = _virar(px, tex.larg_arm, tex.alt_arm)
    png.write_rgba(caminho, tex.larg_arm, tex.alt_arm, [tuple(px[i:i + 4]) for i in range(0, len(px), 4)])


def de_png(tex, caminho, virar=False) -> bytes:
    """RGBA armazenado a partir de um PNG do mesmo tamanho exportado por para_png (mesmo `virar`)."""
    from . import png
    im = png.read(caminho)
    _exigir((im.width, im.height) == (tex.larg_arm, tex.alt_arm),
            f'{caminho}: {im.width}x{im.height}; a textura armazenada é {tex.larg_arm}x{tex.alt_arm} '
            '(mesmo tamanho e formato da original)')
    px = bytes(v for p in im.rgba for v in p)
    return _virar(px, im.width, im.height) if virar else px
