"""Pacotes `map/tex/pack` e `voice/pack`: u32 N, N registros de 12 B (u32 CRC32 do nome, u32 deslocamento,
u32 tamanho), dados. Cada entrada pode estar comprimida (LZ10/LZ11). A troca de uma entrada é recomprimida com o
mesmo método, e as entradas seguintes andam mantendo o alinhamento original. CRCs e ordem não mudam."""
from __future__ import annotations
import struct

from . import lz
from .texto import exigir


def ler(b: bytes):
    n = struct.unpack_from('<I', b)[0]
    return [struct.unpack_from('<III', b, 4 + k * 12) for k in range(n)]


def montar(b: bytes, novos: dict[int, bytes], ja_comprimidos=False) -> bytes:
    """novos = {índice da entrada: conteúdo DESCOMPRIMIDO} (ou já comprimido, com ja_comprimidos=True)."""
    ent = ler(b)
    exigir(set(novos) <= set(range(len(ent))), 'pack: índice desconhecido')
    ordem = sorted(range(len(ent)), key=lambda k: ent[k][1])
    out = bytearray(b[:ent[ordem[0]][1]]) if ent else bytearray(b)
    for k in ordem:
        crc, off, tam = ent[k]
        orig = b[off:off + tam]
        dado = orig if k not in novos else (novos[k] if ja_comprimidos else lz.recomprimir_como(orig, novos[k]))
        alin = 1
        while alin < 0x80 and off % (alin * 2) == 0:
            alin *= 2
        out += b'\0' * (-len(out) % alin)
        struct.pack_into('<III', out, 4 + k * 12, crc, len(out), len(dado))
        out += dado
    fim = max((o + t for _, o, t in ent), default=len(b))
    out += b[fim:]
    return bytes(out)
