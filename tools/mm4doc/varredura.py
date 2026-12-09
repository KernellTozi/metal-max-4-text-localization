"""Varredura byte a byte: acha trechos de texto japonês em qualquer arquivo, sem depender do formato.

Procura três codificações:
- UTF-8 (a codificação de quase todo o texto do jogo);
- UTF-16LE (metadados SMDH, manual, catálogo da DLC);
- Shift-JIS (só indício: pares válidos em sequência; dá falso positivo em dados binários).
Um trecho só conta se tiver pelo menos um caractere japonês (kana, kanji ou pontuação/letra de largura total).
"""
from __future__ import annotations
import re

RE_UTF8 = re.compile(rb'(?:[\x09\x0a\x0d\x20-\x7e]|[\xc2-\xdf][\x80-\xbf]|[\xe2-\xef][\x80-\xbf]{2})+')
RE_UTF16 = re.compile(rb'(?:[\x09\x0a\x20-\x7e]\x00|[\x00-\xff][\x30\x4e-\x9f\xff])+')
RE_SJIS = re.compile(rb'(?:[\x81-\x84\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]){4,}')


def e_japones(ch: str) -> bool:
    o = ord(ch)
    # kana, pontuação japonesa, kanji comuns (CJK unificado) e formas de largura total. O bloco CJK Extensão A
    # (U+3400-4DBF) fica de fora: o jogo não usa, e em dados binários ele só aparece como ruído.
    return 0x3000 <= o <= 0x30FF or 0x4E00 <= o <= 0x9FFF or 0xFF00 <= o <= 0xFFEF


RE_JP8 = re.compile(rb'(?:\xe3[\x80-\x83]|[\xe4-\xe9][\x80-\xbf]|\xef[\xbc-\xbf])[\x80-\xbf]')   # um caractere japonês em UTF-8
RE_JP16 = re.compile(rb'(?:[\x00-\xff][\x30\x4e-\x9f])(?:[\x00-\xff][\x30\x4e-\x9f])')


def trechos_utf8(b: bytes, minimo_jp=1):
    """[(deslocamento, texto)] dos trechos UTF-8 com japonês."""
    out = []
    # pré-filtro: só varre a vizinhança de onde há caractere japonês (mesmo resultado, muito mais rápido em binários)
    pos = [m.start() for m in RE_JP8.finditer(b)]
    if not pos:
        return out
    if len(pos) * 64 < len(b):
        fim = 0
        for p in pos:
            if p < fim:
                continue
            for m in RE_UTF8.finditer(b, max(fim, p - 2048)):
                if m.end() <= p:
                    continue
                fim = m.end()
                if m.start() <= p:
                    t = m.group().decode('utf-8', 'replace')
                    if sum(map(e_japones, t)) >= minimo_jp:
                        out.append((m.start(), t))
                break
        return out
    for m in RE_UTF8.finditer(b):
        t = m.group().decode('utf-8', 'replace')
        if sum(map(e_japones, t)) >= minimo_jp: out.append((m.start(), t))
    return out


def trechos_utf16(b: bytes, minimo_jp=2):
    out = []
    for m in RE_UTF16.finditer(b):
        s = m.start()
        seg = m.group()
        if s % 2: continue   # só alinhado em 2 bytes
        t = seg[:len(seg) // 2 * 2].decode('utf-16le', 'replace')
        if sum(map(e_japones, t)) >= minimo_jp: out.append((s, t))
    return out


def trechos_sjis(b: bytes):
    out = []
    for m in RE_SJIS.finditer(b):
        try: t = m.group().decode('cp932')
        except UnicodeDecodeError: continue
        if sum(map(e_japones, t)) >= 4: out.append((m.start(), t))
    return out
