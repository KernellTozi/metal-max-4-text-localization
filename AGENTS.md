# Notes for AI agents and automated contributors

- Purpose: a technical reference plus an **optional** toolkit. Each module must stay usable on its own; do not make
  one depend on the pipeline or on the private translation ([docs/TOOLS_MAP.md](docs/TOOLS_MAP.md),
  [docs/MODULES.md](docs/MODULES.md)). Keep the code language-neutral: no step may assume the target language.
- This repository documents and rebuilds the **text** of *Metal Max 4: Gekkou no Diva* (3DS, Japanese). It must never
  contain game data: no ROM/CIA/`.app`, extracted files, text exports, `.po`/`.pot`, images, audio or video from the
  game. `.gitignore` blocks the usual names; check before committing anyway.
- Tools are Python 3.11+, standard library only, and they have no cryptography. Do not add decryption, key handling
  or downloading of game content. Work only on files the user legally owns and keeps locally.
- Originals are read-only. Writers never overwrite an existing output (`--out` must be a new folder) and deliver
  nothing when any check fails.
- Fonts, art and glyphs come from the user. Never add the game's fonts or textures, or anyone's private ones.
- Code and data names are Portuguese ([docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)). Public docs are in English.
- Before claiming that something works, give its evidence class ([docs/STATUS.md](docs/STATUS.md)). "Tested" means
  the synthetic tests and the identity round trip on real files. Gameplay is confirmed only by people.
- Run every test after a change: `teste_kit.py`, `teste_consolidacao.py`, `teste_fontes_texturas.py`,
  `teste_patches.py`, `teste_repositorio.py` (all in `tools/testes/`; CI runs them on Windows and Linux). A fix needs
  a test that fails without it.
- Unknown is not the same as nonexistent: say "no reference found", not "no reference".
- Map of the code:
  - `tools/mm4doc/`: readers (sources, containers, formats, scan);
  - `tools/mm4kit/`: writers, fonts, textures, patches and the build;
  - `tools/0N_*.py`: the documentation pipeline;
  - `tools/mm4.py`: the command line for translators.
