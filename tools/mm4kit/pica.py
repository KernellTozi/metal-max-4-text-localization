"""Formatos de textura do PICA200 (3DS): decodificação para RGBA e codificação a partir de RGBA.

Layout: blocos de 8x8 pixels em ordem de linha; dentro do bloco, ordem Morton (Z).
ETC1/ETC1A4: cada bloco 8x8 contém 4 sub-blocos 4x4 na ordem (0,0),(4,0),(0,4),(4,4);
palavra ETC1 de 64 bits em little-endian; índices de pixel em ordem de coluna.

As imagens são devolvidas na ORIENTAÇÃO ARMAZENADA (linha 0 = primeira linha na memória).
Quem precisar da orientação de exibição decide se inverte verticalmente.

Codificação: formatos diretos (RGBA8 ... A4) sim; ETC1/ETC1A4 só DECODIFICAM. O kit não tem codificador ETC1:
encode_preserving aceita uma imagem ETC1 só sem nenhuma mudança (devolve os bytes
originais) e recusa com ErroCodificacao quando algum bloco mudou. Para editar uma textura ETC1, use um codificador
externo e valide o resultado com decode().
"""


class ErroCodificacao(ValueError):
    pass

FORMATS = {
    0: ("RGBA8", 32), 1: ("RGB8", 24), 2: ("RGBA5551", 16), 3: ("RGB565", 16),
    4: ("RGBA4", 16), 5: ("LA8", 16), 6: ("HILO8", 16), 7: ("L8", 8), 8: ("A8", 8),
    9: ("LA4", 8), 10: ("L4", 4), 11: ("A4", 4), 12: ("ETC1", 4), 13: ("ETC1A4", 8),
}
HAS_ALPHA = {0, 2, 4, 5, 8, 9, 11, 13}


def name(fmt):
    return FORMATS.get(fmt, (f"desconhecido_{fmt}", 0))[0]


def bpp(fmt):
    return FORMATS[fmt][1]


def data_size(fmt, w, h):
    return w * h * bpp(fmt) // 8


# ordem Morton dentro de um bloco 8x8: MORTON[i] = (x, y) do i-ésimo pixel armazenado
MORTON = []
for i in range(64):
    x = (i & 1) | ((i >> 1) & 2) | ((i >> 2) & 4)
    y = ((i >> 1) & 1) | ((i >> 2) & 2) | ((i >> 3) & 4)
    MORTON.append((x, y))


def _e5(v):
    return (v << 3) | (v >> 2)


def _e6(v):
    return (v << 2) | (v >> 4)


def _pixel_decoder(fmt):
    if fmt == 0:
        return 4, lambda b, o: (b[o + 3], b[o + 2], b[o + 1], b[o])
    if fmt == 1:
        return 3, lambda b, o: (b[o + 2], b[o + 1], b[o], 255)
    if fmt == 2:
        def f(b, o):
            v = b[o] | (b[o + 1] << 8)
            return (_e5(v >> 11), _e5((v >> 6) & 31), _e5((v >> 1) & 31), 255 if v & 1 else 0)
        return 2, f
    if fmt == 3:
        def f(b, o):
            v = b[o] | (b[o + 1] << 8)
            return (_e5(v >> 11), _e6((v >> 5) & 63), _e5(v & 31), 255)
        return 2, f
    if fmt == 4:
        def f(b, o):
            v = b[o] | (b[o + 1] << 8)
            return (((v >> 12) & 15) * 17, ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17)
        return 2, f
    if fmt == 5:
        return 2, lambda b, o: (b[o + 1], b[o + 1], b[o + 1], b[o])
    if fmt == 6:
        return 2, lambda b, o: (b[o + 1], b[o], 0, 255)
    if fmt == 7:
        return 1, lambda b, o: (b[o], b[o], b[o], 255)
    if fmt == 8:
        return 1, lambda b, o: (255, 255, 255, b[o])
    if fmt == 9:
        return 1, lambda b, o: ((b[o] >> 4) * 17, (b[o] >> 4) * 17, (b[o] >> 4) * 17, (b[o] & 15) * 17)
    return None, None


ETC_MOD = [(2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183)]


def _clamp(v):
    return 0 if v < 0 else 255 if v > 255 else v


def etc1_block(word):
    """Decodifica 1 bloco ETC1 (palavra de 64 bits já como int). Retorna 16 (r,g,b) em ordem coluna."""
    hi = word >> 32
    lo = word & 0xFFFFFFFF
    diff = (hi >> 1) & 1
    flip = hi & 1
    t1 = (hi >> 5) & 7
    t2 = (hi >> 2) & 7
    if diff:
        r1 = (hi >> 27) & 31; g1 = (hi >> 19) & 31; b1 = (hi >> 11) & 31
        dr = ((hi >> 24) & 7); dg = ((hi >> 16) & 7); db = ((hi >> 8) & 7)
        dr = dr - 8 if dr >= 4 else dr; dg = dg - 8 if dg >= 4 else dg; db = db - 8 if db >= 4 else db
        r2, g2, b2 = r1 + dr, g1 + dg, b1 + db
        c1 = (_e5(r1), _e5(g1), _e5(b1)); c2 = (_e5(r2 & 31), _e5(g2 & 31), _e5(b2 & 31))
    else:
        c1 = (((hi >> 28) & 15) * 17, ((hi >> 20) & 15) * 17, ((hi >> 12) & 15) * 17)
        c2 = (((hi >> 24) & 15) * 17, ((hi >> 16) & 15) * 17, ((hi >> 8) & 15) * 17)
    out = []
    for i in range(16):
        x, y = i >> 2, i & 3
        second = (y >= 2) if flip else (x >= 2)
        base, t = (c2, t2) if second else (c1, t1)
        msb = (lo >> (16 + i)) & 1
        lsb = (lo >> i) & 1
        m = ETC_MOD[t]
        d = (m[1] if lsb else m[0]) * (-1 if msb else 1)
        out.append((_clamp(base[0] + d), _clamp(base[1] + d), _clamp(base[2] + d)))
    return out


def decode(fmt, data, w, h, offset=0):
    """Retorna bytes RGBA (w*h*4) na orientação armazenada."""
    out = bytearray(w * h * 4)
    if fmt in (12, 13):
        blk = 16 if fmt == 13 else 8
        p = offset
        for ty in range(0, h, 8):
            for tx in range(0, w, 8):
                for sy, sx in ((0, 0), (0, 4), (4, 0), (4, 4)):
                    alpha = None
                    if fmt == 13:
                        alpha = int.from_bytes(data[p:p + 8], "little"); p += 8
                    word = int.from_bytes(data[p:p + 8], "little"); p += 8
                    px = etc1_block(word)
                    for i, (r, g, b) in enumerate(px):
                        x, y = tx + sx + (i >> 2), ty + sy + (i & 3)
                        a = ((alpha >> (4 * i)) & 15) * 17 if alpha is not None else 255
                        if x < w and y < h:
                            q = (y * w + x) * 4
                            out[q:q + 4] = bytes((r, g, b, a))
        return bytes(out)
    if fmt in (10, 11):
        p = offset
        for ty in range(0, h, 8):
            for tx in range(0, w, 8):
                for i in range(0, 64, 2):
                    byte = data[p]; p += 1
                    for k, v in ((i, byte & 15), (i + 1, byte >> 4)):
                        x, y = MORTON[k]
                        q = ((ty + y) * w + tx + x) * 4
                        c = v * 17
                        out[q:q + 4] = bytes((c, c, c, 255)) if fmt == 10 else bytes((255, 255, 255, c))
        return bytes(out)
    step, f = _pixel_decoder(fmt)
    if f is None:
        raise ValueError(f"formato nao suportado: {fmt}")
    p = offset
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for (x, y) in MORTON:
                q = ((ty + y) * w + tx + x) * 4
                out[q:q + 4] = bytes(f(data, p))
                p += step
    return bytes(out)


def encode(fmt, rgba, w, h):
    """Codifica RGBA (orientação armazenada) no formato PICA. ETC1/ETC1A4: recusado (sem codificador no kit)."""
    if fmt in (12, 13):
        raise ErroCodificacao(f"{name(fmt)}: o kit não codifica ETC1 (use um codificador externo)")
    if fmt not in FORMATS or w % 8 or h % 8:
        raise ErroCodificacao(f"formato {fmt} ou tamanho {w}x{h} inválido (múltiplos de 8)")
    if len(rgba) != w * h * 4:
        raise ErroCodificacao(f"imagem com {len(rgba)} bytes; {w}x{h} RGBA precisa de {w * h * 4}")
    out = bytearray()
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            if fmt in (10, 11):
                for i in range(0, 64, 2):
                    vals = []
                    for k in (i, i + 1):
                        x, y = MORTON[k]
                        q = ((ty + y) * w + tx + x) * 4
                        r, g, b, a = rgba[q:q + 4]
                        vals.append((r + 8) // 17 if fmt == 10 else (a + 8) // 17)
                    out.append(vals[0] | (vals[1] << 4))
                continue
            for (x, y) in MORTON:
                q = ((ty + y) * w + tx + x) * 4
                r, g, b, a = rgba[q:q + 4]
                if fmt == 0:
                    out += bytes((a, b, g, r))
                elif fmt == 1:
                    out += bytes((b, g, r))
                elif fmt == 2:
                    v = ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (1 if a >= 128 else 0)
                    out += v.to_bytes(2, "little")
                elif fmt == 3:
                    v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
                    out += v.to_bytes(2, "little")
                elif fmt == 4:
                    v = (((r + 8) // 17) << 12) | (((g + 8) // 17) << 8) | (((b + 8) // 17) << 4) | ((a + 8) // 17)
                    out += v.to_bytes(2, "little")
                elif fmt == 5:
                    out += bytes((a, r))
                elif fmt == 6:
                    out += bytes((g, r))
                elif fmt == 7:
                    out.append(r)
                elif fmt == 8:
                    out.append(a)
                elif fmt == 9:
                    out.append((((r + 8) // 17) << 4) | ((a + 8) // 17))
                else:
                    raise ValueError(fmt)
    return bytes(out)


def encode_preserving(fmt, rgba_new, rgba_old, orig_bytes, w, h):
    """Como encode(), mas imagem igual devolve os bytes originais. ETC1/ETC1A4: só sem mudança nenhuma (o kit não
    codifica ETC1); qualquer sub-bloco 4x4 alterado gera ErroCodificacao com a posição do primeiro."""
    if rgba_new == rgba_old:
        return bytes(orig_bytes[:data_size(fmt, w, h)])
    if fmt not in (12, 13):
        return encode(fmt, rgba_new, w, h)
    b = 0
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for sx, sy in ((0, 0), (4, 0), (0, 4), (4, 4)):
                same = True
                for y in range(ty + sy, ty + sy + 4):
                    q = (y * w + tx + sx) * 4
                    if rgba_new[q:q + 16] != rgba_old[q:q + 16]:
                        same = False
                        break
                if not same:
                    raise ErroCodificacao(f"{name(fmt)}: o bloco 4x4 em ({tx + sx}, {ty + sy}) mudou e o kit não "
                                          "codifica ETC1 (use um codificador externo)")
                b += 1
    return bytes(orig_bytes[:data_size(fmt, w, h)])
