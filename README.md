# Quran-md

Generates one Obsidian note per surah of the Quran, with Arabic text,
transliteration and four English translations, plus a CSS snippet that
styles the notes.

## Run

```bash
python quran_md/generateQuran.py --out <vault>/References/Quran --cache .cache
```

Optional: `--qul <folder>` reads translations or Arabic text downloaded by hand
from the [Quranic Universal Library](https://qul.tarteel.ai/resources) (free
account needed), saved as `asad.json`, `pickthall.json`, `haleem.json`,
`arberry.json`, `arabic.json` or `transliteration.json`. Missing files fall back
to the sources below.

Existing files that would change are listed and left alone. Add `--force`
to overwrite them. The generated files are not committed to this repository.

To use the styling, copy `obsidian/quran.css` to `<vault>/.obsidian/snippets/`
and turn it on in Settings → Appearance → CSS snippets.

## Note format

- File names: `<number>-<name>.md`, e.g. `36-Yaseen.md`.
- Each ayah is a heading `# <ayah>`, so `[[36-Yaseen#5|Q36:5]]` links to Q36:5.
- Each ayah has a link to Mishary Rashid Alafasy's recitation
  ([everyayah.com](https://everyayah.com)); each surah has an audio player for
  the full surah ([quranicaudio.com](https://quranicaudio.com)).
- The index `__Quran.md` embeds `__Quran.base` (Obsidian Bases): all surahs,
  grouped by revelation, and the surahs your notes link to.
- Block IDs: `^<edition>-<surah>-<ayah>`, e.g. `![[36-Yaseen#^asad-36-1]]`.
  Editions: `ar` (Arabic), `trans` (transliteration), `asad`, `pickthall`,
  `haleem`, `arberry`.

`quran_md/migrate_block_ids.py <vault>` rewrites links that use the old block
IDs (`^qAsad361`) to the new ones. It only prints the changes unless you add
`--apply`.

## Sources

| Text | Source |
|---|---|
| Arabic (KFGQPC Uthmani Hafs) | [fawazahmed0/quran-api](https://github.com/fawazahmed0/quran-api) |
| Muhammad Asad, Pickthall, Arberry, transliteration | [alquran.cloud](https://alquran.cloud) |
| Abdel Haleem | fawazahmed0/quran-api (verse-final punctuation is missing in this source) |
| Juz, page and sajda data | fawazahmed0/quran-api |
| Font in `obsidian/quran.css` | KFGQPC HAFS Uthmanic Script, [King Fahd Glorious Quran Printing Complex](https://fonts.qurancomplex.gov.sa) |

The translations are copyrighted by their publishers. This is why the
generated notes are kept out of the repository.
