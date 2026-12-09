"""Passo 9: compara o volume de texto do original com o de uma tradução, por categoria, e desenha os gráficos (SVG).

Conta só o texto exibível: tira códigos de controle e escapes. Entradas vazias (preenchimento de pool) não contam.
Uso: python -X utf8 -B 09_comparar_volumes.py textos_ptbr_v108 "PT-BR V1.0.8"
Saída: saida/<nome>/volumes.json e repositorio/docs/img/*.svg
"""
import csv, json, re, sys, importlib.util, collections
from pathlib import Path
from xml.sax.saxutils import escape as xesc

csv.field_size_limit(1 << 30)
RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cc', Path(__file__).parent / '05_codigos_controle.py')
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)
KK = re.compile('[ぁ-ゖァ-ヺ一-鿿]')
ESC = re.compile(r'\\[nrt0\\]')
NOME = sys.argv[1] if len(sys.argv) > 1 else 'textos_ptbr_v108'
ROTULO = sys.argv[2] if len(sys.argv) > 2 else 'PT-BR V1.0.8'
INTERNAS = {'listas_internas', 'scripts_nut', 'varredura_candidatos'}
EN = {'dialogos': 'Dialogue (.msg)', 'tabelas_nam': 'Name lists and system messages (.nam)', 'descricoes_set': 'Descriptions (.set)',
      'manual_eletronico': 'Electronic manual', 'executavel': 'Executable strings (.code)', 'dlc_catalogo': 'DLC catalog',
      'creditos': 'Staff credits', 'nomes_falantes': 'Speaker names', 'menu_interface': 'Menu labels',
      'dlc_nomes': 'DLC character/vehicle names', 'nomes_npc': 'NPC names (name_npc.arr)', 'smdh_titulo': 'HOME menu title',
      'scripts_nut': 'Script literals (.nut, mostly debug)', 'listas_internas': 'Internal dev lists'}


def visivel(t):
    return ESC.sub('', cc.CODIGO.sub('', t))


def ler(pasta):
    out = collections.defaultdict(collections.Counter)
    with (RAIZ / 'saida' / pasta / 'todos.tsv').open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if l['vale_no_jogo'] != 'sim' or l['categoria'] == 'varredura_candidatos':
                continue
            v = visivel(l['texto']).strip()
            if not v:
                continue
            o = out[l['categoria']]
            o['registros'] += 1
            o['caracteres'] += len(v)
            o['bytes_utf8'] += len(v.encode())
            o['kana_kanji'] += len(KK.findall(v))
    return out


def barras(titulo, dados, series, arquivo, unidade):
    """SVG horizontal agrupado. dados: [(rótulo, [valor por série])]."""
    cores = ['#3b6fb6', '#e08a2e', '#9aa5b1']
    W, esq, alt_l, topo = 900, 300, 16 * len(series) + 14, 70
    rodape = [x.strip() for x in unidade.split('. ') if x.strip()]
    H = topo + alt_l * len(dados) + 24 + 16 * len(rodape)
    mx = max(max(v) for _, v in dados) or 1
    esc = (W - esq - 90) / mx
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI,Helvetica,Arial,sans-serif" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="20" y="28" font-size="17" font-weight="600" fill="#1f2328">{xesc(titulo)}</text>']
    for i, n in enumerate(series):
        s.append(f'<rect x="{20 + i * 190}" y="42" width="12" height="12" fill="{cores[i]}"/><text x="{38 + i * 190}" y="52" fill="#1f2328">{n}</text>')
    for k, (rot, vals) in enumerate(dados):
        y = topo + k * alt_l
        s.append(f'<text x="{esq - 8}" y="{y + alt_l / 2}" text-anchor="end" dominant-baseline="middle" fill="#1f2328">{xesc(rot)}</text>')
        for i, v in enumerate(vals):
            yy = y + 4 + i * 16
            s.append(f'<rect x="{esq}" y="{yy}" width="{max(v * esc, 1):.1f}" height="13" fill="{cores[i]}"/>')
            s.append(f'<text x="{esq + v * esc + 5:.1f}" y="{yy + 10}" fill="#57606a">{v:,}</text>')
    for i, r in enumerate(rodape):
        s.append(f'<text x="20" y="{H - 12 - 16 * (len(rodape) - 1 - i)}" fill="#57606a">{xesc(r.rstrip(".") + ".")}</text>')
    s.append('</svg>')
    arquivo.write_text('\n'.join(s), encoding='utf-8')


def main():
    jp, tr = ler('textos_jp'), ler(NOME)
    cats = sorted(set(jp) | set(tr), key=lambda c: -jp[c]['caracteres'])
    tab = {c: dict(original=dict(jp[c]), traducao=dict(tr[c])) for c in cats}
    (RAIZ / 'saida' / NOME / 'volumes.json').write_text(json.dumps(tab, ensure_ascii=False, indent=1), encoding='utf-8')
    img = RAIZ / 'docs/img'; img.mkdir(parents=True, exist_ok=True)
    # o leitor do executável só acha strings com japonês, então o lado traduzido não é comparável
    jogo = [c for c in cats if c not in INTERNAS and c != 'executavel']
    barras('Displayed text per category: Japanese original vs. a translation', [(EN.get(c, c), [jp[c]['caracteres'], tr[c]['caracteres']]) for c in jogo],
           ['Japanese (characters)', f'{ROTULO} (characters)'], img / 'volume_por_categoria.svg',
           'Characters of displayed text, control codes removed. Japanese uses 3 bytes per character in UTF-8; Latin text mostly 1.')
    barras('Same comparison in bytes (UTF-8): what the files must hold', [(EN.get(c, c), [jp[c]['bytes_utf8'], tr[c]['bytes_utf8']]) for c in jogo],
           ['Japanese (bytes)', f'{ROTULO} (bytes)'], img / 'bytes_por_categoria.svg', 'UTF-8 bytes of displayed text.')
    barras('Japanese text in the original, by category (characters)', [(EN.get(c, c), [jp[c]['caracteres']]) for c in cats],
           ['Japanese original'], img / 'jp_por_categoria.svg', 'All 64,161 entries, including internal/debug text.')
    for c in cats:
        print(f"{c:22} JP {jp[c]['registros']:6} regs {jp[c]['caracteres']:8} ch {jp[c]['bytes_utf8']:8} B | TR {tr[c]['registros']:6} regs {tr[c]['caracteres']:8} ch {tr[c]['bytes_utf8']:8} B  resto JP {tr[c]['kana_kanji']}")


if __name__ == '__main__':
    main()
