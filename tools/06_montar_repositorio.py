"""Passo 6: monta as duas pastas de publicação a partir da saída.

- repositorio/          (pode ser público): README, docs/, ferramentas/ e dados/ SEM o texto do jogo
                         (mapa de IDs com rótulos, endereços, tamanhos em bytes, códigos usados e medidas; cobertura;
                         censo de códigos; resumo).
- repositorio_texto_jp/ (publicação a decidir pelo mantenedor): o texto japonês em si, ou seja, os TSV por
                         categoria, os .pot por recurso, as mudanças da 1.1 e as transcrições de texto em imagem.
Uso: python -X utf8 -B 06_montar_repositorio.py
"""
import csv, json, re, shutil, hashlib, collections
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SAI = RAIZ / 'saida'
PUB = RAIZ / 'repositorio'
TXT = RAIZ / 'repositorio_texto_jp'
csv.field_size_limit(1 << 30)
JP = re.compile('[\u3040-\u30ff\u4e00-\u9fff\uff00-\uffef]+')
CODIGO = re.compile(r"\$![?!]\([^()\r\n\x00]+\)|\$\?[sm]\([^()\r\n\x00]*\)|[$@][A-Za-z0-9_]+(?:\([^()\r\n\x00]*\))?|%(?:\d+\$)?[-+#0 .0-9*]*[diufxXs%]")


def desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}[m.group(1)], t)


# a cópia pública não leva caminhos internos do projeto nem nomes de pastas de origem
PUBLICO = [
    ("parents[2] / 'originals'", "parents[2] / 'originals'"),
    ("", ''), ('', ''),
    ('', ''), ('', ''), ('(711 conteúdos', '(711 conteúdos'),
    ("ORIG / 'dlc_romfs'", "ORIG / 'dlc_romfs'"),
    ('', ''),
    ("parents[1] / 'inventario_texturas'", "parents[1] / 'inventario_texturas'"),
    ('Entrada: inventario_texturas/ (classificacao_texto.csv, telas.csv).', 'Entrada: inventario_texturas/ (classificacao_texto.csv, telas.csv).'),
    ("RAIZ / 'docs/img'", "RAIZ / 'docs/img'"),
]


def publico(codigo):
    for a, b in PUBLICO:
        codigo = codigo.replace(a, b)
    return codigo


def copiar_ferramentas():
    dst = PUB / 'tools'
    if dst.exists():
        shutil.rmtree(dst)
    (dst / 'mm4doc').mkdir(parents=True)
    for f in sorted((RAIZ / 'ferramentas').glob('0*.py')):
        (dst / f.name).write_text(publico(f.read_text(encoding='utf-8')), encoding='utf-8')
    for f in sorted((RAIZ / 'ferramentas/mm4doc').glob('*.py')):
        (dst / 'mm4doc' / f.name).write_text(publico(f.read_text(encoding='utf-8')), encoding='utf-8')


def mapa_sem_texto():
    """Uma linha por texto, sem o texto: o que é preciso para localizar e medir cada entrada."""
    linhas = []
    with (SAI / 'textos_jp/todos.tsv').open(encoding='utf-8') as f:
        for l in csv.DictReader(f, delimiter='\t'):
            if l['categoria'] == 'varredura_candidatos':
                continue
            t = desesc(l['texto'])
            info = json.loads(l['info']) if l['info'] else {}
            linhas.append(dict(categoria=l['categoria'], origem=l['origem'], arquivo=l['arquivo'], chave=l['chave'],
                               deslocamento=l['deslocamento'], vale_no_jogo=l['vale_no_jogo'],
                               bytes_utf8=len(t.encode('utf-8')), paginas=t.count('\0') + 1,
                               linhas_max=max(p.count('\n') + 1 for p in t.split('\0')),
                               codigos=' '.join(re.sub(r'\(.*\)$', '(…)', c) for c in CODIGO.findall(t)) if l['categoria'] not in ('scripts_nut', 'listas_internas') else '',
                               rotulo_script=info.get('rotulo', ''), mesmo_texto_que=' '.join(info.get('mesmo_texto_que', [])),
                               sha1_texto=hashlib.sha1(t.encode('utf-8')).hexdigest()[:12]))
    return linhas


def gravar(p, linhas):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(linhas)


def main():
    copiar_ferramentas()
    dados = PUB / 'data'
    dados.mkdir(parents=True, exist_ok=True)
    mapa = mapa_sem_texto()
    gravar(dados / 'mapa_de_textos.tsv', mapa)
    for nome in ('cobertura.tsv', 'medidas.json', 'resumo.json'):
        shutil.copy2(SAI / 'textos_jp' / nome, dados / nome)
    # censo de códigos: os exemplos são só referências (arquivo#chave); a coluna 'codigo' das escolhas traz as opções
    # japonesas, então no público ela vai abreviada
    cods = list(csv.DictReader((SAI / 'textos_jp/codigos_controle.tsv').open(encoding='utf-8'), delimiter='\t'))
    pub = [dict(c, codigo=re.sub(r'\(.*\)$', '(…)', c['codigo'])) for c in cods]
    agreg = collections.OrderedDict()
    for c in pub:
        a = agreg.setdefault(c['codigo'], dict(c, ocorrencias=0, registros=0))
        a['ocorrencias'] += int(c['ocorrencias']); a['registros'] += int(c['registros'])
    gravar(dados / 'codigos_controle.tsv', list(agreg.values()))
    inv = list(csv.DictReader((SAI / 'inventario/arquivos.csv').open(encoding='utf-8-sig')))
    gravar(dados / 'inventario_arquivos.tsv', [{k: v for k, v in r.items() if k != 'amostra'} for r in inv])
    # mapa da texto em imagem sem a transcrição
    img = list(csv.DictReader((SAI / 'imagens/texto_em_imagem.tsv').open(encoding='utf-8'), delimiter='\t'))
    comp = SAI / 'textos_ptbr_v108/volumes.json'
    if comp.exists():
        shutil.copy2(comp, dados / 'comparacao_volumes.json')
    fonte = lambda r: dict(r, classe='fonte', observacao='glyph sheet; not extracted') if r.get('classe') == 'fonte_codex' else r
    gravar(dados / 'texturas_com_texto.tsv', [{k: (JP.sub('…', v) if k == 'observacao' else v) for k, v in fonte(r).items() if k != 'texto'} for r in img])

    # pacote do texto japonês
    if TXT.exists():
        shutil.rmtree(TXT)
    shutil.copytree(SAI / 'textos_jp', TXT / 'textos', ignore=shutil.ignore_patterns('resumo.json', 'cobertura.tsv', 'medidas.json'))
    shutil.copytree(SAI / 'locale', TXT / 'locale')
    shutil.copy2(SAI / 'imagens/texto_em_imagem.tsv', TXT / 'textos/texto_em_imagem.tsv')
    (TXT / 'README.md').write_text(
        '# Metal Max 4: Gekkou no Diva — extracted Japanese text\n\n'
        'This package holds the game text itself (script, names and descriptions in Japanese), whose rights belong to '
        'KADOKAWA GAMES. It is kept apart from the documentation repository, which contains no game text; the tools there '
        'regenerate this package from your own copy of the game.\n\n'
        '- `textos/todos.tsv` and one TSV per category: every text with the key that locates it '
        '(column meanings: `docs/DATA_DICTIONARY.md` in the documentation repository).\n'
        '- `textos/mudancas_1_1.tsv`: what Update 1.1 changed.\n'
        '- `textos/texto_em_imagem.tsv`: transcriptions of the textures with text.\n'
        '- `locale/ja_JP/`: one gettext `.pot` template per game resource (same convention as Metal Dreamers\' mm3-script).\n',
        encoding='utf-8')
    if (TXT / 'LEIA-ME.md').exists():
        (TXT / 'LEIA-ME.md').unlink()
    print('mapa:', len(mapa), 'linhas | ferramentas copiadas | pacote de texto em', TXT)


if __name__ == '__main__':
    main()
