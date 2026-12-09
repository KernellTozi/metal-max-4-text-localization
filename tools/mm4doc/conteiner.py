"""Leitura (somente leitura) dos contêineres do 3DS usados pelo Metal Max 4: NCSD (.3ds), CIA, NCCH, ExeFS e RomFS.

Só lê arquivos já decifrados ("Decrypted"); recusa NCCH cifrado. Não tem chaves, não decifra nada e não grava nos originais.
Referência dos formatos: 3DBrew (NCSD, NCCH, ExeFS, RomFS/IVFC, CIA, TMD).
Python 3.10+, só biblioteca padrão.
"""
from __future__ import annotations
import hashlib, mmap, struct
from dataclasses import dataclass, field
from pathlib import Path

NADA = 0xFFFFFFFF
def u16(b, p=0): return struct.unpack_from('<H', b, p)[0]
def u32(b, p=0): return struct.unpack_from('<I', b, p)[0]
def u64(b, p=0): return struct.unpack_from('<Q', b, p)[0]
def be16(b, p=0): return struct.unpack_from('>H', b, p)[0]
def be32(b, p=0): return struct.unpack_from('>I', b, p)[0]
def be64(b, p=0): return struct.unpack_from('>Q', b, p)[0]
def alinhar(n, a): return (n + a - 1) // a * a
def sha256(b): return hashlib.sha256(b).hexdigest()


@dataclass
class Arquivo:
    """Um arquivo dentro de uma RomFS ou ExeFS: onde está no arquivo de origem e quanto mede."""
    origem: str          # rótulo da origem (ex.: 'base', 'update', 'dlc/0012')
    caminho: str         # caminho dentro da RomFS (ou 'exefs/.code')
    deslocamento: int    # deslocamento absoluto no arquivo de origem
    tamanho: int


@dataclass
class NCCH:
    rotulo: str
    deslocamento: int
    tamanho: int
    title_id: str
    codigo_produto: str
    exheader: bytes
    secoes: dict = field(default_factory=dict)       # nome -> (deslocamento absoluto, tamanho)
    exefs: list = field(default_factory=list)        # [Arquivo]
    romfs: list = field(default_factory=list)        # [Arquivo]
    codigo_comprimido: bool = False


def abrir(caminho: Path):
    """Abre um arquivo em modo somente leitura (mmap)."""
    f = Path(caminho).open('rb')
    return f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


def ler_romfs(mm, inicio: int, tamanho: int, rotulo: str) -> list[Arquivo]:
    """Percorre a árvore da RomFS (IVFC nível 3) e devolve todos os arquivos com deslocamento absoluto."""
    if mm[inicio:inicio + 4] != b'IVFC':
        raise ValueError(f'{rotulo}: RomFS sem IVFC em texto claro (cifrada?)')
    tam_hash_mestre = u32(mm, inicio + 8)
    log_bloco_3 = u32(mm, inicio + 0x3C + 16)
    base = inicio + alinhar(0x60 + tam_hash_mestre, 1 << log_bloco_3)
    cab = struct.unpack_from('<10I', mm, base)
    if cab[0] != 0x28:
        raise ValueError(f'{rotulo}: cabeçalho do nível 3 inesperado')
    dt, ft, fd = cab[3], cab[7], cab[9]
    saida, vistos = [], set()

    def nome(p, n):
        return mm[p:p + n].decode('utf-16le')

    def visitar(d, pai):
        if d in vistos: raise ValueError('ciclo na RomFS')
        vistos.add(d)
        a = base + dt + d
        _, irmao, filho, arq, _, n = struct.unpack_from('<6I', mm, a)
        cam = f'{pai}/{nome(a + 24, n)}'.lstrip('/') if d else ''
        while arq != NADA:
            p = base + ft + arq
            _, prox, off, sz, _, ln = struct.unpack_from('<IIQQII', mm, p)
            c = f'{cam}/{nome(p + 32, ln)}'.lstrip('/')
            saida.append(Arquivo(rotulo, c, base + fd + off, sz))
            arq = prox
        while filho != NADA:
            irmao_filho = u32(mm, base + dt + filho + 4)
            visitar(filho, cam)
            filho = irmao_filho
    visitar(0, '')
    if not (0 < tamanho): raise ValueError(rotulo)
    return saida


def ler_ncch(mm, off: int, rotulo: str) -> NCCH:
    """Lê um NCCH decifrado: ExHeader, ExeFS (com a lista de arquivos) e RomFS."""
    if mm[off + 0x100:off + 0x104] != b'NCCH':
        raise ValueError(f'{rotulo}: sem assinatura NCCH')
    h = mm[off:off + 0x200]
    flags = h[0x188:0x190]
    if not flags[7] & 4:
        raise ValueError(f'{rotulo}: NCCH cifrado; use um dump "Decrypted"')
    unid = 0x200 << flags[6]
    n = NCCH(rotulo, off, u32(h, 0x104) * unid, f'{u64(h, 0x118):016X}', h[0x150:0x160].rstrip(b'\0').decode('ascii'),
             bytes(mm[off + 0x200:off + 0x200 + u32(h, 0x180)]))
    if n.exheader:
        n.codigo_comprimido = bool(n.exheader[0x0D] & 1)
    for nome_sec, p in (('exefs', 0x1A0), ('romfs', 0x1B0)):
        rel, ln = struct.unpack_from('<II', h, p)
        if ln: n.secoes[nome_sec] = (off + rel * unid, ln * unid)
    if 'exefs' in n.secoes:
        e, _ = n.secoes['exefs']
        for j in range(10):
            nm, eo, el = struct.unpack_from('<8sII', mm, e + j * 16)
            nm = nm.rstrip(b'\0').decode('ascii')
            if nm: n.exefs.append(Arquivo(rotulo, f'exefs/{nm}', e + 0x200 + eo, el))
    if 'romfs' in n.secoes:
        r, rl = n.secoes['romfs']
        n.romfs = ler_romfs(mm, r, rl, rotulo)
    return n


def particoes_ncsd(mm) -> list[NCCH]:
    """Lista as partições NCCH de um cartucho (.3ds/.cci)."""
    if mm[0x100:0x104] != b'NCSD': raise ValueError('não é NCSD')
    out = []
    for i in range(8):
        o, s = struct.unpack_from('<II', mm, 0x120 + 8 * i)
        if s: out.append(ler_ncch(mm, o * 0x200, f'particao{i}'))
    return out


def conteudos_cia(mm) -> list[dict]:
    """Lista os conteúdos de um CIA decifrado a partir do TMD: id, índice, deslocamento absoluto e tamanho."""
    hdr = u32(mm, 0)
    cert, tik, tmd = u32(mm, 8), u32(mm, 0xC), u32(mm, 0x10)   # 0x14: meta; 0x18: tamanho total dos conteúdos
    p_cert = alinhar(hdr, 64); p_tik = alinhar(p_cert + cert, 64); p_tmd = alinhar(p_tik + tik, 64)
    p_cont = alinhar(p_tmd + tmd, 64)
    tipo_sig = be32(mm, p_tmd)
    tam_sig = {0x10000: 0x200 + 0x3C, 0x10001: 0x100 + 0x3C, 0x10002: 0x3C + 0x40, 0x10003: 0x200 + 0x3C,
               0x10004: 0x100 + 0x3C, 0x10005: 0x3C + 0x40}[tipo_sig]
    th = p_tmd + 4 + tam_sig
    n_cont = be16(mm, th + 0x9E)
    reg = th + 0xC4 + 64 * 36
    out, pos = [], p_cont
    for i in range(n_cont):
        r = reg + i * 0x30
        cid, idx, tipo, tam = be32(mm, r), be16(mm, r + 4), be16(mm, r + 6), be64(mm, r + 8)
        out.append(dict(id=f'{cid:08X}', indice=idx, tipo=tipo, deslocamento=pos, tamanho=tam,
                        cifrado=bool(tipo & 1)))
        pos = alinhar(pos + tam, 64)
    return out


def blz_descomprimir(dados: bytes) -> bytes:
    """Descomprime o .code do ExeFS (LZ "de trás para frente", BLZ)."""
    fim_info, extra = struct.unpack_from('<II', dados, len(dados) - 8)
    tam_cab, tam_comp = fim_info >> 24, fim_info & 0xFFFFFF
    buf = bytearray(dados) + bytearray(extra)
    ent = len(dados) - tam_cab
    sai = len(buf)
    parada = len(dados) - tam_comp
    while ent > parada:
        ent -= 1; flags = buf[ent]
        for _ in range(8):
            if ent <= parada: break
            if flags & 0x80:
                ent -= 2
                cod = buf[ent + 1] << 8 | buf[ent]
                desl = (cod & 0x0FFF) + 2
                n = (cod >> 12) + 3
                for _ in range(n):
                    v = buf[sai + desl]
                    sai -= 1; buf[sai] = v
            else:
                ent -= 1; sai -= 1; buf[sai] = buf[ent]
            flags = (flags << 1) & 0xFF
    return bytes(buf)


def lz11_descomprimir(dados: bytes) -> bytes | None:
    """Descomprime LZ11 (cabeçalho 0x11 + tamanho de 24 bits). Devolve None se não for LZ11 válido."""
    if len(dados) < 4 or dados[0] != 0x11: return None
    tam = dados[1] | dados[2] << 8 | dados[3] << 16; p = 4
    if tam == 0: tam = u32(dados, 4); p = 8
    out = bytearray()
    try:
        while len(out) < tam:
            flags = dados[p]; p += 1
            for _ in range(8):
                if len(out) >= tam: break
                if flags & 0x80:
                    b0 = dados[p]; ind = b0 >> 4
                    if ind == 0:
                        n = (((b0 & 0xF) << 4) | (dados[p + 1] >> 4)) + 0x11
                        d = (((dados[p + 1] & 0xF) << 8) | dados[p + 2]) + 1; p += 3
                    elif ind == 1:
                        n = (((b0 & 0xF) << 12) | (dados[p + 1] << 4) | (dados[p + 2] >> 4)) + 0x111
                        d = (((dados[p + 2] & 0xF) << 8) | dados[p + 3]) + 1; p += 4
                    else:
                        n = ind + 1; d = (((b0 & 0xF) << 8) | dados[p + 1]) + 1; p += 2
                    if d > len(out): return None
                    for _ in range(n): out.append(out[-d])
                else:
                    out.append(dados[p]); p += 1
                flags = (flags << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:tam])


def lz10_descomprimir(dados: bytes) -> bytes | None:
    """Descomprime LZ10 (cabeçalho 0x10 + tamanho de 24 bits), usado dentro do manual eletrônico. None se inválido."""
    if len(dados) < 4 or dados[0] != 0x10: return None
    tam = dados[1] | dados[2] << 8 | dados[3] << 16; p = 4
    out = bytearray()
    try:
        while len(out) < tam:
            flags = dados[p]; p += 1
            for _ in range(8):
                if len(out) >= tam: break
                if flags & 0x80:
                    n = (dados[p] >> 4) + 3; d = (((dados[p] & 0xF) << 8) | dados[p + 1]) + 1; p += 2
                    if d > len(out): return None
                    for _ in range(n): out.append(out[-d])
                else:
                    out.append(dados[p]); p += 1
                flags = (flags << 1) & 0xFF
    except IndexError:
        return None
    return bytes(out[:tam])


def darc_arquivos(b: bytes, prefixo: str = '') -> list[tuple[str, bytes]]:
    """Lista [(caminho, bytes)] de um arquivo 'darc' (little-endian). Pacotes .arc internos comprimidos em LZ10
    e que também são darc são abertos recursivamente."""
    if b[:4] != b'darc': return []
    tab, tablen, _dados = struct.unpack_from('<III', b, 0x10)
    n = u32(b, tab + 8)
    nomes0 = tab + n * 12
    def nome(o):
        s = nomes0 + o; e = s
        while b[e:e + 2] != b'\0\0': e += 2
        return b[s:e].decode('utf-16le')
    out, pilha = [], []   # pilha: (indice final, nome do diretório)
    for i in range(n):
        while pilha and i >= pilha[-1][0]: pilha.pop()
        cn, a, z = struct.unpack_from('<III', b, tab + i * 12)
        nm = nome(cn & 0xFFFFFF)
        if cn >> 24:
            pilha.append((z, nm)); continue
        cam = '/'.join(x for _, x in pilha if x not in ('', '.')) + '/' + nm
        cam = prefixo + cam.lstrip('/')
        f = b[a:a + z]
        d = lz10_descomprimir(f) if f[:1] == b'\x10' else None
        if d and d[:4] == b'darc':
            out += darc_arquivos(d, cam + '/')
        else:
            out.append((cam, d or f))
    return out