# Reference scripts — not part of the build

These four produced the frozen files in `data/motifs/reference/`. They are kept
so the provenance of that data is reproducible and inspectable, not because
anything needs them to run again.

| Script | Writes |
|---|---|
| `fetch_pudding_motifs.py` | `data/motifs/reference/pudding-hamilton.json` |
| `fetch_visualhamilton.py` | `data/motifs/reference/visualhamilton.json` (+ `--slides`) |
| `build_manual_motifs.py` | `data/motifs/reference/manual.json` |
| `merge_motifs.py` | `data/motifs/reference/merged.json` |

Each **overwrites the file it owns**. None of them touch
`data/motifs/catalogue.json`, and none of them may be made to: the catalogue is
hand-edited, and a scrape that could reach it would eventually eat somebody's
work. `fetch_pudding_motifs.py` in particular scrapes a deployed build artifact
and is expected to break on The Pudding's next deploy.

## The active path

Nothing here is on it. The path from data to page is:

    data/motifs/catalogue.json  ─┐
    data/alignments/*.json      ─┼─→ scripts/build_viz_data.py ─→ app/src/data/motifs.json
    data/songs.json             ─┘

with `scripts/seed_catalogue.py` having created the catalogue once, from
`pudding-hamilton.json`, and `scripts/align.py` producing the alignments.
