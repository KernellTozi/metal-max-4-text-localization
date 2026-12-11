"""mm4.py — linha de comando única do kit de tradução do Metal Max 4 (JP).

  python -X utf8 mm4.py sources   [fontes]                          identifica e confere as fontes fornecidas
  python -X utf8 mm4.py validate  <po|tsv|pasta>... [fontes] [opções] confere tudo sem gravar (código 1 se houver erro)
  python -X utf8 mm4.py build     <po|tsv|pasta>... --out=<pasta nova> [--rom=<arquivo novo .3ds>] [fontes] [opções]
  python -X utf8 mm4.py check-code <po|tsv|pasta>...                só os códigos de controle (sem arquivos do jogo)
  python -X utf8 mm4.py ips-apply <arquivo> <patch.ips> <saída>      aplica um IPS (ex.: exefs/code.ips num .code)

Fontes: --base= --update= --dlc= --dlc-oficial= --dlc-extraida= --dlc-manifesto= --sem-update --sem-dlc
        (ou as variáveis MM4_ROM_JP, MM4_UPDATE_JP, MM4_DLC_ARCHIVE…; ver mm4doc/fontes.py)
Opções: --variants=BASE,UPDATE_1_1   --accept-changed-source (original divergente vira aviso, não erro)
        --no-hash (não calcula o SHA-256 das fontes; mais rápido)
Os passos 01–09 (inventário, exportação, .pot…) continuam como scripts próprios.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mm4kit import traducao as TR, codigos as K, ips, VERSION   # noqa: E402
from mm4kit.texto import ErroMontagem   # noqa: E402

FONTE_OPC = ('--base=', '--update=', '--dlc=', '--dlc-oficial=', '--dlc-extraida=', '--dlc-manifesto=',
             '--sem-update', '--sem-dlc')


def opcao(args, nome, padrao=None):
    for a in args:
        if a.startswith(nome + '='):
            return a.split('=', 1)[1]
    return padrao


def fontes(args):
    from mm4doc.fontes import Fontes
    return Fontes([a for a in args if a.startswith(FONTE_OPC)], conferir_hash='--no-hash' not in args)


def entradas(args):
    arqs = [a for a in args if not a.startswith('--')]
    if not arqs:
        sys.exit('informe ao menos um .po, .tsv ou pasta com traduções')
    e = TR.ler(arqs)
    print(f'{len(e)} entradas traduzidas lidas de {len(arqs)} caminho(s)')
    return e


def cmd_sources(args):
    F = fontes(args)
    print(json.dumps(F.resumo_fontes(), ensure_ascii=False, indent=1, default=str))
    return 1 if F.relatorio.get('erros') else 0


def cmd_check_code(args):
    erros = avisos = 0
    for e in entradas(args):
        if e.original is None:
            continue
        for p in K.conferir(e.original, e.traducao):
            if p.nivel == 'erro':
                erros += 1
                print(f'ERRO  {e.fonte} {e.origem}/{e.arquivo}#{e.chave}: {p.mensagem}')
            else:
                avisos += 1
    print(f'{erros} erro(s), {avisos} aviso(s)')
    return 1 if erros else 0


def _montar(args, so_conferir):
    from mm4kit import montar as MO
    ents = entradas(args)
    F = fontes(args)
    variantes = tuple(opcao(args, '--variants', 'BASE,UPDATE_1_1').split(','))
    saida = opcao(args, '--out')
    if not so_conferir and not saida:
        sys.exit('build precisa de --out=<pasta nova>')
    try:
        rel = MO.montar(F, ents, Path(saida or '.'), aceitar_divergencia='--accept-changed-source' in args,
                        variantes=variantes, rom=opcao(args, '--rom'), so_conferir=so_conferir)
    except ErroMontagem as ex:
        print(f'ERRO: {ex}')
        return 1
    for e in rel['erros'][:200]:
        print('ERRO ', e)
    for a in rel['divergentes'][:50]:
        print('DIVERGENTE ', a)
    print(f"{len(rel['erros'])} erro(s), {len(rel['avisos'])} aviso(s), {len(rel['divergentes'])} divergente(s) "
          f"entre BASE e 1.1, {rel['compartilhadas']} tradução(ões) da BASE reaproveitada(s) na 1.1")
    for v, r in rel['por_variante'].items():
        print(f"  {v}: {r['arquivos_romfs']} arquivo(s) da RomFS, code.ips={'sim' if r['patch_code'] else 'não'}, "
              f"conferência {r['conferencia']}")
    if 'rom' in rel:
        print(f"  cartucho: {rel['rom']['arquivo']} conferência ok={rel['rom']['conferencia']['ok']}")
    if not so_conferir:
        print(f'gravado em {saida} (relatorio.json)')
    return 1 if rel['erros'] else 0


def cmd_ips_apply(args):
    a, p, s = (Path(x) for x in args[:3])
    if s.exists():
        sys.exit(f'{s} já existe')
    s.write_bytes(ips.aplicar(a.read_bytes(), p.read_bytes()))
    print(f'gravado {s}')
    return 0


def main(argv):
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__.strip()); print(f'kit {VERSION}'); return 0
    cmd, args = argv[0], argv[1:]
    tabela = {'sources': cmd_sources, 'validate': lambda a: _montar(a, True), 'build': lambda a: _montar(a, False),
              'check-code': cmd_check_code, 'ips-apply': cmd_ips_apply}
    if cmd not in tabela:
        print(f'comando desconhecido: {cmd}\n'); print(__doc__.strip()); return 2
    return tabela[cmd](args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
