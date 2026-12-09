"""Passo 2: exporta TODOS os textos japoneses do jogo, por formato, com a chave que localiza cada um.

Fontes: cartucho JP (partições 0 e 1), Update 1.1 JP e DLC do Internet Archive (532 conteúdos, por índice).
Saída (saida/textos_jp/):
- um TSV por categoria (dialogos, nomes_falantes, tabelas_nam, descricoes_set, menu_interface, creditos, manual_eletronico,
  nomes_npc, scripts_nut, executavel, smdh_titulo, dlc_catalogo, dlc_nomes, listas_internas, varredura_candidatos);
- todos.tsv: tudo junto;
- mudancas_1_1.tsv: o que a Update 1.1 mudou em relação ao cartucho;
- resumo.json: contagens e a conferência de cobertura (caracteres japoneses achados pela varredura
  byte a byte × caracteres exportados pelos leitores de formato, arquivo por arquivo).
Colunas: categoria, origem, arquivo, chave, deslocamento, vale_no_jogo, texto, info.
No texto: \\n = quebra de linha, \\r, \\t, \\0 = NUL (separa páginas/opções dentro do mesmo grupo), \\\\ = barra.
Uso: python -X utf8 -B 02_exportar_textos.py
"""
import csv, json, sys, collections, struct, difflib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from mm4doc.fontes import Fontes, FontesMontagem
from mm4doc import formatos as F, varredura as V, conteiner as C

# uso alternativo: 02_exportar_textos.py <pasta de uma montagem traduzida> <nome da saída>
MONTAGEM = Path(sys.argv[1]) if len(sys.argv) > 1 else None
SAI = Path(__file__).resolve().parents[1] / 'saida' / (sys.argv[2] if len(sys.argv) > 2 else 'textos_jp')
SAI.mkdir(parents=True, exist_ok=True)
TEXTO_PURO = {'msg', 'nam', 'set', 'txt'}   # arquivos que são só texto: todo trecho conta
COLUNAS = ['categoria', 'origem', 'arquivo', 'chave', 'deslocamento', 'vale_no_jogo', 'texto', 'info']


def esc(t: str) -> str:
    return t.replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t').replace('\0', '\\0')


def jp(t: str) -> int:
    return sum(map(V.e_japones, t))


def nome(c): return c.rsplit('/', 1)[-1]


def ext(c):
    n = nome(c)
    return n.rsplit('.', 1)[-1].lower() if '.' in n else ''


def main():
    fontes = FontesMontagem(MONTAGEM) if MONTAGEM else Fontes()
    itens = [it for it in fontes.itens(incluir_sistema=False)]
    # passo A: rótulos dos scripts (CRC32 = ID das falas), tabelas .arr e caminhos da 1.1
    rotulos, arrs, caminhos_upd = {}, {}, set()
    for it in itens:
        if it.origem == 'update':
            caminhos_upd.add(it.caminho)
        if ext(it.caminho) == 'nut':
            for _, t in F.nut_literais(it.bytes()):
                rotulos.setdefault(F.crc_rotulo(t), t)
        elif ext(it.caminho) == 'arr':
            arrs[(it.origem, it.caminho)] = it.bytes()

    linhas, cobertura, falhas = [], [], []
    por_cat = collections.defaultdict(collections.Counter)
    textos_por_arquivo = {}   # (origem, caminho) -> {chave: texto}, para comparar BASE × 1.1

    def vale(it):
        if it.origem == 'base' and it.caminho in caminhos_upd:
            return 'substituido_pela_1.1'
        return 'sim'

    for it in itens:
        c, e, n = it.caminho, ext(it.caminho), nome(it.caminho)
        b = it.bytes()
        if b[:1] == b'\x11':
            d = C.lz11_descomprimir(b)
            if d is not None and len(d) >= len(b) // 2:
                b = d
        regs, cat, ruido = [], None, 0
        try:
            if e == 'msg':
                falas, nomes_, _ = F.ler_msg(b, rotulos)
                emitir(linhas, por_cat, 'dialogos', it, vale(it), falas)
                emitir(linhas, por_cat, 'nomes_falantes', it, vale(it), nomes_)
                regs = falas + nomes_
            elif e == 'nam':
                stem = n[:-4]
                arr = arrs.get((it.origem, c[:-4] + '.arr')) or arrs.get(('base', c[:-4] + '.arr'))
                regs, cat = F.ler_nam(b, stem, arr), 'tabelas_nam'
            elif e == 'set':
                regs, cat = F.ler_setu(b), 'descricoes_set'
            elif c == 'menu/menu.text.txt':
                regs, cat = F.ler_menu(b), 'menu_interface'
            elif c == 'xls/data/name_npc.arr':
                regs, cat = F.ler_tabela_nomes_crc(b), 'nomes_npc'
            elif c == 'xls/data/staff_list.arr':
                regs, cat = F.ler_staff(b), 'creditos'
            elif e == 'nut':
                regs = [F.Registro(f'0x{o:X}', t, o) for o, t in F.nut_literais(b) if any(ord(ch) > 127 for ch in t)]
                cat = 'scripts_nut'
            elif c == 'exefs/.code':
                regs, cat = F.ler_executavel(b), 'executavel'
            elif n == 'Manual.bcma':
                regs, cat = F.ler_manual(b), 'manual_eletronico'
            elif b[:4] == b'SMDH':
                regs, cat = F.ler_smdh(b), 'smdh_titulo'
            elif n == 'ContentInfoArchive_JPN_ja.bin':
                regs, cat = F.ler_catalogo_dlc(b)[0], 'dlc_catalogo'
            elif it.origem.startswith('dlc/') and e == 'bin' and n[:1] in 'ct' and n[1:-4].isdigit() and len(b) in (58, 104):
                regs, cat = F.ler_nome_fixo(b), 'dlc_nomes'
            elif e == 'txt':
                regs, cat = F.ler_linhas(b), 'listas_internas'
            else:
                (regs, ruido), cat = F.varrer(b), 'varredura_candidatos'
        except (F.FormatoInvalido, UnicodeDecodeError, ValueError, struct.error) as ex:
            falhas.append(dict(origem=it.origem, arquivo=c, erro=f'{type(ex).__name__}: {ex}'))
            (regs, ruido), cat = F.varrer(b), 'varredura_candidatos'
        if cat:
            emitir(linhas, por_cat, cat, it, vale(it), regs)
        if e in ('msg', 'nam', 'set') or cat in ('menu_interface', 'creditos', 'dlc_catalogo', 'smdh_titulo', 'manual_eletronico', 'nomes_npc'):
            textos_por_arquivo[(it.origem, c)] = {r.chave: r.texto for r in regs}
        # cobertura: japonês plausível que a varredura byte a byte acha no arquivo × japonês exportado
        if e == 'msg':   # só as seções de texto; nas tabelas de ID, bytes aleatórios às vezes formam um kanji
            s = F.msg_secoes(b)
            trechos = V.trechos_utf8(s[b'TEXT']) + V.trechos_utf8(s.get(b'NAME', b''))
        else:
            trechos = V.trechos_utf8(b)
        achado = sum(jp(t) for _, t in trechos if F.texto_plausivel(t) or (e in TEXTO_PURO))
        if b[:4] == b'SMDH':   # só a área de títulos (16 idiomas × 0x200); o resto é o ícone em pixels
            achado = sum(jp(t) for _, t in V.trechos_utf16(b[8:0x2008]))
        if cat == 'manual_eletronico':
            achado = sum(jp(r.texto) for r in regs)   # UTF-16 dentro de LZ10: a varredura direta não enxerga
        exportado = sum(jp(r.texto) for r in regs)
        if achado or exportado or ruido:
            cobertura.append(dict(origem=it.origem, arquivo=c, categoria=cat or 'dialogos', jp_varredura=achado,
                                  jp_exportado=exportado, trechos_descartados_como_ruido=ruido))
    # Update 1.1 × cartucho
    mud = []
    for (o, c), novos in textos_por_arquivo.items():
        if o != 'update' or ('base', c) not in textos_por_arquivo:
            continue
        velhos = textos_por_arquivo[('base', c)]
        if ext(c) == 'nam':
            # pools: a chave é o índice, então uma inserção desloca tudo; alinha as sequências de texto
            kv, kn = list(velhos), list(novos)
            sm = difflib.SequenceMatcher(None, [velhos[k] for k in kv], [novos[k] for k in kn], autojunk=False)
            for op, a1, a2, b1, b2 in sm.get_opcodes():
                if op == 'equal':
                    continue
                for i in range(max(a2 - a1, b2 - b1)):
                    kvi = kv[a1 + i] if a1 + i < a2 else None
                    kni = kn[b1 + i] if b1 + i < b2 else None
                    tipo = 'alterado' if kvi is not None and kni is not None else 'novo' if kni is not None else 'removido'
                    mud.append(dict(arquivo=c, chave=f'cartucho:{kvi}' if kni is None else f'{kni}' + (f' (cartucho:{kvi})' if kvi not in (None, kni) else ''),
                                    tipo=tipo, cartucho=esc(velhos.get(kvi, '')), update_1_1=esc(novos.get(kni, ''))))
            continue
        for k in sorted(set(velhos) | set(novos)):
            if velhos.get(k) != novos.get(k):
                mud.append(dict(arquivo=c, chave=k, tipo='novo' if k not in velhos else 'removido' if k not in novos else 'alterado',
                                cartucho=esc(velhos.get(k, '')), update_1_1=esc(novos.get(k, ''))))

    gravar(SAI / 'todos.tsv', COLUNAS, linhas)
    for cat in sorted({l['categoria'] for l in linhas}):
        gravar(SAI / f'{cat}.tsv', COLUNAS, [l for l in linhas if l['categoria'] == cat])
    if mud:
        gravar(SAI / 'mudancas_1_1.tsv', list(mud[0]), mud)
    menos = [x for x in cobertura if x['jp_exportado'] < x['jp_varredura']]
    resumo = dict(
        arquivos_lidos=len(itens), registros=len(linhas),
        por_categoria={k: dict(v) for k, v in sorted(por_cat.items())},
        rotulos_de_script=len(rotulos),
        mudancas_1_1=collections.Counter(m['tipo'] for m in mud),
        falhas_de_leitor=falhas,
        cobertura=dict(arquivos_com_japones=len(cobertura),
                       jp_varredura=sum(x['jp_varredura'] for x in cobertura),
                       jp_exportado=sum(x['jp_exportado'] for x in cobertura),
                       arquivos_com_menos_exportado_que_achado=menos))
    (SAI / 'resumo.json').write_text(json.dumps(resumo, ensure_ascii=False, indent=1), encoding='utf-8')
    gravar(SAI / 'cobertura.tsv', list(cobertura[0]), cobertura)
    print(json.dumps({k: resumo[k] for k in ('arquivos_lidos', 'registros', 'rotulos_de_script', 'mudancas_1_1')}, ensure_ascii=False))
    for k, v in resumo['por_categoria'].items():
        print(f'  {k:18} {v["registros"]:7} registros  {v["caracteres_jp"]:9} caracteres JP  {v["arquivos"]:5} arquivos')
    print('falhas:', len(falhas), '| arquivos com menos japonês exportado do que achado:', len(menos))


def emitir(linhas, por_cat, cat, it, vale, regs):
    if not regs:
        return
    pc = por_cat[cat]
    pc['arquivos'] += 1
    for r in regs:
        linhas.append(dict(categoria=cat, origem=it.origem, arquivo=it.caminho, chave=r.chave, deslocamento=r.deslocamento,
                           vale_no_jogo=vale, texto=esc(r.texto),
                           info=json.dumps(r.extra, ensure_ascii=False, separators=(',', ':')) if r.extra else ''))
        pc['registros'] += 1
        pc['caracteres_jp'] += jp(r.texto)


def gravar(p, campos, linhas):
    with p.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter='\t', quoting=csv.QUOTE_MINIMAL, lineterminator='\n')
        w.writeheader()
        w.writerows(linhas)


if __name__ == '__main__':
    main()
