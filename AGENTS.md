# Notes for AI agents and automated contributors

- This repository documents and rebuilds the **text** of *Metal Max 4: Gekkou no Diva* (3DS, Japanese). It must never
  contain game data: no ROM/CIA/`.app`, extracted files, text exports, `.po`/`.pot`, images, audio or video from the
  game. `.gitignore` blocks the usual names; check before committing anyway.
- Tools are Python 3.11+, standard library only, and they have no cryptography. Do not add decryption, key handling
  or downloading of game content. Work only on files the user legally owns and keeps locally.
- Originals are read-only. Writers never overwrite an existing output (`--out` must be a new folder).
- Code and data names are Portuguese ([docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md)). Public docs are in English.
- Before claiming that something works, give its evidence class ([docs/STATUS.md](docs/STATUS.md)). "Tested" means
  the synthetic tests and the identity round trip on real files. Gameplay is confirmed only by people.
- Run `python -X utf8 -B tools/testes/teste_kit.py` after any change to `tools/mm4kit/`.
- Map of the code:
  - `tools/mm4doc/`: readers (sources, containers, formats, scan);
  - `tools/mm4kit/`: writers and the build;
  - `tools/0N_*.py`: the documentation pipeline;
  - `tools/mm4.py`: the command line for translators.
