"""IPS: o formato de patch que o Luma3DS e o Azahar/Citra aplicam ao .code DESCOMPRIMIDO (LayeredFS: exefs/code.ips).

Limites do formato: deslocamento de 24 bits (até 16 MiB), registro de até 65.535 bytes, e o deslocamento 0x454F46
("EOF") não pode iniciar um registro (é deslocado um byte para trás, repetindo o byte novo anterior).
A leitura é estrita: cabeçalho, registros completos, RLE com tamanho e valor, nada além do arquivo (o .code não
muda de tamanho), marcador EOF obrigatório e nada depois dele (a extensão de truncamento de 3 bytes também é
recusada, porque o .code não pode mudar de tamanho). Entrada inválida → ValueError, nunca um resultado parcial.
"""
from __future__ import annotations
import struct

EOF = 0x454F46
MAX_REG = 0xFFFF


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
        ini = i - 1 if i == EOF else i        # um registro não pode começar em 0x454F46
        j = i
        while j < n and j - ini < MAX_REG and (novo[j] != original[j] or (j + 1 < n and novo[j + 1] != original[j + 1])):
            j += 1
        bloco = novo[ini:j]
        out += struct.pack('>I', ini)[1:] + struct.pack('>H', len(bloco)) + bloco
        i = j
    out += b'EOF'
    if aplicar(original, bytes(out), tamanho=len(original)) != novo:
        raise ValueError('IPS: conferência falhou')
    return bytes(out)


def _ler(patch: bytes, limite: int | None):
    """Gera (deslocamento, tamanho, dados | (n, valor)) conferindo cada registro."""
    if patch[:5] != b'PATCH':
        raise ValueError('IPS: cabeçalho inválido (esperado "PATCH")')
    p, n = 5, len(patch)
    while True:
        if p + 3 > n:
            raise ValueError('IPS: sem o marcador EOF (arquivo truncado?)')
        if patch[p:p + 3] == b'EOF':
            p += 3
            if p != n:
                raise ValueError(f'IPS: {n - p} byte(s) depois do EOF (extensão de truncamento não é aceita para o .code)')
            return
        if p + 5 > n:
            raise ValueError(f'IPS: registro truncado na posição {p}')
        off = int.from_bytes(patch[p:p + 3], 'big'); tam = int.from_bytes(patch[p + 3:p + 5], 'big'); p += 5
        if tam == 0:   # RLE
            if p + 3 > n:
                raise ValueError(f'IPS: registro RLE incompleto em 0x{off:06X}')
            cont, v = int.from_bytes(patch[p:p + 2], 'big'), patch[p + 2]; p += 3
            if cont == 0:
                raise ValueError(f'IPS: registro RLE de tamanho zero em 0x{off:06X}')
            fim = off + cont
            item = (cont, v)
        else:
            if p + tam > n:
                raise ValueError(f'IPS: registro truncado em 0x{off:06X} ({tam} bytes declarados)')
            fim = off + tam
            item = patch[p:p + tam]; p += tam
        if limite is not None and fim > limite:
            raise ValueError(f'IPS: registro em 0x{off:06X}–0x{fim:06X} fora do arquivo ({limite} bytes)')
        yield off, fim - off, item


def aplicar(original: bytes, patch: bytes, tamanho: int | None = None) -> bytes:
    """Aplica um IPS. Nenhum registro pode passar do fim do arquivo (o .code não muda de tamanho); `tamanho`, se dado,
    é o tamanho que o arquivo de entrada precisa ter (ex.: o .code daquela variante)."""
    if tamanho is not None and len(original) != tamanho:
        raise ValueError(f'IPS: tamanho do arquivo errado: {len(original)} bytes, o esperado é {tamanho} '
                         '(outra variante ou versão?)')
    out = bytearray(original)
    for off, tam, item in list(_ler(patch, len(original))):
        out[off:off + tam] = bytes([item[1]]) * item[0] if isinstance(item, tuple) else item
    return bytes(out)


def registros(patch: bytes, limite: int | None = None) -> list[tuple[int, int]]:
    """[(deslocamento, tamanho)] de cada registro (para conferir colisões entre patches)."""
    return [(off, tam) for off, tam, _ in _ler(patch, limite)]
