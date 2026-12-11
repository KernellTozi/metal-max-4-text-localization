"""Passo 6: monta as duas pastas de publicação a partir da saída.

- repositorio/          (pode ser público): README, docs/, ferramentas/ e dados/ SEM o texto do jogo
                         (mapa de IDs com rótulos, endereços, tamanhos em bytes, códigos usados e medidas; cobertura;
                         censo de códigos; resumo).
- repositorio_texto_jp/ (publicação a decidir pelo mantenedor): o texto japonês em si, ou seja, os TSV por
                         categoria, os .pot por recurso, as mudanças da 1.1 e as transcrições de texto em imagem.
No fim roda a AUDITORIA DE PUBLICAÇÃO (`auditar`), que olha cada arquivo de repositorio/ e termina com código 1 se
achar conteúdo proibido: extensão de arquivo do jogo, arquivo grande, japonês fora dos exemplos técnicos curtos
permitidos, caminho local, e-mail pessoal, nome de pasta privada ou de site (lista privada em
06_regras_publicacao.json, que não vai para o público). Nada é enviado: publicar é sempre um passo manual.
Uso: python -X utf8 -B 06_montar_repositorio.py            (monta e audita)
     python -X utf8 -B 06_montar_repositorio.py --auditar  (só audita a pasta repositorio/ como está)
Rodado de dentro de um clone público (pasta tools/), não copia ferramentas: só audita.
"""
import csv, json, re, sys, shutil, hashlib, collections
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PRIVADO = Path(__file__).resolve().parent.name == 'ferramentas'   # cópia de trabalho do mantenedor
SAI = RAIZ / 'saida'
PUB = RAIZ / 'repositorio' if PRIVADO else RAIZ
TXT = RAIZ / 'repositorio_texto_jp'
csv.field_size_limit(1 << 30)
JP = re.compile('[\u3040-\u30ff\u4e00-\u9fff\uff00-\uffef]+')
CODIGO = re.compile(r"\$![?!]\([^()\r\n\x00]+\)|\$\?[sm]\([^()\r\n\x00]*\)|[$@][A-Za-z0-9_]+(?:\([^()\r\n\x00]*\))?|%(?:\d+\$)?[-+#0 .0-9*]*[diufxXs%]")


def desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}[m.group(1)], t)


# a cópia pública não leva caminhos internos do projeto nem nomes de pastas de origem: as regras ficam num arquivo
# privado (se ficassem aqui, a própria regra seria apagada ao copiar este arquivo)
REGRAS = Path(__file__).with_name('06_regras_publicacao.json')
_R = json.loads(REGRAS.read_text(encoding='utf-8')) if REGRAS.exists() else {}
PUBLICO = [tuple(x) for x in _R.get('substituicoes', [])]
PROIBIDOS = _R.get('proibidos', [])
# o que vai para o público (o resto de ferramentas/ é privado)
PUBLICAR = ['0[0-9]_*.py', 'mm4.py', 'mm4doc/*.py', 'mm4kit/*.py', 'testes/*.py']
NAO_PUBLICAR = {'10_dialogos_pendentes.py'}


def publico(codigo):
    for a, b in PUBLICO:
        codigo = codigo.replace(a, b)
    return codigo


def copiar_ferramentas():
    dst = PUB / 'tools'
    if dst.exists():
        shutil.rmtree(dst)
    for padrao in PUBLICAR:
        for f in sorted((RAIZ / 'ferramentas').glob(padrao)):
            if f.name in NAO_PUBLICAR or '__pycache__' in f.parts:
                continue
            d = dst / f.relative_to(RAIZ / 'ferramentas')
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_text(publico(f.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')


# ---------------------------------------------------------------- auditoria de publicação
EXT_PROIBIDA = {'.3ds', '.cci', '.cia', '.cxi', '.app', '.tmd', '.tik', '.nds', '.bin', '.code', '.ips', '.bps', '.xdelta',
                '.msg', '.nam', '.arr', '.set', '.nut', '.bcfnt', '.bclim', '.bcma', '.bclyt', '.darc', '.arc', '.cgfx',
                '.bcmdl', '.moflex', '.bcwav', '.bcstm', '.mp4', '.wav', '.ogg', '.po', '.pot', '.mo', '.sav', '.zip', '.7z',
                '.rar', '.key', '.pem', '.pyc', '.png', '.jpg', '.ttf', '.otf', '.woff', '.woff2', '.bak', '.p12', '.pfx',
                '.vcdiff', '.bctex', '.f3xt', '.bcsar', '.tex'}
# arquivos de segredo ou chave, pelo nome (qualquer pasta)
NOMES_PROIBIDOS = {'credentials.json', 'aes_keys.txt', 'seeddb.bin', '.env', 'id_rsa', 'id_ed25519', 'boot9.bin',
                   'secret_sector.bin', 'movable.sed'}
IMAGENS_OK = 'docs/img/'            # só gráficos próprios (SVG) ficam aqui
LIMITE_BYTES = 8 << 20
# exemplos técnicos curtos são permitidos (padrões nas ferramentas, exemplos nas docs); corpus não:
# limite de caracteres japoneses por arquivo e de tamanho de cada trecho contínuo
JP_POR_ARQUIVO = {'tools/': 600, 'docs/': 250, 'README.md': 60, 'data/': 0}
JP_TRECHO_MAX = 24
LOCAL = re.compile(r'(?<![A-Za-z])[A-Z]:[\\/](?:Users|Proj[a-z]+|Documents)|/home/[a-z][^/\s]*/|/Users/[A-Za-z][^/\s]*/')
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')


def padroes_gitignore(raiz):
    gi = raiz / '.gitignore'
    if not gi.is_file():
        return []
    return [l.strip() for l in gi.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith(('#', '!'))]


def ignorado(rel, padroes):
    """O git não levaria este caminho (pastas e arquivos que o próprio usuário cria ao rodar as ferramentas)."""
    import fnmatch
    partes = rel.split('/')
    for pat in padroes:
        if pat.endswith('/'):
            if any(fnmatch.fnmatchcase(c, pat[:-1].lstrip('/')) for c in partes[:-1]):
                return True
        elif fnmatch.fnmatchcase(partes[-1], pat) or fnmatch.fnmatchcase(rel, pat.lstrip('/')):
            return True
    return False


def arquivos_do_git(raiz):
    """(arquivos que o git levaria, rastreados apesar do .gitignore) num clone; (None, []) fora de um clone.
    'Levaria' = rastreados (inclusive os preparados para commit) + não rastreados que o .gitignore não bloqueia.
    Um arquivo já rastreado continua indo para o GitHub mesmo que o .gitignore passe a citá-lo."""
    import shutil as _sh, subprocess
    if not (Path(raiz) / '.git').exists() or not _sh.which('git'):
        return None, []
    def ls(*a):
        r = subprocess.run(['git', '-C', str(raiz), '-c', 'core.quotepath=off', 'ls-files', '-z', *a],
                           capture_output=True, check=True)
        return [x for x in r.stdout.decode('utf-8').split('\0') if x]
    levaria = set(ls('--cached')) | set(ls('--others', '--exclude-standard'))
    return sorted(levaria), sorted(ls('--cached', '-i', '--exclude-standard'))


def blobs_do_indice(raiz) -> dict:
    """{caminho: bytes} de cada arquivo no ÍNDICE do git (o que o próximo commit leva), que pode ser diferente do
    disco: conteúdo preparado com git add e depois mudado ou apagado só na cópia local."""
    import subprocess
    r = subprocess.run(['git', '-C', str(raiz), '-c', 'core.quotepath=off', 'ls-files', '-s', '-z'],
                       capture_output=True, check=True)
    entradas = []
    for x in r.stdout.decode('utf-8').split('\0'):
        if x:
            info, caminho = x.split('\t', 1)
            modo, sha, _estagio = info.split()
            if modo != '160000':          # submódulo não tem conteúdo aqui
                entradas.append((caminho, sha))
    if not entradas:
        return {}
    r = subprocess.run(['git', '-C', str(raiz), 'cat-file', '--batch'], capture_output=True, check=True,
                       input=''.join(f'{sha}\n' for _, sha in entradas).encode())
    out, pos = {}, 0
    for caminho, _sha in entradas:
        fim = r.stdout.index(b'\n', pos)
        tam = int(r.stdout[pos:fim].split()[2])
        out[caminho] = r.stdout[fim + 1:fim + 1 + tam]
        pos = fim + 1 + tam + 1
    return out


def conferir_conteudo(rel: str, ext: str, dados: bytes, onde: str = '') -> list[str]:
    """Problemas no CONTEÚDO de um arquivo (texto do jogo, caminhos locais, e-mails, termos privados, tamanho)."""
    erros, rot = [], f'{rel}{onde}'
    if len(dados) > LIMITE_BYTES:
        erros.append(f'{rot}: {len(dados) >> 20} MB (limite {LIMITE_BYTES >> 20} MB)')
    try:
        t = dados.decode('utf-8')
    except UnicodeDecodeError:
        return erros + [f'{rot}: binário']
    trechos = JP.findall(t)
    n_jp = sum(len(x) for x in trechos)
    lim = next((v for k, v in JP_POR_ARQUIVO.items() if rel.startswith(k)), 0)
    if n_jp > lim:
        erros.append(f'{rot}: {n_jp} caracteres japoneses (limite {lim}): parece corpus do jogo')
    longos = [x for x in trechos if len(x) > JP_TRECHO_MAX]
    if longos:
        erros.append(f'{rot}: trecho japonês com {len(longos[0])} caracteres (máximo {JP_TRECHO_MAX})')
    for m in LOCAL.finditer(t):
        erros.append(f'{rot}: caminho local {m.group()!r}')
    for m in EMAIL.finditer(t):
        if not m.group().endswith(('users.noreply.github.com', 'noreply@anthropic.com', '@example.com')):
            erros.append(f'{rot}: e-mail {m.group()!r}')
    for w in PROIBIDOS:
        if w in t:
            erros.append(f'{rot}: termo privado {w!r}')
    if rel.startswith('data/') and ext == '.tsv':
        cab = t.split('\n', 1)[0].replace('\r', '').split('\t')
        if 'texto' in cab or 'traducao' in cab or 'msgstr' in cab:
            erros.append(f'{rot}: coluna de texto do jogo/tradução')
    return erros


def auditar(raiz=None) -> list[str]:
    """Problemas que impedem a publicação (lista vazia = pode publicar). Num clone, olha o que o git levaria
    (rastreados, preparados e não rastreados fora do .gitignore) e acusa arquivos rastreados que o .gitignore cita;
    o conteúdo é conferido no disco E no índice do git (os bytes que o próximo commit leva), inclusive de arquivos
    preparados e apagados do disco. Fora de um clone, simula o .gitignore. Confere também que o .gitignore bloqueia cada extensão proibida e as pastas
    de saída. Não apaga nem tira nada do git: só lista."""
    raiz = Path(raiz or PUB)
    erros = []
    padroes = padroes_gitignore(raiz)
    do_git, rastreados_ignorados = arquivos_do_git(raiz)
    for rel in rastreados_ignorados:
        erros.append(f'{rel}: rastreado pelo git apesar do .gitignore (iria para o GitHub; tire com git rm --cached)')
    for e in sorted(EXT_PROIBIDA - {'.png', '.jpg', '.pyc'}):
        if padroes and not ignorado(f'x/a{e}', padroes):
            erros.append(f'.gitignore não bloqueia *{e}')
    for d in ('saida', 'romfs', 'exefs', 'build', 'layeredfs'):
        if padroes and not ignorado(f'{d}/a.txt', padroes):
            erros.append(f'.gitignore não bloqueia {d}/')
    indice = blobs_do_indice(raiz) if do_git is not None else {}
    if do_git is not None:
        candidatos = [raiz / r for r in do_git if (raiz / r).is_file() or r in indice]
    else:
        candidatos = [f for f in sorted(raiz.rglob('*')) if f.is_file()
                      and '.git' not in f.relative_to(raiz).parts and '__pycache__' not in f.relative_to(raiz).parts
                      and not ignorado(f.relative_to(raiz).as_posix(), padroes)]
    for f in candidatos:
        rel = f.relative_to(raiz).as_posix()
        if f.name.lower() in NOMES_PROIBIDOS:
            erros.append(f'{rel}: arquivo de chave ou segredo')
            continue
        ext = f.suffix.lower()
        if ext in EXT_PROIBIDA and not (ext in ('.png', '.jpg') and rel.startswith(IMAGENS_OK)):
            erros.append(f'{rel}: tipo de arquivo proibido ({ext})')
            continue
        disco = f.read_bytes() if f.is_file() else None
        if disco is not None:
            erros += conferir_conteudo(rel, ext, disco)
        if rel in indice and indice[rel] != disco:
            onde = ' (no índice do git; apagado do disco)' if disco is None else ' (no índice do git, diferente do disco)'
            erros += conferir_conteudo(rel, ext, indice[rel], onde)
    for obrig in ('README.md', '.gitignore'):
        if not (raiz / obrig).exists():
            erros.append(f'{obrig} ausente')
    return erros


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
    if '--auditar' in sys.argv or not PRIVADO:
        return fim(auditar())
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
    fim(auditar())


def fim(erros):
    for e in erros[:200]:
        print('PROIBIDO:', e)
    print('AUDITORIA DE PUBLICAÇÃO:', 'ok' if not erros else f'{len(erros)} problema(s); NÃO publicar')
    if erros:
        sys.exit(1)


if __name__ == '__main__':
    main()
