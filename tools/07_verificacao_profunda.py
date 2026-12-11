"""Passo 7: verificação profunda. Procura texto que a varredura direta do passo 2 não enxergaria.

1. Entradas dos pacotes `map/tex/pack` e `voice/pack`: cada entrada é extraída e descomprimida (LZ10/LZ11)
   e varrida separadamente.
2. Blocos comprimidos embutidos: em todo arquivo que não é áudio ou vídeo, procura cabeçalhos LZ10/LZ11 alinhados
   em 4 bytes no meio do arquivo, tenta descomprimir e varre o resultado.
3. Executável: procura também strings UTF-16LE e Shift-JIS plausíveis (o passo 2 só procura UTF-8 nele).
Só conta texto japonês plausível (JIS, com kana; ver formatos.texto_plausivel).
Uso: python -X utf8 -B 07_verificacao_profunda.py [opções das fontes, ver 01]
     python -X utf8 -B 07_verificacao_profunda.py --montagem=<pasta> [--rom=<.3ds>] --saida=<nome>   (montagem traduzida)
Saída: saida/verificacao[_<nome>]/profunda.json e achados.tsv (sempre regravados; achados.tsv pode ter só o cabeçalho)
"""
import csv, json, re, struct, sys, collections, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mm4doc.fontes import Fontes, FontesMontagem
from mm4doc import conteiner as C, varredura as V, formatos as F

OPC = {a.split('=', 1)[0]: a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--') and '=' in a}
SAI = Path(__file__).resolve().parents[1] / 'saida' / ('verificacao_' + OPC['--saida'] if '--saida' in OPC else 'verificacao')
SAI.mkdir(parents=True, exist_ok=True)
MIDIA = {'bcwav', 'moflex', 'bcsar'}
# formatos de recurso com estrutura conhecida (modelo, textura, colisão, animação, fonte, shader): sem blocos LZ internos
RECURSO = (b'CGFX', b'F3XT', b'CWAV', b'COL0', b'ANIG', b'CFNT', b'DVLB', b'tank')
CAND = re.compile(rb'(?=[\x10\x11][\x00-\xff][\x00-\xff][\x00-\x0f])', re.S)


def kana(t):
    return sum(0x3041 <= ord(c) <= 0x30FF for c in t)


def bons(b, utf16=False, sjis=False):
    out = [('utf8', o, t) for o, t in V.trechos_utf8(b) if F.texto_plausivel(t) and kana(t) >= 2]
    if utf16:
        out += [('utf16', o, t) for o, t in V.trechos_utf16(b) if F.texto_plausivel(t) and kana(t) >= 2]
    if sjis:
        out += [('sjis', o, t) for o, t in V.trechos_sjis(b) if F.texto_plausivel(t) and kana(t) >= 2]
    return out


def descomprimir(b, o):
    if b[o] == 0x11:
        return C.lz11_descomprimir(b[o:o + 0x1000000])
    if b[o] == 0x10:
        return C.lz10_descomprimir(b[o:o + 0x1000000])


def main():
    t0 = time.time()
    achados, stats = [], collections.Counter()
    fontes = FontesMontagem(OPC['--montagem'], OPC.get('--rom')) if '--montagem' in OPC else Fontes(sys.argv[1:])
    for it in fontes.itens(incluir_sistema=False):
        c = it.caminho
        e = c.rsplit('.', 1)[-1].lower() if '.' in c.rsplit('/', 1)[-1] else ''
        b = it.bytes()
        if c in ('map/tex/pack', 'voice/pack'):
            n = struct.unpack_from('<I', b)[0]
            for k in range(n):
                crc, off, tam = struct.unpack_from('<III', b, 4 + k * 12)
                ent = b[off:off + tam]
                d = descomprimir(ent, 0) if ent[:1] in (b'\x10', b'\x11') else None
                stats[f'{c}: entradas'] += 1
                if d:
                    stats[f'{c}: entradas comprimidas abertas'] += 1
                for cod, o, t in bons(d or ent, utf16=True):
                    achados.append(dict(origem=it.origem, arquivo=f'{c}#{k}', onde=f'{cod}@0x{o:X}', texto=t[:80]))
            continue
        if e in MIDIA:
            stats['midia (só varredura direta)'] += 1
            continue
        if c == 'exefs/.code':
            for cod, o, t in bons(b, utf16=True, sjis=True):
                if cod != 'utf8':
                    achados.append(dict(origem=it.origem, arquivo=c, onde=f'{cod}@0x{o:X}', texto=t[:80]))
            stats['executavel: UTF-16 e SJIS'] += 1
        # arquivo inteiro já descomprimido no passo 2; aqui o alvo são blocos no meio
        base = b
        if b[:1] == b'\x11':
            d = C.lz11_descomprimir(b)
            if d:
                base = d
        if base[:4] in RECURSO or b[:4] in RECURSO:
            stats['recurso de formato conhecido (só varredura direta)'] += 1
            continue
        stats['arquivos com busca de blocos embutidos'] += 1
        for m in CAND.finditer(base, 4):
            o = m.start()
            if o % 4:
                continue
            tam = base[o + 1] | base[o + 2] << 8 | base[o + 3] << 16
            if not 64 <= tam <= 0x100000:
                continue
            d = descomprimir(base, o)
            if not d or len(d) != tam:
                continue
            stats['blocos embutidos descomprimidos'] += 1
            for cod, oo, t in bons(d, utf16=True):
                achados.append(dict(origem=it.origem, arquivo=c, onde=f'bloco@0x{o:X}/{cod}@0x{oo:X}', texto=t[:80]))
    res = dict(fontes=fontes.resumo_fontes(), segundos=round(time.time() - t0), estatisticas=stats, achados=len(achados),
               achados_por_arquivo=collections.Counter(a['arquivo'] for a in achados).most_common(40))
    (SAI / 'profunda.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    with (SAI / 'achados.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['origem', 'arquivo', 'onde', 'texto'], delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(achados)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])


if __name__ == '__main__':
    main()
