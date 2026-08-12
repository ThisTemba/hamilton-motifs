#!/usr/bin/env python
"""Cut the audio the page actually plays, one clip per appearance.

ROLE: active, build step. Reads app/src/data/motifs.json — which already carries
the exact bounds of every clip — and writes app/public/clips/.

Why this exists: the album is licensed and 345 MB, so it cannot ship. What the
page needs is far less than the album. A motif appearance is a ten-second
statement, and there are 120 of them: about twenty minutes of audio in total,
cut to the phrase and nothing around it. Those clips ship; the album does not.

The bounds are not decided here. build_viz_data.py owns them, bakes the lead-in
and tail into `clip.duration`, and rebases every lyric timing onto the clip, so
the player starts each file at zero and never seeks. This script only has to
honour what the bundle already says — which means the audio and the timings
cannot drift apart.

    python scripts/build_clips.py            # cut what is missing or stale
    python scripts/build_clips.py --force    # re-cut everything
    python scripts/build_clips.py --mono     # half the bytes, one channel

Needs the project venv (soundfile), and data/audio/ populated:

    .venv/bin/python scripts/build_clips.py
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "app" / "src" / "data" / "motifs.json"
AUDIO = ROOT / "data" / "audio"
OUT = ROOT / "app" / "public" / "clips"
# What each clip on disk was cut from: file -> [slug, offset, duration]. Cheap
# insurance that the audio and the bundle cannot disagree — see `current()`.
MANIFEST = OUT / "manifest.json"

# libsndfile's scale, where 0 is best quality and 1 is smallest file. 0.6 keeps
# a sung phrase clean at roughly a third of the source bitrate.
COMPRESSION = 0.6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-cut clips that already exist")
    ap.add_argument("--mono", action="store_true", help="fold to one channel")
    args = ap.parse_args()

    try:
        import soundfile as sf
    except ImportError:
        sys.exit("soundfile is missing — run this with the project venv:\n"
                 "    .venv/bin/python scripts/build_clips.py")

    if not BUNDLE.exists():
        sys.exit(f"no bundle at {BUNDLE.relative_to(ROOT)} — run build_viz_data.py first")
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))

    songs = {s["slug"]: s for s in json.loads(
        (ROOT / "data" / "songs.json").read_text(encoding="utf-8"))["songs"]}

    # One read per song rather than one per clip: several motifs land in the
    # same track, and these are 9 MB files.
    wanted = {}
    for motif in bundle["motifs"]:
        for a in motif["appearances"]:
            wanted.setdefault(a["slug"], []).append(a)

    OUT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    written = skipped = restaled = 0
    missing_sources = []
    total_bytes = 0.0
    total_seconds = 0.0

    def current(a):
        """Is the file on disk the audio this bundle asks for?

        Presence is not enough. A clip file outlives the bounds it was cut
        from: move an occurrence in the catalogue and the old file still sits
        there under the same name, so the page shows one lyric and plays a
        different part of the song. That went unnoticed across 30 clips — the
        page looked right and only sounded wrong. The manifest records what
        each file was actually cut from, so a moved occurrence re-cuts.
        """
        path = ROOT / "app" / "public" / a["clip"]["file"]
        if not path.exists():
            return False
        was = manifest.get(a["clip"]["file"])
        return bool(was) and was == [a["slug"], a["clip"]["offset"], a["clip"]["duration"]]

    for slug, appearances in sorted(wanted.items()):
        targets = [a for a in appearances if args.force or not current(a)]
        restaled += sum(1 for a in targets
                        if not args.force
                        and (ROOT / "app" / "public" / a["clip"]["file"]).exists())
        total_seconds += sum(a["clip"]["duration"] for a in appearances)
        skipped += len(appearances) - len(targets)
        if not targets:
            continue

        source = AUDIO / Path(songs[slug]["audioFile"]).name
        if not source.exists():
            missing_sources.append(slug)
            continue

        info = sf.info(str(source))
        for a in targets:
            clip = a["clip"]
            start = int(round(clip["offset"] * info.samplerate))
            frames = int(round(clip["duration"] * info.samplerate))
            data, rate = sf.read(str(source), start=start, frames=frames, dtype="float32")
            if args.mono and data.ndim > 1:
                data = data.mean(axis=1)

            target = ROOT / "app" / "public" / clip["file"]
            channels = 1 if data.ndim == 1 else data.shape[1]
            with sf.SoundFile(str(target), "w", samplerate=rate, channels=channels,
                              format="MP3", subtype="MPEG_LAYER_III",
                              compression_level=COMPRESSION) as out:
                out.write(data)
            written += 1
            total_bytes += target.stat().st_size
            manifest[clip["file"]] = [slug, clip["offset"], clip["duration"]]

        print(f"  {slug}: {len(targets)} clip(s)")

    # Only the clips this bundle still asks for; a renamed motif leaves a file
    # behind and its manifest row should not outlive the entry.
    live = {a["clip"]["file"] for aps in wanted.values() for a in aps}
    manifest = {k: v for k, v in manifest.items() if k in live}
    MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")

    on_disk = sum(f.stat().st_size for f in OUT.glob("*.mp3"))
    print(f"\n{written} written ({restaled} of them replacing a file the manifest "
          f"could not vouch for), {skipped} already current")
    print(f"{len(list(OUT.glob('*.mp3')))} clips in {OUT.relative_to(ROOT)}"
          f" — {total_seconds / 60:.1f} min, {on_disk / 1e6:.1f} MB")
    if missing_sources:
        print(f"\nno source audio for {len(missing_sources)} song(s); "
              f"those clips were not cut: {', '.join(sorted(missing_sources)[:6])}")
        print(f"expected mp3s in {AUDIO.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
