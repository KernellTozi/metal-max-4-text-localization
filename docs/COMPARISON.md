# How much text is there? Japanese original vs. a finished translation

These numbers help you size a translation project. They compare the Japanese original with our Brazilian Portuguese release (v1.0.8), measured by the same tools (`tools/09_comparar_volumes.py`). Only displayed text is counted: control codes, escapes and empty pool slots are removed. Raw numbers: [`data/comparacao_volumes.json`](../data/comparacao_volumes.json).

## Characters per category

![Displayed characters per category, Japanese vs. PT-BR](img/volume_por_categoria.svg)

| Category | Entries | Japanese chars | PT-BR chars | Ratio |
|---|---:|---:|---:|---:|
| Dialogue (`.msg`) | 26,679 | 687,428 | 1,369,498 | ×1.99 |
| Name lists and system messages (`.nam`) | 15,735 | 283,336 | 404,484 | ×1.43 |
| Descriptions (`.set`) | 2,736 | 103,195 | 217,899 | ×2.11 |
| DLC catalogue | 1,422 | 11,388 | 20,330 | ×1.79 |
| Menu labels | 359 | 1,756 | 2,973 | ×1.69 |
| Speaker names | 238 | 1,376 | 3,118 | ×2.27 |
| DLC character/vehicle names | 128 | 599 | 1,177 | ×1.97 |
| NPC names (`name_npc.arr`) | 40 | 132 | 142 | — (mostly untranslated in v1.0.8) |
| Electronic manual | 4,120 | 46,441 | 46,441 | — (not translated in v1.0.8) |
| Staff credits | 608 | 4,367 | 4,367 | — (kept in Japanese) |

**Rule of thumb:** a European-language translation needs about **twice as many characters** as the Japanese. Expect around 1.4 million characters of dialogue alone — roughly 230,000 words in Portuguese.

## But fewer bytes

![UTF-8 bytes per category, Japanese vs. PT-BR](img/bytes_por_categoria.svg)

| Category | Japanese bytes | PT-BR bytes | Ratio |
|---|---:|---:|---:|
| Dialogue | 1,996,783 | 1,730,907 | ×0.87 |
| Name lists and system messages | 517,491 | 426,075 | ×0.82 |
| Descriptions | 309,403 | 223,956 | ×0.72 |

Japanese takes 3 bytes per character in UTF-8, Latin letters mostly 1. So even with twice the characters, a Latin-script translation is **smaller in bytes**. Byte limits (the 16-bit `itemlist` pool, the electronic-manual boxes, in-place executable strings) are therefore rarely the bottleneck; **screen width** is. Plan for shorter wording in menus, item names and battle messages.

## Where the Japanese text is

![Japanese characters per category, including internal text](img/jp_por_categoria.svg)

Dialogue is 60% of the displayed Japanese text; name lists and descriptions are another 34%. The remaining 6% — the electronic manual, executable strings, NPC names, menus, titles — is small in volume but appears on almost every screen, which is why it is the part players notice first when it is missing.

## What a dialogue-centred workflow misses

Running the leftover check (`tools/08_residuos_traducao.py`) on our own release found visible Japanese that months of play-testing had not caught; see [TRANSLATION_GUIDE.md §7](TRANSLATION_GUIDE.md#7-lessons-from-the-brazilian-portuguese-translation). The check classifies every leftover; in our build:

| Class | Entries | Main sources |
|---|---:|---|
| Visible | 3,859 manual boxes + ~1,700 game entries | electronic manual (not translated); executable strings still referenced by code (~160 used in normal play, plus ~140 debug-only); staff credits (580, still in Japanese); DLC list (504); NPC name table (35 names → 223 dialogue entries); titles (166); name-entry keyboard tabs (10); two system lines |
| Probably visible | 542 | `skill_table.nam` (skill names with levels) |
| Internal | 4,761 | test files, dummy/spare/debug entries, dev lists, script literals |

About 540 more Japanese strings remain in our executable with no code reference: copies left behind when strings were moved. They are harmless.