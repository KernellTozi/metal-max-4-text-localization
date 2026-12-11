"""mm4.py — linha de comando única do kit de tradução do Metal Max 4 (JP).

  python -X utf8 mm4.py sources   [fontes]                          identifica e confere as fontes fornecidas
  python -X utf8 mm4.py validate  <po|tsv|pasta>... [fontes] [opções] confere tudo sem gravar (código 1 se houver erro)
  python -X utf8 mm4.py build     <po|tsv|pasta>... --out=<pasta nova> [--rom=<arquivo novo .3ds>] [fontes] [opções]
  python -X utf8 mm4.py check-code <po|tsv|pasta>...                só os códigos de controle (sem arquivos do jogo)
  python -X utf8 mm4.py ips-apply <arquivo> <patch.ips> <saída>      aplica um IPS (ex.: exefs/code.ips num .code)
  python -X utf8 mm4.py patch-make <original> <modificado> <saída.bps|.vcdiff>   patch de um arquivo (conferido)
  python -X utf8 mm4.py patch-apply <original> <patch.bps|.vcdiff> <saída>
  python -X utf8 mm4.py font-info <fonte.bcfnt>                      células, folhas, faixas da CMAP, caracteres
  python -X utf8 mm4.py font-add <fonte.bcfnt> <pasta de PNGs> <saída.bcfnt> [--metrics=<tsv>]
        PNG por caractere, do tamanho da célula, com o nome do código: U+00E1.png. Caractere novo é acrescentado
        (folhas novas; índices antigos não mudam); caractere que já existe é redesenhado. --metrics: TSV com
        colunas codigo, esquerda, largura, avanco (sem ele: largura até a última coluna com tinta, avanço +1)
  python -X utf8 mm4.py check-width <fonte.bcfnt> <po|tsv|pasta>... [--max=<pixels>]
        largura em pixels de cada linha traduzida (CWDH); aviso se passar da linha mais larga do original;
        erro (código 1) se passar de --max ou usar caractere que a fonte não tem
  python -X utf8 mm4.py texture-export <arquivo> <saída.png> [--name=<textura do CGFX>] [--flip]
  python -X utf8 mm4.py texture-import <arquivo> <imagem.png> <saída> [--name=...] [--flip]
        F3XT (.tex), BCLIM, CGFX (.bcres/.bctex), comprimidos ou não; mesmo tamanho e formato; conferido lendo de
        volta. ETC1/ETC1A4: só exporta. Arquivos de map/tex/pack: extraia a entrada antes (ver docs/MODULES.md)

Fontes: --base= --update= --dlc= --dlc-oficial= --dlc-extraida= --dlc-manifesto= --sem-update --sem-dlc
        (ou as variáveis MM4_ROM_JP, MM4_UPDATE_JP, MM4_DLC_ARCHIVE…; ver mm4doc/fontes.py)
Opções: --variants=BASE,UPDATE_1_1 (sem a opção: BASE e, se a Update foi fornecida, UPDATE_1_1; pedida e sem a
        fonte, ou nome desconhecido: erro)   --accept-changed-source (original divergente vira aviso, não erro)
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


def entradas(args, estatisticas=None):
    arqs = [a for a in args if not a.startswith('--')]
    if not arqs:
        sys.exit('informe ao menos um .po, .tsv ou pasta com traduções')
    est = {} if estatisticas is None else estatisticas
    e = TR.ler(arqs, estatisticas=est)
    print(f"{est.get('lidas', 0)} entrada(s) lidas de {len(arqs)} caminho(s): {est.get('traduzidas', 0)} traduzida(s) "
          f"({est.get('vazias_intencionais', 0)} vazia(s) de propósito), {est.get('nao_traduzidas', 0)} sem tradução, "
          f"{est.get('fuzzy', 0)} fuzzy (ignoradas)")
    return e


def cmd_sources(args):
    F = fontes(args)
    print(json.dumps(F.resumo_fontes(), ensure_ascii=False, indent=1, default=str))
    return 1 if F.relatorio.get('erros') else 0


def cmd_check_code(args):
    """Só os códigos de controle, sem arquivos do jogo: precisa do texto original em cada entrada (msgid do .po ou
    coluna 'original' do .tsv). Entradas sem original NÃO são validadas, e isso é dito; nenhuma validada = código 1."""
    erros = avisos = validadas = 0
    ignoradas = {}
    ents = entradas(args)
    for e in ents:
        if e.original is None:
            ignoradas['sem texto original (coluna original/msgid)'] = ignoradas.get('sem texto original (coluna original/msgid)', 0) + 1
            continue
        validadas += 1
        for p in K.conferir(e.original, e.traducao):
            if p.nivel == 'erro':
                erros += 1
                print(f'ERRO  {e.fonte} {e.origem}/{e.arquivo}#{e.chave}: {p.mensagem}')
            else:
                avisos += 1
                print(f'aviso {e.fonte} {e.origem}/{e.arquivo}#{e.chave}: {p.mensagem}')
    n_ign = sum(ignoradas.values())
    print(f'{len(ents)} entrada(s) traduzida(s): {validadas} validada(s), {n_ign} ignorada(s)'
          + (' (' + '; '.join(f'{v} {k}' for k, v in ignoradas.items()) + ')' if ignoradas else ''))
    print(f'{erros} erro(s), {avisos} aviso(s)')
    if not validadas:
        print('nenhuma entrada foi validada: isto NÃO é uma validação (inclua o texto original)')
        return 1
    if n_ign:
        print('validação PARCIAL: as entradas ignoradas não foram conferidas (use validate com as fontes do jogo)')
    return 1 if erros else 0


def _montar(args, so_conferir):
    from mm4kit import montar as MO
    est = {}
    ents = entradas(args, est)
    F = fontes(args)
    variantes = MO.variantes_pedidas(opcao(args, '--variants'))
    saida = opcao(args, '--out')
    if not so_conferir and not saida:
        sys.exit('build precisa de --out=<pasta nova>')
    try:
        rel = MO.montar(F, ents, Path(saida or '.'), aceitar_divergencia='--accept-changed-source' in args,
                        variantes=variantes, rom=opcao(args, '--rom'), so_conferir=so_conferir,
                        proveniencia=est.get('_proveniencia'))
    except ErroMontagem as ex:
        print(f'ERRO: {ex}')
        return 1
    for e in rel['erros'][:200]:
        print('ERRO ', e)
    for a in rel['divergentes'][:50]:
        print('DIVERGENTE ', a)
    print(f"{len(rel['erros'])} erro(s), {len(rel['avisos'])} aviso(s), {len(rel['divergentes'])} divergente(s) "
          f"entre BASE e 1.1, {rel['compartilhadas']} tradução(ões) da BASE reaproveitada(s) na 1.1")
    pv = rel.get('proveniencia') or {}
    print(f"  proveniência das traduções: {pv.get('conferidas', 0)} conferida(s), {pv.get('nao_verificaveis', 0)} "
          f"não verificável(is) (opcional), {pv.get('divergentes', 0)} divergente(s)")
    print(f"  variantes: {', '.join(rel['variantes']['montadas'])}{' (automático)' if rel['variantes']['automatica'] else ''}")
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
    s = _novo(s, a, p)
    s.write_bytes(ips.aplicar(a.read_bytes(), p.read_bytes()))
    print(f'gravado {s}')
    return 0


def _novo(caminho, *origens):
    s = Path(caminho)
    if s.exists():
        sys.exit(f'{s} já existe (escolha um arquivo novo)')
    if any(s.resolve() == Path(o).resolve() for o in origens):
        sys.exit('a saída não pode ser um dos arquivos de entrada')
    if not s.parent.exists():
        sys.exit(f'a pasta {s.parent} não existe')
    return s


LIMITE_PATCH = 256 << 20


def cmd_patch_make(args):
    from mm4kit import patch as P
    if len([a for a in args if not a.startswith('--')]) < 3:
        sys.exit('uso: patch-make <original> <modificado> <saída.bps|.vcdiff>')
    a, b, s = [Path(x) for x in args if not x.startswith('--')][:3]
    s = _novo(s, a, b)
    if max(a.stat().st_size, b.stat().st_size) > LIMITE_PATCH and '--force' not in args:
        sys.exit('arquivo grande demais para o gerador em Python (mais de 256 MiB): para o cartucho inteiro use a '
                 'pasta LayeredFS ou um gerador externo; --force tenta mesmo assim')
    src, dst = a.read_bytes(), b.read_bytes()
    if s.suffix.lower() == '.bps':
        pt = P.make_bps(src, dst)
        assert P.apply_bps(src, pt) == dst
    elif s.suffix.lower() in ('.vcdiff', '.xdelta'):
        pt = P.make_vcdiff(src, dst)
        assert P.apply_vcdiff(src, pt) == dst
    else:
        sys.exit('extensão da saída: .bps, .vcdiff ou .xdelta')
    s.write_bytes(pt)
    print(f'gravado {s} ({len(pt)} bytes; aplicado e conferido)')
    return 0


def cmd_patch_apply(args):
    from mm4kit import patch as P
    a, pt, s = (Path(x) for x in args[:3])
    s = _novo(s, a, pt)
    src, dados = a.read_bytes(), pt.read_bytes()
    out = P.apply_bps(src, dados) if dados[:4] == b'BPS1' else P.apply_vcdiff(src, dados)
    s.write_bytes(out)
    print(f'gravado {s} ({len(out)} bytes)')
    return 0


def cmd_font_info(args):
    from mm4kit import fonte as FT
    f = FT.Fonte(Path(args[0]).read_bytes())
    print(json.dumps(f.info(), ensure_ascii=False, indent=1))
    latinos = ''.join(c for c in 'áàâãäéèêëíìîïóòôõöúùûüçñÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ¡¿ªº' if ord(c) not in f.mapa)
    print(f'ASCII ausente: {"".join(chr(c) for c in range(0x20, 0x7F) if c not in f.mapa)!r}')
    print(f'acentuadas ausentes: {latinos}')
    return 0


def cmd_font_add(args):
    from mm4kit import fonte as FT
    pos = [a for a in args if not a.startswith('--')]
    if len(pos) < 3:
        sys.exit('uso: font-add <fonte.bcfnt> <pasta de PNGs> <saída.bcfnt> [--metrics=<tsv>]')
    ent, pasta, s = Path(pos[0]), Path(pos[1]), _novo(pos[2], pos[0])
    f = FT.Fonte(ent.read_bytes())
    met = {}
    if opcao(args, '--metrics'):
        linhas = Path(opcao(args, '--metrics')).read_text(encoding='utf-8-sig').splitlines()
        cab = linhas[0].split('	')
        for ln in linhas[1:]:
            if ln.strip():
                r = dict(zip(cab, ln.split('	')))
                met[int(r['codigo'].upper().replace('U+', ''), 16)] = r
    novos, redes = {}, {}
    for png in sorted(pasta.glob('*.png')):
        try:
            cod = int(png.stem.upper().replace('U+', ''), 16)
        except ValueError:
            sys.exit(f'{png.name}: o nome precisa ser o código do caractere (ex.: U+00E1.png)')
        m = met.get(cod, {})
        n = FT.novo_glifo_png(f, png, int(m.get('esquerda') or 0),
                              int(m['largura']) if m.get('largura') else None,
                              int(m['avanco']) if m.get('avanco') else None)
        (redes if cod in f.mapa else novos)[chr(cod)] = n
    if not novos and not redes:
        sys.exit(f'nenhum PNG em {pasta}')
    dados = f.redesenhar(redes) if redes else f.dados
    out, mapa = FT.Fonte(dados).acrescentar(novos) if novos else (dados, {})
    s.write_bytes(out)
    f2 = FT.Fonte(out)
    print(f'{len(mapa)} caractere(s) acrescentado(s), {len(redes)} redesenhado(s); folhas {f.folhas} -> {f2.folhas}; '
          f'gravado {s} (conferido: índices e folhas antigas iguais)')
    return 0


def cmd_check_width(args):
    from mm4kit import fonte as FT
    pos = [a for a in args if not a.startswith('--')]
    if len(pos) < 2:
        sys.exit('uso: check-width <fonte.bcfnt> <po|tsv|pasta>... [--max=<pixels>]')
    f = FT.Fonte(Path(pos[0]).read_bytes())
    maximo = int(opcao(args, '--max', '0')) or None
    erros = avisos = 0
    faltam = set()
    for e in entradas(pos[1:]):
        w = FT.larguras_texto(f, e.traducao)
        nome = f'{e.origem}/{e.arquivo}#{e.chave}'
        if w['faltando']:
            faltam.update(w['faltando'])
            erros += 1
            print(f'ERRO  {nome}: caractere(s) sem glifo nesta fonte: {"".join(w["faltando"])}')
        est = ' (com substituição: estimativa por baixo)' if w['com_substituicao'] else ''
        if maximo and w['maior'] > maximo:
            erros += 1
            print(f'ERRO  {nome}: linha com {w["maior"]} px, limite {maximo}{est}')
        elif e.original is not None:
            limite = FT.larguras_texto(f, e.original)['maior']
            if w['maior'] > limite:
                avisos += 1
                print(f'aviso {nome}: linha com {w["maior"]} px; a mais larga do original tem {limite}{est}')
    if faltam:
        print(f'caracteres que a fonte não tem: {"".join(sorted(faltam))} (font-add acrescenta)')
    print(f'{erros} erro(s), {avisos} aviso(s). Medida pelo CWDH desta fonte; confirme no jogo.')
    return 1 if erros else 0


def _textura(args):
    from mm4kit import textura as TX
    t = TX.abrir(Path(args[0]).read_bytes())
    if isinstance(t, TX.CGFX):
        nome = opcao(args, '--name')
        if nome is None:
            if len(t.texturas) != 1:
                sys.exit(f'CGFX com {len(t.texturas)} texturas; escolha com --name=: {", ".join(t.texturas)}')
            nome = next(iter(t.texturas))
        if nome not in t.texturas:
            sys.exit(f'--name={nome}: não existe ({", ".join(t.texturas)})')
        return TX, t.texturas[nome]
    return TX, t


def cmd_texture_export(args):
    pos = [a for a in args if not a.startswith('--')]
    TX, t = _textura(args)
    s = _novo(pos[1], pos[0])
    TX.para_png(t, s, virar='--flip' in args)
    print(json.dumps(t.info(), ensure_ascii=False))
    print(f'gravado {s}')
    return 0


def cmd_texture_import(args):
    pos = [a for a in args if not a.startswith('--')]
    TX, t = _textura(args)
    s = _novo(pos[2], pos[0], pos[1])
    out = t.trocar(TX.de_png(t, pos[1], virar='--flip' in args))
    s.write_bytes(out)
    print(f'gravado {s} (lido de volta e conferido)')
    return 0


def main(argv):
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__.strip()); print(f'kit {VERSION}'); return 0
    cmd, args = argv[0], argv[1:]
    tabela = {'sources': cmd_sources, 'validate': lambda a: _montar(a, True), 'build': lambda a: _montar(a, False),
              'check-code': cmd_check_code, 'ips-apply': cmd_ips_apply, 'patch-make': cmd_patch_make,
              'patch-apply': cmd_patch_apply, 'font-info': cmd_font_info, 'font-add': cmd_font_add,
              'check-width': cmd_check_width, 'texture-export': cmd_texture_export,
              'texture-import': cmd_texture_import}
    if cmd not in tabela:
        print(f'comando desconhecido: {cmd}\n'); print(__doc__.strip()); return 2
    return tabela[cmd](args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
