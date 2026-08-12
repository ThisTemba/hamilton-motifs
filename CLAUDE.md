# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A visualisation of the recurring motifs in *Hamilton*. A Python pipeline in `scripts/`
turns hand-catalogued motifs into one JSON bundle; a Vite/React/TypeScript app in `app/`
draws it. The claim the project rests on is that every mark is anchored to a real second
of the recording, so the page can play what it draws.

## Commands

`python` is not on PATH — use the venv interpreter (`uv sync` creates it; torch is pinned
to a CUDA 12.6 index, see `pyproject.toml`).

```bash
.venv/bin/python scripts/build_viz_data.py --clips   # the everyday loop: bundle + audio
.venv/bin/python scripts/build_viz_data.py    # data/ -> app/src/data/motifs.json
.venv/bin/python scripts/build_clips.py       # cut app/public/clips/ from data/audio/
.venv/bin/python scripts/lines.py <slug> [<from> <to>]    # lines with numbers + timings
.venv/bin/python scripts/lines.py --find "phrase"         # find a line across the album
.venv/bin/python scripts/clip.py <slug> <line> [<end>]   # wav to clips/, to check by ear

cd app
npm run dev        # vite
npm run build      # tsc -b && vite build
npm run lint       # oxlint
npm run clips      # build_clips.py through the venv
npm run deploy     # build + gh-pages to the project site
```

There is no test suite. The safety net is that `build_viz_data.py` **refuses to write** on
a bad catalogue edit — unknown song slug, a line the song doesn't have, a backwards or
overrunning range, or a window resting on an alignment stretch `check_alignment.py` flags
as unrepaired counterpoint. Treat a failed build as the test failing, and take its
warnings seriously: an occurrence on a bad stretch plays the wrong audio and looks fine.

## The one data flow

```
data/lyrics/NN-slug.json   (line n = stable address)
data/alignments/NN-slug.json  (per-line start/end, from align.py)
data/motifs/catalogue.json    (THE hand-edited file: occurrences as line ranges)
        |
        |  scripts/build_viz_data.py  — the only path from data/ to the page
        v
app/src/data/motifs.json   ->  app/src/data/index.ts casts it to types.ts
        |
        v
app/src/App.tsx  ->  charts/Threads.tsx (sketch I), charts/Diffs.tsx (sketch II)
```

Consequences worth holding onto:

- **The catalogue is the file you edit.** Adding a motif, adding an occurrence, changing
  which statement is `primary` — all one file. Playback times and lyric text are *derived*,
  never stored there, so nothing can disagree with itself.
- **Line numbers are addresses.** `slug:n` addresses both text and audio. Changing a song's
  lyric lines moves those addresses and invalidates its timings.
- **The app only draws.** All joining, diffing, speaker resolution and clip-bound
  arithmetic happen in `build_viz_data.py`. Don't push that work into the browser.
- **`app/src/types.ts` mirrors the builder's output.** Change one, change the other.
- **Appearance vs occurrence**: an appearance is one motif in one song. Its window is the
  catalogue's `primary`; the other statements in that same song ride along as `extras`,
  with timings but no lyrics. Charts draw and play primaries only.

After editing lyrics, the full sequence is:

```bash
.venv/bin/python scripts/clean_lyrics.py         # normalises; names the songs to re-align
.venv/bin/python scripts/align.py <slug>         # for each one it named
.venv/bin/python scripts/realign_counterpoint.py # always, after align.py
.venv/bin/python scripts/tighten_onsets.py       # always, after realign_counterpoint.py
.venv/bin/python scripts/build_viz_data.py --clips
```

## Things that bite

- **Counterpoint.** Forced alignment assumes one sequential stream; where characters sing
  different words at once it compresses them and pushes the rest of the song late (8–12s in
  "Non-Stop"). `score` does *not* find these — `check_alignment.py` looks for
  oversubscription instead. See *Counterpoint* in `data/README.md` before touching
  alignment.
- **Leading slack.** A quieter alignment fault: a line whose start reaches back over audio
  it never sang — laughter, a shriek, a vamp — because CTC spent its first letter there
  instead of the star token. Nothing is displaced, so `check_alignment.py` cannot see it;
  the tell is a low-confidence line far longer than its words. `tighten_onsets.py` repairs
  the five that qualify. A clip opening on noise before the first word is this bug.
- **Stale clips.** A clip file outlives the bounds it was cut from. `build_clips.py` keeps
  `app/public/clips/manifest.json` and re-cuts when bounds move; `--force` re-cuts all. A
  panel showing the new lyric while playing the old seconds is this bug.
- **Nothing seeks.** The player loads one small pre-cut file per appearance and plays it
  from zero; `PREROLL`/`TAIL` are baked in by `build_viz_data.py` and every lyric timing is
  rebased onto the clip. This is what keeps the 345 MB album off the server.
- **Display names live in `app/src/labels.ts`**, not in the data — catalogue keys are
  lowercase identity strings. An unlisted key falls back to title case.
- **Characters are reported, not inferred.** `speakers` is Genius's header verbatim, `cast`
  is the canonical set it maps to (via `CANON` in `build_viz_data.py`). Don't reintroduce a
  derived "lead" — compound headers make it a lie.

## Conventions

- **The colour channel is spent.** Madder red (`--thread`) means *the motif itself* and
  nothing else; everything not the motif is iron gall. Aged paper, Caslon, nothing pure
  black or pure white. New UI accents must find another channel.
- Every chart is anchored to album-absolute seconds, so any one can overlay any other.
- Sketch I's x-axis is real album time, not one column per song.
- `scripts/` and `data/` are split into **active** (the page depends on it) and
  **reference** (frozen, kept for provenance — `data/motifs/reference/`, `scripts/reference/`).
  Copying reference → catalogue is by hand and one-directional. Each script's docstring
  declares its role.

## Not in git, and deliberately

`data/audio/` (licensed, 345 MB), `app/public/clips/` (derived), `app/public/cast/`
(production stills). A fresh clone runs without them: play buttons report missing clips and
absent portraits fall back to an engraved monogram. Anything placed in `app/public/` ships
with the build — mind the licence table at the foot of `data/README.md`.

## Deeper reading

The three READMEs are current and detailed; prefer them over re-deriving:
`data/README.md` (formats, alignment quality, counterpoint, sources and licences),
`scripts/README.md` (per-script roles and the usual loop), `app/README.md` (the sketches,
audio, cast portraits, typography).
