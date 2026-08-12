# Motif sketches

Two visualisations of Hamilton's motif structure. Vite + React + TypeScript,
hand-rolled SVG, no chart library.

```bash
python ../scripts/build_viz_data.py   # regenerate src/data/motifs.json
npm install
npm run dev
```

`scripts/build_viz_data.py` reads `data/motifs/catalogue.json`, joins it to the
forced alignment, and writes one bundle. The app only draws. It **refuses to
write** if a catalogue window names an unknown song slug, ends before it starts,
runs past the end of its track, or covers no aligned lyric line — so a bad
hand-edit fails loudly at build time rather than rendering a plausible-looking
lie.

## The sketches

| # | Sketch | Reads |
|---|--------|-------|
| I | The album spine | every motif against every song, one node per song it turns up in |
| II | The words that keep coming back | each statement's lyric, recurring phrases in full ink |

## Appearances vs occurrences

The catalogue's unit is the **appearance**: one motif in one song, with a
`primary` window and any `extras` it repeats in that same song. The app draws
and plays the primary only — 120 marks, not 200. Extras carry timings but no
lyrics; they exist so a tooltip can say "1 of 4 in this song" honestly.

## Labels

Motif keys in the catalogue are lowercase identity strings (`aaron burr sir`).
Display names live in `src/labels.ts`, not in the data, so renaming one never
means re-cutting the bundle. An unlisted key falls back to title case, so a motif
added to the catalogue reads sensibly straight away and only needs a line in
`labels.ts` when the default isn't good enough.

## Cast portraits

Section II shows who is singing each statement, dimming anyone not credited with
the line currently sounding.

Portraits live in `app/public/cast/`, named for the canonical character:

    app/public/cast/<name>.png     hamilton.png, burr.png, king-george.png

Lowercase, spaces to hyphens, matching the canonical names in
`scripts/build_viz_data.py` — so `King George` is `king-george`, not `king`.
png / jpg / jpeg / webp are all tried in that order; a character with no file
falls back to an engraved monogram rather than erroring. Photos get a mild
sepia so they sit on the paper rather than on top of it.

Everything here ships with a build, so mind what goes in.

## Attribution

Characters are **reported, not inferred**. An earlier version ranked canonical
names by how much of a window each sang; that looked precise and was not, because
Genius writes compound headers (`JEFFERSON/MADISON/BURR & ENSEMBLE MEN`) for
lines only one of them sings, so every name in the header got credited for the
whole line. What ships now is the header verbatim (`speakers`) plus the canonical
set it maps to (`cast`) — no ordering claim, no derived "lead".

## Audio

Every mark plays. Nothing seeks: the page loads one small file per appearance,
starts it at zero, and stops when it runs out.

Those files are cut at build time by `scripts/build_clips.py`, which reads the
bounds the bundle already carries — so the audio and the lyric timings cannot
drift apart. `build_viz_data.py` bakes a 0.3 s lead-in and a 0.25 s tail into
`clip.duration` and rebases every line timing onto the clip; the cutter only has
to honour that.

    .venv/bin/python scripts/build_clips.py     # or: cd app && npm run clips

120 clips, about 20 minutes, ~16 MB. They are **not committed** — they are
derived from `data/audio/`, which is licensed and 345 MB. A fresh clone needs
the album in `data/audio/` and one run of the cutter before audio works; without
it the page still runs and the play buttons report the missing clip.

This is what makes the site deployable: what ships is the excerpts the page
actually plays, not the record.


## Conventions

Aged laid paper and iron gall ink, set in Caslon — the typeface Dunlap used for
the Declaration. Nothing is pure black or pure white.

**There is no colour coding.** Every data mark is `--mark`, one ink, so the
colour channel is free for whatever turns out to be worth spending it on.

Everything is anchored to album-absolute seconds, so any chart here can be laid
over any other.
