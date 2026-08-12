#!/usr/bin/env python
"""Pull a line's start forward off the audio it never sang.

    python scripts/tighten_onsets.py            # every song
    python scripts/tighten_onsets.py take-a-break   # one song
    python scripts/tighten_onsets.py --check    # report, write nothing

ROLE: active. Run after `align.py` and `realign_counterpoint.py`, before
`build_viz_data.py`. See scripts/README.md.

`align.py` gives a line the first frame that consumed any character of it, which
is the right rule everywhere the singing runs continuously. It fails where the
recording holds sound with no lyric on it — laughter, a shriek, a vamp — sitting
between one line and the next. The star token is meant to absorb exactly that,
but CTC is free to spend the leading letter of the coming word on it instead,
holding an `a` across four seconds of noise, and the line's start slides back to
wherever the smear began. Eliza's "Angelica" in "Take a Break" is timed from
186.28 when she does not sing it until 188.91; the two and a half seconds in
front are the sisters shrieking, and every clip cut from that window opened on
them.

This is not the counterpoint failure. Nothing is displaced and nothing downstream
moves: the line is in the right place and its end is correct, it is only reaching
backwards. So the repair is local and one-directional — re-align the line over
its own span and keep the later start, never a later end. A sustained note is the
thing this must not touch, and its end is where it would be touched: Eliza holds
"Burn" for eight seconds, and where a word's characters stop is not where a held
vowel stops. Fronts are safe in a way ends are not.

Lines repaired this way carry `"tightened": <the start they moved from>`, which
is both provenance and the reason a second run leaves them alone.
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torchaudio

sys.path.insert(0, str(Path(__file__).resolve().parent))
from align import SR, load_audio, normalize          # noqa: E402
from voices import alignment_text                    # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# What a smear looks like from the outside. Near-zero confidence on its own is no
# evidence — 30% of this album's lines score near zero simply because they are
# sung over a loud band — and a long line on its own is no evidence either, since
# plenty of them are held. It is the combination that is diagnostic: a line the
# aligner is not confident about, occupying far more seconds than its words could
# fill at any rate a person articulates. Album-wide that is 30 lines, and most of
# them turn out to be genuine held notes, which is what the re-align is for.
SCORE_MAX = 0.15
MIN_DUR_S = 2.0
MAX_RATE = 4.0        # characters per second

# Below this the difference is not worth a write. Onsets are quantised to the
# model's frame (~20ms) and a real attack is soft-edged; a fifth of a second
# either way is the measurement, not the fault. The failure this repairs is
# seconds wide.
MIN_SLACK_S = 1.0

# Borrowed from realign_counterpoint.py, and for the same reason: a placement
# that depends on the window it was given is not a placement. So every onset is
# put a second time, over a window starting halfway between the old start and
# the proposed one, and only an onset that lands in the same place both times is
# believed.
#
# The second window must not reach outside the line's own span, which rules out
# the obvious perturbation of padding it. Padding backwards crosses into the
# previous line and padding forwards into the next, and this album repeats
# itself: "Angelica's arriving today" sits directly in front of "Angelica", a
# second "burn" directly behind Eliza's held one, and "the first private
# orphanage" behind "The orphanage". Given that audio a single-line alignment
# happily matches the neighbour's word instead, and answers a question nobody
# asked. Halving the disputed stretch stays inside the line and perturbs the
# only edge in doubt.
#
# The separation is clean enough to read off: album-wide the onsets that hold
# move by at most 0.20s and the ones that wander by at least 0.53s, so the
# threshold sits in an empty gap rather than on a judgement. It is also what
# MIN_SLACK_S is for — a slack of a second guarantees the window moves by half of
# one, which is more than the tolerance, so a placement that merely follows the
# edge cannot pass by standing still.
STABILITY_TOL_S = 0.35


def suspect(line):
    """Does this line look like it is reaching back over audio it never sang?"""
    if line.get("start") is None or line.get("counterpoint") or "tightened" in line:
        return False
    dur = line["end"] - line["start"]
    if dur < MIN_DUR_S or not line["text"]:
        return False
    return (line["score"] or 0) < SCORE_MAX and len(line["text"]) / dur < MAX_RATE


def onset(wav, model, dic, vocab, device, duration, t0, t1, text):
    """Align `text` over [t0, t1] alone. -> the second its first letter lands on.

    A star at each end and nowhere else. The window is deliberately larger than
    the words in it — that surplus is the whole question — and the stars are what
    let the alignment decline the audio rather than stretch across it.
    """
    words = normalize(alignment_text(text), vocab)
    if not words:
        return None
    t0, t1 = max(0.0, t0), min(duration, t1)
    clip = wav[:, int(t0 * SR):int(t1 * SR)]
    if clip.size(1) < SR // 10:
        return None
    with torch.inference_mode():
        emit, _ = model(clip.to(device))
    ratio = clip.size(1) / emit.size(1)

    star = dic["*"]
    ids, owner = [star], [False]
    for w in words:
        for c in w:
            ids.append(dic[c])
            owner.append(True)
    ids.append(star)
    owner.append(False)

    path, _ = torchaudio.functional.forced_align(
        emit.cpu(), torch.tensor([ids], dtype=torch.int32), blank=0)

    # Standard CTC merge: recover which target token each frame consumed, then
    # take the first frame that consumed a letter rather than a star or a blank.
    ti, prev = -1, -1
    for frame, tok in enumerate(path[0].tolist()):
        if tok == 0:
            prev = 0
            continue
        if tok != prev:
            ti += 1
        prev = tok
        if ti < len(owner) and owner[ti]:
            return round(t0 + frame * ratio / SR, 3)
    return None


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
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        candidates = [l for l in doc["lines"] if suspect(l)]
        if not candidates:
            continue

        wav = load_audio(DATA / song["audioFile"])
        duration = doc["durationSeconds"]
        updates = {}

        for line in candidates:
            here = onset(wav, model, dic, vocab, device, duration,
                         line["start"], line["end"], line["text"])
            slack = None if here is None else here - line["start"]

            if here is None:
                verdict = "unalignable"
            elif slack < MIN_SLACK_S:
                verdict = "sings from the start"
            else:
                again = onset(wav, model, dic, vocab, device, duration,
                              (line["start"] + here) / 2, line["end"], line["text"])
                if again is None or abs(again - here) > STABILITY_TOL_S:
                    verdict = "onset moves with the window — left alone"
                else:
                    verdict = None
                    updates[line["n"]] = here

            note = verdict or f"starts {slack:.2f}s later, at {here:.2f}"
            print(f"  {song['slug']:<28} {line['n']:>4} "
                  f"{line['start']:7.2f}-{line['end']:7.2f} "
                  f"score {line['score']:.3f}  {line['text'][:30]:<30} {note}")

        if not updates or args.check:
            changed += bool(updates)
            continue
        changed += 1
        for line in doc["lines"]:
            if line["n"] in updates:
                line["tightened"] = line["start"]
                line["start"] = updates[line["n"]]
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    print(f"\n{changed} song(s) {'would change' if args.check else 'changed'}")


if __name__ == "__main__":
    main()
