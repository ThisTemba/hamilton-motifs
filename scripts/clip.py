#!/usr/bin/env python
"""Cut the audio for a lyric line (or range) so alignment can be checked by ear.

    python scripts/clip.py burn 12          # line 12
    python scripts/clip.py burn 12 18       # lines 12-18
    python scripts/clip.py burn 12 --pad 1  # 1s either side

Writes a .wav next to the project (clips/) and prints the timing.

ROLE: active (utility). Nothing depends on it, but it is how a suspect
timestamp gets checked by ear. See scripts/README.md.
"""
import argparse, json, sys
from pathlib import Path

import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CLIPS = ROOT / "clips"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("start_line", type=int)
    ap.add_argument("end_line", type=int, nargs="?")
    ap.add_argument("--pad", type=float, default=0.25, help="seconds of padding")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    song = next((s for s in songs if s["slug"] == args.slug), None)
    if not song:
        sys.exit(f"no song with slug {args.slug!r}")
    apath = DATA / song.get("alignmentFile", "")
    if not apath.is_file():
        sys.exit(f"no alignment for {args.slug} (run scripts/align.py first)")

    al = json.loads(apath.read_text(encoding="utf-8"))
    lo, hi = args.start_line, args.end_line or args.start_line
    sel = [l for l in al["lines"] if lo <= l["n"] <= hi and l["start"] is not None]
    if not sel:
        sys.exit(f"lines {lo}-{hi} have no alignment")

    start = max(0.0, min(l["start"] for l in sel) - args.pad)
    end = max(l["end"] for l in sel) + args.pad

    apath_audio = str(DATA / song["audioFile"])
    file_sr = sf.info(apath_audio).samplerate
    data, sr = sf.read(apath_audio, dtype="float32",
                       start=int(start * file_sr), stop=int(end * file_sr))
    CLIPS.mkdir(exist_ok=True)
    out = CLIPS / f"{args.slug}-{lo}{'' if hi == lo else f'-{hi}'}.wav"
    sf.write(str(out), data, sr)

    print(f"{song['title']}  lines {lo}-{hi}  {start:.2f}s -> {end:.2f}s  ({end-start:.2f}s)")
    for l in sel:
        print(f"  n={l['n']:>3} {l['start']:>7.2f} [{l['speaker']}] score={l['score']:.2f}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
