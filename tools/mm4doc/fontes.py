"""As fontes originais do Metal Max 4 (JP), identificadas de forma explícita, e o acesso unificado aos arquivos delas.

Fontes (só a BASE é obrigatória; cada uma é aberta somente para leitura):
- base:        cartucho japonês (NCSD .3ds/.cci já decifrado). Partição 0 = jogo, 1 = manual eletrônico,
               7 = atualização de sistema do cartucho (62 CIAs do sistema, sem texto do jogo).
- update:      Update 1.1 japonês (CIA decifrado, Title ID 0004000E000AFD00, versão do TMD 1056).
- dlc:         um CIA de DLC (Title ID 0004008C000AFD00). O pacote documentado aqui tem 532 conteúdos (índices 0–531).
- dlc_oficial: (opcional) um segundo CIA de DLC, completo (711 conteúdos, índices 0–710, todos legíveis). Só é usado
               para ler os conteúdos de `dlc` que estão em NCCH de chave fixa e cujo cabeçalho é idêntico ao do mesmo
               índice aqui (ver `conteudos_dlc`).
- dlc_extraida: (opcional) pasta com a RomFS de cada conteúdo da DLC já extraída, uma subpasta por índice (0000, 0001…).
               NÃO é aceita às cegas: cada conteúdo é conferido contra o que dá para ler das fontes (ver `itens_dlc`).

Nada aqui decifra conteúdo: NCCH cifrado ou de chave fixa sem cópia legível é registrado como INDISPONÍVEL.
Caminhos: argumentos (`--base=`, `--update=`, `--dlc=`, `--dlc-oficial=`, `--dlc-extraida=`, `--dlc-manifesto=`) ou
variáveis de ambiente (MM4_ROM_JP, MM4_UPDATE_JP, MM4_DLC_ARCHIVE, MM4_DLC_OFICIAL, MM4_DLC_EXTRAIDA, MM4_DLC_MANIFESTO).
Sem nenhum dos dois, usa os nomes padrão da pasta de originais.
Uma fonte pedida EXPLICITAMENTE (argumento ou variável de ambiente) que não existe é erro; só as do padrão podem
faltar em silêncio (ficam em 'ausentes').
Manifesto da pasta extraída: lista posicional (um item por índice) ou {"title_id", "sha256", "conteudos": [...]}.
Se ele diz de qual DLC é (Title ID ou SHA-256 do CIA) e não bate com a DLC fornecida, é erro; sem identificação, o
número de itens precisa ser o número de conteúdos da DLC fornecida, e o relatório avisa que a fonte do manifesto não
pôde ser conferida.
"""
from __future__ import annotations
import hashlib, json, os, struct
from dataclasses import dataclass
from pathlib import Path
from . import conteiner as C

ORIG = Path(__file__).resolve().parents[2] / 'originals'
PADRAO = {
    'base': ('MM4_ROM_JP', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan).3ds'),
    'update': ('MM4_UPDATE_JP', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan) (Update v1.1) Decrypted.cia'),
    'dlc': ('MM4_DLC_ARCHIVE', ORIG / 'Metal Max 4 - Gekkou no Diva Patched DLC Decrypted.cia'),
    'dlc_oficial': ('MM4_DLC_OFICIAL', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan) (DLC) Decrypted.cia'),
    'dlc_extraida': ('MM4_DLC_EXTRAIDA', ORIG / 'dlc_romfs'),
    'dlc_manifesto': ('MM4_DLC_MANIFESTO', ORIG / 'dlc_romfs_manifest.json'),
}
# O que se espera de cada fonte. O hash é o da cópia documentada; outra cópia com o mesmo Title ID é aceita com aviso.
ESPERADO = {
    'base': dict(title_id='00040000000AFD00', produto='CTR-P-AX4J',
                 sha256='c815bff9d8a41bde58bd98a08c698ea0d7a573c06a59c0d8af1144b8ad5b697f'),
    'update': dict(title_id='0004000E000AFD00', produto='CTR-U-AX4J', versao_tmd=1056,
                   sha256='01ae10fd86cfbdbe9f04b3bfaa4f58b5529f0346ad013d89fc43644d8c6a9c94'),
    'dlc': dict(title_id='0004008C000AFD00', conteudos=532,
                sha256='ead7ba42356285e318aa88a384cf167704a266520b6d0a06137a5943d4bf2bcf'),
    'dlc_oficial': dict(title_id='0004008C000AFD00', conteudos=711, sha256=None),
}
HASHES = {k: v['sha256'] for k, v in ESPERADO.items()}   # compatibilidade
OPCOES = {'--base=': 'base', '--update=': 'update', '--dlc=': 'dlc', '--dlc-oficial=': 'dlc_oficial',
          '--dlc-extraida=': 'dlc_extraida', '--dlc-manifesto=': 'dlc_manifesto'}


def caminhos(argv=()) -> dict:
    """{fonte: Path | None}. Argumento > variável de ambiente > padrão. `--sem-update`, `--sem-dlc` desligam uma fonte."""
    out = {}
    for k, (var, padrao) in PADRAO.items():
        out[k] = Path(os.environ[var]) if os.environ.get(var) else padrao
    for a in argv:
        for op, k in OPCOES.items():
            if a.startswith(op):
                out[k] = Path(a[len(op):])
    if '--sem-update' in argv: out['update'] = None
    if '--sem-dlc' in argv: out.update(dlc=None, dlc_oficial=None, dlc_extraida=None, dlc_manifesto=None)
    return out


def explicitos(argv=()) -> set:
    """Fontes pedidas por argumento ou variável de ambiente (as do padrão não contam)."""
    out = {k for k, (var, _) in PADRAO.items() if os.environ.get(var)}
    for a in argv:
        for op, k in OPCOES.items():
            if a.startswith(op):
                out.add(k)
    if '--sem-update' in argv: out.discard('update')
    if '--sem-dlc' in argv: out -= {'dlc', 'dlc_oficial', 'dlc_extraida', 'dlc_manifesto'}
    return out


def sha256_arquivo(p: Path) -> str:
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for bloco in iter(lambda: f.read(1 << 22), b''):
            h.update(bloco)
    return h.hexdigest()


def tmd_conteudos(tmd: bytes, base: int = 0) -> list[dict]:
    """Registros de conteúdo de um TMD: [{id, indice, tipo, tamanho}] (ID e índice são campos distintos)."""
    tipo_sig = C.be32(tmd, base)
    tam_sig = {0x10000: 0x200 + 0x3C, 0x10001: 0x100 + 0x3C, 0x10002: 0x3C + 0x40, 0x10003: 0x200 + 0x3C,
               0x10004: 0x100 + 0x3C, 0x10005: 0x3C + 0x40}[tipo_sig]
    th = base + 4 + tam_sig
    n = C.be16(tmd, th + 0x9E)
    reg = th + 0xC4 + 64 * 36
    return [dict(id=f'{C.be32(tmd, reg + i * 0x30):08X}', indice=C.be16(tmd, reg + i * 0x30 + 4),
                 tipo=C.be16(tmd, reg + i * 0x30 + 6), tamanho=C.be64(tmd, reg + i * 0x30 + 8)) for i in range(n)]


def tmd_info(tmd: bytes, base: int = 0) -> dict:
    tipo_sig = C.be32(tmd, base)
    tam_sig = {0x10000: 0x23C, 0x10001: 0x13C, 0x10002: 0x7C, 0x10003: 0x23C, 0x10004: 0x13C, 0x10005: 0x7C}[tipo_sig]
    th = base + 4 + tam_sig
    return dict(title_id=f'{C.be64(tmd, th + 0x4C):016X}', versao=C.be16(tmd, th + 0x9C))


def cia_tmd_pos(mm) -> int:
    hdr, cert, tik = C.u32(mm, 0), C.u32(mm, 8), C.u32(mm, 0xC)
    p_cert = C.alinhar(hdr, 64); p_tik = C.alinhar(p_cert + cert, 64)
    return C.alinhar(p_tik + tik, 64)


@dataclass
class Item:
    origem: str      # 'base', 'base/manual', 'base/sistema', 'update', 'dlc/0012'
    caminho: str     # caminho dentro da RomFS, ou 'exefs/.code' etc.
    leitura: str     # 'claro' | 'oficial_mesmo_id' | 'extraido_verificado' | 'extraido_nao_verificado'
    _mm: object = None
    _off: int = 0
    tamanho: int = 0
    comprimido_blz: bool = False
    exheader: bytes = b''   # só no exefs/.code: o ExHeader do NCCH (seções do código)

    def bytes(self) -> bytes:
        b = bytes(self._mm[self._off:self._off + self.tamanho])
        return C.blz_descomprimir(b) if self.comprimido_blz else b


class ItemArquivo(Item):
    """Item lido de um arquivo já extraído em disco."""
    def __init__(self, origem, caminho, leitura, arquivo: Path):
        super().__init__(origem, caminho, leitura, None, 0, arquivo.stat().st_size, False, b'')
        self._arq = arquivo

    def bytes(self) -> bytes:
        return self._arq.read_bytes()


def _itens_ncch(n, mm, rot, leitura='claro'):
    for a in n.exefs:
        e = a.caminho == 'exefs/.code'
        yield Item(rot, a.caminho, leitura, mm, a.deslocamento, a.tamanho, e and n.codigo_comprimido, n.exheader if e else b'')
    for a in n.romfs:
        yield Item(rot, a.caminho, leitura, mm, a.deslocamento, a.tamanho)


class Fontes:
    """Abre e identifica as fontes (somente leitura). `self.relatorio` diz o que foi fornecido, conferido e lido."""

    def __init__(self, argv=(), conferir_hash=True):
        cam = caminhos(argv)
        pedidas = explicitos(argv)
        self._abertos, self.caminhos = {}, cam
        self.relatorio = dict(fornecidas={}, ausentes=[], avisos=[], erros=[])
        faltam = [f'{k} ({cam[k]})' for k in sorted(pedidas) if cam.get(k) is not None and not Path(cam[k]).exists()]
        if faltam:
            raise SystemExit('fonte pedida e não encontrada: ' + '; '.join(faltam))
        for k in ('base', 'update', 'dlc', 'dlc_oficial'):
            p = cam.get(k)
            if p is None or not p.exists():
                self.relatorio['ausentes'].append(k)
                continue
            self._abertos[k] = C.abrir(p)
            self.relatorio['fornecidas'][k] = self._identificar(k, p, conferir_hash)
        if 'base' not in self._abertos:
            raise SystemExit('BASE (cartucho japonês) não encontrada: use --base=<arquivo .3ds> ou MM4_ROM_JP')
        if self.relatorio['erros']:
            raise SystemExit('fonte com identificação errada: ' + '; '.join(self.relatorio['erros']))
        self._dlc = None
        self._conferir_manifesto()

    # ---------------------------------------------------------------- identificação
    def _identificar(self, k, p, conferir_hash):
        mm, esp = self._abertos[k][1], ESPERADO[k]
        info = dict(arquivo=p.name, bytes=p.stat().st_size)
        if k == 'base':
            if mm[0x100:0x104] != b'NCSD':
                self.relatorio['erros'].append(f'{k}: não é NCSD'); return info
            p0 = C.particoes_ncsd(mm)[0]
            info.update(title_id=p0.title_id, produto=p0.codigo_produto)
        else:
            t = tmd_info(mm, cia_tmd_pos(mm))
            cs = C.conteudos_cia(mm)
            info.update(title_id=t['title_id'], versao_tmd=t['versao'], conteudos=len(cs))
            if k == 'update':
                n = C.ler_ncch(mm, cs[0]['deslocamento'], k)
                info['produto'] = n.codigo_produto
        for campo in ('title_id', 'produto', 'versao_tmd'):
            if campo in esp and info.get(campo) != esp[campo]:
                self.relatorio['erros'].append(f'{k}: {campo} = {info.get(campo)}, esperado {esp[campo]}')
        if esp.get('conteudos') and info.get('conteudos') != esp['conteudos']:
            self.relatorio['avisos'].append(f'{k}: {info.get("conteudos")} conteúdos (a cópia documentada tem {esp["conteudos"]})')
        if conferir_hash:
            info['sha256'] = sha256_arquivo(p)
            info['hash_confere'] = esp['sha256'] is None or info['sha256'] == esp['sha256']
            if not info['hash_confere']:
                self.relatorio['avisos'].append(f'{k}: SHA-256 difere da cópia documentada (os resultados podem diferir)')
        return info

    def mm(self, k): return self._abertos[k][1]
    def tem(self, k): return k in self._abertos

    # ---------------------------------------------------------------- arquivos
    def itens(self, incluir_sistema=False):
        mm = self.mm('base')
        for n in C.particoes_ncsd(mm):
            rot = {'particao0': 'base', 'particao1': 'base/manual', 'particao7': 'base/sistema'}[n.rotulo]
            if rot == 'base/sistema' and not incluir_sistema:
                continue
            yield from _itens_ncch(n, mm, rot)
        if self.tem('update'):
            mu = self.mm('update')
            for c in C.conteudos_cia(mu):
                yield from _itens_ncch(C.ler_ncch(mu, c['deslocamento'], 'update'), mu, 'update')
        yield from self.itens_dlc()

    def conteudos_dlc(self) -> list[dict]:
        """Um dicionário por conteúdo do CIA `dlc` (vazio se a DLC não foi fornecida):
        indice, content_id, tamanho, chave_fixa, cifrado, romfs (bytes), modo e de onde ele pode ser lido.
        modo: 'claro' (NCCH sem cifra) | 'chave_fixa_igual_oficial' (cabeçalho, com os hashes do ExeFS e da RomFS,
        idêntico ao do mesmo índice em dlc_oficial) | 'chave_fixa_romfs_substituido' (cabeçalho diferente)
        | 'chave_fixa_sem_oficial' (sem dlc_oficial para comparar)."""
        if self._dlc is not None:
            return self._dlc
        self._dlc = []
        if not self.tem('dlc'):
            return self._dlc
        ma = self.mm('dlc')
        mz = self.mm('dlc_oficial') if self.tem('dlc_oficial') else None
        oficiais = {c['indice']: c for c in C.conteudos_cia(mz)} if mz is not None else {}
        for c in C.conteudos_cia(ma):
            h = ma[c['deslocamento']:c['deslocamento'] + 0x200]
            flags = h[0x188:0x190]
            unid = 0x200 << flags[6]
            romfs = struct.unpack_from('<I', h, 0x1B4)[0] * unid
            d = dict(indice=c['indice'], content_id=c['id'], tamanho=c['tamanho'], romfs_bytes=romfs,
                     chave_fixa=bool(flags[7] & 1), sem_cifra=bool(flags[7] & 4), _c=c)
            if d['sem_cifra']:
                d.update(modo='claro', fonte='dlc')
            elif c['indice'] not in oficiais:
                d.update(modo='chave_fixa_sem_oficial', fonte=None)
            else:
                z = oficiais[c['indice']]
                hz = mz[z['deslocamento']:z['deslocamento'] + 0x200]
                igual = h[0x100:0x188] == hz[0x100:0x188] and h[0x190:0x200] == hz[0x190:0x200]
                d.update(modo='chave_fixa_igual_oficial' if igual else 'chave_fixa_romfs_substituido',
                         fonte='dlc_oficial' if igual else None, _z=z, content_id_oficial=z['id'])
            self._dlc.append(d)
        return self._dlc

    def _conferir_manifesto(self):
        """O manifesto da pasta extraída pertence à DLC fornecida? (erro se ele mesmo disser que não)"""
        p = self.caminhos.get('dlc_manifesto')
        if not p or not Path(p).exists() or not self.tem('dlc'):
            return
        m = json.loads(Path(p).read_text(encoding='utf-8'))
        info = self.relatorio['fornecidas'].get('dlc', {})
        if isinstance(m, dict) and (m.get('title_id') or m.get('sha256')):
            if m.get('title_id') and str(m['title_id']).upper() != info.get('title_id'):
                raise SystemExit(f'manifesto da DLC de outra fonte: Title ID {m["title_id"]}, a DLC fornecida é {info.get("title_id")}')
            if m.get('sha256') and info.get('sha256') and str(m['sha256']).lower() != info['sha256']:
                raise SystemExit('manifesto da DLC de outra fonte: o SHA-256 do CIA não bate com a DLC fornecida')
            if m.get('sha256') and not info.get('sha256'):
                self.relatorio['avisos'].append('manifesto da DLC: SHA-256 do CIA não conferido (rode sem --no-hash)')
        else:
            n = len(m if isinstance(m, list) else m.get('conteudos', []))
            if n != info.get('conteudos'):
                raise SystemExit(f'manifesto da DLC de outra fonte: {n} conteúdos, a DLC fornecida tem {info.get("conteudos")}')
            self.relatorio['avisos'].append('manifesto da DLC sem identificação da fonte (Title ID/SHA-256): só o número de '
                                            'conteúdos foi conferido')

    def _manifesto_dlc(self):
        p = self.caminhos.get('dlc_manifesto')
        if not p or not Path(p).exists():
            return None
        m = json.loads(Path(p).read_text(encoding='utf-8'))
        out = {}
        for c in m if isinstance(m, list) else m.get('conteudos', []):
            idx = c.get('indice', c.get('index'))
            if idx is not None:
                out[int(idx)] = {a['caminho']: a['sha256'] for a in c.get('arquivos', [])}
        if not out:   # lista posicional (o índice é a posição)
            out = {i: {a['caminho']: a['sha256'] for a in c.get('arquivos', [])} for i, c in enumerate(m)}
        return out

    def itens_dlc(self):
        """Arquivos da DLC por conteúdo, cada um da fonte mais direta e conferida:
        1. conteúdo legível no próprio CIA → lido dele;
        2. chave fixa com cabeçalho igual ao oficial → lido do CIA oficial de mesmo índice;
        3. senão, a pasta `dlc_extraida/<índice>` só é usada se cada arquivo bater com um manifesto de hashes
           (`--dlc-manifesto=`); sem manifesto é usada mas marcada 'extraido_nao_verificado'.
        Uma pasta extraída de conteúdo dos casos 1 ou 2 é conferida arquivo a arquivo contra a leitura direta
        (divergência = erro). Conteúdo que não dá para ler fica em `self.dlc_indisponiveis`."""
        self.dlc_indisponiveis, self.dlc_verificacao, self.dlc_leitura = [], {}, {}
        if not self.tem('dlc'):
            return
        ext = self.caminhos.get('dlc_extraida')
        ext = Path(ext) if ext and Path(ext).exists() else None
        manif = self._manifesto_dlc() if ext else None
        for d in self.conteudos_dlc():
            idx, rot = d['indice'], f"dlc/{d['indice']:04d}"
            pasta = ext / f'{idx:04d}' if ext else None
            diretos = []
            if d['fonte'] == 'dlc':
                diretos = list(_itens_ncch(C.ler_ncch(self.mm('dlc'), d['_c']['deslocamento'], rot), self.mm('dlc'), rot))
            elif d['fonte'] == 'dlc_oficial':
                mz = self.mm('dlc_oficial')
                diretos = list(_itens_ncch(C.ler_ncch(mz, d['_z']['deslocamento'], rot), mz, rot, 'oficial_mesmo_id'))
            if diretos:
                if pasta and pasta.exists():   # a pasta extraída precisa bater com a leitura direta
                    ext_arq = {f.relative_to(pasta).as_posix(): f for f in pasta.rglob('*') if f.is_file()}
                    rom = {i.caminho: i for i in diretos if not i.caminho.startswith('exefs/')}
                    ok = set(ext_arq) == set(rom) and all(
                        hashlib.sha256(ext_arq[k].read_bytes()).digest() == hashlib.sha256(rom[k].bytes()).digest() for k in rom)
                    self.dlc_verificacao[idx] = 'extracao_confere' if ok else 'EXTRACAO_DIVERGE'
                self.dlc_leitura[idx] = 'claro' if d['fonte'] == 'dlc' else 'oficial_mesmo_id'
                yield from diretos
                continue
            if (pasta is None or not pasta.exists()) and manif is not None and manif.get(idx) == {}:
                self.dlc_verificacao[idx] = 'romfs_sem_arquivos_pelo_manifesto'   # árvore vazia: nada a ler
                continue
            if pasta is None or not pasta.exists():
                self.dlc_indisponiveis.append(dict(indice=idx, modo=d['modo'],
                                                   motivo='RomFS vazia' if d['romfs_bytes'] == 0 else 'sem leitura direta e sem pasta extraída'))
                continue
            arqs = sorted(p for p in pasta.rglob('*') if p.is_file())
            leitura = 'extraido_nao_verificado'
            if manif is not None:
                esperado = manif.get(idx)
                achado = {p.relative_to(pasta).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in arqs}
                if esperado is None or achado != esperado:
                    self.dlc_verificacao[idx] = 'EXTRACAO_DIVERGE_DO_MANIFESTO'
                    self.dlc_indisponiveis.append(dict(indice=idx, modo=d['modo'], motivo='pasta extraída diverge do manifesto'))
                    continue
                leitura = 'extraido_verificado'
            self.dlc_verificacao[idx] = leitura
            self.dlc_leitura[idx] = leitura
            for f in arqs:
                yield ItemArquivo(rot, f.relative_to(pasta).as_posix(), leitura, f)

    def resumo_fontes(self) -> dict:
        """Para os relatórios: fontes fornecidas/ausentes e, da DLC, o que foi lido de onde e o que ficou indisponível."""
        r = dict(self.relatorio)
        if self.tem('dlc'):
            if not hasattr(self, 'dlc_leitura'):   # as estatísticas só existem depois de percorrer a DLC
                for _ in self.itens_dlc():
                    pass
            cs = self.conteudos_dlc()
            from collections import Counter
            r['dlc'] = dict(conteudos=len(cs), por_modo=dict(Counter(c['modo'] for c in cs)),
                            romfs_vazia=sum(1 for c in cs if c['romfs_bytes'] == 0),
                            verificacao_da_pasta_extraida=dict(Counter(getattr(self, 'dlc_verificacao', {}).values())),
                            indisponiveis=getattr(self, 'dlc_indisponiveis', []),
                            leitura_por_conteudo={str(k): v for k, v in sorted(self.dlc_leitura.items())},
                            divergencias_da_pasta=sorted(str(k) for k, v in self.dlc_verificacao.items() if v.startswith('EXTRACAO')))
        return r


class FontesMontagem(Fontes):
    """Uma montagem instalada (por exemplo, uma tradução): o cartucho e, se houver, o Update e a DLC como o emulador
    os guarda (.app NCCH sem cifra + .tmd). Mesmas origens e caminhos da documentação JP.
    O cartucho é escolhido explicitamente (`rom=`) ou, se a pasta tiver exatamente um .3ds/.cci, esse; com mais de um,
    é erro. O índice de cada .app vem do TMD (o nome do .app é o Content ID, não o índice).
    pasta/  <rom>.3ds | update/<id>.app + .tmd | dlc/content/<...>/<id>.app + .tmd"""

    def __init__(self, pasta, rom=None):
        self.pasta = Path(pasta)
        if rom is None:
            roms = sorted(p for p in self.pasta.iterdir() if p.suffix.lower() in ('.3ds', '.cci'))
            if len(roms) != 1:
                raise SystemExit(f'{self.pasta}: {len(roms)} cartuchos; indique qual com --rom=<arquivo>')
            rom = roms[0]
        self.rom = Path(rom)
        self._abertos = {'base': C.abrir(self.rom)}
        p0 = C.particoes_ncsd(self.mm('base'))[0]
        self.relatorio = dict(fornecidas=dict(base=dict(arquivo=self.rom.name, title_id=p0.title_id, produto=p0.codigo_produto)),
                              ausentes=[], avisos=[], erros=[])
        if p0.title_id != ESPERADO['base']['title_id']:
            raise SystemExit(f'{self.rom.name}: Title ID {p0.title_id}, esperado {ESPERADO["base"]["title_id"]}')
        self._dlc = []
        self.caminhos = {}

    def _apps(self, sub):
        """[(índice, Content ID, arquivo .app)] pelo TMD da pasta; sem TMD, erro (não adivinhar pelo nome)."""
        pasta = self.pasta / sub
        if not pasta.exists():
            self.relatorio['ausentes'].append(sub); return []
        tmds = sorted(pasta.rglob('*.tmd'))
        if len(tmds) != 1:
            raise SystemExit(f'{pasta}: {len(tmds)} arquivos .tmd (esperado 1)')
        regs = tmd_conteudos(tmds[0].read_bytes())
        apps = {p.stem.upper().zfill(8): p for p in pasta.rglob('*.app')}
        out = []
        for r in regs:
            if r['id'] in apps:
                out.append((r['indice'], r['id'], apps.pop(r['id'])))
            else:
                self.relatorio['avisos'].append(f'{sub}: conteúdo {r["indice"]} (ID {r["id"]}) ausente')
        if apps:
            self.relatorio['avisos'].append(f'{sub}: {len(apps)} .app fora do TMD ignorados')
        info = tmd_info(tmds[0].read_bytes())
        self.relatorio['fornecidas'][sub] = dict(title_id=info['title_id'], versao_tmd=info['versao'], conteudos=len(out))
        return out

    def itens(self, incluir_sistema=False):
        mm = self.mm('base')
        for n in C.particoes_ncsd(mm):
            rot = {'particao0': 'base', 'particao1': 'base/manual', 'particao7': 'base/sistema'}[n.rotulo]
            if rot == 'base/sistema' and not incluir_sistema:
                continue
            yield from _itens_ncch(n, mm, rot)
        for sub, rotulo in (('update', lambda i: 'update'), ('dlc', lambda i: f'dlc/{i:04d}')):
            for idx, cid, arq in self._apps(sub):
                _, m = C.abrir(arq)
                yield from _itens_ncch(C.ler_ncch(m, 0, rotulo(idx)), m, rotulo(idx))
