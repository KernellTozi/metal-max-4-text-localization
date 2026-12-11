"""RomFS (IVFC) e NCCH: troca de arquivos com a árvore de hashes refeita, para reconstruir um cartucho (.3ds) ou um
conteúdo de DLC (.app). Só trabalha com NCCH SEM cifra (NoCrypto): não há rotina de cifra ou decifra aqui.

Generaliza o reconstrutor usado na tradução PT-BR (ROM de teste aprovada em jogo). Layout físico da RomFS do NCCH:
cabeçalho IVFC + hash mestre | nível 3 (metadados + dados) | nível 1 | nível 2, cada um alinhado em 4 KiB;
nível 2 = SHA-256 de cada bloco de 4 KiB do nível 3, nível 1 = do nível 2, hash mestre = do nível 1.
Arquivos trocados podem mudar de tamanho; os arquivos ficam na ordem original, alinhados em 16 bytes; a tabela de
metadados (pastas, nomes, buckets de hash) não muda, só o deslocamento e o tamanho de cada arquivo.
"""
from __future__ import annotations
import hashlib
import io
import struct

from mm4doc import conteiner as C
from .texto import exigir

BLOCO = 0x1000
MIDIA = 0x200
NADA = 0xFFFFFFFF


def al(n, a):
    return (n + a - 1) // a * a


def analisar(mm, ini: int):
    """Estrutura de uma RomFS: níveis, cabeçalho do nível 3 e arquivos com o registro de metadados de cada um."""
    exigir(mm[ini:ini + 4] == b'IVFC', 'RomFS sem IVFC (cifrada?)')
    master = C.u32(mm, ini + 8)
    niveis = [dict(log=C.u64(mm, ini + 0x0C + 0x18 * k), tam=C.u64(mm, ini + 0x14 + 0x18 * k),
                   bloco=C.u32(mm, ini + 0x1C + 0x18 * k)) for k in range(3)]
    exigir(all(1 << n['bloco'] == BLOCO for n in niveis), 'IVFC com bloco diferente de 4 KiB')
    corpo = ini + al(0x60 + master, BLOCO)
    cab = struct.unpack_from('<10I', mm, corpo)
    exigir(cab[0] == 0x28, 'cabeçalho do nível 3 inesperado')
    dir_tab, file_tab, file_meta_len, dados = cab[3], cab[7], cab[8], cab[9]
    arquivos = []

    def nome(p, n):
        return bytes(mm[p:p + n]).decode('utf-16le')

    def visitar(d, pai):
        a = corpo + dir_tab + d
        _, _, filho, arq, _, n = struct.unpack_from('<6I', mm, a)
        cam = f'{pai}/{nome(a + 24, n)}'.lstrip('/') if d else ''
        while arq != NADA:
            p = corpo + file_tab + arq
            _, prox, off, sz, _, ln = struct.unpack_from('<IIQQII', mm, p)
            arquivos.append(dict(caminho=f'{cam}/{nome(p + 32, ln)}'.lstrip('/'), meta=arq, off=off, tam=sz))
            arq = prox
        while filho != NADA:
            irmao = C.u32(mm, corpo + dir_tab + filho + 4)
            visitar(filho, cam)
            filho = irmao
    visitar(0, '')
    return dict(ini=ini, master=master, niveis=niveis, corpo=corpo, file_tab=file_tab, dados=dados,
                arquivos=sorted(arquivos, key=lambda x: x['off']), cab_ivfc=bytes(mm[ini:ini + 0x60]))


def _hashes(f, ini, tam):
    out = bytearray()
    f.seek(ini)
    resto = tam
    while resto > 0:
        bloco = f.read(min(BLOCO, resto))
        resto -= len(bloco)
        out += hashlib.sha256(bloco + b'\0' * (-len(bloco) % BLOCO)).digest()
    return bytes(out)


def reconstruir(mm, ini: int, trocas: dict[str, bytes], f, destino: int) -> int:
    """Escreve em `f` (arquivo aberto em r+b), a partir de `destino`, a RomFS de `mm`@`ini` com os arquivos trocados.
    Devolve o tamanho escrito (alinhado em 4 KiB)."""
    r = analisar(mm, ini)
    exigir(set(trocas) <= {a['caminho'] for a in r['arquivos']}, f'RomFS: arquivos que não existem: {sorted(set(trocas) - {a["caminho"] for a in r["arquivos"]})[:3]} (acrescentar arquivos não é suportado)')
    meta = bytearray(mm[r['corpo']:r['corpo'] + r['dados']])
    corpo_tam, plano = r['dados'], []
    for a in r['arquivos']:
        novo = trocas.get(a['caminho'])
        tam = a['tam'] if novo is None else len(novo)
        corpo_tam = al(corpo_tam, 16)
        struct.pack_into('<QQ', meta, r['file_tab'] + a['meta'] + 8, corpo_tam - r['dados'], tam)
        plano.append((corpo_tam, a, novo))
        corpo_tam += tam
    n2 = al(corpo_tam, BLOCO) // BLOCO * 32
    n1 = al(n2, BLOCO) // BLOCO * 32
    nm = al(n1, BLOCO) // BLOCO * 32
    corpo = destino + al(0x60 + nm, BLOCO)
    p1 = corpo + al(corpo_tam, BLOCO)
    p2 = p1 + al(n1, BLOCO)
    fim = al(p2 + n2, BLOCO)
    f.seek(corpo); f.write(meta)
    for o, a, novo in plano:
        f.seek(corpo + o)
        if novo is None:
            src = r['corpo'] + r['dados'] + a['off']
            for k in range(0, a['tam'], 1 << 22):
                f.write(mm[src + k:src + min(a['tam'], k + (1 << 22))])
        else:
            f.write(novo)
    f.seek(fim - 1); f.write(b'\0')   # garante o tamanho final (o último bloco de hash é escrito em seguida)
    h2 = _hashes(f, corpo, corpo_tam)
    f.seek(p2); f.write(h2)
    h1 = _hashes(f, p2, n2)
    f.seek(p1); f.write(h1)
    hm = _hashes(f, p1, n1)
    exigir((len(h2), len(h1), len(hm)) == (n2, n1, nm), 'IVFC: árvore de hashes com tamanho inesperado')
    cab = bytearray(r['cab_ivfc'])
    struct.pack_into('<I', cab, 8, nm)
    struct.pack_into('<QQ', cab, 0x0C, 0, n1)
    struct.pack_into('<QQ', cab, 0x24, al(n1, BLOCO), n2)
    struct.pack_into('<QQ', cab, 0x3C, al(n1, BLOCO) + al(n2, BLOCO), corpo_tam)
    f.seek(destino); f.write(cab); f.write(hm)
    f.seek(destino + 0x60 + nm); f.write(b'\0' * (al(0x60 + nm, BLOCO) - 0x60 - nm))
    return fim - destino


def verificar(mm, ini: int) -> dict:
    """Confere a árvore de hashes inteira de uma RomFS (nível 3 → 2 → 1 → mestre)."""
    r = analisar(mm, ini)
    nm = r['master']
    n1, n2, n3 = (n['tam'] for n in r['niveis'])
    corpo = r['corpo']
    p1 = corpo + al(n3, BLOCO)
    p2 = p1 + al(n1, BLOCO)
    def hs(a, tam):
        return b''.join(hashlib.sha256(bytes(mm[a + k:a + min(tam, k + BLOCO)]) + b'\0' * (-min(BLOCO, tam - k) % BLOCO)).digest()
                        for k in range(0, tam, BLOCO))
    ok = (hs(corpo, n3) == bytes(mm[p2:p2 + n2]) and hs(p2, n2) == bytes(mm[p1:p1 + n1])
          and hs(p1, n1) == bytes(mm[ini + 0x60:ini + 0x60 + nm]))
    return dict(ok=ok, arquivos=len(r['arquivos']), blocos=al(n3, BLOCO) // BLOCO)


def ncch_trocar_exefs(ncch: bytes, trocas: dict[str, bytes]) -> bytes:
    """Troca membros do ExeFS de um NCCH sem cifra por conteúdo do MESMO tamanho (ex.: 'icon', SMDH de 0x36C0 B);
    refaz o hash do membro e o da área de hash do ExeFS."""
    exigir(ncch[0x100:0x104] == b'NCCH' and ncch[0x18F] & 4, 'NCCH ausente ou cifrado')
    unid = MIDIA << ncch[0x18E]
    out = bytearray(ncch)
    ini = C.u32(out, 0x1A0) * unid
    feitos = set()
    for k in range(10):
        nome, off, ln = struct.unpack_from('<8sII', out, ini + k * 16)
        nome = nome.rstrip(b'\0').decode()
        if nome in trocas:
            exigir(len(trocas[nome]) == ln, f'ExeFS {nome}: tamanho diferente do original')
            out[ini + 0x200 + off:ini + 0x200 + off + ln] = trocas[nome]
            out[ini + 0x1E0 - k * 32:ini + 0x200 - k * 32] = hashlib.sha256(trocas[nome]).digest()
            feitos.add(nome)
    exigir(feitos == set(trocas), f'ExeFS: membros inexistentes {sorted(set(trocas) - feitos)}')
    out[0x1C0:0x1E0] = hashlib.sha256(bytes(out[ini:ini + C.u32(out, 0x1A8) * unid])).digest()
    return bytes(out)


def ncch_trocar_romfs(ncch: bytes, trocas: dict[str, bytes]) -> bytes:
    """Um NCCH sem cifra (conteúdo de DLC ou do Update, .app) com arquivos da RomFS trocados; ExHeader e ExeFS iguais.
    Atualiza tamanhos e o hash da área de hash da RomFS no cabeçalho do NCCH."""
    exigir(ncch[0x100:0x104] == b'NCCH', 'não é NCCH')
    exigir(ncch[0x18F] & 4, 'NCCH cifrado: use um conteúdo sem cifra')
    unid = MIDIA << ncch[0x18E]
    rel, ln = struct.unpack_from('<II', ncch, 0x1B0)
    exigir(ln, 'NCCH sem RomFS')
    ini = rel * unid
    f = io.BytesIO()
    f.write(ncch[:ini])
    tam = reconstruir(memoryview(ncch), ini, trocas, f, ini)
    out = bytearray(f.getvalue()[:ini + tam])
    out += b'\0' * (al(len(out), unid) - len(out))
    hash_tam = al(0x60 + C.u32(out, ini + 8), unid)   # cabeçalho IVFC + hash mestre
    struct.pack_into('<I', out, 0x1B8, hash_tam // unid)
    struct.pack_into('<I', out, 0x1B4, al(tam, unid) // unid)
    struct.pack_into('<I', out, 0x104, len(out) // unid)
    out[0x1E0:0x200] = hashlib.sha256(bytes(out[ini:ini + hash_tam])).digest()
    return bytes(out)
