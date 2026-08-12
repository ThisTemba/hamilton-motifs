#!/usr/bin/env python
"""Print lyric lines with their numbers and timings, or search for a phrase.

    python scripts/lines.py my-shot              # whole song
    python scripts/lines.py my-shot 100 120      # a range
    python scripts/lines.py --find "rise up"     # every song

ROLE: active. Curating the catalogue means writing line numbers by hand, and
this is how you find them. Pairs with clip.py, which plays them back.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def songs():
    return json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]


def load(song):
    stem = f"{song['track']:02d}-{song['slug']}"
    lyric = json.loads((DATA / "lyrics" / f"{stem}.json").read_text(encoding="utf-8"))
    align = json.loads((DATA / "alignments" / f"{stem}.json").read_text(encoding="utf-8"))
    times = {l["n"]: l for l in align["lines"]}
    return [(l["n"], b["speaker"], l["text"], times.get(l["n"]))
            for b in lyric["blocks"] for l in b["lines"]]


def show(rows):
    for n, speaker, text, t in rows:
        stamp = f"{t['start']:7.2f}-{t['end']:7.2f}" if t else " " * 15
        print(f"  {n:>4} {stamp} {speaker[:22]:<22} | {text}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("start", nargs="?", type=int)
    ap.add_argument("end", nargs="?", type=int)
    ap.add_argument("--find", help="case-insensitive phrase to search for")
    args = ap.parse_args()

    all_songs = songs()

    if args.find:
        needle = re.compile(re.escape(args.find), re.I)
        for song in all_songs:
            hits = [r for r in load(song) if needle.search(r[2])]
            if hits:
                print(f"\n{song['track']:02d} {song['title']}  ({song['slug']})")
                show(hits)
        return

    if not args.slug:
        for song in all_songs:
            print(f"{song['track']:>3}  {song['slug']}")
        return

    song = next((s for s in all_songs if s["slug"] == args.slug), None)
    if song is None:
        sys.exit(f"no song with slug '{args.slug}'")
    rows = load(song)
    if args.start:
        rows = [r for r in rows if args.start <= r[0] <= (args.end or args.start)]
    print(f"{song['track']:02d} {song['title']}  ({len(rows)} lines shown)")
    show(rows)


if __name__ == "__main__":
    main()
