"""Leitores (somente leitura) de todos os formatos com texto do Metal Max 4 (3DS).

Cada leitor recebe os bytes de um arquivo e devolve uma lista de Registro, sempre com a chave que localiza
o texto no arquivo (ID, índice, deslocamento) e o texto decodificado exatamente como está, sem normalizar.
Os formatos foram conferidos nos arquivos japoneses originais; os detalhes estão na documentação (docs/).
"""
from __future__ import annotations
import struct
import zlib
from dataclasses import dataclass, field

from . import varredura as V


@dataclass
class Registro:
    chave: str              # ID/índice/deslocamento que localiza o texto
    texto: str
    deslocamento: int = -1  # posição do texto (em bytes) dentro do arquivo ou do bloco indicado em 'extra'
    extra: dict = field(default_factory=dict)


class FormatoInvalido(ValueError):
    pass


def _exigir(cond, msg):
    if not cond:
        raise FormatoInvalido(msg)


def cstr(b: bytes, ini: int, enc='utf-8') -> str:
    fim = b.index(0, ini)
    return b[ini:fim].decode(enc)


def pool(b: bytes) -> dict[int, str]:
    """Pool de strings UTF-8 terminadas em NUL: {deslocamento: texto}."""
    _exigir(not b or b.endswith(b'\0'), 'pool sem o NUL final')
    out, i = {}, 0
    while i < len(b):
        j = b.index(0, i)
        out[i] = b[i:j].decode('utf-8')
        i = j + 1
    return out


# ---------------------------------------------------------------- .msg (TCRC/TEXT[/NPCT/NAME])
def msg_secoes(b: bytes) -> dict[bytes, bytes]:
    secoes, i = {}, 0
    while i < len(b):
        _exigir(i + 8 <= len(b), 'cabeçalho de seção truncado')
        tag, tam = struct.unpack_from('<4sI', b, i)
        _exigir(tag not in secoes and i + 8 + tam <= len(b), 'seção repetida ou truncada')
        secoes[tag] = b[i + 8:i + 8 + tam]
        i += 8 + tam
    _exigir(tuple(secoes) in ((b'TCRC', b'TEXT'), (b'TCRC', b'TEXT', b'NPCT', b'NAME')), f'layout MSG desconhecido {list(secoes)}')
    return secoes


def ler_msg(b: bytes, rotulos: dict[int, str] | None = None):
    """Falas: um registro por ID do TCRC. Vários IDs podem apontar para o mesmo texto (grupo compartilhado).
    Nomes de quem fala: um registro por entrada do pool NAME, com os registros NPCT que apontam para ela."""
    s = msg_secoes(b)
    tcrc = list(struct.iter_unpack('<II', s[b'TCRC']))
    texto = s[b'TEXT']
    offs = sorted({o for _, o in tcrc})
    grupos = {}
    for a, z in zip(offs, offs[1:] + [len(texto)]):
        raw = texto[a:z]
        _exigir(raw.endswith(b'\0'), f'grupo em {a} sem NUL')
        grupos[a] = raw[:-1].decode('utf-8')
    por_off = {}
    for ident, o in tcrc:
        por_off.setdefault(o, []).append(ident)
    falas = []
    for n, (ident, o) in enumerate(tcrc):
        ex = dict(ordem=n, offset_text=o)
        if len(por_off[o]) > 1:
            ex['mesmo_texto_que'] = [f'{x:08X}' for x in por_off[o] if x != ident]
        if rotulos and ident in rotulos:
            ex['rotulo'] = rotulos[ident]
        falas.append(Registro(f'{ident:08X}', grupos[o], o, ex))
    nomes = []
    if b'NAME' in s:
        np = s[b'NPCT']
        _exigir(len(np) % 32 == 0, 'NPCT com tamanho inválido')
        refs = {}
        for k in range(0, len(np), 32):
            refs.setdefault(struct.unpack_from('<I', np, k)[0], []).append(k // 32)
        for o, t in pool(s[b'NAME']).items():
            nomes.append(Registro(f'NAME@{o}', t, o, dict(registros_npct=refs.get(o, []))))
    return falas, nomes, dict(ids=len(tcrc), textos_distintos=len(grupos), npct=len(s.get(b'NPCT', b'')) // 32)


# ---------------------------------------------------------------- .nam (+ .arr que aponta para ele)
# Tabelas .arr conferidas: (tamanho do registro, [(posição do campo, tipo)]) — o campo é o deslocamento no .nam.
TABELAS_ARR = {
    'itemlist': (12, [(0, 'H')]),
    'ene_monster': (118, [(0, 'H')]),
    'player_initdata': (30, [(0, 'H')]),
    'carinit_initdata': (40, [(0, 'H')]),
    'hunter_data': (8, [(0, 'H')]),
    'shop_rentalmenu': (4, [(2, 'H')]),
    'guide_gaiyou': (20, [(8, 'H')]),
    'guide_shousai': (12, [(0, 'H'), (8, 'I')]),
    'guide_tokubetu': (4, [(2, 'H')]),
}


def ler_nam(b: bytes, nome: str = '', arr: bytes | None = None):
    p = pool(b)
    refs = {}
    if arr is not None and nome in TABELAS_ARR:
        passo, campos = TABELAS_ARR[nome]
        if len(arr) % passo == 0:
            for pos, tipo in campos:
                for r in range(len(arr) // passo):
                    v = struct.unpack_from('<' + tipo, arr, r * passo + pos)[0]
                    if v in p:
                        refs.setdefault(v, []).append(r)
    out = []
    for i, (o, t) in enumerate(p.items()):
        ex = dict(indice=i)
        if o in refs:
            ex['registros_arr'] = refs[o]
        out.append(Registro(f'{i}', t, o, ex))
    return out


# ---------------------------------------------------------------- .set (SETU)
def ler_setu(b: bytes):
    _exigir(b[:4] == b'SETU', 'sem assinatura SETU')
    n = struct.unpack_from('<I', b, 4)[0]
    ptr = struct.unpack_from(f'<{n}I', b, 8)
    out = []
    for i, o in enumerate(ptr):
        if o == 0:
            continue
        out.append(Registro(f'{i}', cstr(b, o), o, dict(indice=i)))
    return out


# ---------------------------------------------------------------- menu/menu.text.txt + menu/menu.dat
def ler_menu(texto: bytes):
    """menu.text.txt (apesar do nome) é um pool UTF-8: 360 rótulos da interface, na ordem do arquivo.
    O layout (menu.dat) aponta para eles pelo endereço em bytes; por isso a chave guarda índice e endereço."""
    return [Registro(f'{i}', t, o, dict(indice=i, endereco=o)) for i, (o, t) in enumerate(pool(texto).items())]


# ---------------------------------------------------------------- xls/data/staff_list.arr (créditos)
def ler_staff(b: bytes):
    """u16 N; N registros de 5 × u16 (deslocamentos absolutos de strings no próprio arquivo); pool no fim."""
    n = struct.unpack_from('<H', b, 0)[0]
    ini_pool = 2 + n * 10
    out = []
    for r in range(n):
        campos = struct.unpack_from('<5H', b, 2 + r * 10)
        vistos = {}
        for c, o in enumerate(campos):
            _exigir(ini_pool <= o < len(b), f'staff_list: registro {r} campo {c} fora do pool')
            vistos.setdefault(o, []).append(c)
        for o, cs in vistos.items():
            t = cstr(b, o)
            if t:
                out.append(Registro(f'{r}.{cs[0]}', t, o, dict(registro=r, campos=cs)))
    return out


# ---------------------------------------------------------------- .nut (Squirrel 3 compilado)
OT_STRING = b'\x10\x00\x00\x08'


def nut_literais(b: bytes):
    """[(deslocamento, texto)] de todos os objetos string (tipo 0x08000010 + u32 tamanho + bytes)."""
    _exigir(b[:6] == b'\xfa\xfaRIQS', 'não é Squirrel compilado (FAFA RIQS)')
    out, i = [], b.find(OT_STRING)
    while i >= 0:
        if i + 8 <= len(b):
            n = struct.unpack_from('<I', b, i + 4)[0]
            if n < 0x10000 and i + 8 + n <= len(b):
                try:
                    out.append((i + 8, b[i + 8:i + 8 + n].decode('utf-8')))
                except UnicodeDecodeError:
                    pass
        i = b.find(OT_STRING, i + 4)
    return out


def crc_rotulo(t: str) -> int:
    return zlib.crc32(t.encode('utf-8')) & 0xFFFFFFFF


# ---------------------------------------------------------------- SMDH (exefs/icon e icon da DLC)
SMDH_IDIOMAS = ['japones', 'ingles', 'frances', 'alemao', 'italiano', 'espanhol', 'chines_simpl', 'coreano',
                'holandes', 'portugues', 'russo', 'chines_trad', 'reservado12', 'reservado13', 'reservado14', 'reservado15']


def ler_smdh(b: bytes):
    _exigir(b[:4] == b'SMDH', 'sem assinatura SMDH')
    out = []
    for k, idioma in enumerate(SMDH_IDIOMAS):
        base = 8 + k * 0x200
        for nome, rel, tam in (('titulo_curto', 0, 0x80), ('titulo_longo', 0x80, 0x100), ('editora', 0x180, 0x80)):
            t = b[base + rel:base + rel + tam].decode('utf-16le').split('\0', 1)[0]
            if t:
                out.append(Registro(f'{idioma}.{nome}', t, base + rel, dict(idioma=idioma, campo=nome, capacidade_utf16=tam // 2)))
    return out


# ---------------------------------------------------------------- DLC: catálogo e descritores
def ler_catalogo_dlc(b: bytes):
    """ContentInfoArchive_JPN_ja.bin: u32 versão, u32 maior índice, registros de 200 bytes (título 64 + descrição 128 + 2 × u32)."""
    ver, maior = struct.unpack_from('<II', b, 0)
    out = []
    for i in range(maior + 1):
        base = 8 + i * 200
        tit = b[base:base + 64].split(b'\0', 1)[0].decode('utf-8')
        desc = b[base + 64:base + 192].split(b'\0', 1)[0].decode('utf-8')
        u1, u2 = struct.unpack_from('<II', b, base + 192)
        if tit:
            out.append(Registro(f'{i}.titulo', tit, base, dict(indice=i, capacidade_bytes=64, u32=[u1, u2])))
        if desc:
            out.append(Registro(f'{i}.descricao', desc, base + 64, dict(indice=i, capacidade_bytes=128)))
    return out, dict(versao=ver, maior_indice=maior)


def ler_nome_fixo(b: bytes, capacidade=30):
    """cN.bin (58 B, personagem) e tN.bin (104 B, veículo) da DLC: nome UTF-8 num campo fixo de 30 bytes no início.
    tN.bin tem um segundo texto em +0x46 (campo de 32 bytes, provavelmente o nome da pintura: カーニバル, クリスマス…)."""
    out = []
    t = b[:capacidade].split(b'\0', 1)[0].decode('utf-8')
    if t:
        out.append(Registro('nome', t, 0, dict(capacidade_bytes=capacidade)))
    if len(b) == 104:
        t2 = b[0x46:0x66].split(b'\0', 1)[0].decode('utf-8')
        if t2:
            out.append(Registro('nome2_pintura', t2, 0x46, dict(capacidade_bytes=32)))
    return out

# ---------------------------------------------------------------- texto solto (namelist.txt) e executável
def ler_linhas(b: bytes):
    t = b.decode('utf-8-sig')
    return [Registro(f'linha{n + 1}', l, -1, dict(linha=n + 1)) for n, l in enumerate(t.splitlines()) if l.strip()]


def _string_c(b: bytes, o: int, t: str) -> bool:
    """O trecho é uma string C inteira: começa logo após um NUL (ou no início) e termina num NUL."""
    fim = o + len(t.encode('utf-8'))
    return (o == 0 or b[o - 1] == 0) and fim < len(b) and b[fim] == 0


def _jp_comum(c: str) -> bool:
    """Kana ou kanji do nível 1 do JIS (os 2.965 mais comuns)."""
    if 0x3041 <= ord(c) <= 0x30FF:
        return True
    try:
        k = c.encode('cp932')
    except UnicodeEncodeError:
        return False
    return len(k) == 2 and 0x889F <= int.from_bytes(k, 'big') <= 0x9872


def ler_executavel(b: bytes):
    """Strings UTF-8 com japonês dentro do .code descomprimido (literais embutidos no programa).
    Conta string C inteira: termina num NUL e começa logo após um NUL ou, quando vem colada no fim de uma função
    (pool de literais do ARM, sem NUL antes), num endereço alinhado em 4 bytes. Precisa ser toda representável em JIS;
    com um só caractere japonês, ele precisa ser kana ou kanji comum (o resto é ruído de instruções).
    extra.inicio: 'apos_nul' ou 'alinhado_apos_codigo' (este segundo caso faltava até a versão 1.0 da documentação)."""
    out = []
    for o, t in V.trechos_utf8(b, minimo_jp=1):
        fim = o + len(t.encode('utf-8'))
        if not (fim < len(b) and b[fim] == 0):
            continue
        inicio = 'apos_nul'
        if not (o == 0 or b[o - 1] == 0):
            a = (o + 3) // 4 * 4   # o primeiro endereço alinhado dentro do trecho (o prefixo é lixo ASCII do código)
            cab = t.encode('utf-8')[:a - o]
            if a >= fim or any(c >= 0x80 for c in cab):
                continue
            t, o, inicio = t[len(cab):], a, 'alinhado_apos_codigo'
            if not any(V.e_japones(c) for c in t):
                continue
        try:
            t.encode('cp932')
        except UnicodeEncodeError:
            continue
        jp = [c for c in t if V.e_japones(c)]
        if len(jp) == 1 and not _jp_comum(jp[0]):
            continue
        out.append(Registro(f'0x{o:06X}', t, o, {} if inicio == 'apos_nul' else dict(inicio=inicio)))
    return out

BASE_CODE = 0x100000   # endereço virtual do início do .code no 3DS


def tamanho_texto(exheader: bytes) -> int | None:
    """Tamanho da seção .text (instruções) pelo ExHeader (CodeSetInfo, campo em 0x18); None sem ExHeader."""
    return struct.unpack_from('<I', exheader, 0x18)[0] if len(exheader) >= 0x40 else None


def indice_referencias(b: bytes, base: int = BASE_CODE, fim_texto: int | None = None):
    """Referências conhecidas a endereços dentro do .code descomprimido:
    - 'absoluta': palavra de 32 bits alinhada igual ao endereço virtual (ponteiro, pool de literais), em qualquer seção;
    - 'adr': endereço calculado pelo código relativo ao PC (ARM ADD/SUB Rd, PC, #imm), procurado só na seção .text
      (`fim_texto`, do ExHeader). O MM4 é código ARM: há 2.800 'BX LR' ARM e 1 Thumb, então ADR Thumb não é procurado
      (o padrão Thumb aparece ao acaso dentro de strings UTF-8 e só gera falsas referências).
    Devolve (Counter absoluta, Counter adr). Não achar referência NÃO prova que a string está sem uso: o endereço
    pode ser calculado de outra forma (base + índice, tabela de deslocamentos, cópia em tempo de execução)."""
    import collections
    fim = base + len(b)
    absol = collections.Counter(v for v in struct.unpack_from(f'<{len(b) // 4}I', b) if base <= v < fim)
    adr = collections.Counter()
    n = (fim_texto or len(b)) // 4
    for i, ins in enumerate(struct.unpack_from(f'<{n}I', b)):
        op = ins & 0x0FFF0000
        if op in (0x028F0000, 0x024F0000) and ins >> 28 != 0xF:
            rot = (ins >> 8) & 0xF; imm8 = ins & 0xFF
            imm = ((imm8 >> (2 * rot)) | (imm8 << (32 - 2 * rot))) & 0xFFFFFFFF if rot else imm8
            alvo = base + i * 4 + 8 + (imm if op == 0x028F0000 else -imm)
            if base <= alvo < fim:
                adr[alvo] += 1
    return absol, adr


def texto_plausivel(t: str) -> bool:
    """Separa texto japonês real de ruído binário: pelo menos 2 caracteres japoneses, todos os caracteres
    representáveis em JIS (cp932) e pelo menos um kana ou 3 caracteres japoneses."""
    jp = [c for c in t if V.e_japones(c)]
    if len(jp) < 2:
        return False
    try:
        t.encode('cp932')
    except UnicodeEncodeError:
        return False
    return any(0x3041 <= ord(c) <= 0x30FF for c in jp) or len(jp) >= 3


def varrer(b: bytes):
    """Último recurso, para arquivos sem leitor próprio: trechos UTF-8 com japonês plausível.
    Devolve (candidatos, quantidade de trechos descartados como ruído). UTF-16 só é procurado nos formatos que o
    usam de fato (SMDH e manual, que têm leitor próprio); em binários ele só produz ruído (conferido: 8,1 milhões de
    falsos trechos em modelos, vídeos, áudio e texturas)."""
    todos = V.trechos_utf8(b, minimo_jp=1)
    bons = [Registro(f'utf8@0x{o:X}', t, o, dict(codificacao='utf-8')) for o, t in todos if texto_plausivel(t)]
    return bons, len(todos) - len(bons)


def ler_tabela_nomes_crc(b: bytes):
    """xls/data/name_npc.arr: u32 N; N registros de 12 B (u32 CRC32 do nome original, u32 endereço no pool,
    u32 índice); pool UTF-8 + NUL logo depois da tabela. Ordenado pelo CRC."""
    n = struct.unpack_from('<I', b, 0)[0]
    base = 4 + n * 12
    out = []
    for i in range(n):
        crc, o, idx = struct.unpack_from('<III', b, 4 + i * 12)
        t = cstr(b, base + o)
        out.append(Registro(f'{crc:08X}', t, base + o, dict(indice=idx, crc_do_texto=crc == crc_rotulo(t))))
    return out

# ---------------------------------------------------------------- manual eletrônico (Manual.bcma = darc de layouts CLYT)
def clyt_caixas(f: bytes):
    """[(nome da caixa, capacidade em bytes, texto)] das seções txt1 de um layout CLYT (texto em UTF-16LE)."""
    _exigir(f[:4] == b'CLYT', 'não é CLYT')
    hs = struct.unpack_from('<H', f, 6)[0]; ns = struct.unpack_from('<I', f, 0x10)[0]
    p, out = hs, []
    for _ in range(ns):
        mg, sz = struct.unpack_from('<4sI', f, p)
        if mg == b'txt1':
            s = f[p:p + sz]
            nome = s[0x0C:0x24].split(b'\0')[0].decode('ascii', 'replace')
            cap, n = struct.unpack_from('<HH', s, 0x4C)
            off = struct.unpack_from('<I', s, 0x58)[0]
            t = s[off:off + n].decode('utf-16le')
            out.append((nome, cap, t[:-1] if t.endswith('\0') else t))
        p += sz
    return out


def clyt_intervalos(f: bytes):
    """[(início, fim)] em bytes, dentro do layout, do texto UTF-16 de cada seção txt1 (para a conferência por posição)."""
    hs = struct.unpack_from('<H', f, 6)[0]; ns = struct.unpack_from('<I', f, 0x10)[0]
    p, out = hs, []
    for _ in range(ns):
        mg, sz = struct.unpack_from('<4sI', f, p)
        if mg == b'txt1':
            _, n = struct.unpack_from('<HH', f, p + 0x4C)
            off = struct.unpack_from('<I', f, p + 0x58)[0]
            out.append((p + off, p + off + n))
        p += sz
    return out


def ler_manual(b: bytes):
    from . import conteiner as C
    out = []
    for cam, f in C.darc_arquivos(b):
        if f[:4] != b'CLYT':
            continue
        for nome, cap, t in clyt_caixas(f):
            if t:
                out.append(Registro(f'{cam}#{nome}', t, -1, dict(layout=cam, caixa=nome, capacidade_utf16_bytes=cap)))
    return out