"""Passo 3: gera modelos gettext (.pot) por recurso, no mesmo espírito do repositório mm3-script da Metal Dreamers.

Um .pot por arquivo do jogo: msgctxt = chave (ID do TCRC, índice do pool, etc.), msgid = texto japonês original,
msgstr vazio. Comentários (#.) trazem origem, deslocamento, rótulo de script, IDs que compartilham o mesmo texto e
o que mais o leitor achou. Convenções iguais às da Metal Dreamers: NUL dentro do texto = "{END TEXTBOX}\\n";
texto vazio = "<!empty>".
Por padrão só entra o que é tarefa de tradução: ficam de fora os candidatos da varredura (ruído binário), os
literais de script (.nut: rótulos e depuração), as listas internas de desenvolvimento e as linhas da BASE que a
Update 1.1 substitui (a 1.1 tem a sua própria entrada, com a mesma chave). Esses vão para o catálogo técnico
separado (`--tecnico`), para investigação.
Textos compartilhados: um mesmo texto apontado por vários IDs vira uma entrada por ID (msgctxt = ID) com o comentário
`mesmo_texto_que`; traduzir os IDs de forma diferente é permitido (o montador separa o grupo).
Saída: saida/locale/ja_JP/<origem>/<caminho>.pot (+ locale/indice.tsv)
       com --tecnico: saida/locale_tecnico/ja_JP/... (+ locale_tecnico/indice.tsv)
Uso: python -X utf8 -B 03_gerar_po.py [--tecnico]
"""
import csv, json, shutil, sys, collections
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / 'saida'
ENT = RAIZ / 'textos_jp/todos.tsv'
TECNICO = '--tecnico' in sys.argv
LOCALE = 'locale_tecnico' if TECNICO else 'locale'
SAI = RAIZ / LOCALE / 'ja_JP'
NAO_TRADUZIVEL = {'varredura_candidatos', 'scripts_nut', 'listas_internas'}


def tarefa(l) -> bool:
    """A linha é tarefa de tradução comum?"""
    return l['categoria'] not in NAO_TRADUZIVEL and l['vale_no_jogo'] == 'sim'
CATS = ['dialogos', 'nomes_falantes', 'tabelas_nam', 'descricoes_set', 'menu_interface', 'creditos', 'nomes_npc', 'manual_eletronico', 'executavel',
        'smdh_titulo', 'dlc_catalogo', 'dlc_nomes', 'scripts_nut', 'listas_internas', 'varredura_candidatos']
csv.field_size_limit(1 << 30)


def desesc(t):
    out, i = [], 0
    while i < len(t):
        if t[i] == '\\' and i + 1 < len(t):
            out.append({'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}[t[i + 1]]); i += 2
        else:
            out.append(t[i]); i += 1
    return ''.join(out)


def po_str(t):
    t = t.replace('\0', '{END TEXTBOX}\n')
    if t == '':
        t = '<!empty>'
    e = t.replace('\\', '\\\\').replace('"', '\\"').replace('\t', '\\t').replace('\r', '\\r')
    partes = e.split('\n')
    if len(partes) == 1:
        return f'"{e}"'
    linhas = [p + '\\n' for p in partes[:-1]] + ([partes[-1]] if partes[-1] else [])
    return '""\n' + '\n'.join(f'"{l}"' for l in linhas)


def main():
    grupos = collections.defaultdict(list)
    with ENT.open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if tarefa(l) != TECNICO:
                grupos[(l['origem'], l['arquivo'])].append(l)
    if SAI.exists():   # sempre regerado: nada de .pot velho de uma execução anterior
        shutil.rmtree(SAI)
    indice = []
    for (origem, arq), linhas in sorted(grupos.items()):
        destino = SAI / origem / (arq.replace('exefs/', 'exefs_') + '.pot')
        destino.parent.mkdir(parents=True, exist_ok=True)
        cab = ['msgid ""', 'msgstr ""', '"Project-Id-Version: Metal Max 4 Gekkou no Diva (JP)\\n"',
               '"Content-Type: text/plain; charset=UTF-8\\n"', '"Content-Transfer-Encoding: 8bit\\n"', '"Language: ja_JP\\n"',
               f'"X-Origem: {origem}\\n"', f'"X-Arquivo: {arq}\\n"', '']
        corpo, vistos = [], collections.Counter()
        for l in sorted(linhas, key=lambda x: CATS.index(x['categoria'])):
            ctx = l['chave'] if l['categoria'] != 'nomes_falantes' else l['chave']
            vistos[ctx] += 1
            if vistos[ctx] > 1:
                ctx = f"{ctx}#{vistos[ctx]}"
            info = json.loads(l['info']) if l['info'] else {}
            com = [f"categoria: {l['categoria']}", f"deslocamento: {l['deslocamento']}"]
            if l['vale_no_jogo'] != 'sim':
                com.append(f"vale no jogo: {l['vale_no_jogo']}")
            com += [f'{k}: {v}' for k, v in info.items()]
            corpo += [f'#. {c}' for c in com]
            corpo += [f'#: {origem}/{arq}', f'msgctxt "{ctx}"', f'msgid {po_str(desesc(l["texto"]))}', 'msgstr ""', '']
        destino.write_text('\n'.join(cab + corpo), encoding='utf-8')
        indice.append(dict(origem=origem, arquivo=arq, pot=destino.relative_to(RAIZ).as_posix(), entradas=len(linhas),
                           categorias=','.join(sorted({l['categoria'] for l in linhas}))))
    with (RAIZ / LOCALE / 'indice.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['origem', 'arquivo', 'pot', 'entradas', 'categorias'], delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(indice)
    print(len(indice), 'arquivos .pot;', sum(i['entradas'] for i in indice), 'entradas')


if __name__ == '__main__':
    main()
