import { useState } from 'react'
import type { ReactNode } from 'react'
import { data } from './data'
import { Tip, useTip } from './lib'
import MotifMatrix from './charts/MotifMatrix'
import Diffs from './charts/Diffs'
import Player from './Player'

function Sketch({
  n,
  title,
  note,
  children,
}: {
  n: string
  title: string
  note: string
  children: ReactNode
}) {
  return (
    <section className="sketch">
      <div className="sketch-head">
        <span className="sketch-num">{n}</span>
        <h2 className="sketch-title">{title}</h2>
        <p className="sketch-note">{note}</p>
        <div className="sketch-body">{children}</div>
      </div>
    </section>
  )
}

export default function App() {
  const tip = useTip()
  const [hot, setHot] = useState<string | null>(null)
  const { counts } = data

  return (
    <>
      <header className="masthead">
        <div className="masthead-head">
          <p className="eyebrow">Two sketches</p>
          <h1 className="wordmark">
            The Motifs
            <span className="thin">of Hamilton</span>
          </h1>
          <p className="standfirst">
            Where the score quotes itself, and what it is quoting. Every mark below is
            anchored to a real second of the recording, so <b>click one to hear it</b> — or
            click a motif's name to hear all of its returns in a row. Escape stops.
          </p>
        </div>


        <p className="figures">
          <span><b>{counts.motifs}</b> motifs</span>
          <span><b>{counts.appearances}</b> appearances</span>
          <span><b>{counts.occurrences}</b> occurrences</span>
          <span><b>{counts.lines.toLocaleString()}</b> aligned lines</span>
        </p>
      </header>


      <Player />

      <main>
        <Sketch
          n="I"
          title="The album spine"
          note="Every motif against every song, in running order. A statement lasts about ten seconds inside a two-and-a-half-hour recording, so these are drawn as instants rather than spans, one node per song the motif turns up in. The staircase down the left is the show laying material in; the pile-up on the right is Act II spending it, and the empty columns are the eight songs that quote nothing."
        >
          <MotifMatrix data={data} tip={tip} hot={hot} setHot={setHot} />
        </Sketch>

        <Sketch
          n="II"
          title="The words that keep coming back"
          note="The lyric under each statement, with the recurring phrases in full ink and everything the song wraps around them held back. This is the figure neither prior version could make — it needs the motif timestamps and the line-level alignment in the same place."
        >
          <Diffs data={data} />
        </Sketch>

        <footer className="colophon">
          <p>
            Motifs from <code>data/motifs/catalogue.json</code>, seeded from The Pudding
            (MIT) and hand-edited from there. Line timings from <code>scripts/align.py</code>;
            this bundle from <code>scripts/build_viz_data.py</code>, which refuses to write if
            a catalogue window names an unknown song or runs past the end of its track. No
            colour coding yet — every mark is the same ink, so the channel is free when there
            is something worth spending it on.
          </p>
        </footer>
      </main>

      <Tip tip={tip.tip} />
    </>
  )
}
