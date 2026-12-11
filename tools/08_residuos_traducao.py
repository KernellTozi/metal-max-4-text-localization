"""Passo 8: japonês que sobrou numa tradução, a partir da exportação da montagem (02 com --montagem).

Conta só kana e kanji: a pontuação japonesa (「」！ etc.) pode ficar de propósito. Cada registro com japonês recebe uma
classe e o motivo (as classes estão em docs/LEFTOVERS.md):
- visivel                    o jogo mostra este texto em uso normal (pela estrutura do formato);
- potencialmente_visivel     formato de texto exibível, mas o uso não foi comprovado (ex.: string do executável
                             com referência no código; literal de script que não é rótulo);
- chave_interna              o japonês é identificador e deve continuar em japonês (rótulo CRC32 de script, argumento
                             de $!?()/$!!() cujo nome a tabela name_npc.arr da montagem já resolve para texto traduzido);
- antiga_sem_referencia      string do executável sem nenhuma referência conhecida (nem ponteiro absoluto, nem ADR).
                             NÃO é prova de que está sem uso: o endereço pode ser calculado de outra forma;
- ruido_binario              candidato da varredura em arquivo sem leitor (pixels, áudio);
- preservado_intencionalmente  chave listada no arquivo do tradutor (--preservar=<tsv com origem, arquivo, chave>);
- confirmar_em_gameplay      entrada de teste, reserva ou depuração (padrão no nome ou arquivo de teste): pode não
                             aparecer, mas só o jogo confirma.
Uso: python -X utf8 -B 08_residuos_traducao.py <nome da exportação em saida/> [--preservar=<tsv>]
Saída: saida/<nome>/residuos.tsv e residuos_resumo.json (sempre regravados; uma montagem sem japônes gera os dois
com zero linhas e termina com sucesso).
"""
import csv, json, re, sys, collections, zlib
from pathlib import Path

csv.field_size_limit(1 << 30)
KK = re.compile('[ぁ-ゖァ-ヺ一-鿿]')
FALANTE = re.compile(r'\$!([?!])\(([^()]+)\)')
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OPC = {a.split('=', 1)[0]: a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--') and '=' in a}
PASTA = Path(__file__).resolve().parents[1] / 'saida' / (ARGS[0] if ARGS else 'textos_ptbr_v108')
# padrão de teste/reserva: só quando o texto é curto (um nome), não quando a palavra aparece numa frase
RESERVA = re.compile(r'予備|ダミー|デバッグ|削除|偽|説明文不要|能力０|固定\d|NPC$|テスト|未定|◆')
CLASSES = ['visivel', 'potencialmente_visivel', 'confirmar_em_gameplay', 'antiga_sem_referencia', 'chave_interna',
           'preservado_intencionalmente', 'ruido_binario']
COLUNAS = ['classe', 'motivo', 'categoria', 'origem', 'arquivo', 'chave', 'caracteres_jp', 'texto']


def desesc(t):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', '\\': '\\'}.get(m.group(1), m.group(1)), t)


def crc(t):
    return f'{zlib.crc32(t.encode("utf-8")) & 0xFFFFFFFF:08X}'


def carregar(pasta):
    linhas = list(csv.DictReader((pasta / 'todos.tsv').open(encoding='utf-8'), delimiter='\t'))
    nomes_npc = {}   # CRC32 do nome original -> nome que a montagem mostra
    for l in linhas:
        if l['categoria'] == 'nomes_npc':
            nomes_npc[l['chave'].upper()] = desesc(l['texto'])
    ids_msg = {l['chave'].upper() for l in linhas if l['categoria'] == 'dialogos'}
    return linhas, nomes_npc, ids_msg


def classificar(l, nomes_npc, ids_msg, preservar):
    cat, arq, t = l['categoria'], l['arquivo'], desesc(l['texto'])
    info = json.loads(l['info']) if l['info'] else {}
    if (l['origem'], arq, l['chave']) in preservar:
        return 'preservado_intencionalmente', 'listado pelo tradutor em --preservar'
    if cat == 'varredura_candidatos':
        return 'ruido_binario', 'fragmento em arquivo sem leitor (pixels, áudio, modelo)'
    if cat == 'scripts_nut':
        if crc(t) in ids_msg:
            return 'chave_interna', 'rótulo de script: o CRC32 dele é o ID de uma fala (não aparece na tela)'
        return 'potencialmente_visivel', 'literal de script que não é rótulo de fala (pode ir para a tela)'
    if cat == 'listas_internas':
        return 'chave_interna', 'lista de desenvolvimento (namelist.txt); o jogo não a exibe pelo que se sabe'
    if cat == 'dialogos':
        resto, chaves, falta = t, [], []
        for m in FALANTE.finditer(t):
            nome = nomes_npc.get(crc(m.group(2)))
            (chaves if nome is not None and not KK.search(nome) else falta).append(m.group(2))
        resto = FALANTE.sub('', t)
        if not KK.search(resto):
            if falta:
                return 'visivel', 'argumento de $!?()/$!!() sem nome traduzido em name_npc.arr (procura por CRC32)'
            return 'chave_interna', 'só no argumento de $!?()/$!!(): name_npc.arr da montagem já mostra o nome traduzido'
    curto = len(KK.findall(FALANTE.sub('', t))) <= 12
    if '/T00/' in arq or 'TEST' in arq.upper():
        return 'confirmar_em_gameplay', 'arquivo de teste (T00_TEST*): fora do jogo normal, a confirmar'
    if curto and RESERVA.search(t):
        return 'confirmar_em_gameplay', 'nome de reserva, teste ou dummy (予備/ダミー/デバッグ/◆…): a confirmar'
    if cat == 'executavel':
        ra, rd = info.get('refs_absolutas'), info.get('refs_adr')
        if ra is None:
            return 'potencialmente_visivel', 'string do executável (exportação sem o índice de referências: rode o 02 atual)'
        if ra or rd:
            return 'potencialmente_visivel', ('string do executável referenciada pelo código: '
                                              + ('ponteiro absoluto' if ra else '') + (' e ' if ra and rd else '') + ('ADR' if rd else ''))
        return 'antiga_sem_referencia', 'string do executável sem referência conhecida (pode ser cópia antiga ou endereço calculado)'
    if cat == 'nomes_npc':
        return 'visivel', 'nome de NPC mostrado no rótulo de quem fala e em $!!() (procura por CRC32)'
    if cat == 'tabelas_nam' and 'skill_table' in arq:
        return 'potencialmente_visivel', 'tabela de habilidades com nível (+1…MAX): exibição a confirmar'
    motivos = {'creditos': 'créditos finais', 'manual_eletronico': 'manual eletrônico (menu HOME), fora do jogo em si',
               'smdh_titulo': 'título no menu HOME', 'dlc_catalogo': 'lista de conteúdos para baixar',
               'dlc_nomes': 'nome de personagem/veículo da DLC', 'menu_interface': 'rótulo da interface',
               'nomes_falantes': 'nome de quem fala (seção NAME do .msg)', 'descricoes_set': 'descrição de item/habilidade',
               'tabelas_nam': 'lista de nomes ou mensagem do sistema', 'dialogos': 'fala'}
    return 'visivel', motivos.get(cat, cat)


def main():
    preservar = set()
    if '--preservar' in OPC:
        for r in csv.DictReader(Path(OPC['--preservar']).open(encoding='utf-8'), delimiter='\t'):
            preservar.add((r['origem'], r['arquivo'], r['chave']))
    todas, nomes_npc, ids_msg = carregar(PASTA)
    linhas = []
    for l in todas:
        if l['vale_no_jogo'] != 'sim' or not KK.search(desesc(l['texto'])):
            continue
        classe, motivo = classificar(l, nomes_npc, ids_msg, preservar)
        linhas.append(dict(classe=classe, motivo=motivo, categoria=l['categoria'], origem=l['origem'], arquivo=l['arquivo'],
                           chave=l['chave'], caracteres_jp=len(KK.findall(desesc(l['texto']))), texto=l['texto'][:300]))
    linhas.sort(key=lambda x: (CLASSES.index(x['classe']), x['motivo'], x['arquivo'], x['chave']))
    with (PASTA / 'residuos.tsv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, delimiter='\t', lineterminator='\n')
        w.writeheader(); w.writerows(linhas)
    por_classe = collections.Counter(l['classe'] for l in linhas)
    det = collections.defaultdict(lambda: collections.Counter())
    for l in linhas:
        det[f"{l['classe']} | {l['motivo']}"]['registros'] += 1
        det[f"{l['classe']} | {l['motivo']}"]['caracteres'] += l['caracteres_jp']
    resumo = dict(exportacao=PASTA.name, registros_com_japones=len(linhas),
                  por_classe={c: por_classe.get(c, 0) for c in CLASSES},
                  detalhes={k: dict(v) for k, v in sorted(det.items(), key=lambda x: (CLASSES.index(x[0].split(' |')[0]), -x[1]['registros']))})
    (PASTA / 'residuos_resumo.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(linhas)} registros com japonês em {PASTA.name}')
    for k, v in resumo['detalhes'].items():
        print(f"{v['registros']:6} {v['caracteres']:7}  {k}")


if __name__ == '__main__':
    main()
