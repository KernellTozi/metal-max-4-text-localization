"""Montagem de uma tradução: entradas (PO/TSV) → arquivos do jogo por variante, com conferência completa.

Variantes (cada uma calculada a partir dos SEUS arquivos; endereços do executável não são iguais entre elas):
- BASE        cartucho sem atualização: RomFS da partição 0 + .code do cartucho;
- UPDATE_1_1  jogo com a Update 1.1 instalada: os arquivos que a 1.1 traz substituem os do cartucho (a mesma regra do
              jogo: o caminho que existe na 1.1 vale no lugar do cartucho) + .code da 1.1.
Compartilhamento: uma tradução feita para 'base' vale também para a 1.1 quando a 1.1 tem a mesma chave com o MESMO
texto original (strings do executável: o mesmo texto, endereço diferente). Se o original da 1.1 difere, a entrada
fica como DIVERGENTE no relatório e precisa de tradução própria (origem 'update').
DLC: cada conteúdo é tratado à parte (dlc/<índice>): arquivos traduzidos + o conteúdo .app reconstruído quando há uma
fonte sem cifra daquele índice. Manual (base/manual) e título do HOME (exefs/icon): arquivos à parte (não há
LayeredFS para eles; o cartucho reconstruído com --rom inclui o ícone, não o manual).

Entrega (nada fica pela metade): tudo é montado numa pasta temporária ao lado da saída; o cartucho (--rom), num
arquivo temporário ao lado do destino. O cartucho é relido e conferido (ROM.verificar) e só é entregue se `ok` for
verdadeiro. Depois o cartucho é renomeado para o nome final e, por último, a pasta (com relatorio.json, status 'ok').
Se algo falhar, o que esta execução já entregou é removido. Nada que já existe é sobrescrito.

Saída (pasta nova; montada numa pasta temporária ao lado e renomeada só no fim):
  layeredfs/<VARIANTE>/<TitleID>/romfs/...      arquivos traduzidos (estrutura do Azahar/Citra: load/mods/<TitleID>/)
  layeredfs/<VARIANTE>/<TitleID>/exefs/code.ips patch do .code descomprimido daquela variante
  dlc/<índice>/romfs/... e dlc/<índice>.app     DLC
  extras/base_manual/Manual.bcma, extras/<variante>/exefs/icon
  relatorio.json                                 entradas aplicadas, compartilhadas, divergentes, avisos, conferência
"""
from __future__ import annotations
import collections
import json
import shutil
import struct
import tempfile
from pathlib import Path

from mm4doc import formatos as F, conteiner as C
from . import texto as T, exe as E, ips, manual as M, romfs as R, lz, VERSION
from .texto import ErroMontagem, exigir

TITULO = '00040000000AFD00'
VARIANTES = ('BASE', 'UPDATE_1_1')
# formatos em que um texto vazio não funciona (o jogo procura ou mostra o nome): '<!empty>' é recusado neles
SEM_VAZIO = {'smdh', 'name_npc', 'nome_fixo', 'catalogo'}
ORIGEM_FONTE = {'base': 'base', 'base/manual': 'base', 'update': 'update'}   # dlc/<n> -> 'dlc'


def variantes_pedidas(texto: str | None):
    """'BASE,UPDATE_1_1' -> ('BASE', 'UPDATE_1_1'); None -> None (automático: as que as fontes permitirem)."""
    if texto is None:
        return None
    return tuple(v.strip().upper() for v in texto.split(',') if v.strip())


def escolher_variantes(variantes, tem_update: bool) -> tuple[tuple, bool]:
    """(variantes a montar, automática?). Pedido explícito: só nomes conhecidos, e cada uma precisa da sua fonte."""
    if variantes is None:
        return (('BASE', 'UPDATE_1_1') if tem_update else ('BASE',)), True
    desconhecidas = [v for v in variantes if v not in VARIANTES]
    exigir(not desconhecidas, f'variante desconhecida: {desconhecidas} (aceitas: {", ".join(VARIANTES)})')
    exigir(variantes, 'nenhuma variante pedida (aceitas: BASE, UPDATE_1_1)')
    exigir(tem_update or 'UPDATE_1_1' not in variantes,
           'a variante UPDATE_1_1 foi pedida, mas a Update 1.1 não foi fornecida (--update=)')
    return tuple(dict.fromkeys(variantes)), False


def _gravar_relatorio(pasta: Path, rel: dict):
    (pasta / 'relatorio.json').write_text(json.dumps(rel, ensure_ascii=False, indent=1, default=str), encoding='utf-8')


def _conferir_destinos(saida: Path, rom, fontes):
    """Recusa antes de qualquer trabalho: destino existente, cartucho dentro da pasta de saída, pasta inexistente."""
    if rom is None:
        return None
    rom = Path(rom)
    exigir(not rom.exists(), f'{rom} já existe (não sobrescrevo; o cartucho original nunca é tocado)')
    exigir(not rom.resolve().is_relative_to(saida.resolve()),
           f'{rom} está dentro da pasta de saída {saida}: escolha outro lugar para o cartucho')
    exigir(rom.parent.is_dir(), f'a pasta de {rom} não existe')
    for k, c in (getattr(fontes, 'caminhos', None) or {}).items():
        exigir(not c or Path(c).resolve() != rom.resolve(), f'{rom} é a fonte {k}')
    return rom


def nome(c): return c.rsplit('/', 1)[-1]


def ext(c):
    n = nome(c)
    return n.rsplit('.', 1)[-1].lower() if '.' in n else ''


def formato(origem: str, caminho: str, b: bytes) -> str | None:
    n, e = nome(caminho), ext(caminho)
    if e == 'msg': return 'msg'
    if e == 'nam': return 'nam'
    if e == 'set': return 'set'
    if caminho == 'menu/menu.text.txt': return 'menu'
    if caminho == 'xls/data/name_npc.arr': return 'name_npc'
    if caminho == 'xls/data/staff_list.arr': return 'staff'
    if caminho == 'exefs/.code': return 'code'
    if n == 'Manual.bcma': return 'manual'
    if caminho == 'exefs/icon' and b[:4] == b'SMDH': return 'smdh'
    if n.startswith('ContentInfoArchive_') and n.endswith('.bin'): return 'catalogo'
    if origem.startswith('dlc/') and e == 'bin' and n[:1] in 'ct' and n[1:-4].isdigit() and len(b) in (58, 104):
        return 'nome_fixo'
    return None


def registros(fmt: str, b: bytes) -> dict[str, str]:
    """{chave: texto original} pelo leitor da documentação (as mesmas chaves da exportação)."""
    if fmt == 'msg':
        falas, nomes_, _ = F.ler_msg(b)
        return {r.chave: r.texto for r in falas + nomes_}
    leitor = {'nam': F.ler_nam, 'set': F.ler_setu, 'menu': F.ler_menu, 'name_npc': F.ler_tabela_nomes_crc,
              'staff': F.ler_staff, 'code': F.ler_executavel, 'manual': F.ler_manual, 'smdh': F.ler_smdh,
              'catalogo': lambda x: F.ler_catalogo_dlc(x)[0], 'nome_fixo': F.ler_nome_fixo}[fmt]
    return {r.chave: r.texto for r in leitor(b)}


class Variante:
    def __init__(self, nome_v, arquivos: dict[str, object], code_item):
        self.nome = nome_v
        self.arquivos = arquivos          # caminho -> Item (já com a precedência aplicada)
        self.code_item = code_item
        self._code = None

    def code(self):
        if self._code is None:
            self._code = self.code_item.bytes()
        return self._code


def _desc(b):
    """(bytes descomprimidos, original comprimido ou None)."""
    if b[:1] == b'\x11':
        d = C.lz11_descomprimir(b)
        if d is not None and len(d) >= len(b) // 2:
            return d, b
    return b, None


def tabelas_exe(var: Variante) -> dict[str, list]:
    """Tabelas de deslocamentos u16 nos dados do executável (fora do .text) para cada .nam da variante, pelo critério
    forte (texto.tabelas_u16_fortes) e SEM ambiguidade: uma tabela que serviria para dois pools é descartada.
    Calculado uma vez por variante (~10 s). Evidência extra: as mesmas tabelas aparecem na BASE e na 1.1, ~0x1004
    bytes adiante (ver docs/REINSERTION.md)."""
    if getattr(var, '_tabelas', None) is None:
        code = var.code()
        tt = F.tamanho_texto(var.code_item.exheader) or 0
        por_pool, donos = {}, collections.defaultdict(set)
        for c, it in var.arquivos.items():
            if ext(c) != 'nam':
                continue
            offs = {o for o, _ in T.pool(_desc(it.bytes())[0])}
            por_pool[c] = T.tabelas_u16_fortes(code[tt:], offs, minimo=8, base=tt)
            for a, passo, q, d in por_pool[c]:
                donos[(a, passo)].add(c)
        var._tabelas = {c: [t for t in v if len(donos[(t[0], t[1])]) == 1] for c, v in por_pool.items()}
        var._tabelas_ambiguas = sum(1 for v in donos.values() if len(v) > 1)
    return var._tabelas


def referencias_nam(caminho: str, b_nam: bytes, var: Variante):
    """Todas as referências conhecidas às strings de um .nam: campos da tabela .arr de mesmo nome (layout conferido em
    formatos.TABELAS_ARR, ou achado pelo critério forte no .arr) e tabelas u16 no executável (tabelas_exe).
    Devolve ([(alvo, posição, tipo, valor)], descrição). Referência não achada NÃO quebra o jogo: a string original
    continua no lugar (só se acrescenta no fim do pool), então ela mostraria o texto antigo — por isso o relatório
    lista cada tabela usada."""
    offs = {o for o, _ in T.pool(b_nam)}
    refs, desc = [], []
    stem = nome(caminho)[:-4]
    arr_cam = caminho[:-4] + '.arr'
    if arr_cam in var.arquivos:
        arr, _ = _desc(var.arquivos[arr_cam].bytes())
        if stem in F.TABELAS_ARR:
            passo, campos = F.TABELAS_ARR[stem]
            rr = T.referencias_tabela(arr, passo, campos, offs)
            refs += [(arr_cam, p, t, v) for p, t, v in rr]
            desc.append(f'{arr_cam}: {len(rr)} campos (layout conferido)')
        else:
            for ini, passo, q, d in T.tabelas_u16_fortes(arr, offs, minimo=8):
                refs += [(arr_cam, ini + k * passo, 'H', struct.unpack_from('<H', arr, ini + k * passo)[0]) for k in range(q)]
                desc.append(f'{arr_cam}: tabela achada em 0x{ini:X}, passo {passo}, {q} registros')
    code = var.code()
    for ini, passo, q, d in tabelas_exe(var).get(caminho, []):
        refs += [('exefs/.code', ini + k * passo, 'H', struct.unpack_from('<H', code, ini + k * passo)[0]) for k in range(q)]
        desc.append(f'.code: tabela em 0x{ini:X}, passo {passo}, {q} registros')
    return refs, desc


def aplicar(fmt, caminho, b, edits, var, avisos, mudancas_externas, refs_nam=None):
    """Bytes novos do arquivo. mudancas_externas recebe {alvo: [(posição, valor, tipo)]} para .arr/.code."""
    onde = caminho
    if fmt == 'msg':
        ids = {k: v for k, v in edits.items() if not k.startswith('NAME@')}
        nomes_ = {k: v for k, v in edits.items() if k.startswith('NAME@')}
        return T.Msg(b).montar(ids, nomes_, avisos)
    if fmt == 'nam':
        idx = {int(k): v for k, v in edits.items()}
        refs, desc = referencias_nam(caminho, b, var)
        novo, patches = T.montar_pool(b, idx, refs, onde, avisos)
        if refs_nam is not None:
            refs_nam[caminho] = refs
        for alvo, lst in patches.items():
            mudancas_externas.setdefault(alvo, []).extend(lst)
        if patches:
            avisos.append(f'{onde}: {sum(len(v) for v in patches.values())} referência(s) redirecionada(s) ({"; ".join(desc)})')
        return novo
    if fmt == 'set':
        return T.montar_setu(b, {int(k): v for k, v in edits.items()}, onde, avisos)
    if fmt == 'menu':
        return T.montar_menu_texto(b, {int(k): v for k, v in edits.items()}, onde, avisos)
    if fmt == 'name_npc':
        return T.montar_name_npc(b, edits, onde, avisos)
    if fmt == 'staff':
        return T.montar_staff(b, edits, onde, avisos)
    if fmt == 'manual':
        return M.montar_manual(b, edits, avisos)
    if fmt == 'smdh':
        return T.montar_smdh(b, edits, onde, avisos)
    if fmt == 'catalogo':
        return T.montar_catalogo(b, edits, onde, avisos)
    if fmt == 'nome_fixo':
        return T.montar_nome_fixo(b, edits, onde, avisos)
    raise ErroMontagem(f'{onde}: formato sem reconstrução')


def montar(fontes, entradas, saida: Path, aceitar_divergencia=False, variantes=None, rom=None,
           so_conferir=False, proveniencia=None) -> dict:
    """variantes=None: automático (BASE e, se a Update 1.1 foi fornecida, UPDATE_1_1); uma tupla: exatamente essas.
    proveniencia (opcional) = {arquivo de tradução: {origem: SHA-256 da fonte}} (traducao.proveniencia)."""
    saida = Path(saida)
    exigir(so_conferir or not saida.exists(), f'{saida} já existe (escolha uma pasta nova)')
    vs, auto = escolher_variantes(variantes, fontes.tem('update'))
    exigir(rom is None or 'BASE' in vs, '--rom reconstrói o cartucho da BASE: inclua a variante BASE')
    rom = None if so_conferir else _conferir_destinos(saida, rom, fontes)
    rel = dict(status='em_andamento', versao_kit=VERSION, fontes=None, entradas=len(entradas), erros=[], avisos=[],
               divergentes=[], compartilhadas=0, variantes=dict(montadas=list(vs), automatica=auto),
               vazias_intencionais=sum(1 for e in entradas if 'vazio_intencional' in getattr(e, 'flags', ())),
               proveniencia={}, por_variante={}, dlc={}, extras={})
    itens = {}
    for it in fontes.itens(incluir_sistema=False):
        itens[(it.origem, it.caminho)] = it
    rel['fontes'] = fontes.resumo_fontes()   # depois de ler todas as fontes (a DLC é analisada ao percorrer os itens)
    _avisos_fontes(rel)
    _conferir_proveniencia(rel, fontes, proveniencia, aceitar_divergencia)
    # --- 1. agrupar e conferir chaves e proveniência
    grupos = collections.defaultdict(dict)
    originais = {}
    for e in entradas:
        k = (e.origem, e.arquivo)
        if k not in itens:
            rel['erros'].append(f'{e.fonte}: arquivo {e.origem}/{e.arquivo} não existe nas fontes fornecidas'); continue
        if k not in originais:
            b, _ = _desc(itens[k].bytes())
            fmt = formato(e.origem, e.arquivo, b)
            if fmt is None:
                rel['erros'].append(f'{e.fonte}: {e.arquivo}: formato sem reconstrução (scripts .nut e listas internas não são tarefa de tradução)')
                originais[k] = None; continue
            originais[k] = (fmt, registros(fmt, b))
        if originais[k] is None:
            continue
        fmt, regs = originais[k]
        if e.chave not in regs:
            rel['erros'].append(f'{e.fonte}: chave {e.chave!r} não existe em {e.origem}/{e.arquivo}'); continue
        if e.traducao == '' and fmt in SEM_VAZIO and regs[e.chave] != '':
            rel['erros'].append(f'{e.fonte}: {e.origem}/{e.arquivo}#{e.chave}: tradução vazia não funciona neste formato '
                                f'({fmt}): o jogo usa este texto como nome'); continue
        if e.original is not None and e.original != regs[e.chave]:
            msg = f'{e.fonte}: o original de {e.origem}/{e.arquivo}#{e.chave} mudou (tradução feita para outra versão)'
            if not aceitar_divergencia:
                rel['erros'].append(msg); continue
            rel['avisos'].append(msg)
        grupos[k][e.chave] = e.traducao
    # --- 2. compartilhar BASE → 1.1
    upd = {c for (o, c) in itens if o == 'update'}
    if fontes.tem('update'):
        for (o, c), eds in list(grupos.items()):
            if o != 'base' or c not in upd:
                continue
            b_u, _ = _desc(itens[('update', c)].bytes())
            fmt_u = formato('update', c, b_u)
            regs_u = registros(fmt_u, b_u) if fmt_u else {}
            regs_b = originais[(o, c)][1]
            alvo = grupos[('update', c)]
            if c == 'exefs/.code':   # endereços mudam: casar pelo texto (só quando o texto é único)
                por_texto = collections.defaultdict(list)
                for k, t in regs_u.items():
                    por_texto[t].append(k)
                for k, tr in eds.items():
                    ks = por_texto.get(regs_b[k], [])
                    if len(ks) == 1 and ks[0] not in alvo:
                        alvo[ks[0]] = tr; rel['compartilhadas'] += 1
                    elif len(ks) != 1:
                        rel['divergentes'].append(f'update/{c}: string {k} da BASE {"não existe" if not ks else "aparece várias vezes"} na 1.1')
                continue
            for k, tr in eds.items():
                if k in alvo:
                    continue
                if regs_u.get(k) == regs_b[k]:
                    alvo[k] = tr; rel['compartilhadas'] += 1
                else:
                    rel['divergentes'].append(f'update/{c}#{k}: texto original da 1.1 {"não tem esta chave" if k not in regs_u else "é diferente"}: traduza a entrada da 1.1')
    if rel['erros'] and not so_conferir:
        raise ErroMontagem(f'{len(rel["erros"])} erro(s) nas entradas; nada foi montado:\n  ' + '\n  '.join(rel['erros'][:30]))
    # --- 3. variantes
    def var_de(nome_v):
        arqs = {c: it for (o, c), it in itens.items() if o == 'base'}
        code = itens[('base', 'exefs/.code')]
        if nome_v == 'UPDATE_1_1':
            arqs.update({c: it for (o, c), it in itens.items() if o == 'update'})
            code = itens[('update', 'exefs/.code')]
        return Variante(nome_v, arqs, code)
    resultados = {}
    for nome_v in vs:
        var = var_de(nome_v)
        origem_de = {c: ('update' if nome_v == 'UPDATE_1_1' and c in upd else 'base') for c in var.arquivos}
        avisos, externas, novos, refs_nam = [], {}, {}, {}
        code_edits = {}
        for (o, c), eds in grupos.items():
            # arquivo da BASE substituído pela 1.1 nesta variante: as entradas já foram levadas para a chave da 1.1
            # (compartilhadas) ou estão em 'divergentes'
            if o not in ('base', 'update') or c not in var.arquivos or origem_de[c] != o or not eds:
                continue
            if c == 'exefs/icon':
                continue
            if c == 'exefs/.code':
                code_edits = {int(k, 16): v for k, v in eds.items()}; continue
            b, comp = _desc(var.arquivos[c].bytes())
            fmt = formato(o, c, b)
            try:
                nb = aplicar(fmt, c, b, eds, var, avisos, externas, refs_nam)
            except ErroMontagem as ex:
                rel['erros'] += [f'{nome_v}: {l}' for l in str(ex).splitlines()]; continue
            novos[c] = (nb, comp)
        # referências redirecionadas em .arr e no .code
        code = var.code()
        protegidos = set()
        for alvo, lst in externas.items():
            if alvo == 'exefs/.code':
                code = T.aplicar_campos(code, lst)
                protegidos |= {pos + k for pos, _, tipo in lst for k in range(2 if tipo == 'H' else 4)}
            else:
                base_b = novos[alvo][0] if alvo in novos else _desc(var.arquivos[alvo].bytes())[0]
                novos[alvo] = (T.aplicar_campos(base_b, lst), _desc(var.arquivos[alvo].bytes())[1])
        rel_exe = {}
        if code_edits:
            try:
                code, rel_exe = E.montar(code, code_edits, 'exefs/.code', avisos,
                                         E.Executavel(var.code(), F.tamanho_texto(var.code_item.exheader)),
                                         protegidos=protegidos)
            except ErroMontagem as ex:
                rel['erros'] += [f'{nome_v}: {l}' for l in str(ex).splitlines()]
        patch = ips.criar(var.code(), code) if code != var.code() else None
        icon = None
        for o in (('update',) if nome_v == 'UPDATE_1_1' else ()) + ('base',):
            if grupos.get((o, 'exefs/icon')) and (o, 'exefs/icon') in itens:
                try:
                    icon = T.montar_smdh(itens[(o, 'exefs/icon')].bytes(), grupos[(o, 'exefs/icon')], 'exefs/icon', avisos)
                except ErroMontagem as ex:
                    rel['erros'] += [f'{nome_v}: {l}' for l in str(ex).splitlines()]
                break
        # conferência: cada arquivo novo é relido pelo leitor da documentação
        conf = collections.Counter()
        def final(alvo):
            if alvo == 'exefs/.code':
                return code
            return novos[alvo][0] if alvo in novos else _desc(var.arquivos[alvo].bytes())[0]
        for c, (nb, comp) in novos.items():
            o = origem_de[c]
            fmt = formato(o, c, nb)
            if fmt is None:   # .arr com referências redirecionadas (conferidas junto do .nam)
                conf['arquivos_auxiliares'] += 1; continue
            if comp is not None:
                exigir(C.lz11_descomprimir(lz.recomprimir_como(comp, nb)) == nb, f'{c}: recompressão não confere')
            eds = grupos.get((o, c), {})
            b_o = _desc(var.arquivos[c].bytes())[0]
            if fmt == 'nam':   # pool endereçado por byte: confere no lugar e por cada referência conhecida
                pool_o, pool_n = T.pool(b_o), dict(T.pool(nb))
                esperado_em = {off: eds.get(str(i), t) for i, (off, t) in enumerate(pool_o)}
                for alvo, pos, tipo, v in refs_nam.get(c, []):
                    agora = struct.unpack_from('<' + tipo, final(alvo), pos)[0]
                    if pool_n.get(agora) != esperado_em[v]:
                        rel['erros'].append(f'{nome_v}: {c}: a referência em {alvo}@0x{pos:X} não leva ao texto esperado'); break
                    conf['referencias_conferidas'] += 1
                for i, (off, t) in enumerate(pool_o):
                    esp = eds.get(str(i), t)
                    if pool_n.get(off) == esp:
                        conf['chaves_conferidas'] += 1
                    elif str(i) in eds and any(v == off for _, _, _, v in refs_nam.get(c, [])):
                        conf['chaves_conferidas'] += 1   # movida e conferida pelas referências acima
                    else:
                        rel['erros'].append(f'{nome_v}: conferência falhou em {c}#{i}'); break
                continue
            if fmt == 'menu':   # só no lugar: confere pelo endereço (o NUL que completa vira entrada vazia)
                pool_n = dict(T.pool(nb))
                for i, (off, t) in enumerate(T.pool(b_o)):
                    if pool_n.get(off) != eds.get(str(i), t):
                        rel['erros'].append(f'{nome_v}: conferência falhou em {c}#{i}'); break
                    conf['chaves_conferidas'] += 1
                continue
            regs_n, regs_o = registros(fmt, nb), registros(fmt, b_o)
            if fmt == 'msg':   # nomes de falantes: a chave NAME@<endereço> muda quando o pool cresce; confere pela ordem
                nomes_o = [(k, t) for k, t in regs_o.items() if k.startswith('NAME@')]
                nomes_n = [t for k, t in regs_n.items() if k.startswith('NAME@')]
                if [eds.get(k, t) for k, t in nomes_o] != nomes_n:
                    rel['erros'].append(f'{nome_v}: conferência falhou nos nomes de {c}'); continue
                conf['chaves_conferidas'] += len(nomes_o)
                regs_n = {k: v for k, v in regs_n.items() if not k.startswith('NAME@')}
                regs_o = {k: v for k, v in regs_o.items() if not k.startswith('NAME@')}
            if set(regs_n) != set(regs_o):
                rel['erros'].append(f'{nome_v}: {c}: o conjunto de chaves mudou na releitura'); continue
            for k, t in regs_o.items():
                if regs_n[k] != eds.get(k, t):
                    rel['erros'].append(f'{nome_v}: conferência falhou em {c}#{k}'); break
                conf['chaves_conferidas'] += 1
        if code_edits and rel_exe:
            conf['strings_do_executavel_relidas'] = len(code_edits)   # exe.montar relê cada uma pelo(s) ponteiro(s)
        resultados[nome_v] = (novos, patch, icon, code)
        rel['por_variante'][nome_v] = dict(arquivos_romfs=len(novos), patch_code=bool(patch),
                                           referencias_redirecionadas=[x for x in avisos if 'redirecionada' in x],
                                           strings_executavel=rel_exe, conferencia=dict(conf), avisos=len(avisos))
        rel['avisos'] += [f'{nome_v}: {a}' for a in avisos]
    # --- 4. DLC e manual
    dlc_out = {}
    for (o, c), eds in grupos.items():
        if not o.startswith('dlc/') or not eds:
            continue
        b, comp = _desc(itens[(o, c)].bytes())
        try:
            nb = aplicar(formato(o, c, b), c, b, eds, None, rel['avisos'], {})
        except ErroMontagem as ex:
            rel['erros'] += str(ex).splitlines(); continue
        dlc_out.setdefault(o, {})[c] = lz.recomprimir_como(comp, nb) if comp else nb
    manual = None
    if grupos.get(('base/manual', 'Manual.bcma')):
        try:
            manual = M.montar_manual(itens[('base/manual', 'Manual.bcma')].bytes(), grupos[('base/manual', 'Manual.bcma')], rel['avisos'])
        except ErroMontagem as ex:
            rel['erros'] += str(ex).splitlines()
    if rel['erros']:
        rel['status'] = 'erros'
        if so_conferir:
            return rel
        raise ErroMontagem(f'{len(rel["erros"])} erro(s); nada foi gravado:\n  ' + '\n  '.join(rel['erros'][:30]))
    if so_conferir:
        rel['status'] = 'conferido_sem_gravar'
        return rel
    # --- 5. gravar (pasta temporária ao lado, renomeada no fim)
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='.mm4_montagem_', dir=saida.parent))
    rom_tmp = rom_entregue = None
    try:
        for nome_v, (novos, patch, icon, code) in resultados.items():
            raiz = tmp / 'layeredfs' / nome_v / TITULO
            for c, (nb, comp) in novos.items():
                dst = raiz / 'romfs' / c
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(lz.recomprimir_como(comp, nb) if comp else nb)
            if patch:
                (raiz / 'exefs').mkdir(parents=True, exist_ok=True)
                (raiz / 'exefs/code.ips').write_bytes(patch)
            if icon:
                d = tmp / 'extras' / nome_v / 'exefs'; d.mkdir(parents=True, exist_ok=True); (d / 'icon').write_bytes(icon)
        for o, arqs in dlc_out.items():
            idx = int(o.split('/')[1])
            for c, nb in arqs.items():
                dst = tmp / 'dlc' / f'{idx:04d}' / ('exefs/icon' if c == 'exefs/icon' else 'romfs/' + c)
                dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(nb)
            info = next((d for d in fontes.conteudos_dlc() if d['indice'] == idx), None)
            app = None
            if info and info['fonte'] in ('dlc', 'dlc_oficial'):
                mm = fontes.mm(info['fonte'])
                c0 = info['_c'] if info['fonte'] == 'dlc' else info['_z']
                ncch = bytes(mm[c0['deslocamento']:c0['deslocamento'] + c0['tamanho']])
                rom_arqs = {c: v for c, v in arqs.items() if c != 'exefs/icon'}
                app = R.ncch_trocar_romfs(ncch, rom_arqs) if rom_arqs else ncch
                if 'exefs/icon' in arqs:
                    app = R.ncch_trocar_exefs(app, {'icon': arqs['exefs/icon']})
                (tmp / 'dlc' / f'{idx:04d}.app').write_bytes(app)
            rel['dlc'][o] = dict(arquivos=sorted(arqs), app_reconstruido=app is not None,
                                 motivo='' if app else 'conteúdo sem fonte sem cifra: só os arquivos')
        if manual:
            d = tmp / 'extras' / 'base_manual'; d.mkdir(parents=True, exist_ok=True); (d / 'Manual.bcma').write_bytes(manual)
            rel['extras']['manual'] = 'extras/base_manual/Manual.bcma (partição 1 do cartucho; sem LayeredFS)'
        if rom:
            from . import rom as ROM
            novos, patch, icon, code = resultados['BASE']
            trocas = {c: (lz.recomprimir_como(comp, nb) if comp else nb) for c, (nb, comp) in novos.items()}
            # arquivo temporário AO LADO do destino (mesmo disco: renomear no fim é atômico)
            rom_tmp = rom.parent / f'.mm4_rom_{tmp.name[-8:]}_{rom.name}'
            exigir(not rom_tmp.exists(), f'{rom_tmp} já existe')
            rel['rom'] = ROM.reconstruir(fontes.caminhos['base'], rom_tmp, trocas, code if patch else None, icon)
            rel['rom']['arquivo'] = rom.name
            rel['rom']['conferencia'] = ROM.verificar(rom_tmp, trocas, code if patch else None, icon)
            exigir(rel['rom']['conferencia']['ok'], 'conferência do cartucho reconstruído falhou: '
                   + ', '.join(k for k, v in rel['rom']['conferencia'].items() if v is False) + '; nada foi entregue')
        rel['status'] = 'ok'
        rel['fontes'] = fontes.resumo_fontes()
        _gravar_relatorio(tmp, rel)
        # entrega: cartucho, depois a pasta (com o relatório); conferindo de novo que nada apareceu nos destinos
        if rom:
            exigir(not rom.exists(), f'{rom} apareceu durante a montagem: nada foi entregue')
            rom_tmp.rename(rom); rom_entregue, rom_tmp = rom, None
        exigir(not saida.exists(), f'{saida} apareceu durante a montagem: nada foi entregue')
        tmp.rename(saida)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        for f in (rom_tmp, rom_entregue):
            if f is not None and Path(f).exists():
                Path(f).unlink()
        raise
    return rel


def _avisos_fontes(rel):
    """Conteúdo lido de pasta extraída sem conferência aparece como aviso explícito (pode ser usado, não é prova)."""
    dl = (rel.get('fontes') or {}).get('dlc') or {}
    nv = sorted(k for k, v in (dl.get('leitura_por_conteudo') or {}).items() if v == 'extraido_nao_verificado')
    if nv:
        rel['avisos'].append(f'DLC: {len(nv)} conteúdo(s) lidos de pasta extraída NÃO verificada (sem manifesto de hashes '
                             f'nem leitura direta): {", ".join(nv[:20])}. Use para investigar; não prova que é o original.')
    for k, v in (dl.get('leitura_por_conteudo') or {}).items():
        if v == 'EXTRACAO_DIVERGE':
            rel['avisos'].append(f'DLC {k}: a pasta extraída difere da leitura direta (a leitura direta foi usada)')


def _conferir_proveniencia(rel, fontes, proveniencia, aceitar):
    """Proveniência OPCIONAL das traduções (SHA-256 da fonte para a qual foram feitas). Sem ela: 'não verificável'."""
    forn = (rel.get('fontes') or {}).get('fornecidas', {})
    cont = dict(conferidas=0, nao_verificaveis=0, divergentes=0)
    for arq, por_origem in (proveniencia or {}).items():
        if not por_origem:
            cont['nao_verificaveis'] += 1; continue
        for origem, h in por_origem.items():
            fonte = ORIGEM_FONTE.get(origem, 'dlc' if origem.startswith('dlc') else origem)
            atual = (forn.get(fonte) or {}).get('sha256')
            if not atual:
                rel['avisos'].append(f'{arq}: proveniência de {origem} não conferida (fonte sem SHA-256 calculado: rode sem --no-hash)')
                cont['nao_verificaveis'] += 1
            elif atual.lower() != str(h).lower():
                msg = f'{arq}: feito para outra cópia de {fonte} (SHA-256 {str(h)[:12]}…, fornecida {atual[:12]}…)'
                (rel['avisos'] if aceitar else rel['erros']).append(msg)
                cont['divergentes'] += 1
            else:
                cont['conferidas'] += 1
    rel['proveniencia'] = cont
