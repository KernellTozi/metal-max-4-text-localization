"""Tradução das strings do executável (.code descomprimido) do MM4, para BASE e Update 1.1 separadamente.

O .code é carregado em 0x00100000 (texto, depois dados somente leitura). Uma string é referenciada por:
- ponteiro absoluto (palavra de 32 bits alinhada = endereço virtual), quase sempre num pool de literais do ARM;
- endereço calculado relativo ao PC (ADR / ADD Rd, PC, #imm): o deslocamento está codificado na instrução.
Política (nada é movido sem prova de que todas as referências conhecidas serão atualizadas):
1. tradução que cabe no espaço da original: gravada no lugar, completada com NUL. Bloqueada se houver referência
   ao meio da string (sufixo compartilhado pelo compilador);
2. tradução maior: a "sequência" de strings vizinhas (separadas só por NUL/alinhamento) é rearrumada, se TODAS as
   strings dela tiverem ≥ 1 ponteiro absoluto, nenhum ADR e nenhuma referência ao meio. Cada string mantém o
   alinhamento que tinha; todos os ponteiros absolutos são reescritos; o tamanho total da sequência não muda;
3. sem referência conhecida, ou com ADR, e sem caber no lugar: erro (encurte a tradução).
Antes de gravar, cada palavra de ponteiro a reescrever é conferida: não pode estar dentro de uma região que esta
montagem também muda (outra sequência, uma string trocada no lugar, um campo de tabela u16 de um .nam: `protegidos`)
nem dentro do texto de uma string referenciada (aí é texto que por acaso parece um endereço, não um ponteiro).
Depois, todos os bytes fora das regiões permitidas são comparados com o original (`bytes_fora_conferidos`).
Limites que continuam: uma palavra de DADOS (não texto) igual ao endereço de uma string movida seria reescrita
também; referências calculadas em tempo de execução não são achadas. Por isso só se move o que tem prova, e cada
string movida precisa ser vista no jogo.
O resultado é o .code novo do mesmo tamanho e um IPS (exefs/code.ips), conferidos por releitura.
Endereços e deslocamentos mudam entre BASE e 1.1: cada variante é calculada a partir do seu próprio .code.
"""
from __future__ import annotations
import struct

from mm4doc import formatos as F
from . import codigos as K
from .texto import ErroMontagem, exigir

BASE = F.BASE_CODE


def _cstring(code, ini):
    fim = code.index(0, ini)
    return code[ini:fim]


def _parece_texto(raw: bytes) -> bool:
    if not raw:
        return False
    try:
        t = raw.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return all(c >= ' ' or c in '\n\r\t' for c in t)


class Executavel:
    def __init__(self, code: bytes, fim_texto: int | None = None):
        self.code = code
        self.n_pal = len(code) // 4
        absol, self.adr = F.indice_referencias(code, fim_texto=fim_texto)
        self.pos_abs = {}   # endereço -> [posições das palavras que apontam para ele]
        fim = BASE + len(code)
        for i, v in enumerate(struct.unpack_from(f'<{self.n_pal}I', code)):
            if BASE <= v < fim:
                self.pos_abs.setdefault(v, []).append(i * 4)

    def refs(self, off):
        va = BASE + off
        return len(self.pos_abs.get(va, ())), self.adr.get(va, 0)

    def refs_no_meio(self, ini, fim):
        """Referências (absolutas ou ADR) a posições dentro de (ini, fim]."""
        return [o for o in range(ini + 1, fim + 1) if self.refs(o) != (0, 0)]

    def dentro_de_texto(self, w: int) -> int | None:
        """Início da string referenciada (ponteiro absoluto ou ADR) cujo texto contém a palavra em w..w+3, ou None."""
        code = self.code
        s = w
        while s > 0 and w - s < 256 and code[s - 1] != 0:
            s -= 1
        if s > 0 and code[s - 1] != 0:
            return None
        if self.refs(s) == (0, 0):
            return None
        fim = code.find(0, s)
        if fim < w + 3 or not _parece_texto(code[s:fim]):
            # o NUL da string pode ser o último byte da palavra (ex.: 'CBA\0')
            if not (fim == w + 3 and _parece_texto(code[s:fim])):
                return None
        return s

    def movivel(self, ini, raw):
        a, d = self.refs(ini)
        return a >= 1 and d == 0 and not self.refs_no_meio(ini, ini + len(raw))

    def sequencia(self, ini):
        """[(início, bytes)] da sequência de strings movíveis vizinhas que contém a string em `ini`."""
        raw = _cstring(self.code, ini)
        if not self.movivel(ini, raw):
            return None
        seq = [(ini, raw)]
        p = ini   # para trás
        while True:
            q = p - 1
            while q > 0 and self.code[q - 1] == 0 and self.code[q] == 0:
                q -= 1
            if q <= 0 or self.code[q] != 0:
                break
            s = q
            while s > 0 and self.code[s - 1] != 0:
                s -= 1
            r = self.code[s:q]
            if not (_parece_texto(r) and self.movivel(s, r)) or s == q:
                break
            seq.insert(0, (s, r)); p = s
        p = ini + len(raw)   # para frente
        while True:
            q = p + 1
            while q < len(self.code) and self.code[q] == 0:
                q += 1
            if q >= len(self.code):
                break
            r = _cstring(self.code, q)
            if not (_parece_texto(r) and self.movivel(q, r)):
                break
            seq.append((q, r)); p = q + len(r)
        return seq


def montar(code: bytes, edits: dict[int, str], onde='exefs/.code', avisos=None, ex: Executavel | None = None,
           protegidos: set | None = None):
    """edits = {deslocamento da string no .code: tradução}. Devolve (novo .code, relatório).
    `ex` permite reaproveitar o índice de referências do .code ORIGINAL. `protegidos` = posições de bytes que outra
    parte da montagem já mudou (campos de tabelas u16 dos .nam): nenhuma string ou ponteiro pode cair nelas."""
    ex = ex or Executavel(code)
    protegidos = set(protegidos or ())
    novo = bytearray(code)
    rel = dict(no_lugar=0, rearrumadas=0, sequencias=0, ponteiros_reescritos=0, bloqueadas=[])
    regioes = []     # [ini, fim) de cada região reescrita (no lugar ou sequência)
    grandes, problemas = {}, []
    for off, txt in sorted(edits.items()):
        orig = _cstring(code, off)
        exigir(off == 0 or code[off - 1] == 0 or off % 4 == 0, f'{onde} 0x{off:06X}: não é início de string')
        o_txt = orig.decode('utf-8')
        erros_cod = [p.mensagem for p in K.conferir(o_txt, txt) if p.nivel == 'erro']
        if erros_cod:
            problemas.append(f'{onde} 0x{off:06X}: {erros_cod[0]}'); continue
        val = txt.encode('utf-8')
        meio = ex.refs_no_meio(off, off + len(orig))
        if len(val) <= len(orig):
            if meio:
                problemas.append(f'{onde} 0x{off:06X}: há referência ao meio da string (0x{meio[0]:X}): não dá para trocar no lugar')
                continue
            novo[off:off + len(orig) + 1] = val + b'\0' * (len(orig) + 1 - len(val))
            regioes.append((off, off + len(orig) + 1))
            rel['no_lugar'] += 1
        else:
            grandes[off] = val
    # strings maiores: rearrumar a sequência de cada uma
    feitas, planos = set(), []
    for off, val in sorted(grandes.items()):
        if off in feitas:
            continue
        seq = ex.sequencia(off)
        if seq is None:
            a, d = ex.refs(off)
            rel['bloqueadas'].append(off)
            problemas.append(f'{onde} 0x{off:06X}: {len(val)} bytes > {len(_cstring(code, off))} e a string não pode ser '
                             f'movida ({a} ponteiro(s) absoluto(s), {d} ADR, ou referência ao meio): encurte')
            continue
        ini = seq[0][0]
        fim = seq[-1][0] + len(seq[-1][1]) + 1
        while fim < len(code) and code[fim] == 0 and (fim % 4):
            fim += 1
        destino, p = {}, ini
        for s, raw in seq:
            v = grandes.get(s) or (bytes(novo[s:s + len(raw)]).split(b'\0', 1)[0] if s in edits else raw)
            if s % 4 == 0:
                p = (p + 3) // 4 * 4
            destino[s] = (p, v)
            p += len(v) + 1
        if p > fim:
            problemas.append(f'{onde} 0x{off:06X}: a sequência de {len(seq)} strings (0x{ini:X}–0x{fim:X}, {fim - ini} bytes) '
                             f'não comporta as traduções ({p - ini} bytes): encurte')
            feitas.update(s for s, _ in seq)
            continue
        planos.append((ini, fim, destino))
        regioes.append((ini, fim))
        feitas.update(s for s, _ in seq)
    # conferência das palavras de ponteiro ANTES de gravar qualquer sequência
    def em_regiao(w):
        return next(((a, z) for a, z in regioes if a < w + 4 and w < z), None)
    escritas = []
    for ini, fim, destino in planos:
        for s, (d, v) in destino.items():
            for w in ex.pos_abs.get(BASE + s, ()):
                r = em_regiao(w)
                if r:
                    problemas.append(f'{onde} 0x{s:06X}: o ponteiro em 0x{w:X} está dentro de uma região que esta '
                                     f'montagem também muda (0x{r[0]:X}–0x{r[1]:X}): não dá para mover a string')
                    continue
                if protegidos & set(range(w, w + 4)):
                    problemas.append(f'{onde} 0x{s:06X}: o ponteiro em 0x{w:X} cai num campo de tabela u16 de um .nam '
                                     'que esta montagem também muda')
                    continue
                t = ex.dentro_de_texto(w)
                if t is not None:
                    problemas.append(f'{onde} 0x{s:06X}: a palavra em 0x{w:X} parece um ponteiro, mas está dentro do '
                                     f'texto da string 0x{t:X} (texto, não ponteiro): não dá para mover a string')
                    continue
                escritas.append((w, BASE + d))
    for a, z in regioes:
        if protegidos & set(range(a, z)):
            problemas.append(f'{onde} 0x{a:06X}: a região 0x{a:X}–0x{z:X} cruza um campo de tabela u16 de um .nam '
                             'que esta montagem também muda')
    if problemas:   # todos de uma vez, uma linha por string
        raise ErroMontagem('\n'.join(dict.fromkeys(problemas)))
    for ini, fim, destino in planos:
        novo[ini:fim] = b'\0' * (fim - ini)
        for s, (d, v) in destino.items():
            novo[d:d + len(v)] = v
        rel['sequencias'] += 1
        rel['rearrumadas'] += len(destino)
    for w, valor in escritas:
        struct.pack_into('<I', novo, w, valor)
        rel['ponteiros_reescritos'] += 1
    # releitura: cada string editada aparece pelo(s) seu(s) ponteiro(s) ou no lugar
    for off, txt in edits.items():
        alvos = [off] if off not in feitas else [struct.unpack_from('<I', novo, w)[0] - BASE for w in ex.pos_abs[BASE + off]]
        for a in alvos:
            exigir(_cstring(bytes(novo), a) == txt.encode('utf-8'), f'{onde} 0x{off:06X}: releitura falhou')
    exigir(len(novo) == len(code), f'{onde}: o tamanho mudou')
    # nada fora das regiões reescritas e das palavras de ponteiro mudou
    permitido = bytearray(len(code))
    for a, z in regioes:
        permitido[a:z] = b'\1' * (z - a)
    for w, _ in escritas:
        permitido[w:w + 4] = b'\1\1\1\1'
    mudou = [i for i in _diferencas(code, novo) if not permitido[i]]
    exigir(not mudou, f'{onde}: bytes mudaram fora das regiões permitidas (0x{mudou[0]:X} …)' if mudou else '')
    rel['bytes_fora_conferidos'] = True
    return bytes(novo), rel


def _diferencas(a: bytes, b, bloco=4096):
    """Posições onde a e b diferem (compara por blocos: rápido mesmo com vários MiB)."""
    for i in range(0, len(a), bloco):
        if a[i:i + bloco] != b[i:i + bloco]:
            for j in range(i, min(i + bloco, len(a))):
                if a[j] != b[j]:
                    yield j
