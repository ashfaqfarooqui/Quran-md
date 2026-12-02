"""Generate one Obsidian note per surah of the Quran, plus Ibn Kathir tafsir notes.

Each ayah gets:
  # <ayah>                      heading, so [[36-Yaseen#5|Q36:5]] links work
  > [!theme]                    QUL ayah theme, at the first ayah of each theme
  > [!ayah] Arabic text         QPC Hafs text, block ID ^ar-<surah>-<ayah>
  Alafasy recitation            below the Arabic, outside the callout
  transliteration and five translations, each a paragraph with its own block ID:
  ^trans-36-1, ^asad-36-1, ^pickthall-36-1, ^haleem-36-1, ^arberry-36-1, ^yusufali-36-1
  > [!tafsir]- Jalalayn         folded, block ID ^jalalayn-<surah>-<ayah>
  > [!tafsir]- Ibn Kathir       folded, links to the ayah's section of the tafsir note

Sources (first one found wins, per edition)
  QUL (--qul DIR)   Files downloaded by hand from https://qul.tarteel.ai/resources
                    (needs a free account). DIR may hold the .zip files as
                    downloaded or the extracted files; names are matched by pattern
                    (see SOURCES). Without them the online sources below are used,
                    and Jalalayn, Ibn Kathir and the themes are left out.
  alquran.cloud     Asad, transliteration, surah names (and fallbacks)
  fawazahmed0       juz data, Arabic names (and fallbacks)
                    (https://github.com/fawazahmed0/quran-api)
Asad comes from alquran.cloud even when QUL has it: the QUL text is the same scan
and drops "Sad." from 7:1. Its mismatched brackets "(word]" and stray "_" are
fixed. The transliteration comes from alquran.cloud because it is easier to read.

Audio (Mishary Rashid Alafasy, everyayah.com)
  By default each ayah links to the recitation online. With --local-audio every
  ayah is downloaded once into <out>/Audio/<surah>/ (64 kbps, or --audio-kbps 128)
  and embedded in the note, so it plays offline. Files already there are skipped.

Usage
  python quran_md/generateQuran.py --out PATH [--qul DIR] [--local-audio] [--force] [--cache DIR]
Without --force, files that already exist and would change are listed, not written.
"""

import argparse
import fnmatch
import html
import json
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ALQURAN = "https://api.alquran.cloud/v1"
FAWAZ = "https://cdn.jsdelivr.net/gh/fawazahmed0/quran-api@1"
QURAN_COM = "https://api.quran.com/api/v4"  # revelation order, name spellings

# block-id prefix -> sources in order of preference: ("qul", file pattern) or (site, edition)
SOURCES = {
    "ar": [("qul", "qpc-hafs*.json"), ("fawaz", "ara-quranuthmanihaf")],
    "trans": [("alquran", "en.transliteration")],
    "asad": [("alquran", "en.asad")],
    "pickthall": [("qul", "*pickthall*.json"), ("alquran", "en.pickthall")],
    "haleem": [("qul", "*haleem*.json"), ("fawaz", "eng-abdelhaleem")],
    "arberry": [("qul", "*arberry*.json"), ("alquran", "en.arberry")],
    "yusufali": [("qul", "*yusufali*.json"), ("alquran", "en.yusufali")],
    "jalalayn": [("qul", "*jalalayn*.json")],
}
TRANSLATIONS = [("asad", "Asad"), ("pickthall", "Pickthall"), ("haleem", "Abdel Haleem"),
                ("arberry", "Arberry"), ("yusufali", "Yusuf Ali")]
IBN_KATHIR = "*kathir*.json"
THEMES = "ayah-themes*.db"
TAFSIR_FOLDER = "Tafsir Ibn Kathir"

# Mishary Rashid Alafasy
AYAH_AUDIO = "https://everyayah.com/data/Alafasy_{kbps}kbps/{s:03d}{a:03d}.mp3"
AUDIO_FILE = "alafasy{kbps}-{s:03d}{a:03d}.mp3"  # local copies: <out>/Audio/<surah>/<file>
SURAH_AUDIO = "https://download.quranicaudio.com/quran/mishaari_raashid_al_3afaasee/{s:03d}.mp3"
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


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


def load_online(source, edition, cache):
    """Return {(surah, ayah): text}."""
    if source == "alquran":
        data = fetch_json(f"{ALQURAN}/quran/{edition}", cache)["data"]["surahs"]
        return {(s["number"], a["numberInSurah"]): a["text"].strip()
                for s in data for a in s["ayahs"]}
    data = fetch_json(f"{FAWAZ}/editions/{edition}.min.json", cache)["quran"]
    return {(v["chapter"], v["verse"]): v["text"].strip() for v in data}


def find_qul(folder, pattern):
    """Return (name, bytes) of the one file in folder matching pattern, looking
    inside .zip files too, or None."""
    if not folder:
        return None
    hits = {}
    for f in sorted(Path(folder).expanduser().rglob("*")):
        if f.is_file() and fnmatch.fnmatch(f.name, pattern):
            hits.setdefault(f.name, lambda f=f: f.read_bytes())
        elif f.suffix == ".zip":
            with zipfile.ZipFile(f) as z:
                for m in z.namelist():
                    if fnmatch.fnmatch(Path(m).name, pattern):
                        hits.setdefault(Path(m).name, lambda f=f, m=m: zipfile.ZipFile(f).read(m))
    if len(hits) > 1:
        raise SystemExit(f"{folder}: several files match {pattern}: {', '.join(hits)}")
    return next(((name, read()) for name, read in hits.items()), None)


def strip_html(text):
    text = re.sub(r"<sup[^>]*>.*?</sup>", "", text)  # footnote markers
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def load_qul(name, raw):
    """Read a QUL JSON download. Accepts the documented shapes:
    {"36:1": "text"} or {"36:1": {"t"|"text": "text", ...}}, a list of rows with
    verse_key/ayah_key and text, or {"36": {"1": ...}}."""
    data = json.loads(raw)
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
        raise SystemExit(f"{name}: expected 6236 ayahs, found {len(out)}; unknown QUL format?")
    return out


def fix_asad(t):
    """Scanning errors in the Asad text: "(word]" and "[word)" for "[word]", stray "_"."""
    t = re.sub(r"\(([^()\[\]]*)\]", r"[\1]", t)
    t = re.sub(r"\[([^()\[\]]*)\)", r"[\1]", t)
    return re.sub(r"\s*_\s*", " ", t)


def fix_spacing(t):
    """"Watchful.Neither" -> "Watchful. Neither" (missing space after a sentence)."""
    return re.sub(r"([a-z][.;:!?])([A-Z])", r"\1 \2", t)


FIXES = {"asad": fix_asad, "haleem": fix_spacing}


def load_texts(qul, cache):
    texts = {}
    for prefix, sources in SOURCES.items():
        for source, what in sources:
            if source == "qul":
                found = find_qul(qul, what)
                if not found:
                    continue
                texts[prefix] = load_qul(*found)
                print(f"{prefix}: QUL {found[0]}")
            else:
                texts[prefix] = load_online(source, what, cache)
                print(f"{prefix}: {source} {what}")
            break
        if prefix in FIXES and prefix in texts:
            fixed = {k: FIXES[prefix](v) for k, v in texts[prefix].items()}
            print(f"  {sum(fixed[k] != texts[prefix][k] for k in fixed)} ayahs corrected")
            texts[prefix] = fixed
    return texts


def load_themes(qul):
    """Return {(surah, first ayah): (last ayah, theme)}. The QUL file lists each row twice."""
    found = find_qul(qul, THEMES)
    if not found:
        return {}
    db = sqlite3.connect(":memory:")
    db.deserialize(found[1])
    rows = set(db.execute("select surah_number, ayah_from, ayah_to, theme from themes"))
    print(f"themes: QUL {found[0]} ({len(rows)} themes)")
    return {(s, a): (b, one_line(t)) for s, a, b, t in rows}


class TafsirHTML(HTMLParser):
    """Ibn Kathir HTML -> Markdown blocks: headings, verse translations, paragraphs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.buf, self.kind = [], [], "p"

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "div", "h2", "h3"):
            self.flush()
            cls = dict(attrs).get("class") or ""
            self.kind = "h" if tag in ("h2", "h3") else "tr" if "translation" in cls else "p"

    def handle_endtag(self, tag):
        if tag in ("p", "div", "h2", "h3"):
            self.flush()

    def handle_data(self, data):
        self.buf.append(data)

    def flush(self):
        text = one_line("".join(self.buf)).replace("<", "&lt;")
        self.buf = []
        if text:
            if self.kind != "h" and re.match(r"[#>*+-]|\d+[.)]\s", text):
                text = "\\" + text
            self.blocks.append({"h": "## ", "tr": "> ", "p": ""}[self.kind] + text)
        self.kind = "p"


def tafsir_markdown(raw):
    parser = TafsirHTML()
    parser.feed(raw)
    parser.flush()
    return "\n\n".join(parser.blocks)


def load_ibn_kathir(qul):
    """Return {surah: [(first, last, markdown)]}. QUL gives one entry per group of
    ayahs; the other ayahs of the group point to the first one."""
    found = find_qul(qul, IBN_KATHIR)
    if not found:
        return {}
    data = json.loads(found[1])
    out = {}
    for key, v in data.items():
        if isinstance(v, str):
            continue
        keys = v.get("ayah_keys") or [key]
        s, first = (int(x) for x in keys[0].split(":"))
        last = int(keys[-1].split(":")[1])
        out.setdefault(s, []).append((first, last, tafsir_markdown(v["text"])))
    for groups in out.values():
        groups.sort()
    print(f"ibn kathir: QUL {found[0]}")
    return out


def one_line(text):
    return " ".join(text.split())


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)


def ayah_range(first, last):
    return str(first) if first == last else f"{first}–{last}"


ARTICLE = re.compile(r"^(?:al|an|ar|as|at|ad|adh|az|ash|ath)[- ]", re.I)


def surah_aliases(n, meta, chapter):
    """Spellings people use for the surah name: "Yaseen", "Ya-Sin", "Ya Sin", "Yā-Sīn",
    "Fatir" for "Al-Fatir", each also as "Surah X"."""
    names = []
    for base in (meta["englishName"], chapter["name_simple"]):
        for v in (base, base.replace("-", " ")):
            names += [v, ARTICLE.sub("", v)]
    names = [x for x in dict.fromkeys(names) if x]
    return list(dict.fromkeys(names + [chapter["name_complex"]]
            + [f"Surah {x}" for x in (meta["englishName"], chapter["name_simple"])] + [f"Q{n}"]))


def ordinal(k):
    return f"{k}{'th' if 10 <= k % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"


def label(prefix, text):
    """Translation label as a span, so CSS can style it or hide one translation."""
    return f'<span class="tr-label tr-{prefix}">{text}</span>'


def surah_note(meta, info, chapter, aliases, texts, themes, tafsir_groups, names, bismillah, audio_kbps=None):
    n = meta["number"]
    name = names[n]
    verses = info["verses"]
    juzs = sorted({v["juz"] for v in verses})
    pages = (verses[0]["page"], verses[-1]["page"])
    sajdas = [v["verse"] for v in verses if v.get("sajda")]
    tafsir_heading = {a: ayah_range(f, l) for f, l, _ in tafsir_groups for a in range(f, l + 1)}
    out = ["---", "aliases:"] + [f"  - {yaml_str(x)}" for x in aliases] + [
        f"Name: {yaml_str(meta['englishNameTranslation'])}",
        f"Arabic: {yaml_str(info['arabicname'])}",
        f"Number: {n}",
        f"Revelation: {meta['revelationType']}",
        f"RevelationOrder: {chapter['revelation_order']}",
        f"Ayahs: {meta['numberOfAyahs']}",
        f"Juz: {yaml_str(ayah_range(juzs[0], juzs[-1]))}",
        f"Page: {yaml_str(ayah_range(*pages))}",
    ]
    if sajdas:
        out.append(f"Sajda: {yaml_str(', '.join(map(str, sajdas)))}")
    out += [
        "cssclasses:",
        "  - quran",
        "---",
        "",
        f"<< [[{names[n - 1 or 114]}]] · [[__Quran|Index]] · [[{names[n % 114 + 1]}]] >>",
        "",
        f"> [!surah] {info['arabicname']}",
        "> **" + " · ".join(dict.fromkeys([meta["englishName"], meta["englishNameTranslation"]])) + "** · "
        + " · ".join([meta["revelationType"],
            f"{meta['numberOfAyahs']} ayahs", f"revealed {ordinal(chapter['revelation_order'])}",
            f"page {ayah_range(*pages)}"]),
        "",
        f'<audio controls preload="none" src="{SURAH_AUDIO.format(s=n)}"></audio>',
        "",
    ]
    if n not in (1, 9):
        out += ["> [!bismillah]", f"> {bismillah}", ""]
    for i, v in enumerate(verses):
        a = v["verse"]
        key = (n, a)
        out += [f"# {a}", ""]
        prev = verses[i - 1] if i else None
        marks = []
        if not prev or prev["juz"] != v["juz"]:
            marks.append(f"Juz {v['juz']}")
        if not prev or prev["page"] != v["page"]:
            marks.append(f"Page {v['page']}")
        if marks:
            out += [f"> [!marker] {' · '.join(marks)}", ""]
        if key in themes:
            last, theme = themes[key]
            out += [f"> [!theme] {'Ayah' if last == a else 'Ayahs'} {ayah_range(a, last)}", f"> {theme}", ""]
        arabic = one_line(texts["ar"][key])
        if not re.search(r"[٠-٩]$", arabic):  # ayah-end marker; the Hafs font draws it as the ornament
            arabic += "\u00a0" + str(a).translate(ARABIC_DIGITS)
        title = [str(a)]
        if v.get("sajda"):
            title.append("۩ Sajda" + (" (obligatory)" if v["sajda"].get("obligatory") else ""))
        out += [f"> [!ayah{'|sajda' if v.get('sajda') else ''}] {' · '.join(title)}", f"> {arabic}",
                "", f"^ar-{n}-{a}", ""]
        if audio_kbps:
            out += [f"![[{AUDIO_FILE.format(kbps=audio_kbps, s=n, a=a)}]]", ""]
        else:
            out += [f"[▶ Alafasy]({AYAH_AUDIO.format(kbps=128, s=n, a=a)})", ""]
        out += [f"*{one_line(texts['trans'][key])}* ^trans-{n}-{a}", ""]
        for prefix, lab in TRANSLATIONS:
            out += [f"{label(prefix, lab)} {one_line(texts[prefix][key])} ^{prefix}-{n}-{a}", ""]
        if "jalalayn" in texts:
            out += ["> [!tafsir]- Jalalayn", f"> {one_line(texts['jalalayn'][key])}", "", f"^jalalayn-{n}-{a}", ""]
        if a in tafsir_heading:
            r = tafsir_heading[a]
            out += ["> [!tafsir]- Ibn Kathir",
                    f"> [[{name} (Ibn Kathir)#{r}|Ibn Kathir on {'ayah' if '–' not in r else 'ayahs'} {r}]]", ""]
    return name + ".md", "\n".join(out).rstrip() + "\n"


def tafsir_note(n, names, groups):
    name = names[n]
    out = ["---", f"surah: {yaml_str(f'[[{name}]]')}", "cssclasses:", "  - tafsir", "---", "",
           f"<< [[{names[n - 1 or 114]} (Ibn Kathir)]] · [[{name}]] · [[{names[n % 114 + 1]} (Ibn Kathir)]] >>", ""]
    for first, last, md in groups:
        out += [f"# {ayah_range(first, last)}", "", md, ""]
    return f"{name} (Ibn Kathir).md", "\n".join(out).rstrip() + "\n"


INDEX_BASE = """filters:
  and:
    - file.inFolder({quran})
    - 'Number != null'
formulas:
  notes: 'file.backlinks.filter(!value.asFile().inFolder({quran}) && !value.asFile().inFolder({tafsir})).length'
properties:
  file.name:
    displayName: Surah
  note.Name:
    displayName: Meaning
  formula.notes:
    displayName: Linked from
  note.RevelationOrder:
    displayName: Revealed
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
      - RevelationOrder
      - Juz
      - Page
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
    name: Revelation order
    order:
      - RevelationOrder
      - file.name
      - Arabic
      - Name
      - Revelation
      - Ayahs
      - formula.notes
    sort:
      - property: RevelationOrder
        direction: ASC
  - type: table
    name: Studied
    filters:
      and:
        - 'formula.notes > 0'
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


def download_audio(folder, kbps, counts, workers=8):
    """Download every ayah recitation that is not in folder yet. Returns the failures."""
    todo = [(s, a) for s, c in counts.items() for a in range(1, c + 1)
            if not (folder / f"{s:03d}" / AUDIO_FILE.format(kbps=kbps, s=s, a=a)).is_file()]
    print(f"audio: {len(todo)} of {sum(counts.values())} ayahs to download ({kbps} kbps) into {folder}")

    def get(key):
        s, a = key
        url = AYAH_AUDIO.format(kbps=kbps, s=s, a=a)
        path = folder / f"{s:03d}" / AUDIO_FILE.format(kbps=kbps, s=s, a=a)
        for attempt in range(3):
            try:
                with urlopen(Request(url, headers={"User-Agent": "quran-md"}), timeout=60) as r:
                    data = r.read()
                if not (data[:3] == b"ID3" or data[:1] == b"\xff"):
                    return f"{url}: not an MP3"
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                part.write_bytes(data)
                part.replace(path)
                return None
            except OSError as e:
                if attempt == 2:
                    return f"{url}: {e}"
                time.sleep(2 * (attempt + 1))

    failed = []
    with ThreadPoolExecutor(workers) as pool:
        for i, err in enumerate(pool.map(get, todo), 1):
            if err:
                failed.append(err)
            if i % 500 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    return failed


ORDER_NOTE = """---
cssclasses:
  - quran
---

The surahs in the order they were revealed (order as given by Quran.com).

![[__Quran.base#Revelation order]]
"""


def vault_path(folder):
    """Path of folder relative to the vault root (the parent that holds .obsidian)."""
    folder = folder.resolve()
    for root in [folder, *folder.parents]:
        if (root / ".obsidian").is_dir():
            return folder.relative_to(root).as_posix()
    raise SystemExit(f"{folder} is not inside an Obsidian vault (no .obsidian folder above it)")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, help="output folder, e.g. <vault>/References/Quran")
    p.add_argument("--tafsir-out", help=f"Ibn Kathir folder (default: <out>/../{TAFSIR_FOLDER})")
    p.add_argument("--force", action="store_true", help="overwrite files that changed")
    p.add_argument("--cache", help="folder to cache downloads in")
    p.add_argument("--local-audio", action="store_true",
                   help="download every ayah recitation into <out>/Audio and embed the local files "
                        "(leave out to link to everyayah.com instead)")
    p.add_argument("--audio-kbps", type=int, choices=[64, 128], default=64,
                   help="bitrate of the local audio (default 64: about 0.85 GB; 128: about 1.7 GB)")
    p.add_argument("--qul", help="folder with QUL downloads, zipped or not (see Sources above)")
    args = p.parse_args(argv)
    out = Path(args.out).expanduser()
    tafsir_out = Path(args.tafsir_out).expanduser() if args.tafsir_out else out.parent / TAFSIR_FOLDER
    out.mkdir(parents=True, exist_ok=True)

    metas = fetch_json(f"{ALQURAN}/meta", args.cache)["data"]["surahs"]["references"]
    chapters = {c["id"]: c for c in fetch_json(f"{QURAN_COM}/chapters?language=en", args.cache)["chapters"]}
    infos = fetch_json(f"{FAWAZ}/info.min.json", args.cache)["chapters"]
    texts = load_texts(args.qul, args.cache)
    themes = load_themes(args.qul)
    ibn_kathir = load_ibn_kathir(args.qul)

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
        if ibn_kathir:
            covered = sorted(a for f, l, _ in ibn_kathir.get(n, []) for a in range(f, l + 1))
            if covered != list(range(1, count + 1)):
                errors.append(f"surah {n}: Ibn Kathir groups do not cover ayahs 1–{count} once")
    for (s, a), (b, _) in themes.items():
        if not 1 <= a <= b <= metas[s - 1]["numberOfAyahs"]:
            errors.append(f"surah {s}: theme for ayahs {a}–{b} is out of range")
    if len(metas) != 114 or errors:
        sys.exit("sources disagree:\n  " + "\n  ".join(errors or ["surah count != 114"]))

    audio_kbps = args.audio_kbps if args.local_audio else None
    if audio_kbps:
        failed = download_audio(out / "Audio", audio_kbps, {m["number"]: m["numberOfAyahs"] for m in metas})
        if failed:
            sys.exit(f"{len(failed)} audio downloads failed; run again to retry (notes not written):\n  "
                     + "\n  ".join(failed[:20]))
    elif (out / "Audio").is_dir():
        print(f"note: {out / 'Audio'} has local audio, but --local-audio is off, so the notes link to the web")

    bismillah = re.sub(r"\s*[٠-٩]+$", "", texts["ar"][(1, 1)])
    names = {m["number"]: f"{m['number']}-{m['englishName']}" for m in metas}
    # an alias that two surahs share (e.g. after dropping "Al-") would be ambiguous: drop it
    aliases = {n: surah_aliases(n, m, chapters[n]) for n, m in zip(names, metas)}
    owners = {}
    for n, al in aliases.items():
        for x in al:
            owners.setdefault(x.lower(), set()).add(n)
    aliases = {n: [x for x in al if len(owners[x.lower()]) == 1] for n, al in aliases.items()}
    files = {}
    for m, i in zip(metas, infos):
        n = m["number"]
        fname, body = surah_note(m, i, chapters[n], aliases[n], texts, themes, ibn_kathir.get(n, []), names, bismillah, audio_kbps)
        files[out / fname] = body
        if ibn_kathir:
            fname, body = tafsir_note(n, names, ibn_kathir[n])
            files[tafsir_out / fname] = body
    files[out / "__Quran.md"] = INDEX_NOTE
    files[out / "__Revelation order.md"] = ORDER_NOTE
    files[out / "__Quran.base"] = INDEX_BASE.format(quran=yaml_str(vault_path(out)),
                                                    tafsir=yaml_str(vault_path(tafsir_out)))

    written, skipped = 0, []
    for path, body in files.items():
        if path.exists():
            if path.read_text(encoding="utf-8") == body:
                continue
            if not args.force:
                skipped.append(path.name)
                continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        written += 1
    print(f"wrote {written} files to {out}" + (f" and {tafsir_out}" if ibn_kathir else ""))
    if skipped:
        print(f"{len(skipped)} existing files differ and were left alone (use --force): "
              + ", ".join(skipped[:10]) + (" ..." if len(skipped) > 10 else ""))


if __name__ == "__main__":
    main()
