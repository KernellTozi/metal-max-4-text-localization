"""Códigos de controle do MM4: análise estrutural (em árvore) e conferência de uma tradução contra o original.

Gramática (tirada do censo de todos os textos, data/codigos_controle.tsv):
- falante:      $!?(CHAVE) $!!(CHAVE)        CHAVE = nome original em japonês; o jogo procura o CRC32 dele em
                                             xls/data/name_npc.arr. A chave NUNCA se traduz.
- escolha:      $WSA(a,b,…) $WSB(a,b,…) $WSA1(…) $WSB1(…)   opções traduzíveis; o número de opções é fixo.
- condição:     $?s(masc,fem) $?m(x,) $?r(a,b)               ramos traduzíveis; o número de ramos é fixo
                                                             ($?m tem o segundo ramo vazio).
- espera/janela: $WP $WW $WC $WZ $WQ $WT $WO $WS $WV<n> @w<n> @k @kgsup
- substituição: $_<X> (X = 0–9 ou letra, com sufixo G ou t em alguns), $n<p|u|t|g><n>, $nu4vs, $B<X>
- printf (executável): %d %s %u %x %% …
- página: NUL (\\0) separa páginas/opções de um mesmo grupo; quebra de linha: \\n (\\r\\n em alguns arquivos).

Escolhas e condições são analisadas em ÁRVORE: cada argumento (ramo/opção) é analisado de novo, com os códigos que
tem dentro (substituições, condições aninhadas, esperas, marcadores desconhecidos). Assim a conferência enxerga
`$?s(Olá $_0,Olá $_1)` → `$?s(Olá,Olá)` (variáveis removidas dos ramos) e `$?s($_0,$_1)` → `$?s($_1,$_0)`
(variáveis trocadas de ramo: o jogo escolhe o ramo, então trocar o que cada ramo contém troca o sentido).
"""
from __future__ import annotations
import re
from collections import Counter
from dataclasses import dataclass, field

ARG = r'[^()\r\n\x00]*'
COMPOSTOS = [
    ('falante', re.compile(r'\$![?!]\(')),
    ('escolha', re.compile(r'\$WS[AB]1?\(')),
    ('condicao', re.compile(r'\$\?[smr]\(')),
]
SIMPLES = [
    ('espera', r'\$WV\d+|\$W[PWCZQTOS]|@w\d+|@kgsup|@k'),
    ('substituicao', r'\$_(?:[0-9][Gt]?|[A-Z]G?)|\$nu4vs|\$n[putg]\d*|\$B[A-Z]'),
    ('printf', r'%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?(?:hh|h|ll|l)?[diouxXcsfp%]'),
    ('pagina', r'\x00'),
    ('linha', r'\r\n|\n'),
]
TOKEN = re.compile('|'.join(f'(?P<{n}>{p})' for n, p in SIMPLES))
CABECA = re.compile('|'.join(f'(?P<{n}>{p.pattern})' for n, p in COMPOSTOS))
SOLTO = re.compile(r'[$@][A-Za-z_!?]')   # $ ou @ que não formou código conhecido


@dataclass
class Codigo:
    tipo: str
    texto: str
    pos: int
    ramos: list = field(default_factory=list)        # escolhas/condições: [[Codigo] por argumento]
    ramos_texto: list = field(default_factory=list)  # o texto de cada argumento
    _cobertos: list = field(default_factory=list, repr=False)

    @property
    def forma(self):
        """Forma estrutural: o que não pode mudar. Escolhas e condições: comando + número de argumentos."""
        if self.tipo in ('escolha', 'condicao'):
            cab = self.texto[:self.texto.index('(')]
            return f'{cab}({self.argumentos()}args)'
        return self.texto

    def argumentos(self):
        return len(self.ramos_texto) if self.ramos_texto else 1


def _fechar(texto: str, ini: int):
    """Posição do ')' que fecha o '(' em texto[ini-1]; separa os argumentos de nível 0. None se não fecha antes de
    uma quebra de página/linha (então não é código)."""
    nivel, args, a = 0, [], ini
    for i in range(ini, len(texto)):
        ch = texto[i]
        if ch in '\r\n\x00':
            return None
        if ch == '(':
            nivel += 1
        elif ch == ')':
            if nivel == 0:
                args.append((a, i))
                return i, args
            nivel -= 1
        elif ch == ',' and nivel == 0:
            args.append((a, i)); a = i + 1
    return None


def _analisar(texto: str, ini: int, fim: int, cobertos: list) -> list[Codigo]:
    out, i = [], ini
    while i < fim:
        m = CABECA.match(texto, i)
        if m and m.end() <= fim:
            r = _fechar(texto, m.end())
            if r and r[0] < fim:
                fecha, args = r
                c = Codigo(m.lastgroup, texto[i:fecha + 1], i)
                cobertos.append((i, m.end()))           # cabeça e '('
                cobertos.append((fecha, fecha + 1))
                for a, z in args:
                    if z < fecha:
                        cobertos.append((z, z + 1))     # vírgulas
                    c.ramos_texto.append(texto[a:z])
                    # falante: a chave é um nome (texto puro), não se analisa por dentro
                    c.ramos.append([] if c.tipo == 'falante' else _analisar(texto, a, z, cobertos))
                if c.tipo == 'falante':
                    cobertos.append((m.end(), fecha))
                out.append(c)
                i = fecha + 1
                continue
        m = TOKEN.match(texto, i)
        if m and m.end() <= fim:
            out.append(Codigo(m.lastgroup, m.group(), i))
            cobertos.append((i, m.end()))
            i = m.end()
            continue
        i += 1
    return out


def analisar(texto: str) -> list[Codigo]:
    """Códigos do nível de cima, na ordem; escolhas e condições trazem `ramos` (os códigos de cada argumento)."""
    return _analisar(texto, 0, len(texto), [])


def todos(cs: list[Codigo]) -> list[Codigo]:
    """A árvore achatada (cada código, depois os de dentro dos seus ramos)."""
    out = []
    for c in cs:
        out.append(c)
        for r in c.ramos:
            out += todos(r)
    return out


def soltos(texto: str, todos=False) -> list[str]:
    """Pedaços com $ ou @ que não são código conhecido (erro de digitação provável), também dentro dos argumentos de
    escolhas e condições. Com todos=True, conta qualquer $ ou @ fora de código (inclusive '100$' ou '@' sozinho),
    não só os seguidos de letra."""
    cob = []
    _analisar(texto, 0, len(texto), cob)
    cobertos = set()
    for a, z in cob:
        cobertos.update(range(a, z))
    padrao = re.compile(r'[$@]') if todos else SOLTO
    return [texto[m.start():m.start() + 6] for m in padrao.finditer(texto) if m.start() not in cobertos]


@dataclass
class Problema:
    nivel: str      # 'erro' (impede a montagem) | 'aviso'
    mensagem: str


def _paginas(cs: list[Codigo]) -> list[list[Codigo]]:
    pgs = [[]]
    for c in cs:
        if c.tipo == 'pagina':
            pgs.append([])
        else:
            pgs[-1].append(c)
    return pgs


def _ramo(cs: list[Codigo]):
    """O que um argumento de escolha/condição contém e não pode mudar: substituições (conjunto), esperas e printf
    (sequência) e os compostos aninhados com os seus ramos."""
    return (tuple(sorted(c.texto for c in cs if c.tipo == 'substituicao')),
            tuple(c.texto for c in cs if c.tipo in ('espera', 'printf', 'falante')),
            tuple((c.forma, tuple(_ramo(r) for r in c.ramos)) for c in cs if c.tipo in ('escolha', 'condicao')),
            sum(c.tipo == 'pagina' for c in cs))


def _txt_ramo(r):
    subs, seq, comp, pg = r
    partes = list(subs) + list(seq) + [f for f, _ in comp]
    return ' '.join(partes) or '(nada)'


def conferir(original: str, traducao: str, *, permitir_quebras=True) -> list[Problema]:
    """Compara a estrutura dos códigos. Regras:
    - páginas (NUL): mesmo número;
    - falantes: mesmas chaves, na mesma ordem e na mesma página;
    - escolhas e condições: mesmos comandos, mesmo número de argumentos, mesma ordem, na mesma página; cada argumento
      mantém o que contém (substituições, esperas, printf e compostos aninhados; as palavras são livres);
    - esperas e printf: mesma sequência, na mesma página; esperas, falantes e escolhas mantêm a ordem entre si;
    - substituições fora de escolhas/condições: o mesmo conjunto em cada página (ordem diferente vira aviso: não está
      provado que o jogo aceite);
    - quebras de linha: livres dentro da página (com permitir_quebras), senão iguais;
    - $ ou @ solto que não forma código, também dentro de argumentos: erro (os que já existem no original, como '@'
      nos créditos, podem ficar)."""
    p = []
    a, b = analisar(original), analisar(traducao)
    pa, pb = _paginas(a), _paginas(b)
    if len(pa) != len(pb):
        p.append(Problema('erro', f'páginas: {len(pa)} no original, {len(pb)} na tradução'))

    def seq(pgs, tipos):
        return [c.forma for pg in pgs for c in pg if c.tipo in tipos]

    def por_pag(pgs, tipos):
        return [[c.forma for c in pg if c.tipo in tipos] for pg in pgs]

    for tipos, nome in ((('falante',), 'falantes'), (('escolha', 'condicao'), 'escolhas/condições'),
                        (('espera',), 'esperas'), (('printf',), 'formatos printf')):
        sa, sb = seq(pa, tipos), seq(pb, tipos)
        if sa != sb:
            p.append(Problema('erro', f'{nome} diferentes: {sa} → {sb}'))
        elif len(pa) == len(pb) and por_pag(pa, tipos) != por_pag(pb, tipos):
            p.append(Problema('erro', f'{nome}: um código mudou de página'))
    # ordem relativa entre janela/espera, falante e escolha na página (a escolha abre a janela de opções)
    if len(pa) == len(pb) and not p:
        if por_pag(pa, ('espera', 'falante', 'escolha')) != por_pag(pb, ('espera', 'falante', 'escolha')):
            p.append(Problema('erro', 'esperas, falantes e escolhas trocaram de ordem na página: '
                                      f'{por_pag(pa, ("espera", "falante", "escolha"))} → '
                                      f'{por_pag(pb, ("espera", "falante", "escolha"))}'))
    # conteúdo de cada ramo/opção
    ca = [c for pg in pa for c in pg if c.tipo in ('escolha', 'condicao')]
    cb = [c for pg in pb for c in pg if c.tipo in ('escolha', 'condicao')]
    if [c.forma for c in ca] == [c.forma for c in cb]:
        for x, y in zip(ca, cb):
            for n, (ra, rb) in enumerate(zip(x.ramos, y.ramos), 1):
                if _ramo(ra) != _ramo(rb):
                    p.append(Problema('erro', f'{x.forma}: o argumento {n} mudou o que contém '
                                              f'({_txt_ramo(_ramo(ra))} → {_txt_ramo(_ramo(rb))}); só as palavras são livres'))
    # substituições do nível de cima
    sa, sb = seq(pa, ('substituicao',)), seq(pb, ('substituicao',))
    if sorted(sa) != sorted(sb):
        p.append(Problema('erro', f'substituições diferentes: {sa} → {sb}'))
    elif len(pa) == len(pb) and [Counter(x) for x in por_pag(pa, ('substituicao',))] != \
            [Counter(x) for x in por_pag(pb, ('substituicao',))]:
        p.append(Problema('erro', 'uma substituição mudou de página'))
    elif sa != sb:
        p.append(Problema('aviso', f'substituições em outra ordem: {sa} → {sb} (não provado que o jogo aceite)'))
    if not permitir_quebras and seq(pa, ('linha',)) != seq(pb, ('linha',)):
        p.append(Problema('erro', 'quebras de linha diferentes'))
    s = soltos(traducao)
    if s and len(s) > len(soltos(original)):
        p.append(Problema('erro', f'$ ou @ que não forma código conhecido: {s}'))
    elif len(soltos(traducao, True)) > len(soltos(original, True)):
        # o original pode ter $ ou @ literais (créditos: '@'); a tradução não pode ganhar novos: o jogo os lê como código
        p.append(Problema('erro', f'$ ou @ a mais fora de código: {soltos(traducao, True)}'))
    if '\r\n' in original and '\n' in traducao.replace('\r\n', ''):
        p.append(Problema('aviso', 'o original usa \\r\\n e a tradução tem \\n sozinho'))
    return p


def erros(original, traducao, **kw):
    return [x.mensagem for x in conferir(original, traducao, **kw) if x.nivel == 'erro']
