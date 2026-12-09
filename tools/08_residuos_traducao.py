"""Passo 8: japonês que sobrou numa tradução, a partir da exportação da montagem (02 com a pasta da montagem).

Conta só kana e kanji: a pontuação japonesa (「」！ etc.) pode ficar de propósito. Classifica cada caso em
visível no jogo / provavelmente visível / interno (teste, depuração, reserva) e explica de onde vem.
Uso: python -X utf8 -B 08_residuos_traducao.py textos_ptbr_v108
Saída: saida/<nome>/residuos.tsv e residuos_resumo.json
"""
import csv, json, re, sys, collections
from pathlib import Path

csv.field_size_limit(1 << 30)
KK = re.compile('[ぁ-ゖァ-ヺ一-鿿]')
FALANTE = re.compile(r'\$!([?!])\(([^()]+)\)')
PASTA = Path(__file__).resolve().parents[1] / 'saida' / (sys.argv[1] if len(sys.argv) > 1 else 'textos_ptbr_v108')
RESERVA = re.compile(r'予備|ダミー|デバッグ|削除|偽|説明文不要|能力０|固定\d|NPC$|テスト|未定|◆')


def classificar(l):
    cat, arq, t = l['categoria'], l['arquivo'], l['texto']
    sem_falante = FALANTE.sub('', t)
    if cat in ('listas_internas', 'scripts_nut', 'varredura_candidatos'):
        return 'interno', 'lista de desenvolvimento / literal de script / ruído binário'
    if '/T00/' in arq or 'TEST' in arq.upper():
        return 'interno', 'arquivo de teste (T00_TEST*)'
    if RESERVA.search(t):
        return 'interno', 'entrada reservada, de teste ou dummy (予備/ダミー/デバッグ/◆…)'
    if cat == 'dialogos' and not KK.search(sem_falante):
        return 'visivel', 'só no argumento de $!?()/$!!(): o nome exibido vem de xls/data/name_npc.arr'
    if cat == 'nomes_npc':
        return 'visivel', 'nome de NPC mostrado no rótulo de quem fala e em $!!() (procura por CRC32)'
    if cat == 'creditos':
        return 'visivel', 'créditos finais'
    if cat == 'manual_eletronico':
        return 'visivel', 'manual eletrônico (menu HOME), fora do jogo em si'
    if cat == 'smdh_titulo':
        return 'visivel', 'título no menu HOME (campo do idioma japonês)'
    if cat == 'executavel':
        return 'visivel', 'string fixa no executável (.code): só se troca com patch de código'
    if cat == 'tabelas_nam' and 'skill_table' in arq:
        return 'provavel', 'tabela de habilidades com nível (+1…MAX): exibição a confirmar'
    if cat == 'tabelas_nam' and 'toorina' in arq:
        return 'visivel', 'alcunha/título do personagem (通り名)'
    if cat == 'menu_interface':
        return 'visivel', 'abas do teclado de entrada de nome'
    if cat == 'dlc_catalogo':
        return 'visivel', 'lista de conteúdos para baixar'
    return 'visivel', cat


def main():
    linhas = []
    with (PASTA / 'todos.tsv').open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if l['vale_no_jogo'] != 'sim' or not KK.search(l['texto']):
                continue
            vis, motivo = classificar(l)
            linhas.append(dict(visibilidade=vis, motivo=motivo, categoria=l['categoria'], origem=l['origem'], arquivo=l['arquivo'],
                               chave=l['chave'], caracteres_jp=len(KK.findall(l['texto'])), texto=l['texto'][:300]))
    ordem = {'visivel': 0, 'provavel': 1, 'interno': 2}
    linhas.sort(key=lambda x: (ordem[x['visibilidade']], x['motivo'], x['arquivo'], x['chave']))
    with (PASTA / 'residuos.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(linhas)
    res = collections.defaultdict(lambda: collections.Counter())
    for l in linhas:
        res[f"{l['visibilidade']} | {l['motivo']}"]['registros'] += 1
        res[f"{l['visibilidade']} | {l['motivo']}"]['caracteres'] += l['caracteres_jp']
    resumo = {k: dict(v) for k, v in sorted(res.items(), key=lambda x: (ordem[x[0].split(' |')[0]], -x[1]['registros']))}
    (PASTA / 'residuos_resumo.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding='utf-8')
    for k, v in resumo.items():
        print(f"{v['registros']:6} {v['caracteres']:7}  {k}")


if __name__ == '__main__':
    main()
