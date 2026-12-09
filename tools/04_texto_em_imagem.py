"""Passo 4: catálogo do texto desenhado em imagens (texturas), a partir da classificação visual feita no trabalho de gráficos.

A varredura de bytes não acha texto que está em pixels. Este catálogo vem da inspeção visual de TODAS as texturas do
jogo base e da DLC (9.774 texturas: .tex F3XT, .bctex e texturas dentro de .bcmdl), feita em dezembro de 2026
(folhas de contato; classe e transcrição por textura). Entrada: inventario_texturas/ (classificacao_texto.csv, telas.csv).
Saída: saida/imagens/texto_em_imagem.tsv e saida/imagens/resumo.json
"""
import csv, json, collections
from pathlib import Path

INV = Path(__file__).resolve().parents[1] / 'inventario_texturas'
SAI = Path(__file__).resolve().parents[1] / 'saida/imagens'
SAI.mkdir(parents=True, exist_ok=True)
CLASSES_COM_TEXTO = {'jp_confirmado': 'japonês confirmado', 'outro_idioma': 'letras latinas/números (inglês, siglas)',
                     'decorativo': 'texto decorativo/ilegível', 'fonte_codex': 'folha de fonte (glifos)'}


def main():
    cls = list(csv.DictReader((INV / 'classificacao_texto.csv').open(encoding='utf-8')))
    telas = list(csv.DictReader((INV / 'telas.csv').open(encoding='utf-8')))
    onde = collections.defaultdict(list)
    for t in telas:
        for ic in (t['icones_traduzidos'] + ' ' + t['icones_pendentes']).split():
            onde[f'menu/{ic}.tex'].append(t['tela'])
    linhas = []
    for c in cls:
        if c['classe'] not in CLASSES_COM_TEXTO:
            continue
        linhas.append(dict(arquivo=c['caminho'], textura=c['id_interno'], conteiner=c['contenedor'], classe=c['classe'],
                           texto=c['texto'], observacao=c['obs'], telas_do_menu=' '.join(sorted(set(onde.get(c['caminho'], []))))))
    linhas.sort(key=lambda l: (l['classe'] != 'jp_confirmado', l['arquivo'], l['textura']))
    with (SAI / 'texto_em_imagem.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(linhas)
    resumo = dict(texturas_inspecionadas=len(cls), por_classe=collections.Counter(c['classe'] for c in cls),
                  com_texto=len(linhas), por_pasta=collections.Counter(l['arquivo'].split('/')[0] for l in linhas),
                  legenda=CLASSES_COM_TEXTO)
    (SAI / 'resumo.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(resumo, ensure_ascii=False))


if __name__ == '__main__':
    main()
