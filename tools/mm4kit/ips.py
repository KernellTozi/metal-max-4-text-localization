"""IPS: o formato de patch que o Luma3DS e o Azahar/Citra aplicam ao .code DESCOMPRIMIDO (LayeredFS: exefs/code.ips).

Limites do formato: deslocamento de 24 bits (até 16 MiB), registro de até 65.535 bytes, e o deslocamento 0x454F46
("EOF") não pode iniciar um registro (é deslocado um byte para trás, repetindo o byte original).
"""
from __future__ import annotations
import struct


def criar(original: bytes, novo: bytes) -> bytes:
    if len(novo) != len(original):
        raise ValueError('IPS para o .code: o tamanho não pode mudar')
    if len(novo) > 1 << 24:
        raise ValueError('IPS: arquivo maior que 16 MiB')
    out = bytearray(b'PATCH')
    i, n = 0, len(novo)
    while i < n:
        if novo[i] == original[i]:
            i += 1
            continue
        j = i
        while j < n and (novo[j] != original[j] or (j + 1 < n and novo[j + 1] != original[j + 1])) and j - i < 0xFFFF:
            j += 1
        ini = i
        if ini == 0x454F46:
            ini -= 1
        bloco = novo[ini:j]
        out += struct.pack('>I', ini)[1:] + struct.pack('>H', len(bloco)) + bloco
        i = j
    out += b'EOF'
    if aplicar(original, bytes(out)) != novo:
        raise ValueError('IPS: conferência falhou')
    return bytes(out)


def aplicar(original: bytes, patch: bytes) -> bytes:
    if patch[:5] != b'PATCH':
        raise ValueError('não é IPS')
    out, p = bytearray(original), 5
    while patch[p:p + 3] != b'EOF':
        off = int.from_bytes(patch[p:p + 3], 'big'); tam = int.from_bytes(patch[p + 3:p + 5], 'big'); p += 5
        if tam == 0:   # RLE
            n = int.from_bytes(patch[p:p + 2], 'big'); v = patch[p + 2]; p += 3
            out[off:off + n] = bytes([v]) * n
        else:
            out[off:off + tam] = patch[p:p + tam]; p += tam
    return bytes(out)


def registros(patch: bytes) -> list[tuple[int, int]]:
    """[(deslocamento, tamanho)] de cada registro (para conferir colisões entre patches)."""
    out, p = [], 5
    while patch[p:p + 3] != b'EOF':
        off = int.from_bytes(patch[p:p + 3], 'big'); tam = int.from_bytes(patch[p + 3:p + 5], 'big'); p += 5
        if tam == 0:
            n = int.from_bytes(patch[p:p + 2], 'big'); p += 3; out.append((off, n))
        else:
            out.append((off, tam)); p += tam
    return out
