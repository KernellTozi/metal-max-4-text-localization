"""Links da documentação, exemplos de docs/MODULES.md e auditoria de publicação. Só roda onde a documentação existe
(no repositório público: a pasta acima de tools/; no projeto: repositorio/).

python -X utf8 -B testes/teste_repositorio.py
"""
import importlib.util
import os
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
RAIZ = next((r for r in (TOOLS.parent, TOOLS.parent / 'repositorio') if (r / 'docs' / 'MODULES.md').exists()), None)
LINK = re.compile(r'\]\(([^)\s]+)\)')


@unittest.skipIf(RAIZ is None, 'documentação ausente')
class Repositorio(unittest.TestCase):
    def test_links_relativos_existem(self):
        quebrados = []
        for md in [*RAIZ.glob('*.md'), *(RAIZ / 'docs').glob('*.md')]:
            for alvo in LINK.findall(md.read_text(encoding='utf-8')):
                if re.match(r'[a-z]+:', alvo) or alvo.startswith('#') or '…' in alvo:
                    continue
                if not (md.parent / alvo.split('#')[0]).exists():
                    quebrados.append(f'{md.relative_to(RAIZ)} -> {alvo}')
        self.assertEqual(quebrados, [])

    def test_exemplos_de_modules_rodam(self):
        texto = (RAIZ / 'docs' / 'MODULES.md').read_text(encoding='utf-8')
        blocos = re.findall(r'```python\n(.*?)```', texto, re.S)
        self.assertGreaterEqual(len(blocos), 8)
        antes, cwd = list(sys.path), os.getcwd()
        os.chdir(TOOLS.parent)
        try:
            sys.path[:0] = [str(TOOLS), str(TOOLS / 'testes')]
            ambiente = {}
            for i, b in enumerate(blocos):
                with self.subTest(bloco=i):
                    exec(compile(b, f'MODULES.md bloco {i}', 'exec'), ambiente)
        finally:
            sys.path[:] = antes
            os.chdir(cwd)

    def test_auditoria_de_publicacao(self):
        spec = importlib.util.spec_from_file_location('montar_repo', TOOLS / '06_montar_repositorio.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.auditar(RAIZ), [])


if __name__ == '__main__':
    unittest.main(verbosity=1)
