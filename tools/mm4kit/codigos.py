"""Códigos de controle do MM4: análise estrutural e conferência de uma tradução contra o original.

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
"""
from __future__ import annotations
import re
from dataclasses import dataclass

ARG = r'[^()\r\n\x00]*'
PADROES = [
    ('falante', r'\$![?!]\(' + ARG + r'\)'),
    ('escolha', r'\$WS[AB]1?\(' + ARG + r'\)'),
    ('condicao', r'\$\?[smr]\((?:[^()\r\n\x00]|\$\?[smr]\([^()\r\n\x00]*\))*\)'),
    ('espera', r'\$WV\d+|\$W[PWCZQTOS]|@w\d+|@kgsup|@k'),
    ('substituicao', r'\$_(?:[0-9][Gt]?|[A-Z]G?)|\$nu4vs|\$n[putg]\d*|\$B[A-Z]'),
    ('printf', r'%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?(?:hh|h|ll|l)?[diouxXcsfp%]'),
    ('pagina', r'\x00'),
    ('linha', r'\r\n|\n'),
]
TOKEN = re.compile('|'.join(f'(?P<{n}>{p})' for n, p in PADROES))
SOLTO = re.compile(r'[$@][A-Za-z_!?]')   # $ ou @ que não formou código conhecido


@dataclass
class Codigo:
    tipo: str
    texto: str
    pos: int

    @property
    def forma(self):
        """Forma estrutural: o que não pode mudar. Escolhas e condições: comando + número de argumentos."""
        if self.tipo in ('escolha', 'condicao'):
            cab = self.texto[:self.texto.index('(')]
            return f'{cab}({self.argumentos()}args)'
        return self.texto

    def argumentos(self):
        dentro = self.texto[self.texto.index('(') + 1:-1]
        nivel, n = 0, 1
        for ch in dentro:
            nivel += ch == '('
            nivel -= ch == ')'
            n += ch == ',' and nivel == 0
        return n


def analisar(texto: str) -> list[Codigo]:
    return [Codigo(m.lastgroup, m.group(), m.start()) for m in TOKEN.finditer(texto)]


def soltos(texto: str, todos=False) -> list[str]:
    """Pedaços com $ ou @ que não são código conhecido (erro de digitação provável). Com todos=True, conta qualquer
    $ ou @ fora de código (inclusive '100$' ou '@' sozinho), não só os seguidos de letra."""
    cobertos = set()
    for m in TOKEN.finditer(texto):
        cobertos.update(range(m.start(), m.end()))
    padrao = re.compile(r'[$@]') if todos else SOLTO
    return [texto[m.start():m.start() + 6] for m in padrao.finditer(texto) if m.start() not in cobertos]


@dataclass
class Problema:
    nivel: str      # 'erro' (impede a montagem) | 'aviso'
    mensagem: str


def conferir(original: str, traducao: str, *, permitir_quebras=True) -> list[Problema]:
    """Compara a estrutura dos códigos. Regras:
    - páginas (NUL): mesmo número;
    - falantes: mesmas chaves, na mesma ordem e na mesma página;
    - escolhas e condições: mesmos comandos, mesmo número de argumentos, mesma ordem;
    - esperas e printf: mesma sequência;
    - substituições: o mesmo conjunto (ordem diferente vira aviso: não está provado que o jogo aceite);
    - quebras de linha: livres dentro da página (com permitir_quebras), senão iguais;
    - $ ou @ solto que não forma código: erro (os que já existem no original, como '@' nos créditos, podem ficar)."""
    p = []
    a, b = analisar(original), analisar(traducao)
    def seq(cs, tipos): return [c.forma for c in cs if c.tipo in tipos]
    if seq(a, ('pagina',)) != seq(b, ('pagina',)):
        p.append(Problema('erro', f'páginas: {original.count(chr(0)) + 1} no original, {traducao.count(chr(0)) + 1} na tradução'))
    for tipos, nome in ((('falante',), 'falantes'), (('escolha', 'condicao'), 'escolhas/condições'),
                        (('espera',), 'esperas'), (('printf',), 'formatos printf')):
        sa, sb = seq(a, tipos), seq(b, tipos)
        if sa != sb:
            p.append(Problema('erro', f'{nome} diferentes: {sa} → {sb}'))
    # falante na mesma página
    def paginas_falante(cs):
        pg, out = 0, []
        for c in cs:
            pg += c.tipo == 'pagina'
            if c.tipo == 'falante': out.append((pg, c.texto))
        return out
    if paginas_falante(a) != paginas_falante(b) and seq(a, ('falante',)) == seq(b, ('falante',)):
        p.append(Problema('erro', 'um código de falante mudou de página'))
    sa, sb = seq(a, ('substituicao',)), seq(b, ('substituicao',))
    if sorted(sa) != sorted(sb):
        p.append(Problema('erro', f'substituições diferentes: {sa} → {sb}'))
    elif sa != sb:
        p.append(Problema('aviso', f'substituições em outra ordem: {sa} → {sb} (não provado que o jogo aceite)'))
    if not permitir_quebras and seq(a, ('linha',)) != seq(b, ('linha',)):
        p.append(Problema('erro', 'quebras de linha diferentes'))
    s = soltos(traducao)
    if s:
        p.append(Problema('erro', f'$ ou @ que não forma código conhecido: {s}'))
    elif len(soltos(traducao, True)) > len(soltos(original, True)):
        # o original pode ter $ ou @ literais (créditos: '@'); a tradução não pode ganhar novos: o jogo os lê como código
        p.append(Problema('erro', f'$ ou @ a mais fora de código: {soltos(traducao, True)}'))
    if '\r\n' in original and '\n' in traducao.replace('\r\n', '') :
        p.append(Problema('aviso', 'o original usa \\r\\n e a tradução tem \\n sozinho'))
    return p


def erros(original, traducao, **kw):
    return [x.mensagem for x in conferir(original, traducao, **kw) if x.nivel == 'erro']
