"""Reconstrução de um cartucho (.3ds/.cci SEM cifra) com arquivos da RomFS trocados e, opcionalmente, um .code novo.

Generaliza o reconstrutor da tradução PT-BR (ROM de teste aprovada em jogo em 07/12/2026). Partição 0 (o jogo):
- ExeFS: o .code vai DESCOMPRIMIDO (a flag de compressão do ExHeader é desligada e o hash do ExHeader refeito);
  o ícone (SMDH, título do menu HOME) pode ser trocado por um do mesmo tamanho; banner e logo ficam iguais;
  hashes do ExeFS refeitos;
- RomFS: romfs.reconstruir (árvore IVFC refeita);
- cabeçalho NCCH: tamanhos, posições e hashes das áreas; NCSD: tabela de partições.
As partições 1 (manual) e 7 (atualização do sistema) são copiadas como estão, deslocadas se preciso. O tamanho do
arquivo e a capacidade declarada do cartucho não mudam; se o jogo não couber, é erro.
Nunca escreve por cima de um arquivo que já existe.
"""
from __future__ import annotations
import hashlib
import mmap
import struct
from pathlib import Path

from mm4doc import conteiner as C
from . import romfs as R
from .texto import exigir

MIDIA = 0x200


def _exefs(mm, ini, tam, code_novo, icon_novo=None):
    membros = []
    for k in range(10):
        nome, off, ln = struct.unpack_from('<8sII', mm, ini + k * 16)
        if nome.strip(b'\0'):
            dado = bytes(mm[ini + MIDIA + off:ini + MIDIA + off + ln])
            exigir(hashlib.sha256(dado).digest() == bytes(mm[ini + 0x1E0 - k * 32:ini + 0x200 - k * 32]), 'ExeFS: hash não confere')
            membros.append((k, nome.rstrip(b'\0').decode(), dado))
    out = bytearray(mm[ini:ini + MIDIA])
    for k, nome, dado in membros:
        if nome == '.code' and code_novo is not None:
            dado = code_novo
        if nome == 'icon' and icon_novo is not None:
            exigir(icon_novo[:4] == b'SMDH' and len(icon_novo) == len(dado), 'ícone novo: SMDH de tamanho diferente')
            dado = icon_novo
        struct.pack_into('<II', out, k * 16 + 8, len(out) - MIDIA, len(dado))
        out[0x1E0 - k * 32:0x200 - k * 32] = hashlib.sha256(dado).digest()
        out += dado
        out += b'\0' * (-len(out) % MIDIA)
    return bytes(out)


def reconstruir(origem: Path, destino: Path, trocas: dict[str, bytes], code_novo: bytes | None = None,
                icon_novo: bytes | None = None) -> dict:
    """trocas = {caminho na RomFS da partição 0: bytes}; code_novo = .code descomprimido (mesmo tamanho do original);
    icon_novo = SMDH (título e ícone do menu HOME) traduzido, do mesmo tamanho."""
    destino = Path(destino)
    exigir(not destino.exists(), f'{destino} já existe (não sobrescrevo)')
    with Path(origem).open('rb') as fo, mmap.mmap(fo.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        exigir(mm[0x100:0x104] == b'NCSD', 'não é NCSD')
        parts = [struct.unpack_from('<II', mm, 0x120 + 8 * i) for i in range(8)]
        base, tam0 = parts[0][0] * MIDIA, parts[0][1] * MIDIA
        h = bytearray(mm[base:base + MIDIA])
        exigir(h[0x18F] & 4, 'partição 0 cifrada: use um cartucho sem cifra')
        exefs_rel, exefs_ln = struct.unpack_from('<II', h, 0x1A0)
        romfs_rel, romfs_ln = struct.unpack_from('<II', h, 0x1B0)
        exefs_ini = base + exefs_rel * MIDIA
        exh_tam = C.u32(h, 0x180)
        prefixo = bytearray(mm[base:exefs_ini])
        code_orig = None
        if code_novo is not None:
            n = C.ler_ncch(mm, base, 'p0')
            a = next(x for x in n.exefs if x.caminho == 'exefs/.code')
            bruto = bytes(mm[a.deslocamento:a.deslocamento + a.tamanho])
            code_orig = C.blz_descomprimir(bruto) if n.codigo_comprimido else bruto
            exigir(len(code_novo) == len(code_orig), '.code novo com tamanho diferente do original')
            prefixo[MIDIA + 0x0D] &= 0xFE   # ExHeader: código não comprimido
            prefixo[0x160:0x180] = hashlib.sha256(bytes(prefixo[MIDIA:MIDIA + exh_tam])).digest()
        exe = _exefs(mm, exefs_ini, exefs_ln * MIDIA, code_novo, icon_novo)
        novo_romfs = R.al(exefs_ini + len(exe), 0x1000)
        fim_orig = max(o * MIDIA + t * MIDIA for o, t in parts if t)
        with destino.open('x+b') as f:
            f.write(mm[:base]); f.write(prefixo); f.write(exe)
            romfs_tam = R.reconstruir(mm, base + romfs_rel * MIDIA, trocas, f, novo_romfs)
            novo_tam0 = R.al(novo_romfs + romfs_tam - base, MIDIA)
            delta = novo_tam0 - tam0
            # cabeçalho NCCH
            struct.pack_into('<I', prefixo, 0x104, novo_tam0 // MIDIA)
            struct.pack_into('<I', prefixo, 0x1A4, len(exe) // MIDIA)
            struct.pack_into('<II', prefixo, 0x1B0, (novo_romfs - base) // MIDIA, R.al(romfs_tam, MIDIA) // MIDIA)
            prefixo[0x1C0:0x1E0] = hashlib.sha256(exe[:C.u32(prefixo, 0x1A8) * MIDIA]).digest()
            f.seek(novo_romfs)
            prefixo[0x1E0:0x200] = hashlib.sha256(f.read(C.u32(prefixo, 0x1B8) * MIDIA)).digest()
            exigir(prefixo[0x1E0:0x200] != b'\0' * 32, 'hash da RomFS vazio')
            # NCSD: partições seguintes deslocadas
            cab = bytearray(mm[:base])
            struct.pack_into('<I', cab, 0x124, novo_tam0 // MIDIA)
            for i in range(1, 8):
                o, t = parts[i]
                if t:
                    struct.pack_into('<I', cab, 0x120 + 8 * i, o + delta // MIDIA)
            exigir(fim_orig + delta <= len(mm), 'o jogo reconstruído não cabe na capacidade do cartucho')
            if C.u64(cab, 0x300) == fim_orig:   # campo "tamanho usado" do cartucho
                struct.pack_into('<Q', cab, 0x300, fim_orig + delta)
            f.seek(0); f.write(cab); f.write(prefixo)
            f.seek(base + novo_tam0)
            p, fim = base + tam0, fim_orig
            while p < fim:
                f.write(mm[p:min(fim, p + (1 << 24))]); p += 1 << 24
            resto = len(mm) - f.tell()
            f.write(b'\xff' * resto if mm[len(mm) - 1] == 0xFF else b'\0' * resto)
            exigir(f.tell() == len(mm), 'tamanho final do cartucho diferente do original')
    return dict(arquivo=destino.name, particao0_bytes=novo_tam0, delta=delta, romfs_bytes=romfs_tam,
                arquivos_trocados=len(trocas), code_trocado=code_novo is not None, icon_trocado=icon_novo is not None)


def verificar(caminho: Path, trocas: dict[str, bytes], code_novo: bytes | None = None,
              icon_novo: bytes | None = None) -> dict:
    """Relê o cartucho reconstruído: hashes do ExeFS (superbloco e cada membro), da RomFS (árvore inteira) e dos
    superblocos; arquivos trocados, .code e ícone. `ok` só é verdadeiro se tudo conferir."""
    with Path(caminho).open('rb') as fo, mmap.mmap(fo.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        n = C.ler_ncch(mm, struct.unpack_from('<I', mm, 0x120)[0] * MIDIA, 'p0')
        r_ini, _ = n.secoes['romfs']
        ver = R.verificar(mm, r_ini)
        h = mm[n.deslocamento:n.deslocamento + MIDIA]
        unid = MIDIA
        sup = hashlib.sha256(mm[r_ini:r_ini + C.u32(h, 0x1B8) * unid]).digest() == h[0x1E0:0x200]
        e_ini, _ = n.secoes['exefs']
        sup_e = hashlib.sha256(mm[e_ini:e_ini + C.u32(h, 0x1A8) * unid]).digest() == h[0x1C0:0x1E0]
        arqs = {a.caminho: a for a in n.romfs}
        trocados = all(bytes(mm[arqs[c].deslocamento:arqs[c].deslocamento + arqs[c].tamanho]) == v for c, v in trocas.items())
        membros_ok = True
        for k in range(10):
            nm, off, ln = struct.unpack_from('<8sII', mm, e_ini + k * 16)
            if nm.strip(b'\0'):
                d = bytes(mm[e_ini + MIDIA + off:e_ini + MIDIA + off + ln])
                membros_ok &= hashlib.sha256(d).digest() == bytes(mm[e_ini + 0x1E0 - k * 32:e_ini + 0x200 - k * 32])
        icon_ok = True
        if icon_novo is not None:
            a = next((x for x in n.exefs if x.caminho == 'exefs/icon'), None)
            icon_ok = a is not None and bytes(mm[a.deslocamento:a.deslocamento + a.tamanho]) == icon_novo
        code_ok = True
        if code_novo is not None:
            a = next(x for x in n.exefs if x.caminho == 'exefs/.code')
            code_ok = not n.codigo_comprimido and bytes(mm[a.deslocamento:a.deslocamento + a.tamanho]) == code_novo
        parts = [C.ler_ncch(mm, o * MIDIA, f'p{i}').codigo_produto for i, (o, t) in
                 enumerate(struct.unpack_from('<II', mm, 0x120 + 8 * i) for i in range(8)) if t]
        return dict(ivfc_ok=ver['ok'], blocos=ver['blocos'], arquivos=ver['arquivos'], superbloco_romfs=sup,
                    superbloco_exefs=sup_e, membros_exefs=membros_ok, trocados_conferem=trocados, code_confere=code_ok,
                    icon_confere=icon_ok, particoes=parts,
                    ok=bool(ver['ok'] and sup and sup_e and membros_ok and trocados and code_ok and icon_ok))
