# Quran-md

Generates one Obsidian note per surah of the Quran, with Arabic text,
transliteration, five English translations, the Jalalayn tafsir and ayah themes.
It also generates one Ibn Kathir tafsir note per surah and a CSS snippet that
styles the notes.

## Run

```bash
python quran_md/generateQuran.py --out <vault>/References/Quran --qul ~/Downloads/quran --cache .cache
```

`--qul <folder>` reads files downloaded by hand from the
[Quranic Universal Library](https://qul.tarteel.ai/resources) (QUL; a free account
is needed). Keep the `.zip` files as downloaded or extract them. The script finds
them by name:

| QUL resource | File name pattern |
|---|---|
| Quran script, QPC Hafs, ayah by ayah (JSON) | `qpc-hafs*.json` |
| Pickthall, Abdel Haleem, Arberry, Yusuf Ali (simple JSON) | `*pickthall*`, `*haleem*`, `*arberry*`, `*yusufali*` `.json` |
| Tafsir al-Jalalayn (JSON) | `*jalalayn*.json` |
| Tafsir Ibn Kathir, English (JSON) | `*kathir*.json` |
| Ayah themes (SQLite) | `ayah-themes*.db` |

Without `--qul`, the translations and the Arabic text come from the online
sources below, and Jalalayn, Ibn Kathir and the themes are left out.

The Ibn Kathir notes go to `<out>/../Tafsir Ibn Kathir/` (change this with
`--tafsir-out`). The output folder must be inside an Obsidian vault, because the
index uses the folder's path in the vault.

`--local-audio` downloads Mishary Rashid Alafasy's recitation of every ayah
from [everyayah.com](https://everyayah.com) into `<out>/Audio/<surah>/`
(`alafasy64-036001.mp3`) and embeds it below the ayah box, so it plays offline.
The default is 64 kbps, about 0.85 GB; `--audio-kbps 128` is about 1.7 GB. Files
already there are not downloaded again, and if a download fails, no notes are
written, so you can run the command again. Without `--local-audio`, the notes
link to the recitation online and the downloaded files are left where they are.

Existing files that would change are listed and left alone. Add `--force`
to overwrite them. The generated files are not committed to this repository.

To use the styling, copy `obsidian/quran.css` to `<vault>/.obsidian/snippets/`
and turn it on in Settings → Appearance → CSS snippets.

## Note format

- File names: `<number>-<name>.md`, e.g. `36-Yaseen.md`, and
  `36-Yaseen (Ibn Kathir).md`.
- Each ayah is a heading `# <ayah>`, so `[[36-Yaseen#5|Q36:5]]` links to Q36:5.
  Ibn Kathir explains ayahs in groups, so its headings are ranges (`# 1–7`).
- Properties: aliases (common spellings: `Yaseen`, `Ya-Sin`, `Ya Sin`, `Fatir`
  for `Faatir`, `Surah …`, `Q36`; an alias two surahs would share is dropped),
  meaning, Arabic name, Meccan or Medinan, revelation order, ayahs, juz, mushaf
  pages and sajda ayahs. Aliases help search and link suggestions, but Obsidian
  does not resolve `[[Fatir]]` to the file.
- A small marker shows where each juz and each page of the Madani mushaf starts.
  Sajda ayahs have a highlighted box and a "۩ Sajda" label.
- Translation labels are `<span class="tr-label tr-asad">` and so on, so CSS can
  style them or hide one translation, e.g. `.quran p:has(> .tr-yusufali) { display: none; }`.
- At the first ayah of each QUL theme there is a `[!theme]` callout with the
  theme and its ayah range.
- Each ayah has a link to Mishary Rashid Alafasy's recitation, or a local player with `--local-audio`
  ([everyayah.com](https://everyayah.com)) and to its Ibn Kathir section. Each
  surah has an audio player for the full surah
  ([quranicaudio.com](https://quranicaudio.com)).
- Jalalayn is a folded `[!tafsir]` callout under each ayah.
- The index `__Quran.md` embeds `__Quran.base` (Obsidian Bases): all surahs,
  grouped by revelation, in revelation order (also on its own page,
  `__Revelation order.md`), and the surahs your notes link to ("Linked from" does
  not count links from the generated notes).
- Block IDs: `^<edition>-<surah>-<ayah>`, e.g. `![[36-Yaseen#^asad-36-1]]`.
  Editions: `ar` (Arabic), `trans` (transliteration), `asad`, `pickthall`,
  `haleem`, `arberry`, `yusufali`, `jalalayn`.

`quran_md/migrate_block_ids.py <vault>` rewrites links that use the old block
IDs (`^qAsad361`) to the new ones. It only prints the changes unless you add
`--apply`.

## Sources

| Text | Source |
|---|---|
| Arabic (QPC Hafs) | QUL; fallback [fawazahmed0/quran-api](https://github.com/fawazahmed0/quran-api) |
| Pickthall, Arberry, Yusuf Ali | QUL; fallback [alquran.cloud](https://alquran.cloud) |
| Abdel Haleem | QUL; fallback fawazahmed0/quran-api (no verse-final punctuation) |
| Muhammad Asad | alquran.cloud (QUL has the same text but drops "Sad." from 7:1) |
| Transliteration | alquran.cloud (easier to read than the QUL one) |
| Jalalayn, Ibn Kathir, ayah themes | QUL only |
| Surah names, juz, page and sajda data | alquran.cloud, fawazahmed0/quran-api |
| Revelation order, name spellings | [Quran.com API](https://api.quran.com/api/v4/chapters) |
| Font in `obsidian/quran.css` | KFGQPC HAFS Uthmanic Script, [King Fahd Glorious Quran Printing Complex](https://fonts.qurancomplex.gov.sa) |

Corrections made while generating:
- Asad: brackets from the scan, `(word]` and `[word)`, become `[word]`, and stray
  `_` characters are removed (56 ayahs).
- Abdel Haleem: a missing space after a full stop is added, e.g.
  `Watchful.Neither` (9 ayahs).

Known gaps in the QUL themes: no theme for 2:134, 40:61, 54:45–55 and 55:56–78.

The translations and tafsirs are copyrighted by their publishers. This is why
the generated notes are kept out of the repository.
