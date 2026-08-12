#!/usr/bin/env python
"""Seed data/motifs/catalogue.json -- the one motif file this project maintains.

ROLE: reference, already run. It produced the catalogue on 2026-08-11 and has no
part in the build; everything the web page shows comes from the catalogue by way
of scripts/build_viz_data.py. The catalogue has been hand-edited since, so this
script no longer describes what is in it. Kept for provenance.

Run once. The catalogue is hand-edited after seeding, so this refuses to
overwrite an existing file unless you ask for it outright:

    python scripts/seed_catalogue.py
    python scripts/seed_catalogue.py --force    # discard hand edits and re-seed

## Appearances, not occurrences

A motif can recur several times inside a single song -- "my shot" states itself
eight times in *My Shot* -- and for almost every chart that is one fact, not
eight. So the catalogue groups by song. Each appearance holds:

    primary   the representative statement, the one views draw and play
    extras    the other times the same motif sounds in the same song

Which occurrence is primary is recorded *as data*, not recomputed downstream:
move an object between `primary` and `extras` by hand and the whole site follows.
`primaryReason` only says how the seed chose, so an edited entry can just say so.

The seed rule: the song's first statement of the motif, unless a later one is
substantially fuller (more than MORE_IS_FULLER longer), in which case the fullest
wins. First is the right default -- it is where the song introduces the material
-- but a first statement that is a two-second fragment ahead of a thirty-second
one is not what anybody means by representative. PRIMARY_OVERRIDES settles the
ones where the ear disagrees with both.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SEED = DATA / "motifs" / "reference" / "pudding-hamilton.json"
OUT = DATA / "motifs" / "catalogue.json"

# How much longer a later window must be before it outranks the song's first
# statement -- by ratio *and* in plain seconds. Either test alone misfires: 25%
# of a 1.2s tag is 0.3s, which is inside the error of a region someone dragged by
# ear, and two seconds is nothing next to a thirty-second one. Together they only
# fire when a later statement is fuller by an amount you could hear.
MORE_IS_FULLER = 1.25
MIN_GAIN_SECONDS = 2.0

# (motif, slug) -> start of the occurrence that should be primary, where neither
# rule above picks the right one. Empty at seed time; this is the escape hatch
# for "I listened, and it is the third one".
PRIMARY_OVERRIDES: dict[tuple[str, str], float] = {}


def choose(occs):
    """-> (primary, extras, reason). occs are in start order within one song."""
    first = occs[0]
    if len(occs) == 1:
        return first, [], "only statement in this song"

    longest = max(occs, key=lambda o: o["end"] - o["start"])
    gain = (longest["end"] - longest["start"]) - (first["end"] - first["start"])
    fuller = (gain >= MIN_GAIN_SECONDS
              and (longest["end"] - longest["start"])
              > (first["end"] - first["start"]) * MORE_IS_FULLER)
    pick = longest if fuller else first
    reason = ("fullest statement in this song" if fuller
              else "first statement in this song")

    return pick, [o for o in occs if o is not pick], reason


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing catalogue, losing hand edits")
    args = ap.parse_args()

    if OUT.exists() and not args.force:
        raise SystemExit(
            f"{OUT.relative_to(ROOT)} already exists -- it is hand-maintained, so "
            f"seeding again would throw away every edit made since. Pass --force "
            f"if that is really what you want.")

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    track = {s["slug"]: s["track"] for s in songs}
    title = {s["slug"]: s["title"] for s in songs}
    seed = json.loads(SEED.read_text(encoding="utf-8"))

    motifs, overridden = [], 0
    for m in seed["motifs"]:
        by_song = {}
        for o in m["occurrences"]:
            if o["slug"] not in track:
                raise SystemExit(f"unknown slug '{o['slug']}' in motif '{m['name']}'")
            by_song.setdefault(o["slug"], []).append(
                {"start": round(o["start"], 3), "end": round(o["end"], 3),
                 "characters": o["characters"]})

        appearances = []
        for slug, occs in sorted(by_song.items(), key=lambda kv: track[kv[0]]):
            occs.sort(key=lambda o: o["start"])
            forced = PRIMARY_OVERRIDES.get((m["name"], slug))
            if forced is not None:
                hit = [o for o in occs if abs(o["start"] - forced) < 0.01]
                if not hit:
                    raise SystemExit(f"override for '{m['name']}' in {slug} points at "
                                     f"{forced}s, which is not one of its occurrences")
                primary = hit[0]
                extras = [o for o in occs if o is not primary]
                reason = "chosen by hand"
                overridden += 1
            else:
                primary, extras, reason = choose(occs)

            appearances.append({
                "slug": slug,
                "track": track[slug],
                "title": title[slug],
                "occurrenceCount": len(occs),
                "primaryReason": reason,
                "primary": primary,
                "extras": extras,
            })

        motifs.append({
            "name": m["name"],
            "alias": m["alias"],
            "emoji": m["emoji"],
            "source": "pudding",
            "appearanceCount": len(appearances),
            "occurrenceCount": sum(a["occurrenceCount"] for a in appearances),
            "appearances": appearances,
        })

    motifs.sort(key=lambda m: m["name"])
    n_app = sum(m["appearanceCount"] for m in motifs)
    n_occ = sum(m["occurrenceCount"] for m in motifs)

    OUT.write_text(json.dumps({
        "role": "active",
        "title": "Hamilton motif catalogue",
        "note": "The maintained motif set. Grouped by song: each appearance has "
                "one `primary` statement -- the moment every view draws and plays "
                "-- and `extras` for the other times the motif sounds in that same "
                "song. Move an object between the two to change which moment "
                "represents the song; nothing recomputes it. Timestamps are "
                "seconds into that song's track.",
        "seededFrom": "data/motifs/reference/pudding-hamilton.json",
        "seededBy": "scripts/seed_catalogue.py",
        "seeded": "2026-08-11",
        "editing": "Hand-edited from here on. Add motifs and appearances freely; "
                   "`source` records where each motif came from. Run "
                   "scripts/build_viz_data.py to rebuild the site bundle, which "
                   "validates every slug and timestamp on the way through.",
        "motifCount": len(motifs),
        "appearanceCount": n_app,
        "occurrenceCount": n_occ,
        "motifs": motifs,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{len(motifs)} motifs, {n_app} appearances, {n_occ} occurrences "
          f"-> {OUT.relative_to(ROOT)}")
    print(f"  collapsed {n_occ - n_app} repeat statements into extras")
    reasons: dict[str, int] = {}
    for m in motifs:
        for a in m["appearances"]:
            reasons[a["primaryReason"]] = reasons.get(a["primaryReason"], 0) + 1
    for r, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  {n:>4}  {r}")
    if overridden:
        print(f"  {overridden} primaries set by hand")


if __name__ == "__main__":
    main()
