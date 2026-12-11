"""Compressão LZ10 e LZ11 (formato Nintendo), com conferência: cada saída é descomprimida e comparada antes de voltar.
Parse ótimo (menor saída) sobre cadeias de hash. Os descompressores estão em mm4doc/conteiner.py.
"""
from __future__ import annotations
import struct

from mm4doc import conteiner as C


# ------------------------------------------------------------------ match finder
def _longest_matches(data: bytes, min_len: int, max_len: int, min_dist: int, max_dist: int, chain: int = 48):
    """For every position: (length, distance) of the longest earlier match (length 0 when none).
    Hash chains on 3-byte prefixes; 'chain' bounds the work per position."""
    n = len(data)
    head: dict[int, int] = {}
    prev = [-1] * n
    best_len = [0] * n
    best_dist = [0] * n
    for i in range(n - 2):
        key = data[i] | data[i + 1] << 8 | data[i + 2] << 16
        j = head.get(key, -1)
        bl = bd = 0
        lim = min(max_len, n - i)
        steps = 0
        while j >= 0 and steps < chain:
            d = i - j
            if d > max_dist:
                break
            if d >= min_dist:
                k = 3
                while k < lim and data[j + k] == data[i + k]:
                    k += 1
                if k > bl:
                    bl, bd = k, d
                    if k == lim:
                        break
            j = prev[j]
            steps += 1
        if bl >= min_len:
            best_len[i], best_dist[i] = bl, bd
        prev[i] = head.get(key, -1)
        head[key] = i
    return best_len, best_dist


def _optimal_parse(data: bytes, min_len: int, max_len: int, min_dist: int, max_dist: int, match_bits):
    """Minimum-size parse: list of tokens (literal byte as int, or (length, distance))."""
    n = len(data)
    bl, bd = _longest_matches(data, min_len, max_len, min_dist, max_dist)
    INF = float('inf')
    cost = [INF] * (n + 1)
    choice = [0] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        c = cost[i + 1] + 9
        ch = 1
        L = bl[i]
        for k in range(min_len, L + 1):
            cc = cost[i + k] + match_bits(k)
            if cc < c:
                c, ch = cc, k
        cost[i] = c
        choice[i] = ch
    toks, i = [], 0
    while i < n:
        k = choice[i]
        if k == 1:
            toks.append(data[i])
            i += 1
        else:
            toks.append((k, bd[i]))
            i += k
    return toks


# ------------------------------------------------------------------ LZ11 / NCPS
def _lz11_match_bits(k):
    return 8 + (16 if k <= 16 else 24 if k <= 0x110 else 32)


def compress_lz11(data: bytes) -> bytes:
    n = len(data)
    # 24-bit size; 0 in those bits means 'a u32 size follows' (needed for 0 and for >= 16 MiB)
    out = bytearray([0x11, n & 0xFF, n >> 8 & 0xFF, n >> 16 & 0xFF]) if 0 < n < 1 << 24 else \
        bytearray(b'\x11\0\0\0' + struct.pack('<I', n))
    toks = _optimal_parse(data, 3, 0x10110, 1, 0x1000, _lz11_match_bits)
    for g in range(0, len(toks), 8):
        flag_pos = len(out)
        out.append(0)
        flag = 0
        for b, t in enumerate(toks[g:g + 8]):
            if isinstance(t, int):
                out.append(t)
                continue
            flag |= 0x80 >> b
            k, d = t
            d -= 1
            if k <= 16:
                out += bytes([(k - 1) << 4 | d >> 8, d & 0xFF])
            elif k <= 0x110:
                k -= 0x11
                out += bytes([k >> 4, (k & 0xF) << 4 | d >> 8, d & 0xFF])
            else:
                k -= 0x111
                out += bytes([0x10 | k >> 12, k >> 4 & 0xFF, (k & 0xF) << 4 | d >> 8, d & 0xFF])
        out[flag_pos] = flag
    out += b'\0' * (-len(out) % 4)
    if C.lz11_descomprimir(bytes(out)) != data:
        raise ValueError('LZ11 self-check failed')
    return bytes(out)




def _lz10_match_bits(k):
    return 17


def compress_lz10(data: bytes) -> bytes:
    """LZ10: tokens de 2 bytes, comprimento 3–18, distância 1–4096. Usado dentro do manual eletrônico."""
    n = len(data)
    if n >= 1 << 24:
        raise ValueError('LZ10: até 16 MiB')
    out = bytearray([0x10, n & 0xFF, n >> 8 & 0xFF, n >> 16 & 0xFF])
    toks = _optimal_parse(data, 3, 18, 1, 0x1000, _lz10_match_bits)
    for g in range(0, len(toks), 8):
        flag_pos = len(out)
        out.append(0)
        flag = 0
        for b, t in enumerate(toks[g:g + 8]):
            if isinstance(t, int):
                out.append(t)
                continue
            flag |= 0x80 >> b
            k, d = t
            d -= 1
            out += bytes([(k - 3) << 4 | d >> 8, d & 0xFF])
        out[flag_pos] = flag
    out += b'\0' * (-len(out) % 4)
    if C.lz10_descomprimir(bytes(out)) != data:
        raise ValueError('LZ10 self-check failed')
    return bytes(out)


def recomprimir_como(original: bytes, novo: bytes) -> bytes:
    """Comprime `novo` com o mesmo método do arquivo original (LZ10, LZ11 ou nenhum)."""
    if original[:1] == b'\x11' and C.lz11_descomprimir(original) is not None:
        return compress_lz11(novo)
    if original[:1] == b'\x10' and C.lz10_descomprimir(original) is not None:
        return compress_lz10(novo)
    return novo
