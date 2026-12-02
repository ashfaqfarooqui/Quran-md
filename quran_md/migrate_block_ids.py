"""Rewrite old Quran block links in a vault to the new block-ID format.

  [[36-Yaseen#^qAsad361]]      ->  [[36-Yaseen#^asad-36-1]]
  ![[2-Al-Baqara#^qTrans2255]]  ->  ![[2-Al-Baqara#^trans-2-255]]

The old ID was the edition + surah number + ayah number with no separator.
The surah number comes from the linked file name, so the ayah is what remains.
Links whose ayah does not exist in that surah are reported and left alone.

Usage
  python migrate_block_ids.py VAULT [--quran References/Quran] [--apply]
Without --apply it only prints what it would change.
"""

import argparse
import re
from pathlib import Path

OLD = re.compile(r"\[\[(?P<file>(?P<surah>\d{1,3})-[^\]#|]+)#\^q(?P<ed>Trans|Asad|Pickthall|Arberry)(?P<num>\d+)")
EDITION = {"Trans": "trans", "Asad": "asad", "Pickthall": "pickthall", "Arberry": "arberry"}


def ayah_counts(quran_dir):
    counts = {}
    for f in quran_dir.glob("*.md"):
        m = re.search(r"^Ayahs:\s*(\d+)", f.read_text(encoding="utf-8"), re.M)
        if m:
            counts[f.stem] = int(m.group(1))
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vault")
    p.add_argument("--quran", default="References/Quran")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    vault = Path(args.vault).expanduser()
    quran = vault / args.quran
    counts = ayah_counts(quran)

    changed = broken = 0
    for f in sorted(vault.rglob("*.md")):
        if quran in f.parents or ".trash" in f.parts or ".obsidian" in f.parts:
            continue
        text = f.read_text(encoding="utf-8")

        def fix(m):
            nonlocal changed, broken
            surah, num, file = m["surah"], m["num"], m["file"]
            ayah = num[len(surah):] if num.startswith(surah) else ""
            if not ayah or not ayah.isdigit() or int(ayah) < 1 or int(ayah) > counts.get(file, 0) or ayah != str(int(ayah)):
                broken += 1
                print(f"  ? {f.relative_to(vault)}: {m.group(0)}]] — no such ayah, left as is")
                return m.group(0)
            new = f"[[{file}#^{EDITION[m['ed']]}-{surah}-{int(ayah)}"
            changed += 1
            print(f"  {f.relative_to(vault)}: {m.group(0)}]] -> {new}]]")
            return new

        new_text = OLD.sub(fix, text)
        if args.apply and new_text != text:
            f.write_text(new_text, encoding="utf-8")
    print(f"{changed} links {'rewritten' if args.apply else 'to rewrite'}, {broken} broken links left alone")


if __name__ == "__main__":
    main()
