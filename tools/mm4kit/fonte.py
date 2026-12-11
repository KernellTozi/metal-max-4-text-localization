"""BCFNT (CFNT versão 3, 3DS): ler, extrair glifos, medir texto, redesenhar e acrescentar glifos. Só biblioteca padrão.

Estrutura (little-endian): cabeçalho CFNT (0x14) -> FINF (métricas gerais e ponteiros) -> TGLP (folhas de glifos)
-> cadeia de CWDH (larguras: esquerda, largura do desenho, avanço) -> cadeia de CMAP (código -> índice do glifo,
modos 0 direto, 1 tabela, 2 varredura). Os ponteiros apontam para o conteúdo da seção (8 bytes depois do nome).

Folhas: formato 11 (A4, 4 bits de alfa) ou 8 (A8), em blocos 8x8 com ordem Morton. Cada célula tem 1 pixel de borda
(passo = célula + 1); o glifo começa em (1, 1) da célula. Outros formatos de folha são recusados com mensagem.

Acrescentar glifos (método provado na tradução PT-BR do Metal Max 4, generalizado):
  1. folhas NOVAS depois da última: nenhum glifo existente muda de índice nem de pixel;
  2. uma seção CWDH nova no fim, ligada à última;
  3. se a última CMAP é uma varredura de 0x0000-0xFFFF, ela recebe os códigos novos; senão, uma CMAP de varredura
     nova é acrescentada. Em qualquer caso o código novo não pode cair na faixa de outra CMAP (o jogo para na
     primeira faixa que contém o código);
  4. os ponteiros das seções que vêm depois das folhas são corrigidos;
  5. o arquivo novo é lido de novo e conferido: mapa e larguras antigas iguais, folhas antigas byte a byte iguais,
     glifos novos com os pixels pedidos (depois da quantização para 4 bits).

Os glifos vêm de quem usa o kit (bitmap de alfa 0-255 do tamanho da célula, ou PNG). O kit não desenha letras nem
traz fontes. medir()/largura_linhas() usam o CWDH: largura em pixels, não em bytes.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

FORMATOS_FOLHA = {11: ('A4', 4), 8: ('A8', 8)}


class ErroFonte(ValueError):
    pass


def _exigir(cond, msg):
    if not cond:
        raise ErroFonte(msg)


def _u16(d, o): return struct.unpack_from('<H', d, o)[0]
def _u32(d, o): return struct.unpack_from('<I', d, o)[0]
def _alinhar(n, a=4): return (n + a - 1) // a * a


def _cadeia(d, ponteiro, nome, pos_prox):
    vistos = set()
    while ponteiro:
        ini = ponteiro - 8
        _exigir(ini >= 0x14 and ini + pos_prox + 4 <= len(d) and ini not in vistos and d[ini:ini + 4] == nome,
                f'cadeia {nome.decode()} inválida em 0x{ini:X}')
        vistos.add(ini)
        fim = ini + _u32(d, ini + 4)
        _exigir(ini + pos_prox + 4 <= fim <= len(d), f'tamanho da seção {nome.decode()} em 0x{ini:X} inválido')
        yield ini, fim
        ponteiro = _u32(d, ini + pos_prox)


def _morton(x, y):
    return sum((((x >> b) & 1) << (2 * b)) | (((y >> b) & 1) << (2 * b + 1)) for b in range(3))


@dataclass
class Glifo:
    indice: int
    esquerda: int      # deslocamento do desenho em relação ao cursor (pode ser negativo)
    largura: int       # largura do desenho usada
    avanco: int        # quanto o cursor anda
    alfa: bytes        # célula inteira, linha a linha, 0-255


@dataclass
class NovoGlifo:
    alfa: bytes        # célula inteira (largura x altura da célula), 0-255
    esquerda: int = 0
    largura: int | None = None   # None = até a última coluna com tinta
    avanco: int | None = None    # None = largura + 1


class Fonte:
    def __init__(self, dados: bytes):
        d = self.dados = bytes(dados)
        _exigir(len(d) >= 0x14 + 0x20 and d[:4] in (b'CFNT', b'CFNU'), 'não é um BCFNT (CFNT)')
        _exigir(d[4:6] == b'\xff\xfe', 'só BCFNT little-endian (3DS)')
        _exigir(_u16(d, 6) == 0x14 and d[11] == 3, f'versão {d[11]} não suportada (só CFNT versão 3)')
        _exigir(_u32(d, 12) == len(d), 'tamanho do arquivo não bate com o cabeçalho (cortado?)')
        self.blocos = _u16(d, 16)
        f = self.finf = 0x14
        _exigir(d[f:f + 4] == b'FINF', 'seção FINF ausente')
        self.tipo, self.altura_linha = d[f + 8], d[f + 9]
        self.indice_alternativo = _u16(d, f + 10)
        self.largura_padrao = struct.unpack_from('<bBB', d, f + 12)
        self.codificacao = d[f + 15]
        _exigir(self.codificacao == 1, f'codificação {self.codificacao}: só UTF-16 (1) é suportada')
        self.altura, self.largura_max_fonte, self.ascendente = d[f + 28], d[f + 29], d[f + 30]
        t = self.tglp = _u32(d, f + 16) - 8
        _exigir(0 <= t < len(d) and d[t:t + 4] == b'TGLP', 'seção TGLP inválida')
        self.cel_l, self.cel_a, self.linha_base, self.largura_max = d[t + 8:t + 12]
        (self.tam_folha, self.folhas, self.formato, self.colunas, self.linhas, self.folha_l, self.folha_a,
         self.inicio_folhas) = struct.unpack_from('<I6HI', d, t + 12)
        _exigir(self.formato in FORMATOS_FOLHA,
                f'formato de folha {self.formato} não suportado (só A4=11 e A8=8; ver docs/FONTS_AND_GRAPHICS.md)')
        self.bpp = FORMATOS_FOLHA[self.formato][1]
        self.fim_folhas = self.inicio_folhas + self.tam_folha * self.folhas
        self.capacidade = self.colunas * self.linhas
        _exigir(self.folha_l % 8 == 0 and self.folha_a % 8 == 0 and self.capacidade > 0
                and self.tam_folha == self.folha_l * self.folha_a * self.bpp // 8
                and self.fim_folhas <= t + _u32(d, t + 4) <= len(d)
                and self.colunas * (self.cel_l + 1) <= self.folha_l
                and self.linhas * (self.cel_a + 1) <= self.folha_a, 'geometria das folhas não suportada')
        self.secoes_cwdh = list(_cadeia(d, _u32(d, f + 20), b'CWDH', 12))
        self.secoes_cmap = list(_cadeia(d, _u32(d, f + 24), b'CMAP', 16))
        self.larguras, self.mapa, self.faixas = {}, {}, []
        for ini, fim in self.secoes_cwdh:
            a, b = struct.unpack_from('<HH', d, ini + 8)
            _exigir(a <= b and ini + 16 + (b - a + 1) * 3 <= fim, f'CWDH em 0x{ini:X} com faixa inválida')
            for g in range(a, b + 1):
                _exigir(g not in self.larguras, f'glifo {g} com duas larguras (CWDH sobrepostos)')
                self.larguras[g] = struct.unpack_from('<bBB', d, ini + 16 + (g - a) * 3)
        for ini, fim in self.secoes_cmap:
            a, b, modo = struct.unpack_from('<HHH', d, ini + 8)
            p = ini + 20
            _exigir(a <= b and p + 2 <= fim, f'CMAP em 0x{ini:X} com faixa inválida')
            if modo == 0:
                primeiro = _u16(d, p)
                pares = [(c, primeiro + c - a) for c in range(a, b + 1)]
            elif modo == 1:
                _exigir(p + 2 * (b - a + 1) <= fim, f'CMAP em 0x{ini:X} curta')
                pares = [(c, _u16(d, p + 2 * (c - a))) for c in range(a, b + 1)]
            else:
                _exigir(modo == 2, f'CMAP em 0x{ini:X} com modo {modo} desconhecido')
                n = _u16(d, p)
                _exigir(p + 2 + 4 * n <= fim, f'CMAP em 0x{ini:X} curta')
                pares = list(struct.iter_unpack('<HH', d[p + 2:p + 2 + 4 * n]))
            self.faixas.append((a, b, modo, ini, fim))
            for c, g in pares:
                if g == 0xFFFF:
                    continue
                _exigir(a <= c <= b and c not in self.mapa and g in self.larguras and g < self.total_glifos,
                        f'CMAP: código U+{c:04X} -> glifo {g} inválido ou repetido')
                self.mapa[c] = g

    @property
    def total_glifos(self):
        return self.folhas * self.capacidade

    # ---- leitura ----
    def _posicao(self, g, x, y):
        folha, cel = divmod(g, self.capacidade)
        lin, col = divmod(cel, self.colunas)
        x += 1 + col * (self.cel_l + 1)
        y += 1 + lin * (self.cel_a + 1)
        px = ((y // 8) * (self.folha_l // 8) + x // 8) * 64 + _morton(x & 7, y & 7)
        base = self.inicio_folhas + folha * self.tam_folha
        if self.bpp == 8:
            return base + px, None
        return base + px // 2, 4 * (px % 2)

    def _ler_pixel(self, d, g, x, y):
        o, s = self._posicao(g, x, y)
        return d[o] if s is None else ((d[o] >> s) & 15) * 17

    def glifo(self, codigo_ou_indice) -> Glifo:
        """Por caractere ('A') ou por índice (int)."""
        g = self.mapa.get(ord(codigo_ou_indice)) if isinstance(codigo_ou_indice, str) else codigo_ou_indice
        _exigir(g is not None and 0 <= g < self.total_glifos, f'glifo {codigo_ou_indice!r} não existe nesta fonte')
        e, l, a = self.larguras.get(g, self.largura_padrao)
        alfa = bytes(self._ler_pixel(self.dados, g, x, y) for y in range(self.cel_a) for x in range(self.cel_l))
        return Glifo(g, e, l, a, alfa)

    def caracteres(self) -> str:
        return ''.join(chr(c) for c in sorted(self.mapa))

    def info(self) -> dict:
        return dict(versao=3, celula=[self.cel_l, self.cel_a], linha_base=self.linha_base, altura_linha=self.altura_linha,
                    folhas=self.folhas, folha=[self.folha_l, self.folha_a], formato=FORMATOS_FOLHA[self.formato][0],
                    glifos_mapeados=len(self.mapa), capacidade=self.total_glifos, cwdh=len(self.secoes_cwdh),
                    cmap=[dict(faixa=f'{a:04X}-{b:04X}', modo=m) for a, b, m, _, _ in self.faixas],
                    largura_padrao=list(self.largura_padrao), indice_alternativo=self.indice_alternativo)

    # ---- medidas ----
    def avanco(self, ch: str) -> tuple[int, bool]:
        """(avanço em pixels, existe na fonte). Caractere ausente: o jogo desenha o glifo alternativo."""
        g = self.mapa.get(ord(ch))
        if g is None:
            return self.larguras.get(self.indice_alternativo, self.largura_padrao)[2], False
        return self.larguras[g][2], True

    def largura_linhas(self, texto: str) -> list[int]:
        """Largura em pixels de cada linha (quebra em \\n). Sem códigos de controle: tire-os antes (larguras_texto)."""
        return [sum(self.avanco(c)[0] for c in linha if c != '\r') for linha in texto.split('\n')]

    def medir(self, texto: str) -> int:
        return max(self.largura_linhas(texto))

    def faltando(self, texto: str) -> list[str]:
        return sorted({c for c in texto if c not in '\n\r' and ord(c) not in self.mapa})

    # ---- escrita ----
    def _gravar_glifo(self, out: bytearray, g: int, alfa: bytes):
        _exigir(len(alfa) == self.cel_l * self.cel_a,
                f'bitmap com {len(alfa)} pixels; a célula tem {self.cel_l}x{self.cel_a} = {self.cel_l * self.cel_a}')
        for y in range(self.cel_a):
            for x in range(self.cel_l):
                o, s = self._posicao(g, x, y)
                v = alfa[y * self.cel_l + x]
                if s is None:
                    out[o] = v
                else:
                    out[o] = (out[o] & ~(15 << s) & 0xFF) | (((v + 8) // 17) << s)

    def _metricas(self, n: NovoGlifo):
        _exigir(len(n.alfa) == self.cel_l * self.cel_a,
                f'bitmap com {len(n.alfa)} pixels; a célula tem {self.cel_l}x{self.cel_a} = {self.cel_l * self.cel_a}')
        larg = n.largura
        if larg is None:
            cols = [x for x in range(self.cel_l) if any(n.alfa[y * self.cel_l + x] for y in range(self.cel_a))]
            larg = (max(cols) + 1) if cols else 0
        av = n.avanco if n.avanco is not None else larg + 1
        _exigir(-128 <= n.esquerda <= 127 and 0 <= larg <= min(255, self.cel_l) and 0 <= av <= 255,
                f'métricas fora do limite: esquerda {n.esquerda}, largura {larg} (célula {self.cel_l}), avanço {av}')
        return n.esquerda, larg, av

    def quantizado(self, alfa: bytes) -> bytes:
        """Como o bitmap fica depois de gravado (A4 guarda 16 níveis)."""
        return bytes(alfa) if self.bpp == 8 else bytes(((v + 8) // 17) * 17 for v in alfa)

    def redesenhar(self, novos: dict) -> bytes:
        """Troca o desenho (e as métricas) de glifos que já existem, sem mudar índices nem o tamanho do arquivo.
        novos: {caractere ou índice: NovoGlifo}."""
        out = bytearray(self.dados)
        for chave, n in novos.items():
            g = self.mapa.get(ord(chave)) if isinstance(chave, str) else chave
            _exigir(g is not None and g in self.larguras, f'{chave!r} não existe nesta fonte (use acrescentar)')
            self._gravar_glifo(out, g, n.alfa)
            for ini, _ in self.secoes_cwdh:
                a, b = struct.unpack_from('<HH', out, ini + 8)
                if a <= g <= b:
                    struct.pack_into('<bBB', out, ini + 16 + (g - a) * 3, *self._metricas(n))
        nova = Fonte(bytes(out))
        _exigir(nova.mapa == self.mapa, 'conferência: o mapa mudou')
        for chave, n in novos.items():
            gl = nova.glifo(chave)
            _exigir(gl.alfa == self.quantizado(n.alfa), f'conferência: o glifo {chave!r} não foi gravado como pedido')
        return bytes(out)

    def acrescentar(self, novos: dict) -> tuple[bytes, dict]:
        """Acrescenta caracteres novos. novos: {caractere: NovoGlifo}. Devolve (arquivo novo, {caractere: índice})."""
        cods = sorted(ord(c) for c in novos)
        ja = [chr(c) for c in cods if c in self.mapa]
        _exigir(not ja, f'já existem nesta fonte (use redesenhar): {"".join(ja)}')
        if not cods:
            return self.dados, {}
        _exigir(all(0x20 <= c < 0xFFFF for c in cods), 'só caracteres imprimíveis do plano básico (U+0020-U+FFFE)')
        _exigir(self.secoes_cwdh and self.secoes_cmap, 'a fonte não tem CWDH ou CMAP')
        primeiro = self.total_glifos
        novas_folhas = (len(cods) + self.capacidade - 1) // self.capacidade
        _exigir(primeiro + len(cods) < 0xFFFF and self.folhas + novas_folhas <= 0xFFFF, 'índice de glifo passaria de 16 bits')
        ult = self.faixas[-1]
        estender = ult[2] == 2 and ult[0] == 0 and ult[1] == 0xFFFF
        for a, b, _m, ini, _f in self.faixas:
            if estender and ini == ult[3]:
                continue
            dentro = [chr(c) for c in cods if a <= c <= b]
            _exigir(not dentro, f'os códigos {"".join(dentro)!r} caem na faixa {a:04X}-{b:04X} de outra CMAP; '
                                'o jogo pararia nela e não acharia o glifo novo')
        mapa_novo = {c: primeiro + i for i, c in enumerate(cods)}
        d = self.dados
        crescimento = self.tam_folha * novas_folhas
        edicoes = [(self.fim_folhas, self.fim_folhas, bytes(crescimento))]   # (início, fim, bytes novos)

        def cmap_varredura(pares, a, b, ini_antigo=None):
            tam = _alinhar(22 + 4 * len(pares))
            reservado = _u16(d, ini_antigo + 14) if ini_antigo is not None else 0
            s = struct.pack('<4sIHHHHIH', b'CMAP', tam, a, b, 2, reservado, 0, len(pares))
            s += b''.join(struct.pack('<HH', c, g) for c, g in pares)
            return s + bytes(tam - len(s))

        if estender:
            _, _, _, ini, fim = ult
            n = _u16(d, ini + 20)
            pares = sorted(list(struct.iter_unpack('<HH', d[ini + 22:ini + 22 + 4 * n])) + list(mapa_novo.items()))
            edicoes.append((ini, fim, cmap_varredura(pares, 0, 0xFFFF, ini)))
        edicoes.sort()

        def desloc(o):
            return o + sum(len(nv) - (f - i) for i, f, nv in edicoes if (o >= i if i == f else o >= f))

        out = bytearray()
        pos = 0
        for i, f, nv in edicoes:
            out += d[pos:i] + nv
            pos = f
        out += d[pos:]
        ponteiros = [self.finf + 16, self.finf + 20, self.finf + 24]
        ponteiros += [ini + 12 for ini, _ in self.secoes_cwdh] + [ini + 16 for ini, _ in self.secoes_cmap]
        for p in ponteiros:
            v = _u32(d, p)
            if v:
                struct.pack_into('<I', out, desloc(p), desloc(v - 8) + 8)
        t = self.tglp
        struct.pack_into('<I', out, t + 4, _u32(d, t + 4) + crescimento)
        struct.pack_into('<H', out, t + 16, self.folhas + novas_folhas)
        blocos_novos = 1
        out += bytes(_alinhar(len(out)) - len(out))
        if not estender:
            ini_c = len(out)
            out += cmap_varredura(sorted(mapa_novo.items()), cods[0], cods[-1])
            struct.pack_into('<I', out, desloc(self.secoes_cmap[-1][0]) + 16, ini_c + 8)
            blocos_novos += 1
        metricas = [self._metricas(novos[chr(c)]) for c in cods]
        tabela = b''.join(struct.pack('<bBB', *m) for m in metricas)
        ini_w = len(out)
        tam_w = _alinhar(16 + len(tabela))
        out += struct.pack('<4sIHHI', b'CWDH', tam_w, primeiro, primeiro + len(cods) - 1, 0) + tabela
        out += bytes(tam_w - 16 - len(tabela))
        struct.pack_into('<I', out, desloc(self.secoes_cwdh[-1][0]) + 12, ini_w + 8)
        struct.pack_into('<I', out, 12, len(out))
        struct.pack_into('<H', out, 16, self.blocos + blocos_novos)
        tmp = Fonte(bytes(out))   # geometria nova, para gravar os pixels
        for c, g in mapa_novo.items():
            tmp._gravar_glifo(out, g, novos[chr(c)].alfa)
        out = bytes(out)
        self._conferir_acrescimo(out, mapa_novo, novos, metricas)
        return out, {chr(c): g for c, g in mapa_novo.items()}

    def _conferir_acrescimo(self, out, mapa_novo, novos, metricas):
        nova = Fonte(out)
        _exigir(all(nova.mapa.get(c) == g for c, g in self.mapa.items()), 'conferência: um código antigo mudou de glifo')
        _exigir(all(nova.larguras.get(g) == w for g, w in self.larguras.items()), 'conferência: uma largura antiga mudou')
        _exigir(out[self.inicio_folhas:self.fim_folhas] == self.dados[self.inicio_folhas:self.fim_folhas],
                'conferência: as folhas antigas mudaram')
        for (c, g), m in zip(sorted(mapa_novo.items()), metricas):
            _exigir(nova.mapa.get(c) == g and nova.larguras.get(g) == m, f'conferência: U+{c:04X} mal mapeado')
            _exigir(nova.glifo(g).alfa == self.quantizado(novos[chr(c)].alfa), f'conferência: pixels de U+{c:04X}')


# ---- PNG (opcional, sem Pillow) ----
def glifo_png(fonte: Fonte, chave, caminho):
    """Grava o glifo como PNG RGBA (branco com o alfa do glifo)."""
    from . import png
    g = fonte.glifo(chave)
    png.write_rgba(caminho, fonte.cel_l, fonte.cel_a, [(255, 255, 255, a) for a in g.alfa])


def novo_glifo_png(fonte: Fonte, caminho, esquerda=0, largura=None, avanco=None) -> NovoGlifo:
    """Lê um PNG do tamanho da célula. Usa o canal alfa; sem transparência nenhuma, usa o brilho (branco = tinta)."""
    from . import png
    im = png.read(caminho)
    _exigir((im.width, im.height) == (fonte.cel_l, fonte.cel_a),
            f'{caminho}: {im.width}x{im.height}, a célula desta fonte é {fonte.cel_l}x{fonte.cel_a}')
    if any(a != 255 for *_, a in im.rgba):
        alfa = bytes(a for *_, a in im.rgba)
    else:
        alfa = bytes((r * 299 + g * 587 + b * 114) // 1000 for r, g, b, _ in im.rgba)
    return NovoGlifo(alfa, esquerda, largura, avanco)


def larguras_texto(fonte: Fonte, texto: str) -> dict:
    """Largura em pixels de cada linha de um texto do jogo (linhas = \\n e fim de página).
    - códigos de controle não ocupam largura; condição ($?s(...)): conta o ramo mais largo; escolha ($WSA(...)):
      cada opção vira uma linha;
    - linhas com substituição (nome, número, printf) ficam em 'com_substituicao': a largura delas é uma estimativa por
      baixo, porque o valor só existe no jogo."""
    from . import codigos as K
    linhas, subst, faltando = [], set(), set()

    def medir(trecho):
        faltando.update(fonte.faltando(trecho))
        return sum(fonte.avanco(ch)[0] for ch in trecho if ch not in '\r\n')

    def andar(t, atual):
        ultimo = 0
        for c in K.analisar(t):
            atual += medir(t[ultimo:c.pos])
            ultimo = c.pos + len(c.texto)
            if c.tipo in ('linha', 'pagina'):
                linhas.append(atual)
                atual = 0
            elif c.tipo in ('substituicao', 'printf'):
                subst.add(len(linhas))
            elif c.tipo == 'condicao':
                larguras = []
                for r in c.ramos_texto:
                    n0 = len(linhas)
                    larguras.append(andar(r, 0))
                    if len(linhas) > n0:   # ramo com quebra de linha: guarda as linhas dele
                        larguras[-1] = max(larguras[-1], *linhas[n0:])
                        del linhas[n0:]
                atual += max(larguras, default=0)
            elif c.tipo == 'escolha':
                for r in c.ramos_texto:
                    linhas.append(andar(r, 0))
        return atual + medir(t[ultimo:])

    fim = andar(texto, 0)
    if fim or not linhas:
        linhas.append(fim)
    return dict(linhas=linhas, maior=max(linhas), com_substituicao=sorted(subst), faltando=sorted(faltando))
