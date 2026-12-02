"""Generate one Obsidian note per surah of the Quran.

Each ayah gets:
  # <ayah>                      heading, so [[36-Yaseen#5|Q36:5]] links work
  > [!ayah] Arabic text         Uthmani Hafs text, block ID ^ar-<surah>-<ayah>
  transliteration and four translations, each a paragraph with its own block ID:
  ^trans-36-1, ^asad-36-1, ^pickthall-36-1, ^haleem-36-1, ^arberry-36-1

Sources (first match wins)
  QUL (--qul DIR)   Files downloaded by hand from https://qul.tarteel.ai/resources
                    (needs a free account), saved as asad.json, pickthall.json,
                    haleem.json, arberry.json, arabic.json, transliteration.json.
                    Any file that is missing falls back to the sources below.
  alquran.cloud     Asad, Pickthall, Arberry, transliteration, surah names
  fawazahmed0       Arabic (KFGQPC Uthmani Hafs), Abdel Haleem, juz/page/sajda data
                    (https://github.com/fawazahmed0/quran-api)
fawazahmed0 drops verse-final punctuation, so it is used only where alquran.cloud
has no equivalent. alquran.cloud's Arabic prepends the Bismillah to ayah 1,
so it is not used for Arabic.

Usage
  python quran_md/generateQuran.py --out PATH [--qul DIR] [--force] [--cache DIR]
Without --force, files that already exist and would change are listed, not written.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

ALQURAN = "https://api.alquran.cloud/v1"
FAWAZ = "https://cdn.jsdelivr.net/gh/fawazahmed0/quran-api@1"

# (block-id prefix, label, source, edition)
TRANSLATIONS = [
    ("asad", "Asad", "alquran", "en.asad"),
    ("pickthall", "Pickthall", "alquran", "en.pickthall"),
    ("haleem", "Abdel Haleem", "fawaz", "eng-abdelhaleem"),
    ("arberry", "Arberry", "alquran", "en.arberry"),
]
TRANSLITERATION = ("trans", "alquran", "en.transliteration")
QUL_FILES = {"asad": "asad", "pickthall": "pickthall", "haleem": "haleem",
             "arberry": "arberry", "ar": "arabic", "trans": "transliteration"}

# Mishary Rashid Alafasy
AYAH_AUDIO = "https://everyayah.com/data/Alafasy_128kbps/{s:03d}{a:03d}.mp3"
SURAH_AUDIO = "https://download.quranicaudio.com/quran/mishaari_raashid_al_3afaasee/{s:03d}.mp3"
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
ARABIC = ("ar", "fawaz", "ara-quranuthmanihaf")


def fetch_json(url, cache=None, tries=3):
    path = Path(cache) / (url.split("//", 1)[1].replace("/", "_")) if cache else None
    if path and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    raw = ""
    for attempt in range(tries):
        try:
            req = Request(url, headers={"User-Agent": "quran-md"})
            with urlopen(req, timeout=120) as r:
                raw = r.read().decode("utf-8")
            break
        except OSError as e:
            if attempt == tries - 1:
                raise SystemExit(f"download failed: {url}: {e}")
            time.sleep(2 * (attempt + 1))
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw, encoding="utf-8")
    return json.loads(raw)


def load_edition(source, edition, cache):
    """Return {(surah, ayah): text}."""
    if source == "alquran":
        data = fetch_json(f"{ALQURAN}/quran/{edition}", cache)["data"]["surahs"]
        return {(s["number"], a["numberInSurah"]): a["text"].strip()
                for s in data for a in s["ayahs"]}
    data = fetch_json(f"{FAWAZ}/editions/{edition}.min.json", cache)["quran"]
    return {(v["chapter"], v["verse"]): v["text"].strip() for v in data}


def strip_html(text):
    text = re.sub(r"<sup[^>]*>.*?</sup>", "", text)  # footnote markers
    return re.sub(r"<[^>]+>", "", text)


def load_qul(path):
    """Read a QUL JSON download. Accepts the documented shapes:
    {"36:1": "text"} or {"36:1": {"t": "text", ...}}, a list of rows with
    verse_key/ayah_key and text, or {"36": {"1": ...}}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}

    def put(key, val):
        if isinstance(val, dict):
            val = val.get("t", val.get("text", ""))
        if isinstance(val, list):  # chunk format: strings and {"type", "text"} parts
            val = "".join(v if isinstance(v, str) else (v.get("text", "") if v.get("type") != "f" else "")
                          for v in val)
        sura, ayah = (int(x) for x in str(key).split(":")[:2])
        out[(sura, ayah)] = strip_html(str(val)).strip()

    if isinstance(data, dict) and any(":" in k for k in data):
        for k, v in data.items():
            put(k, v)
    elif isinstance(data, dict):
        for sk, verses in data.items():
            for ak, v in (verses.items() if isinstance(verses, dict) else enumerate(verses, 1)):
                put(f"{sk}:{ak}", v)
    else:
        for row in data:
            key = row.get("verse_key") or row.get("ayah_key") or f"{row['sura']}:{row['ayah']}"
            put(key, row)
    if len(out) != 6236:
        raise SystemExit(f"{path}: expected 6236 ayahs, found {len(out)}; unknown QUL format?")
    return out


def one_line(text):
    return " ".join(text.split())


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)


def surah_note(meta, info, texts, prev_name, next_name, bismillah):
    n = meta["number"]
    name = f"{n}-{meta['englishName']}"
    verses = info["verses"]
    juzs = sorted({v["juz"] for v in verses})
    out = [
        "---",
        "aliases:",
        f"  - {yaml_str(meta['englishName'])}",
        f"  - Q{n}",
        f"  - {yaml_str('Surah ' + meta['englishName'])}",
        f"Name: {yaml_str(meta['englishNameTranslation'])}",
        f"Arabic: {yaml_str(info['arabicname'])}",
        f"Number: {n}",
        f"Revelation: {meta['revelationType']}",
        f"Ayahs: {meta['numberOfAyahs']}",
        "Juz: [" + ", ".join(str(j) for j in juzs) + "]",
        "cssclasses:",
        "  - quran",
        "---",
        "",
        f"<< [[{prev_name}]] · [[__Quran|Index]] · [[{next_name}]] >>",
        "",
        f"> [!surah] {info['arabicname']}",
        "> " + " · ".join(dict.fromkeys([meta["englishName"], meta["englishNameTranslation"],
                                        meta["revelationType"], f"{meta['numberOfAyahs']} ayahs"])),
        "",
        f'<audio controls preload="none" src="{SURAH_AUDIO.format(s=n)}"></audio>',
        "",
    ]
    if n not in (1, 9):
        out += ["> [!bismillah]", f"> {bismillah}", ""]
    for v in verses:
        a = v["verse"]
        key = (n, a)
        out += [f"# {a}", ""]
        if a == 1 or verses[a - 2]["juz"] != v["juz"]:
            out += [f"> [!juz] Juz {v['juz']}", ""]
        arabic = one_line(texts["ar"][key])
        if not re.search(r"[٠-٩]$", arabic):  # ayah-end marker; the Hafs font draws it as the ornament
            arabic += "\u00a0" + str(a).translate(ARABIC_DIGITS)
        out += [f"> [!ayah] {a} · [▶ Alafasy]({AYAH_AUDIO.format(s=n, a=a)})",
                f"> {arabic}", "", f"^ar-{n}-{a}", ""]
        out += [f"*{one_line(texts['trans'][key])}* ^trans-{n}-{a}", ""]
        for prefix, label, _, _ in TRANSLATIONS:
            out += [f"**{label}:** {one_line(texts[prefix][key])} ^{prefix}-{n}-{a}", ""]
    return name, "\n".join(out).rstrip() + "\n"


INDEX_BASE = """filters:
  and:
    - file.inFolder(this.file.folder)
    - 'Number != null'
formulas:
  notes: 'file.backlinks.length'
properties:
  file.name:
    displayName: Surah
  Name:
    displayName: Meaning
  formula.notes:
    displayName: Linked from
views:
  - type: table
    name: All surahs
    order:
      - Number
      - file.name
      - Arabic
      - Name
      - Ayahs
      - Revelation
      - Juz
      - formula.notes
    sort:
      - property: Number
        direction: ASC
  - type: table
    name: By revelation
    groupBy:
      property: Revelation
      direction: ASC
    order:
      - Number
      - file.name
      - Name
      - Ayahs
    sort:
      - property: Number
        direction: ASC
  - type: table
    name: Studied
    filters:
      and:
        - 'file.backlinks.length > 0'
    order:
      - Number
      - file.name
      - Name
      - formula.notes
    sort:
      - property: Number
        direction: ASC
"""

INDEX_NOTE = """---
cssclasses:
  - quran
---

![[__Quran.base]]
"""


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, help="output folder, e.g. <vault>/References/Quran")
    p.add_argument("--force", action="store_true", help="overwrite files that changed")
    p.add_argument("--cache", help="folder to cache downloads in")
    p.add_argument("--qul", help="folder with QUL JSON downloads (see Sources above)")
    args = p.parse_args(argv)

    metas = fetch_json(f"{ALQURAN}/meta", args.cache)["data"]["surahs"]["references"]
    infos = fetch_json(f"{FAWAZ}/info.min.json", args.cache)["chapters"]

    texts = {ARABIC[0]: load_edition(ARABIC[1], ARABIC[2], args.cache),
             TRANSLITERATION[0]: load_edition(TRANSLITERATION[1], TRANSLITERATION[2], args.cache)}
    for prefix, _, source, edition in TRANSLATIONS:
        texts[prefix] = load_edition(source, edition, args.cache)
    if args.qul:
        for prefix, fname in QUL_FILES.items():
            path = Path(args.qul).expanduser() / f"{fname}.json"
            if path.exists():
                texts[prefix] = load_qul(path)
                print(f"{prefix}: QUL ({path.name})")

    # Every source must agree on the shape of every surah.
    errors = []
    for m, i in zip(metas, infos):
        n, count = m["number"], m["numberOfAyahs"]
        if i["chapter"] != n or len(i["verses"]) != count:
            errors.append(f"surah {n}: metadata disagrees ({len(i['verses'])} vs {count} ayahs)")
        for prefix, t in texts.items():
            have = sum(1 for a in range(1, count + 1) if t.get((n, a)))
            if have != count:
                errors.append(f"surah {n}: {prefix} has {have} of {count} ayahs")
    if len(metas) != 114 or errors:
        sys.exit("sources disagree:\n  " + "\n  ".join(errors or ["surah count != 114"]))

    bismillah = texts["ar"][(1, 1)]
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for idx, (m, i) in enumerate(zip(metas, infos)):
        prev_m, next_m = metas[idx - 1], metas[(idx + 1) % 114]
        name, body = surah_note(m, i, texts,
                                f"{prev_m['number']}-{prev_m['englishName']}",
                                f"{next_m['number']}-{next_m['englishName']}", bismillah)
        files[name + ".md"] = body
    files["__Quran.md"] = INDEX_NOTE
    files["__Quran.base"] = INDEX_BASE

    written, skipped = 0, []
    for fname, body in files.items():
        path = out / fname
        if path.exists():
            old = path.read_text(encoding="utf-8")
            if old == body:
                continue
            if not args.force:
                skipped.append(fname)
                continue
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        written += 1
    print(f"wrote {written} files to {out}")
    if skipped:
        print(f"{len(skipped)} existing files differ and were left alone (use --force): "
              + ", ".join(skipped[:10]) + (" ..." if len(skipped) > 10 else ""))


if __name__ == "__main__":
    main()
