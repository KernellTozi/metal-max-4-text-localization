"""As três fontes japonesas originais documentadas e o acesso unificado a todos os arquivos delas.

- base:   cartucho japonês (NCSD), partição 0 (jogo), 1 (manual eletrônico) e 7 (atualização de sistema do cartucho);
- update: Update 1.1 japonês (CIA, conteúdo 0);
- dlc:    DLC do Internet Archive ("Patched DLC Decrypted", 532 conteúdos).
  464 desses conteúdos estão em NCCH de chave fixa e NÃO são decifrados aqui. Para 440 deles o cabeçalho
  (inclusive os hashes do ExeFS e da RomFS em texto claro) é idêntico ao conteúdo de mesmo ID da DLC oficial
  completa (711 conteúdos, todos legíveis), então o conteúdo é lido de lá. Para 24 o patch trocou a RomFS:
  o texto exibido é o do conteúdo oficial de mesmo ID, marcado como 'oficial_substituido_no_archive'.
Os caminhos podem ser trocados por variáveis de ambiente (MM4_ROM_JP, MM4_UPDATE_JP, MM4_DLC_ARCHIVE, MM4_DLC_OFICIAL).
"""
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from . import conteiner as C

ORIG = Path(__file__).resolve().parents[2] / 'originals'
CAMINHOS = {
    'base': Path(os.environ.get('MM4_ROM_JP', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan).3ds')),
    'update': Path(os.environ.get('MM4_UPDATE_JP', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan) (Update v1.1) Decrypted.cia')),
    'dlc': Path(os.environ.get('MM4_DLC_ARCHIVE', ORIG / 'Metal Max 4 - Gekkou no Diva Patched DLC Decrypted.cia')),
    'dlc_oficial': Path(os.environ.get('MM4_DLC_OFICIAL', ORIG / 'Metal Max 4 - Gekkou no Diva (Japan) (DLC) Decrypted.cia')),
}
# Extração da DLC por índice do TMD, preparada a partir do CIA do Archive
PACOTE_DLC = Path(os.environ.get('MM4_DLC_EXTRAIDA', ORIG / 'dlc_romfs'))
HASHES = {   # sha256 dos originais usados nesta documentação
    'base': 'c815bff9d8a41bde58bd98a08c698ea0d7a573c06a59c0d8af1144b8ad5b697f',
    'update': '01ae10fd86cfbdbe9f04b3bfaa4f58b5529f0346ad013d89fc43644d8c6a9c94',
    'dlc': 'ead7ba42356285e318aa88a384cf167704a266520b6d0a06137a5943d4bf2bcf',   # md5 E8170ACA3C459BC505F85BD6A54665D3
    'dlc_oficial': None,
}


@dataclass
class Item:
    origem: str      # 'base', 'base/manual', 'base/sistema', 'update', 'dlc/0012'
    caminho: str     # caminho dentro da RomFS, ou 'exefs/.code' etc.
    leitura: str     # 'claro' | 'oficial_mesmo_id' | 'oficial_substituido_no_archive'
    _mm: object = None
    _off: int = 0
    tamanho: int = 0
    comprimido_blz: bool = False

    def bytes(self) -> bytes:
        b = bytes(self._mm[self._off:self._off + self.tamanho])
        return C.blz_descomprimir(b) if self.comprimido_blz else b


class Fontes:
    """Abre as fontes uma vez (somente leitura) e lista todos os arquivos."""
    def __init__(self):
        self._abertos = {k: C.abrir(p) for k, p in CAMINHOS.items() if p.exists()}

    def mm(self, k): return self._abertos[k][1]

    def itens(self, incluir_sistema=False):
        mm = self.mm('base')
        for n in C.particoes_ncsd(mm):
            rot = {'particao0': 'base', 'particao1': 'base/manual', 'particao7': 'base/sistema'}[n.rotulo]
            if rot == 'base/sistema' and not incluir_sistema: continue
            for a in n.exefs:
                yield Item(rot, a.caminho, 'claro', mm, a.deslocamento, a.tamanho, a.caminho == 'exefs/.code' and n.codigo_comprimido)
            for a in n.romfs:
                yield Item(rot, a.caminho, 'claro', mm, a.deslocamento, a.tamanho)
        if 'update' not in self._abertos:   # opcional
            yield from self.itens_dlc(); return
        mu = self.mm('update')
        for c in C.conteudos_cia(mu):
            n = C.ler_ncch(mu, c['deslocamento'], 'update')
            for a in n.exefs:
                yield Item('update', a.caminho, 'claro', mu, a.deslocamento, a.tamanho, a.caminho == 'exefs/.code' and n.codigo_comprimido)
            for a in n.romfs:
                yield Item('update', a.caminho, 'claro', mu, a.deslocamento, a.tamanho)
        yield from self.itens_dlc()

    def conteudos_dlc(self):
        """[(conteúdo do Archive, fonte, mm, conteúdo lido, modo de leitura)] para os 532 conteúdos."""
        ma = self.mm('dlc')
        mz = self._abertos['dlc_oficial'][1] if 'dlc_oficial' in self._abertos else None
        oficiais = {c['id']: c for c in C.conteudos_cia(mz)} if mz is not None else {}
        out = []
        for c in C.conteudos_cia(ma):
            claro = ma[c['deslocamento'] + 0x18F] & 4
            if claro:
                out.append((c, ma, c, 'claro'))
            elif c['id'] not in oficiais:   # chave fixa sem cópia legível: não há como ler aqui
                out.append((c, None, None, 'cifrado_sem_leitura'))
            else:
                z = oficiais[c['id']]
                ha, hz = ma[c['deslocamento']:c['deslocamento'] + 0x200], mz[z['deslocamento']:z['deslocamento'] + 0x200]
                igual = ha[0x100:0x188] == hz[0x100:0x188] and ha[0x190:0x200] == hz[0x190:0x200]
                out.append((c, mz, z, 'oficial_mesmo_id' if igual else 'oficial_substituido_no_archive'))
        return out

    def itens_dlc(self):
        """Arquivos da DLC do Archive. Usa a extração por índice do pacote BASE_JP_ARCHIVE (feita a partir do próprio
        CIA do Archive, inclusive os conteúdos de chave fixa); sem o pacote, cai no modo que lê a DLC oficial de mesmo ID."""
        if 'dlc' not in self._abertos:   # opcional
            return
        if PACOTE_DLC.exists():
            modos = {c['indice']: modo for c, _, _, modo in self.conteudos_dlc()}
            for d in sorted(p for p in PACOTE_DLC.iterdir() if p.is_dir()):
                idx = int(d.name)
                modo = 'claro' if modos.get(idx) == 'claro' else 'extraido_do_archive'
                for f in sorted(p for p in d.rglob('*') if p.is_file()):
                    yield ItemArquivo(f'dlc/{idx:04d}', f.relative_to(d).as_posix(), modo, f)
            return
        for c, m, lido, modo in self.conteudos_dlc():
            if m is None:
                print(f"aviso: conteúdo {c['indice']} da DLC está cifrado e não foi lido")
                continue
            rot = f"dlc/{c['indice']:04d}"
            n = C.ler_ncch(m, lido['deslocamento'], rot)
            for a in n.exefs:
                yield Item(rot, a.caminho, modo, m, a.deslocamento, a.tamanho)
            for a in n.romfs:
                yield Item(rot, a.caminho, modo, m, a.deslocamento, a.tamanho)


class ItemArquivo(Item):
    """Item lido de um arquivo já extraído em disco."""
    def __init__(self, origem, caminho, leitura, arquivo: Path):
        super().__init__(origem, caminho, leitura, None, 0, arquivo.stat().st_size)
        self._arq = arquivo

    def bytes(self) -> bytes:
        return self._arq.read_bytes()


class FontesMontagem(Fontes):
    """Uma montagem instalada (cartucho .3ds + update e DLC como .app NCCH sem cifra, como o emulador guarda),
    por exemplo uma tradução. Mesmas origens e caminhos da documentação JP, para cruzar por origem + arquivo + chave.
    pasta/  *.3ds | update/00000000.app | dlc/content/00000000/<índice hex>.app (+ .tmd)."""
    def __init__(self, pasta):
        self.pasta = Path(pasta)
        rom = next(self.pasta.glob('*.3ds'))
        self._abertos = {'base': C.abrir(rom)}

    def itens(self, incluir_sistema=False):
        mm = self.mm('base')
        for n in C.particoes_ncsd(mm):
            rot = {'particao0': 'base', 'particao1': 'base/manual', 'particao7': 'base/sistema'}[n.rotulo]
            if rot == 'base/sistema' and not incluir_sistema: continue
            for a in n.exefs:
                yield Item(rot, a.caminho, 'claro', mm, a.deslocamento, a.tamanho, a.caminho == 'exefs/.code' and n.codigo_comprimido)
            for a in n.romfs:
                yield Item(rot, a.caminho, 'claro', mm, a.deslocamento, a.tamanho)
        for orig, arq in [('update', p) for p in sorted((self.pasta / 'update').glob('*.app'))] + \
                         [(f'dlc/{int(p.stem, 16):04d}', p) for p in sorted((self.pasta / 'dlc').rglob('*.app'))]:
            _, m = C.abrir(arq)
            n = C.ler_ncch(m, 0, orig)
            for a in n.exefs:
                yield Item(orig, a.caminho, 'claro', m, a.deslocamento, a.tamanho, a.caminho == 'exefs/.code' and n.codigo_comprimido)
            for a in n.romfs:
                yield Item(orig, a.caminho, 'claro', m, a.deslocamento, a.tamanho)