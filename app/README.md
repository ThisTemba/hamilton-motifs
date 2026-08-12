# Motif sketches

Three visualisations of Hamilton's motif structure. Vite + React + TypeScript,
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
| I | The threads | every motif a thread stitched through the album, on the recording's own clock |
| II | What changed on the way back | each statement against the motif's first, the shared words in red thread |
| III | The line map | the album as a transit map: songs are stations, motifs are routes |

The first two sections point at one motif: pulling a thread in I (clicking its
name) selects it, scrolls to II, and plays every statement in order; clicking a
single stitch selects and plays just that one, without moving the page. Arrow
keys step through motifs in II.

## The line map

Sketch III throws the clock away, which is the one thing it does that I cannot.
Songs are stations along the running order and each motif is a coloured route
through the songs it is stated in, so a line between two stations says *these two
songs share this material*.

Two rules govern the layout, and between them they decide everything else:

- **A row per motif, and no two lines ever share one.** They occupy the same
  place only at the instant they cross.
- **At each song the routes stopping there are gathered into adjacent rows**, so
  a junction is one solid block rather than something the eye has to collect.
  Within the block the stops sit in the order the song states them.

The gathering is the only thing that moves a line, and a block settles wherever
it disturbs the others least. Which starting order the routes are in matters far
more than the gathering does — the running order costs 36 bends where a settled
order costs 16 — so the layout hill-climbs on adjacent swaps from a spread of
starting orders and keeps the best. The search is deterministic and memoised on
the set of routes and songs, so hovering and playback never pay for it.

**The colour rule is suspended here, and only here.** Everywhere else on the page
madder red means *the motif itself*; a line map cannot work that way, because the
whole point is telling routes apart at a glance. Hues step by the golden angle
with saturation and lightness cycling underneath, which keeps them distinct for
any number of routes rather than repeating past a fixed table. That is still far
past what colour alone can carry, so every route is named on the drawing and
named again at each stop the pointer touches.

The map has a subject — one motif or one song — and it is sticky, because
playback used to be the only thing that lit anything and the map forgot where you
were the moment a clip ended. Click a stop to hear it and hold its motif; click a
station or its name to see everything that song holds. Clicking bare paper, or
Escape, lets go and stops the sound.

Sketch I's axis is album seconds, not one column per song — a song is as wide
as it is long, so the Act I staircase and the Act II pile-up sit where they
actually sound, and the songs that quote nothing read as unstitched paper. On
a real time axis the short interludes are narrower than a line of type, so
the rotated song names at the foot are dodged apart and a leader ties each
back to the seconds it names.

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
bounds the bundle already carries, so there is only one place a window is
decided. `build_viz_data.py` bakes a 0.3 s lead-in and a 0.25 s tail into
`clip.duration` and rebases every line timing onto the clip; the cutter only has
to honour that.

    .venv/bin/python scripts/build_clips.py     # or: cd app && npm run clips

One file name per appearance, though, and a file outlives the bounds it was cut
from. The cutter used to skip any clip that already existed, so moving an
occurrence in the catalogue left the old audio sitting there under the same
name: the panel showed the new lyric and the play button played the old seconds.
Nothing on screen looks wrong — it is only wrong in the ear, which is how "look
around" in *That Would Be Enough* spent a while showing Eliza's first line and
playing her third. The line-number migration moved nearly every window, so
assume any clip cut before it was suspect.

The cutter now keeps `app/public/clips/manifest.json` — what each file was
actually cut from — and re-cuts anything whose bounds have moved. `--force`
re-cuts everything.

~145 clips, about 20 minutes, ~18 MB. They are **not committed** — they are
derived from `data/audio/`, which is licensed and 345 MB. A fresh clone needs
the album in `data/audio/` and one run of the cutter before audio works; without
it the page still runs and the play buttons report the missing clip.

This is what makes the site deployable: what ships is the excerpts the page
actually plays, not the record.


## Conventions

Aged laid paper and iron gall ink, set in Caslon — the typeface Dunlap used for
the Declaration. Nothing is pure black or pure white.

**The colour channel is spent, on exactly one thing.** Madder red (`--thread`)
means *the motif itself* — the followed thread in the spine, the recurring
words in the lyric, the stitch now sounding — and is never ordinary interface
accent. It is the red thread in the idiom's own sense: der rote Faden, the
recurring theme, here also literally the thread a stitched pamphlet is sewn
with. Everything that is not the motif stays iron gall, and in the diff the
context steps back to `--ink-2` so lightness carries the split where hue
cannot (the pair holds a protan ΔE of 11, checked, not eyeballed).

Everything is anchored to album-absolute seconds, so any chart here can be laid
over any other.
