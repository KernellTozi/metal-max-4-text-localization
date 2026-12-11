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


def montar(code: bytes, edits: dict[int, str], onde='exefs/.code', avisos=None, ex: Executavel | None = None):
    """edits = {deslocamento da string no .code: tradução}. Devolve (novo .code, relatório).
    `ex` permite reaproveitar o índice de referências do mesmo .code."""
    ex = ex or Executavel(code)
    novo = bytearray(code)
    rel = dict(no_lugar=0, rearrumadas=0, sequencias=0, ponteiros_reescritos=0, bloqueadas=[])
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
            rel['no_lugar'] += 1
        else:
            grandes[off] = val
    # strings maiores: rearrumar a sequência de cada uma
    feitas = set()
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
        novo[ini:fim] = b'\0' * (fim - ini)
        for s, (d, v) in destino.items():
            novo[d:d + len(v)] = v
            for w in ex.pos_abs.get(BASE + s, ()):
                exigir(not ini <= w < fim, f'{onde}: ponteiro dentro da própria sequência (0x{w:X})')
                struct.pack_into('<I', novo, w, BASE + d)
                rel['ponteiros_reescritos'] += 1
            feitas.add(s)
        rel['sequencias'] += 1
        rel['rearrumadas'] += len(seq)
    if problemas:   # todos de uma vez, uma linha por string
        raise ErroMontagem('\n'.join(problemas))
    # releitura: cada string editada aparece pelo(s) seu(s) ponteiro(s) ou no lugar
    for off, txt in edits.items():
        alvos = [off] if off not in feitas else [struct.unpack_from('<I', novo, w)[0] - BASE for w in ex.pos_abs[BASE + off]]
        for a in alvos:
            exigir(_cstring(bytes(novo), a) == txt.encode('utf-8'), f'{onde} 0x{off:06X}: releitura falhou')
    exigir(len(novo) == len(code), f'{onde}: o tamanho mudou')
    return bytes(novo), rel
