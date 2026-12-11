# What each number counts

Different counts measure different things. All of them come from one run of `02_exportar_textos.py` on the sources in
[SOURCES.md](SOURCES.md) (`resumo.json` → `numeros`).

| Number | What it counts |
|---|---|
| **9,470** files | inventory (`01`): every file of the three sources, including the 62 system CIAs of cartridge partition 7 and the ExeFS icon of DLC content 0 (version 1.0 listed 9,469: the icon was missing) |
| **9,408** files | read by the export (`02`): 9,470 − 62 system CIAs (version 1.0 of this repository read 9,407) |
| **64,307** records | everything the export writes: 64,251 real records + 56 scan candidates |
| **56** candidates | fragments that the raw byte scan found in files with no text reader (textures, models, audio). They were all reviewed as noise, and they are kept in `varredura_candidatos` so nothing is hidden. **Never counted as texts** |
| **64,251** records | real texts from the format readers. Version 1.0 had 64,161. The difference (90 keys) is 84 executable strings that sit right after ARM code, aligned to 4 bytes, which the old reader skipped, plus 6 SMDH titles of DLC content 0 |
| **57,724** records | records that count in the game: real records minus the 6,527 of cartridge files that Update 1.1 replaces (`vale_no_jogo = substituido_pela_1.1`) |
| **45,858** unique texts | distinct strings among those 57,724 |
| **26,721** dialogue IDs | `.msg` IDs that count in the game. No ID shares its text with another ID in this game. 2,020 more IDs exist in the 5 cartridge `.msg` files replaced by 1.1 (their 1.1 versions are counted) |
| **61,642** dialogue pages | NUL-separated pages of those 26,721 IDs |
| **976,803** characters | Japanese characters in the records that count in the game |
| **2,500** executable strings | 1,250 in the cartridge `.code` + 1,250 in the 1.1 `.code`. They are the same strings at other addresses, so translate one set |
| **13** texts changed by 1.1 | 12 changed + 1 new, in 5 `.msg` and 4 `.nam` |
| **53,786** entries in **488** `.pot` files | translation tasks (`03` default): records that count in the game, without scan candidates, `.nut` script literals or internal development lists |
| **10,521** entries in **433** `.pot` files | technical export (`03 --tecnico`): `.nut` literals, internal lists and scan candidates, for researchers |

Rule of thumb: **records** are keys in files, **unique texts** are distinct strings, **pages** are text boxes, and
**characters** measure volume. A translation project tracks records (that is what gets written back). A cost estimate
uses unique texts and characters.
