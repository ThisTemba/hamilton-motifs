#!/usr/bin/env python
"""Re-time the stretches where characters sing over each other.

    python scripts/realign_counterpoint.py            # every suspect region
    python scripts/realign_counterpoint.py non-stop   # one song
    python scripts/realign_counterpoint.py --check    # report, write nothing

ROLE: active. Run after `align.py`, which cannot get these stretches right on
its own. `check_alignment.py` decides which stretches those are.

`align.py` aligns a song as one sequential stream of words, which is what forced
alignment is. Where the score writes counterpoint that assumption breaks badly:
the aligner has to fit lines that are sung *simultaneously* into audio that only
ever held one of them, so it squeezes every one of them and pushes the rest of
the song late. The tail of "Non-Stop" came out eight to twelve seconds adrift.

The fix is to stop asking one pass to hold every voice. Inside a flagged region
the lines are split into streams — consecutive lines led by the same character —
and each stream is aligned over the *same* audio independently. Nothing forces
two streams apart any more, so simultaneous lines are free to land on the same
seconds, which is what they actually do.

Lines re-timed this way carry `"counterpoint": true`. Their timings no longer
increase monotonically across the region, and that is the point: within one
stream they still do, and across streams they should not.
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torchaudio
import torchaudio.functional as AF

sys.path.insert(0, str(Path(__file__).resolve().parent))
from align import SR, load_audio, normalize          # noqa: E402
from build_viz_data import parse_speaker             # noqa: E402
from check_alignment import suspect_regions          # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Audio either side of a region, so a stream has room to sit where it belongs
# rather than being pinned to the region's own (wrong) boundaries.
PAD_S = 6.0

# Ordinary forced alignment must consume the whole window it is given, so a
# stream that only accounts for part of it gets smeared across the rest — the
# three "In New York, you can be a new man"s ending "Helpless" came out as one
# twenty-second line and two short ones. Here the window deliberately holds
# audio the stream does not cover: the padding, the hole, and every second the
# *other* voices are singing. So this pass uses MMS_FA's star token, which is
# free to absorb audio no line claims, placed between the lines and at both
# ends. Placements stop moving when the window moves.
MIN_STREAM_WORDS = 8

# A star cannot rescue a line with nothing to grip — a bare sustained "Helpless"
# still lands wherever the window lets it. Anything slower than a human ever
# articulates is a smear rather than a timing, and is left as it was.
MIN_RATE = 2.0

# MIN_RATE catches a stream smeared across the window, but not one that travelled
# somewhere else intact: "Satisfied, satisfied" in "Non-Stop" moves thirty
# seconds onto the later chorus and sits there at a perfectly plausible rate,
# because two repeated words fit that audio as well as they fit their own.
#
# What separates a placement from a coincidence is whether it depends on the
# window. A stream that is genuinely gripping its audio lands in the same place
# whatever padding it is given; one that has drifted to a look-alike is being
# held there by the window's edges and moves when they do. So every stream is
# aligned twice, over windows differing by this much padding, and only the lines
# that agree to within STABILITY_TOL are written.
STABILITY_PAD_S = 3.0
STABILITY_TOL = 0.3

# Only sustained failures are repaired. A short oversubscribed run is usually a
# burst of rapid antiphony that is timed correctly — "The Schuyler Sisters"
# trading "Angelica / Eliza / And Peggy" in quarter-second lines reads as
# oversubscribed and is perfectly placed. Re-timing those made them worse. A run
# this long is a different animal: it is the score writing several voices at
# once, and the aligner has no way to represent it.
MIN_CORE_LINES = 8


def lead_name(speaker):
    """The character a line is led by — the stream it belongs to."""
    names = parse_speaker(speaker)
    return names[0] if names else "?"


def streams(lines):
    """Consecutive lines under the same lead -> one stream each."""
    out = []
    for line in lines:
        lead = lead_name(line["speaker"])
        if out and out[-1][0] == lead:
            out[-1][1].append(line)
        else:
            out.append((lead, [line]))
    return out


def align_stream(emit, ratio, offset, lines, dic, vocab, device):
    """Place `lines` inside one emission. -> [(n, start, end, score)]."""
    # A star at each end and nowhere else. The unclaimed audio is at the edges —
    # the padding, the hole, the seconds before this voice comes in and after it
    # drops out — and that is what the stars are for. Between the lines there is
    # nothing to absorb: consecutive lines from one voice really are sung back to
    # back, and a star there only lets them drift apart.
    star = dic["*"]
    ids, spec, words = [star], [], 0
    for line in lines:
        first, count = len(ids), 0
        # Unlike align.py, the full text — parenthetical included — goes into
        # the target. The squeeze the strip prevents is a whole-song failure,
        # where a misordered echo displaces everything downstream; inside a
        # padded region the worst it can do is local, and over a bed this loud
        # the echo words are anchor material the CTC badly needs. Stripping
        # them here made repairs worse, not better: "Satisfied, satisfied",
        # reduced to two words with stars either side, wandered 27 seconds to
        # the later chorus, while the full-text repair reproduced the
        # hand-checked Non-Stop finale to within 0.06s.
        for w in normalize(line["text"], vocab):
            ids += [dic[c] for c in w]
            count += 1
        spec.append((line["n"], first, len(ids) - 1, count))
        words += count
    ids.append(star)
    if words < MIN_STREAM_WORDS:
        return []

    tgt = torch.tensor([ids], device=device)
    if tgt.size(1) >= emit.size(1):
        return []                       # more letters than frames; cannot align

    path, scores = AF.forced_align(emit, tgt, blank=0)
    spans = torchaudio.functional.merge_tokens(path[0], scores[0].exp())
    if len(spans) != len(ids):          # not one span per target token; unusable
        return []

    out = []
    for n, first, last, count in spec:
        if count == 0:
            continue
        start = spans[first].start * ratio / SR + offset
        end = spans[last].end * ratio / SR + offset
        letters = last - first + 1
        score = sum(s.score for s in spans[first:last + 1]) / letters
        span = end - start
        if span <= 0 or letters / span < MIN_RATE:
            continue                    # smeared across the window, not timed
        out.append((n, round(start, 3), round(end, 3), round(float(score), 4)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    targets = [s for s in songs if not args.slug or s["slug"] == args.slug]
    if args.slug and not targets:
        sys.exit(f"no song with slug '{args.slug}'")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=True).to(device).eval()
    dic = bundle.get_dict(star="*")
    vocab = set(dic) - {"*"}
    print(f"device={device}")

    changed = 0
    for song in targets:
        path = DATA / "alignments" / f"{song['track']:02d}-{song['slug']}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        lines = doc["lines"]
        regions = suspect_regions(lines)
        if not regions:
            continue

        by_n = {l["n"]: l for l in lines}
        wav = load_audio(DATA / song["audioFile"])
        updates = {}

        for first, last, why, core in regions:
            # A region flagged against a hole is repaired whatever its length:
            # the hole is independent proof the lines are displaced, so the
            # core-length test — which only exists to tell counterpoint from
            # correctly-timed antiphony — has nothing left to decide.
            gapped = why.startswith("beside a gap")
            if core < MIN_CORE_LINES and not gapped:
                print(f"  {song['slug']} {first}-{last}: "
                      f"{core} core lines — too short to be counterpoint, left alone")
                continue
            block = [by_n[n] for n in range(first, last + 1) if n in by_n]

            # A region that already holds repaired lines has been through this
            # once, when the flag described the whole failure. What is left over
            # is the residue the first pass could not place, and re-running on it
            # is not a second opinion — the repaired lines are excluded from the
            # rate measurement that flagged it, so the region the detector is now
            # describing is not the one being aligned. In "Non-Stop" that carried
            # "Satisfied, satisfied" thirty seconds onto the later chorus.
            if any(l.get("counterpoint") for l in block):
                print(f"  {song['slug']} {first}-{last}: "
                      f"already repaired — left alone")
                continue

            def place(pad):
                """Align every stream in the block over a window of this padding."""
                t0 = max(0.0, block[0]["start"] - pad)
                t1 = min(song["durationSeconds"], block[-1]["end"] + pad)
                # The hole is the audio these lines were pushed out of, so the
                # window has to reach back across it. Padding alone does not: it
                # is measured from timings that are themselves the error.
                prev = [l for l in lines if l["n"] < first]
                if gapped and prev:
                    t0 = max(0.0, prev[-1]["end"] - pad)
                clip = wav[:, int(t0 * SR):int(t1 * SR)]
                with torch.inference_mode():
                    emit, _ = model(clip.to(device))
                ratio = clip.size(1) / emit.size(1)

                # Only genuine multi-character counterpoint is repaired here. A
                # region that resolves to one stream is oversubscribed for a
                # different reason — Genius writes a second voice into the line
                # itself, as "Helpless (I do, I do, I do, I do)" — and re-timing
                # one stream against a padded window does not fix that. It only
                # gives short repeated lines room to wander, which is how "say no
                # to this" moved thirteen seconds. Left alone, and left flagged.
                got, voices = {}, set()
                for lead, group in streams(block):
                    for n, start, end, score in align_stream(
                            emit, ratio, t0, group, dic, vocab, device):
                        got[n] = (start, end, score)
                        voices.add(lead)
                return got, voices, t1 - t0

            wide, _, _ = place(PAD_S + STABILITY_PAD_S)
            tight, voices, span = place(PAD_S)

            # Keep only what the two windows agree on. A line held in place by
            # the window's edge rather than by its own audio moves when the edge
            # does, and a timing that depends on how much padding it was given is
            # not a timing.
            stable, moved = {}, []
            for n, (start, end, score) in tight.items():
                other = wide.get(n)
                if other and max(abs(start - other[0]), abs(end - other[1])) <= STABILITY_TOL:
                    stable[n] = (start, end, score)
                else:
                    moved.append(n)

            voices = {lead for lead, group in streams(block)
                      if any(l["n"] in stable for l in group)}
            if len(voices) < 2:
                print(f"  {song['slug']} {first}-{last}: "
                      f"one voice only — left alone")
                continue
            updates.update(stable)

            print(f"  {song['slug']} {first}-{last}: "
                  f"{len(voices)} voice(s), {len(stable)} line(s) placed over {span:.1f}s"
                  + (f", {len(moved)} dropped as window-dependent" if moved else ""))
            for n in sorted(stable):
                if not first <= n <= last:
                    continue
                start, end, _ = stable[n]
                old = by_n[n]
                shift = max(start - old["start"], end - old["end"], key=abs)
                if abs(shift) >= 0.25:
                    print(f"      line {n:>4} {old['start']:7.2f}-{old['end']:7.2f} -> "
                          f"{start:7.2f}-{end:7.2f} ({shift:+.2f}s)  {old['text'][:38]}")
            for n in sorted(moved):
                print(f"      line {n:>4} dropped — moved between windows"
                      f"  {by_n[n]['text'][:38]}")

        if not updates:
            continue
        changed += 1
        if args.check:
            continue
        for line in lines:
            if line["n"] in updates:
                start, end, score = updates[line["n"]]
                line["start"], line["end"], line["score"] = start, end, score
                line["counterpoint"] = True
        doc["meanScore"] = round(sum(l["score"] for l in lines) / len(lines), 4)
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    print(f"\n{changed} song(s) {'would change' if args.check else 'changed'}")


if __name__ == "__main__":
    main()
