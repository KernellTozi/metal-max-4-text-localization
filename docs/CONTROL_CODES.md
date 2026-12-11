# Control codes

MM4 text contains embedded commands starting with `$` or `@`; the executable also uses `%d` / `%s`.
**A translation must keep them exactly as they are, in the same order.** A wrong or missing code can freeze the game, cut the window or print garbage.

The full census — count, categories and three examples of each code — is in [`data/codigos_controle.tsv`](../data/codigos_controle.tsv): **100 distinct forms, 12,581 occurrences**.
The **Function** column below was deduced from the context in which each code appears (**observed**). Only in-game testing confirms exact behaviour.

## Text structure (not commands, but must be kept)

| Mark | Function |
|---|---|
| `\n` (0x0A) | Line break inside the window. |
| `\0` (NUL) | Inside a `.msg` group: separates pages or consecutive lines. Shown as `{END TEXTBOX}\n` in the `.pot` files. **Keep the number of NULs per group.** |
| `「` at the start | Japanese quotation for spoken lines; following lines of the same speech start with an indent space. Most translations drop the bracket and keep the indent. |
| `　` (U+3000) | Full-width space, used for padding in the original. |

## Window and pacing

| Code | Occurrences | Function (observed) |
|---|---:|---|
| `@wN` (`@w3` … `@w150`) | ~1,400 | Pause of N frames while typing (`認証中@w15・@w15・`). |
| `@k` | 169 | Wait for a button mid-page and continue in the same window. |
| `$WP` | 1,007 | Wait for a button and turn the page (paragraph end) in system and guide text. |
| `$WW` | 526 | Wait for a button (end of a system or battle message). |
| `$WZ` | 152 | Close the system window (after choices and notices). |
| `$WC` | 168 | Opens a notice/error (`$WC攻撃がとどきません！`). |
| `$WQ`, `$WT`, `$WO` | 65 / 30 / 8 | Window-opening variants (save notice, enemy appeared, selection). |
| `$WS`, `$WV1002` | 14 / 1 | Only in the `T00_TEST*` test messages (voiced line). |

## Choices — **the text in parentheses is displayed and must be translated**

| Code | Example |
|---|---|
| `$WSB(opt1,opt2,…)` | `よろしいですか？$WSB(はい,いいえ)` → `Is that OK?$WSB(Yes,No)` |
| `$WSA(opt1,opt2,…)` | `$WSA(同じ主人公であそぶ,新しく別の主人公であそぶ)` |
| `$WSB1(…)` / `$WSA1(…)` | Same, with a different default cancel option |

Options are comma-separated. Keep the number of options and never use a comma inside an option.
An option may contain another substitution, as in `機能を$_0する`.

> Tools that treat everything inside `$…(…)` as untouchable will leave these choices in Japanese. Treat the arguments of `$WSA/$WSB` as text.

## Who is speaking — **the text in parentheses is NOT displayed**

| Code | Function |
|---|---|
| `$!?(key)` | Speaker tag of the page (`$!?(ヒーナ)「いらっしゃいませ！`). The game hashes the key with CRC32 and shows the name stored in `xls/data/name_npc.arr`. Example: key `グランマ` shows `サマンサ`. |
| `$!!(key)` | An NPC name quoted inside the sentence (`わたし、$!!(ヒーナ)と申します`), resolved the same way. |

**Keep the Japanese key** (changing it breaks the CRC lookup) and translate the name in `name_npc.arr` — see [FILE_FORMATS.md §5b](FILE_FORMATS.md#5b-npc-names-xlsdataname_npcarr-ler_tabela_nomes_crc). The original uses 40 keys in 453 places.

## Names and titles the player can change

| Code | Function (observed) |
|---|---|
| `$np0` | Protagonist's name. `$np1` … `$np3` are the other party members; `$np` is the player's name in the current line. |
| `$nt0`, `$nt` | Protagonist's title/nickname (`あの$nt0の$np0か`). |
| `$nu0` … `$nu10` | Names of important characters that can be renamed (`ルピエで$nu2と話す`). |
| `$ngNN` | Names of other characters or companions (e.g. `$ng41`). |
| `$?s(male,female)` | Picks a word by gender (`欲のない$?s(男,娘)だな`). **Both words are displayed — translate both.** |
| `$?m(plural,)` | Suffix used when there is more than one person (`あんた$?m(ら,)は`). Keep the second field empty (or adapt both, if your language needs it). |

## Value substitutions (system, shop and battle text)

| Code | Function (observed) |
|---|---|
| `$_N` | Character, vehicle or monster name. |
| `$_I` | Item or equipment name. |
| `$_0` … `$_9` | Generic values: name, number or skill, depending on the message. |
| `$_K` | Quantity. |
| `$_M`, `$_MG`, `$_0G`, `$_2G` | Money. The `G` variant already includes the currency. |
| `$_1t` | Text variant of `$_1`. |
| `$BN` / `$BI` / `$BD` | Battle: actor, action or item used, damage. |
| `%d`, `%s`, `%%` | C-style formatting, executable only. |

Japanese word order often puts the substitution before the particle (`$_Nの　弾倉が`). Reorder freely, but keep each code.

## Practical rules

1. Never translate or respell a code. Exceptions — arguments that are displayed: the options of `$WSA`/`$WSB` and the words of `$?s`/`$?m`. The arguments of `$!?()`/`$!!()` are **keys**, not display text.
2. Keep the number of `\0` (pages) in each group.
3. In the dialogue window, 99% of the original pages have at most 3 lines of up to 17 full-width characters ([`data/medidas.json`](../data/medidas.json)). With a proportional font, measure the width in pixels with `mm4.py check-width`, and confirm in the game.
4. Names that enter through codes (`$np0`, `$_I`…) have the length of the real name. Leave room on the line where they appear.
