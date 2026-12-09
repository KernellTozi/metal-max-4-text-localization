"""Passo 5: censo dos códigos de controle e das medidas de texto (linhas por página, caracteres por linha).

Lê saida/textos_jp/todos.tsv e gera:
- saida/textos_jp/codigos_controle.tsv: cada código ($..., @..., %d...), quantas vezes aparece, em quantos registros,
  em que categorias, e três exemplos (arquivo + chave);
- saida/textos_jp/medidas.json: por categoria, o máximo de linhas por página e de caracteres por linha no original
  (contando os códigos como zero caracteres), útil como orçamento de tradução.
O padrão de reconhecimento é o mesmo usado pela integração do projeto (mm4_text.py), para os dois lados baterem.
"""
import csv, json, re, collections
from pathlib import Path

SAI = Path(__file__).resolve().parents[1] / 'saida/textos_jp'
csv.field_size_limit(1 << 30)
FALANTE = r"\$![?!]\([^()\r\n\x00]+\)"
VAL = r"[^,()$@%\r\n\x00]+"
CODIGO = re.compile(rf"{FALANTE}|\$\?s\({VAL},{VAL}\)|\$\?m\({VAL},\)|[$@][A-Za-z0-9_]+(?:\([^()\r\n\x00]*\))?|%(?:\d+\$)?[-+#0 .0-9*]*[diufxXs%]")
FAMILIA = re.compile(r'^([$@%](?:[!?][!?sm]|_|[a-z]+|[A-Z]+)?)')


def desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}[m.group(1)], t)


def main():
    cods, regs_com, cats, ex = collections.Counter(), collections.Counter(), collections.defaultdict(set), collections.defaultdict(list)
    medidas = collections.defaultdict(lambda: dict(max_linhas_pagina=0, max_chars_linha=0, registros=0))
    dist = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
    with (SAI / 'todos.tsv').open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if l['categoria'] in ('varredura_candidatos', 'listas_internas', 'scripts_nut'):
                continue
            t = desesc(l['texto'])
            achados = CODIGO.findall(t)
            for c in achados:
                k = re.sub(r'\(.*\)$', '(…)', c) if c.startswith(('$!', '$?')) else c
                cods[k] += 1
                cats[k].add(l['categoria'])
                if len(ex[k]) < 3:
                    ex[k].append(f"{l['arquivo']}#{l['chave']}")
            for k in {re.sub(r'\(.*\)$', '(…)', c) if c.startswith(('$!', '$?')) else c for c in achados}:
                regs_com[k] += 1
            limpo = CODIGO.sub('', t)
            m = medidas[l['categoria']]
            m['registros'] += 1
            for pag in limpo.split('\0'):
                linhas = pag.split('\n')
                m['max_linhas_pagina'] = max(m['max_linhas_pagina'], len(linhas))
                dist[l['categoria']][0][len(linhas)] += 1
                for x in linhas:
                    dist[l['categoria']][1][len(x)] += 1
                m['max_chars_linha'] = max(m['max_chars_linha'], max(len(x) for x in linhas))
    linhas = [dict(codigo=k, familia=(FAMILIA.match(k) or [k])[0] if FAMILIA.match(k) else k, ocorrencias=n, registros=regs_com[k],
                   categorias=','.join(sorted(cats[k])), exemplos=' | '.join(ex[k])) for k, n in cods.most_common()]
    with (SAI / 'codigos_controle.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(linhas)
    def pct(c, q):
        alvo, acc = sum(c.values()) * q, 0
        for k in sorted(c):
            acc += c[k]
            if acc >= alvo:
                return k
    for cat, (cl, cc) in dist.items():
        medidas[cat].update(linhas_pagina_moda=cl.most_common(1)[0][0], linhas_pagina_p99=pct(cl, .99),
                            chars_linha_moda=cc.most_common(1)[0][0], chars_linha_p99=pct(cc, .99))
    fam = collections.Counter()
    for l in linhas:
        fam[l['familia']] += l['ocorrencias']
    (SAI / 'medidas.json').write_text(json.dumps(dict(medidas=medidas, familias=fam.most_common()), ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(linhas), 'códigos distintos;', sum(cods.values()), 'ocorrências')
    for k, n in fam.most_common(25):
        print(f'  {k:10} {n}')
    print(json.dumps(medidas, ensure_ascii=False))


if __name__ == '__main__':
    main()
