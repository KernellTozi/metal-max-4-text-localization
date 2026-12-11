# Contributing

- **Never commit game data**: no ROM, CIA, `.app`, extracted files, text exports, `.po`/`.pot` with Japanese, images,
  audio or video from the game. `.gitignore` blocks the usual names. Short quotes (a word or a code) in the docs are
  fine.
- Tools: Python 3.11+, **standard library only**. They read originals read-only, never overwrite an existing output,
  and contain no cryptography.
- Every new writer needs:
  1. an identity round trip on the real files (same bytes, or the same texts if recompressed);
  2. a synthetic test in `tools/testes/teste_kit.py`;
  3. read back in `mm4kit/montar.py`.
- Every new claim in the docs needs its evidence class ([docs/STATUS.md](docs/STATUS.md)).
- Names in the code and data are Portuguese, explained in [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md).
  The public docs are in English.
- Before a pull request, run `python -X utf8 -B tools/testes/teste_kit.py`.
