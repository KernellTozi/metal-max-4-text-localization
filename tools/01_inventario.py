"""Passo 1: inventário de TODOS os arquivos das fontes japonesas, com a varredura de texto byte a byte.

Saída (saida/inventario/):
- arquivos.csv: um arquivo por linha (origem, caminho, tamanho, assinatura, LZ11, trechos de texto por codificação, amostra);
- resumo_extensoes.json: contagem por origem e extensão, e quantos arquivos de cada extensão têm texto;
- dlc_conteudos.json: cada conteúdo da DLC (índice, Content ID, modo de leitura, conferência da pasta extraída);
- fontes.json: fontes fornecidas, identificação (Title ID, produto, versão, SHA-256), ausentes e conteúdos indisponíveis.
Update e DLC são opcionais: sem elas o inventário cobre só o cartucho e o relatório diz o que faltou.
Uso: python -X utf8 -B 01_inventario.py [--base=<.3ds>] [--update=<.cia>] [--dlc=<.cia>] [--dlc-oficial=<.cia>]
                                         [--dlc-extraida=<pasta>] [--dlc-manifesto=<json>] [--sem-update] [--sem-dlc]
"""
import csv, json, sys, collections, hashlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mm4doc.fontes import Fontes
from mm4doc import conteiner as C, varredura as V

SAI = Path(__file__).resolve().parents[1] / 'saida/inventario'; SAI.mkdir(parents=True, exist_ok=True)


def ext(c):
    n = c.rsplit('/', 1)[-1]
    return n.rsplit('.', 1)[-1].lower() if '.' in n else '(sem)'


def main():
    F = Fontes(sys.argv[1:]); linhas = []; resumo = collections.defaultdict(lambda: collections.Counter())
    for it in F.itens(incluir_sistema=True):
        b = it.bytes(); lz = ''
        d = C.lz11_descomprimir(b) if b[:1] == b'\x11' else None
        if d is not None and len(d) >= len(b) // 2: lz = 'LZ11'; b2 = d
        else: b2 = b
        u8 = V.trechos_utf8(b2); u16 = V.trechos_utf16(b2); sj = V.trechos_sjis(b2) if not u8 else []
        nj = sum(sum(map(V.e_japones, t)) for _, t in u8)
        amostra = (u8 or u16 or sj or [(0, '')])[0][1][:60].replace('\n', '⏎').replace('\0', '')
        assin = ''.join(chr(c) if 32 <= c < 127 else '.' for c in b2[:4])
        linhas.append(dict(origem=it.origem, leitura=it.leitura, caminho=it.caminho, extensao=ext(it.caminho), tamanho=it.tamanho,
                           tamanho_util=len(b2), assinatura=assin, compressao=lz or ('BLZ' if it.comprimido_blz else ''),
                           sha256=hashlib.sha256(b).hexdigest(), utf8_trechos=len(u8), utf8_chars_jp=nj,
                           utf16_trechos=len(u16), sjis_indicios=len(sj), amostra=amostra))
        grupo = it.origem.split('/')[0] if not it.origem.startswith('base/') else it.origem
        r = resumo[f'{grupo}|{ext(it.caminho)}']; r['arquivos'] += 1; r['bytes'] += len(b2)
        r['com_utf8'] += bool(u8); r['com_utf16'] += bool(u16); r['com_sjis'] += bool(sj); r['chars_jp'] += nj
    with (SAI / 'arquivos.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
    (SAI / 'resumo_extensoes.json').write_text(json.dumps({k: dict(v) for k, v in sorted(resumo.items())}, ensure_ascii=False, indent=1), encoding='utf-8')
    ver = getattr(F, 'dlc_verificacao', {})
    dl = [dict(indice=c['indice'], content_id=c['content_id'], tamanho=c['tamanho'], romfs_bytes=c['romfs_bytes'],
               modo=c['modo'], lido_de=c['fonte'] or ('pasta_extraida' if c['indice'] in ver and ver[c['indice']].startswith('extraido') else None),
               conferencia=ver.get(c['indice'], '')) for c in F.conteudos_dlc()]
    (SAI / 'dlc_conteudos.json').write_text(json.dumps(dict(contagem=collections.Counter(x['modo'] for x in dl), conteudos=dl), ensure_ascii=False, indent=1), encoding='utf-8')
    fontes = F.resumo_fontes()
    fontes['arquivos_inventariados_por_origem'] = dict(collections.Counter(l['origem'].split('/')[0] if not l['origem'].startswith('base') else l['origem'] for l in linhas))
    (SAI / 'fontes.json').write_text(json.dumps(fontes, ensure_ascii=False, indent=1), encoding='utf-8')
    for a in fontes['avisos']: print('aviso:', a)
    if fontes['ausentes']: print('fontes ausentes (não analisadas):', ', '.join(fontes['ausentes']))
    if fontes.get('dlc', {}).get('indisponiveis'): print('conteúdos da DLC indisponíveis:', len(fontes['dlc']['indisponiveis']))
    print(len(linhas), 'arquivos;', sum(1 for l in linhas if l['utf8_trechos']), 'com UTF-8 japonês;',
          sum(1 for l in linhas if l['utf16_trechos']), 'com UTF-16;', sum(1 for l in linhas if l['sjis_indicios']), 'com indício SJIS')


if __name__ == '__main__':
    main()
