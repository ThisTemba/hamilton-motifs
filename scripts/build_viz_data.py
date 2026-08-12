"""Join every source in data/ into one JSON the sketch app can read.

ROLE: active. This is the only path from data/ to the web page. It reads
data/motifs/catalogue.json — the maintained motif set — and never touches
data/motifs/reference/, which is frozen background reading.

The whole point of this repo's data is that a motif occurrence has a start and
an end, and the alignments turn that window into the actual lines that were
sung. Everything the page shows falls out of that one join, so it happens here
rather than in the browser.

The catalogue's grouping is carried through rather than flattened. A motif's
unit here is the *appearance*: one motif in one song, with the representative
`primary` window every chart draws, and the `extras` it repeats in kept beside
it. Extras keep their timings but not their lyrics — they exist so the page can
say "1 of 8 in this song" honestly, not so it can draw them.

    python scripts/build_viz_data.py            # the bundle alone
    python scripts/build_viz_data.py --clips    # and re-cut the audio to match

writes app/src/data/motifs.json.

`--clips` runs build_clips.py once the bundle is written, which is the whole of
the everyday loop after a catalogue edit. It is a flag rather than the default
because this script is the one path from data/ to the page and must not acquire
a dependency on data/audio/ — 345 MB of licensed audio that a fresh clone does
not have. Nothing is chained past a refused build: a bad catalogue edit exits
before this point, so the clips stay matching the bundle that was last written.
"""

import argparse
import difflib
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from check_alignment import SEVERE_CORE, suspect_regions

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CATALOGUE = DATA / "motifs" / "catalogue.json"
OUT = ROOT / "app" / "src" / "data" / "motifs.json"

# --- speaker vocabulary -----------------------------------------------------
#
# Three vocabularies describe the same people: Genius's uppercase headers in
# lyrics/, the title-case names in songs.json, and The Pudding's lowercase full
# names. This maps all of them onto one canonical set. Anything unmatched falls
# through to None and is reported at the end, so the tail stays visible.

CANON = {
    "hamilton": "Hamilton", "alexander hamilton": "Hamilton", "alexander": "Hamilton",
    "burr": "Burr", "aaron burr": "Burr", "aaron": "Burr",
    "eliza": "Eliza", "eliza schuyler": "Eliza", "eliza hamilton": "Eliza",
    "angelica": "Angelica", "angelica schuyler": "Angelica",
    "peggy": "Peggy", "peggy schuyler": "Peggy",
    "washington": "Washington", "george washington": "Washington",
    "jefferson": "Jefferson", "thomas jefferson": "Jefferson",
    "madison": "Madison", "james madison": "Madison", "james": "Madison",
    "lafayette": "Lafayette", "marquis de lafayette": "Lafayette", "laffayette": "Lafayette",
    "mulligan": "Mulligan", "hercules mulligan": "Mulligan",
    "laurens": "Laurens", "john laurens": "Laurens",
    "king george": "King George", "george iii": "King George", "king": "King George",
    "philip": "Philip", "phillip": "Philip",
    "phillip hamilton": "Philip", "philip hamilton": "Philip",
    "maria": "Maria", "maria reynolds": "Maria",
    "seabury": "Seabury", "samuel seabury": "Seabury",
    "lee": "Lee", "charles lee": "Lee",
    "reynolds": "Reynolds", "james reynolds": "Reynolds",
    "doctor": "Doctor",
}

# Collective voices all fold onto one label. They sing a great deal of motif
# material, and which particular ensemble grouping Genius named on the day is
# not a distinction worth carrying.
ENSEMBLE = {
    "company", "full company", "ensemble", "men", "women", "all", "both",
    "all men", "all women", "ensemble men", "ensemble women", "full ensemble",
    "voters", "schuyler sisters", "everyone", "others", "male ensemble",
    "female ensemble", "ensemble man", "ensemble woman",
    "male company", "female company",
}
ENSEMBLE_LABEL = "Company"

SPLIT = re.compile(r"\s*(?:&|,|/|\band\b|\bwith\b)\s*", re.I)
STRIP = re.compile(r"\*|\(.*?\)|\bexcept\b.*$", re.I)


def parse_speaker(raw):
    """'ANGELICA, MEN, ELIZA & WOMEN, BOTH' -> ['Angelica', 'Company', 'Eliza']"""
    out, seen = [], set()
    for part in SPLIT.split(STRIP.sub("", raw or "")):
        key = part.strip().lower().strip(".:!?")
        if not key:
            continue
        collective = key in ENSEMBLE or re.match(r"^(ensemble|company|chorus)\b", key)
        name = CANON.get(key, ENSEMBLE_LABEL if collective else None)
        if name and name not in seen:
            seen.add(name)
            out.append(name)
        elif not name:
            UNMATCHED[key] += 1
    return out


UNMATCHED = Counter()

# Words are matched on a normalised key but rendered from the original text, so
# capitalisation and punctuation survive the round trip.
#
# A hyphen separates words rather than joining them, because Genius does not
# hyphenate consistently across the album: Right Hand Man writes "right-hand
# man" and Guns and Ships writes "right hand man" for the same phrase. Treating
# the hyphenated form as one token made those two fail to match and lost the
# motif entirely. Split, they match, and `segments` lights the hyphen back up
# whenever the words on both sides of it belong to the motif.
TOKEN = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*")


def key_of(word):
    return word.lower().replace("’", "'")


def line_tokens(text):
    """[(key, start, end)] over the original text, offsets included."""
    return [(key_of(m.group(0)), m.start(), m.end()) for m in TOKEN.finditer(text)]


def segments(text, toks, lit):
    """Split a line into runs of motif / variant, covering the text exactly.

    The gaps between words — spaces, commas — belong to the motif only when the
    words on both sides do, so a highlight never swallows the punctuation that
    ends it.
    """
    parts, pos = [], 0
    for i, (_, start, end) in enumerate(toks):
        if start > pos:
            joined = i > 0 and (i - 1) in lit and i in lit
            parts.append({"t": text[pos:start], "op": "motif" if joined else "variant"})
        parts.append({"t": text[start:end], "op": "motif" if i in lit else "variant"})
        pos = end
    if pos < len(text):
        parts.append({"t": text[pos:], "op": "variant"})

    merged = []
    for part in parts:
        if merged and merged[-1]["op"] == part["op"]:
            merged[-1]["t"] += part["t"]
        else:
            merged.append(dict(part))
    return merged


# Two songs will share "of a" by chance; that is not a motif. A shared run only
# counts as quoted material if it is at least a couple of words long and carries
# something other than grammar.
STOPWORDS = {
    "a", "the", "of", "and", "to", "in", "i", "you", "it", "is", "my", "me",
    "we", "that", "on", "for", "be", "with", "so", "but", "not", "he", "his",
    "her", "she", "they", "as", "at", "all", "was", "are", "do", "no", "if",
    "or", "this", "your", "our", "am", "an", "there", "then", "when",
}


# Genius writes the laughs and the vocal noises into the lyric, and they land
# exactly where a motif ends: Burr's "Ha" follows "Smile more" in both Aaron
# Burr, Sir and The Room Where It Happens. That match is real, but it is the
# same reflex twice rather than the same phrase, and lighting it makes the
# quoted run look one word longer than it is sung. Pared off the ends of a
# match; left alone inside one, where the song really is repeating them.
NOISES = {
    "ha", "hah", "haha", "oh", "ooh", "ohh", "ah", "ahh", "aah", "uh", "huh",
    "hey", "yeah", "yo", "whoa", "woah", "wo", "mm", "mmm", "hmm", "hm",
    "la", "na", "da", "eh", "ay", "aye", "shh", "ugh", "wow",
}


def pared(run):
    """A matched run with its leading and trailing vocal noise removed."""
    i, j = 0, len(run)
    while i < j and run[i] in NOISES:
        i += 1
    while j > i and run[j - 1] in NOISES:
        j -= 1
    return run[i:j]


def is_phrase(run):
    # Two words carry a motif when at least one of them is not grammar. One word
    # can too — "Angelica", "Eliza", "Helpless" and "Satisfied" are each a whole
    # motif on their own — but only when it is distinctive enough that sharing it
    # means something. Short words fail that test: an appearance echoing "know"
    # or "shot" is a coincidence, and lighting it drowns the real repetition.
    if len(run) == 1:
        return run[0] not in STOPWORDS and len(run[0]) >= 5
    return len(run) >= 2 and any(w not in STOPWORDS for w in run)


# A cue is played from a clip cut to exactly these bounds, so the lead-in and
# tail are decided once, here, rather than by the player seeking around a whole
# track. scripts/build_clips.py cuts to match.
PREROLL = 0.3   # a beat of air before the first word
TAIL = 0.25     # and a little after the last


def clip_name(motif, slug):
    """Stable file name for one appearance: a motif in a song."""
    key = re.sub(r"[^a-z0-9]+", "-", motif.lower()).strip("-")
    return f"{key}--{slug}.mp3"


def load(path):
    return json.loads((DATA / path).read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--clips", action="store_true",
                    help="re-cut app/public/clips/ to match, once the bundle is written")
    args = ap.parse_args()

    songs = load("songs.json")["songs"]
    by_slug = {s["slug"]: s for s in songs}

    # Album-absolute time: every chart shares one 2h22m axis, so a song's
    # offset is the running sum of the durations before it.
    offset, running = {}, 0.0
    for s in songs:
        offset[s["slug"]] = running
        running += s["durationSeconds"]
    album_seconds = running

    # Timing comes from the alignments, words and speakers from the lyrics, and
    # the two are joined on the line number `n`. Neither file is asked for what
    # the other one owns.
    timing, words_of, speaker_of = {}, {}, {}
    for s in songs:
        stem = f"{s['track']:02d}-{s['slug']}"
        doc = json.loads((DATA / "alignments" / f"{stem}.json").read_text(encoding="utf-8"))
        timing[s["slug"]] = {l["n"]: l for l in doc["lines"]}
        lyric = json.loads((DATA / "lyrics" / f"{stem}.json").read_text(encoding="utf-8"))
        words_of[s["slug"]] = {l["n"]: l["text"]
                               for b in lyric["blocks"] for l in b["lines"]}
        speaker_of[s["slug"]] = {l["n"]: b["speaker"]
                                 for b in lyric["blocks"] for l in b["lines"]}

    # Stretches where the alignment is known to be wrong. An occurrence sitting
    # on one of these plays the wrong audio — in "Non-Stop" that meant asking
    # for "I am Alexander Hamilton" and hearing "shot" from two lines later —
    # and nothing about the catalogue entry looks wrong, so it has to be caught
    # here rather than by eye. See scripts/check_alignment.py.
    suspect = {}
    for s in songs:
        stem = f"{s['track']:02d}-{s['slug']}"
        doc = json.loads((DATA / "alignments" / f"{stem}.json").read_text(encoding="utf-8"))
        regions = suspect_regions(doc["lines"])
        if regions:
            suspect[s["slug"]] = regions

    catalogue = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    problems, warnings = [], []

    def untrustworthy(slug, lo, hi):
        """The suspect region an occurrence overlaps, if any."""
        for region in suspect.get(slug, ()):
            if lo <= region[1] and hi >= region[0]:
                return region
        return None

    def resolve(where, occ, required=True):
        """Catalogue occurrence -> (start, end, [line]) in that song's own time.

        A `from`/`to` occurrence is the usual case: the lines are looked up by
        number and the window is exactly the span they were sung over, so the
        edges can never land mid-line. An occurrence carrying `start`/`end`
        instead is a wordless one — an instrumental restatement, an ensemble
        figure — and has no lines to show.
        """
        slug = occ.get("song")
        song = by_slug.get(slug)
        if song is None:
            problems.append(f"{where}: unknown song slug '{slug}'")
            return None

        if "from" in occ or "to" in occ:
            lo, hi = occ.get("from"), occ.get("to")
            if lo is None or hi is None:
                problems.append(f"{where}: needs both `from` and `to`")
                return None
            if hi < lo:
                problems.append(f"{where}: `to` {hi} is before `from` {lo}")
                return None
            missing = [n for n in range(lo, hi + 1) if n not in timing[slug]]
            if missing:
                problems.append(
                    f"{where}: {slug} has no line {missing[0]} "
                    f"(it runs 1..{max(timing[slug])})")
                return None
            bad = untrustworthy(slug, lo, hi)
            if bad:
                first, last, reason, core = bad
                note = (f"{where}: lines {lo}-{hi} sit in {slug} {first}-{last}, "
                        f"where the alignment is {reason} ({core} core lines)")
                if core >= SEVERE_CORE:
                    # A primary is what the page draws and plays, so timings
                    # this bad have to stop the build. An extra is only a mark
                    # on the axis and a number in "1 of 8 in this song" — worth
                    # dropping, not worth refusing the whole site over. Said out
                    # loud either way: a silently shrinking count would read as
                    # the motif sounding less often than it does.
                    if not required:
                        warnings.append(
                            note + " — dropped from the count rather than shown "
                            "somewhere it is not sung.")
                        return None
                    problems.append(
                        note + " — playback would be wrong. Move the occurrence, "
                        "or repair the timings (scripts/realign_counterpoint.py).")
                    return None
                warnings.append(note + " — worth checking by ear.")
            lines = [timing[slug][n] for n in range(lo, hi + 1)]
            span_start, span_end = lines[0]["start"], lines[-1]["end"]
            # Where realign_counterpoint.py has split a region into per-character
            # streams, simultaneous lines carry the same seconds and are
            # deliberately not monotonic across the region (see data/README.md).
            # Consecutive line numbers there are not a consecutive stretch of
            # audio, and a window reaching across two streams is not a window at
            # all: its first and last lines describe a span its own members fall
            # outside of. The clip is cut to that span, so those lyrics are
            # rebased past the end of the file and never fire — the panel plays
            # and then quietly stops annotating. Nothing else catches it: the
            # region is already repaired, so `untrustworthy` is content.
            stray = [l for l in lines
                     if l["start"] < span_start - 0.01 or l["end"] > span_end + 0.01]
            if stray:
                l = stray[0]
                note = (f"{where}: lines {lo}-{hi} cross counterpoint streams in "
                        f"{slug} — line {l['n']} ({l['speaker']}) runs "
                        f"{l['start']:.2f}-{l['end']:.2f}, outside the window's own "
                        f"{span_start:.2f}-{span_end:.2f}")
                if not required:
                    warnings.append(
                        note + " — dropped rather than drawn across seconds it "
                        "does not span.")
                    return None
                problems.append(
                    note + f" — {len(stray)} of {len(lines)} lines would be "
                    "annotated off the end of the clip. Keep the window inside "
                    "one stream (one character's run of lines).")
                return None
            return span_start, span_end, lines

        start, end = occ.get("start"), occ.get("end")
        if start is None or end is None:
            problems.append(f"{where}: needs either `from`/`to` or `start`/`end`")
            return None
        if end <= start:
            problems.append(f"{where}: end {end} is not after start {start}")
            return None
        if end > song["durationSeconds"] + 0.5:
            problems.append(
                f"{where}: ends at {end}s, past the {song['durationSeconds']}s track")
            return None
        return start, end, []

    def window(slug, start, end):
        """An occurrence's span, placed on the album axis."""
        return {
            "start": round(start, 2),
            "end": round(end, 2),
            "albumStart": round(offset[slug] + start, 2),
            "albumEnd": round(offset[slug] + end, 2),
        }

    # --- appearances --------------------------------------------------------
    # One motif in one song is one appearance. Its `primary` window is the
    # moment every view draws and plays; `extras` are the other times it sounds
    # in that same song, kept for their timings only.
    motifs = []
    for m in catalogue["motifs"]:
        # The catalogue is a flat list of occurrences; the page wants them
        # grouped one-per-song, so regroup here. Order within a song follows the
        # catalogue, and the occurrence marked `primary` is the one drawn.
        by_song = defaultdict(list)
        for occ in m["occurrences"]:
            by_song[occ.get("song")].append(occ)

        appearances = []
        for slug, occs in by_song.items():
            where = f"{m['name']} @ {slug}"
            primaries = [o for o in occs if o.get("primary")]
            if len(primaries) > 1:
                problems.append(f"{where}: {len(primaries)} occurrences marked primary")
                continue
            chosen = primaries[0] if primaries else occs[0]

            resolved = resolve(where, chosen)
            if resolved is None:
                continue
            song = by_slug[slug]

            start, end, raw = resolved
            lines = [
                {"speaker": speaker_of[slug][l["n"]], "text": words_of[slug][l["n"]],
                 "start": round(l["start"], 2), "end": round(l["end"], 2),
                 "cast": parse_speaker(speaker_of[slug][l["n"]])}
                for l in raw
            ]
            if not lines and "from" in chosen:
                problems.append(f"{where}: primary occurrence resolved to no lines")

            # Attribution is reported, not inferred. Ranking canonical names by
            # how much of a window each sings looked precise and was not: Genius
            # writes compound headers ("JEFFERSON/MADISON/BURR & ENSEMBLE MEN")
            # for lines only one of them sings, so every name in the header got
            # credited for the whole line. What survives is the header itself,
            # verbatim, plus the canonical set it maps to — no ordering claim.
            speakers, cast, seen = [], [], set()
            for l in lines:
                if l["speaker"] not in seen:
                    seen.add(l["speaker"])
                    speakers.append(l["speaker"])
                for name in l["cast"]:
                    if name not in cast:
                        cast.append(name)

            extras = []
            for other in occs:
                if other is chosen:
                    continue
                got = resolve(f"{where} (extra)", other, required=False)
                if got is not None:
                    extras.append(window(slug, got[0], got[1]))

            # The clip this appearance plays from. Its bounds are decided here
            # so the bundle and the audio cannot disagree; every line timing is
            # rebased onto it, because the player starts each clip at zero and
            # never seeks. `start`/`end` on the appearance stay in song time —
            # that is what the panel prints, and what the catalogue means.
            clip_start = max(0.0, start - PREROLL)
            clip_end = min(song["durationSeconds"], end + TAIL)
            for l in lines:
                l["start"] = round(l["start"] - clip_start, 2)
                l["end"] = round(l["end"] - clip_start, 2)

            appearances.append({
                "slug": slug,
                "track": song["track"],
                "title": song["title"],
                "act": song["act"],
                **window(slug, start, end),
                "clip": {
                    "file": f"clips/{clip_name(m['name'], slug)}",
                    "offset": round(clip_start, 2),   # where it sits in the song
                    "duration": round(clip_end - clip_start, 2),
                },
                "occurrenceCount": 1 + len(extras),
                "extras": extras,
                "speakers": speakers,   # Genius's own headers, in window order
                "cast": cast,           # those headers mapped to canonical names
                "lines": lines,
            })

        appearances.sort(key=lambda a: a["albumStart"])
        if not appearances:
            problems.append(f"{m['name']}: no usable appearances")
            continue

        # --- the words that keep coming back --------------------------------
        # Mark the recurring lyric — the motif itself — and let everything the
        # song wraps around it stay quiet. A motif catalogued as `melody` came
        # back as a tune under different words, so there is nothing shared to
        # find and looking anyway would light up whatever grammar happens to
        # coincide. Those keep their lyrics plain.
        diffable = m.get("kind") != "melody"
        toks = [[line_tokens(l["text"]) for l in a["lines"]] for a in appearances]
        # Flat word stream per appearance, remembering which line each came from.
        placed = [[(li, ti) for li, ts in enumerate(lines_toks) for ti in range(len(ts))]
                  for lines_toks in toks]
        words_by = [[toks[i][li][ti][0] for li, ti in placed[i]]
                    for i in range(len(appearances))]

        # Find what recurs: every phrase an appearance shares with the first
        # statement. Sequence alignment picks one path through repeated
        # material, so "my shot" can come back matched in one spot and unmatched
        # two words later — collect the phrases here, then mark them everywhere
        # below, so a lyric that recurs is lit every time it is sung.
        phrases = set()
        for i in range(1, len(appearances) if diffable else 0):
            sm = difflib.SequenceMatcher(None, words_by[0], words_by[i], autojunk=False)
            for _, b, n in sm.get_matching_blocks():
                run = pared(words_by[i][b:b + n])
                if is_phrase(run):
                    phrases.add(tuple(run))

        for i, a in enumerate(appearances):
            words = words_by[i]
            flat_lit = set()
            for phrase in phrases:
                k = len(phrase)
                for j in range(len(words) - k + 1):
                    if tuple(words[j:j + k]) == phrase:
                        flat_lit.update(range(j, j + k))

            # Back from the flat stream onto each line's own token indices.
            per_line = defaultdict(set)
            for j in flat_lit:
                li, ti = placed[i][j]
                per_line[li].add(ti)

            for li, l in enumerate(a["lines"]):
                l["parts"] = segments(l["text"], toks[i][li], per_line[li])
                # `cast` stays on the line: the lyric panel lights the singers of
                # whichever line is sounding, which needs it line by line rather
                # than rolled up.

        motifs.append({
            "name": m["name"],
            "kind": m.get("kind", "both"),
            "note": m.get("note"),
            "source": m.get("source"),
            "firstAlbumStart": appearances[0]["albumStart"],
            "appearanceCount": len(appearances),
            "occurrenceCount": sum(a["occurrenceCount"] for a in appearances),
            "appearances": appearances,
        })

    motifs.sort(key=lambda m: m["firstAlbumStart"])

    doc = {
        "albumSeconds": round(album_seconds, 2),
        "songs": [{"track": s["track"], "act": s["act"], "title": s["title"],
                   "slug": s["slug"], "duration": s["durationSeconds"],
                   "albumStart": round(offset[s["slug"]], 2)} for s in songs],
        "motifs": motifs,
        "counts": {
            "motifs": len(motifs),
            "appearances": sum(m["appearanceCount"] for m in motifs),
            "occurrences": sum(m["occurrenceCount"] for m in motifs),
            "songs": len(songs),
            "lines": sum(len(l) for l in timing.values()),
        },
    }

    if problems:
        print(f"REFUSING TO WRITE — {len(problems)} problem(s) in the catalogue:")
        for p in problems:
            print(f"  - {p}")
        raise SystemExit(1)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")

    for w in warnings:
        print(f"  warning: {w}")

    kb = OUT.stat().st_size / 1024
    print(f"wrote {OUT.relative_to(ROOT)}  ({kb:.0f} KB)")
    for k, v in doc["counts"].items():
        print(f"  {k}: {v}")
    if UNMATCHED:
        print(f"  unmatched speaker tokens ({len(UNMATCHED)} distinct, "
              f"{sum(UNMATCHED.values())} lines): "
              f"{', '.join(k for k, _ in UNMATCHED.most_common(8))}")

    if args.clips:
        # sys.executable rather than "python", so the venv this was started with
        # is the venv that cuts the audio — build_clips.py needs soundfile. The
        # flush matters: the child writes straight to the terminal, so without it
        # the clip report lands above this script's own counts.
        print(flush=True)
        subprocess.run([sys.executable, str(Path(__file__).parent / "build_clips.py")],
                       check=True)


if __name__ == "__main__":
    main()
