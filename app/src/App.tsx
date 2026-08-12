import { useCallback, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import { data } from './data'
import { clock, Tip, useTip } from './lib'
import Threads from './charts/Threads'
import Diffs from './charts/Diffs'
import Lines from './charts/Lines'
import Player from './Player'

function Sketch({
  n,
  title,
  note,
  sref,
  wide,
  children,
}: {
  n: string
  title: string
  note: string
  sref?: RefObject<HTMLElement | null>
  /** Let the plate out of the text column and across the window. */
  wide?: boolean
  children: ReactNode
}) {
  return (
    <section className="sketch" ref={sref}>
      <div className="sketch-head">
        <span className="sketch-num">{n}</span>
        <h2 className="sketch-title">{title}</h2>
        <p className="sketch-note">{note}</p>
        <div className={`sketch-body${wide ? ' bleed' : ''}`}>{children}</div>
      </div>
    </section>
  )
}

/**
 * A transit map carries a dozen or so lines; all forty-six is a smudge. So the
 * map opens on the motifs that reach three songs or more, and the stepper on the
 * map is where that set is edited.
 *
 * Deliberately not stated as a count of motifs anywhere the reader can see: the
 * catalogue is hand-edited, and a number written into prose goes stale the first
 * time someone adds an occurrence.
 */
const MAP_MIN_REACH = 2

export default function App() {
  const tip = useTip()
  const [selected, setSelected] = useState('how does a')
  const [minSongs, setMinSongs] = useState(MAP_MIN_REACH)
  const [hidden, setHidden] = useState<ReadonlySet<string>>(
    () =>
      new Set(
        data.motifs.filter((m) => m.appearanceCount < MAP_MIN_REACH).map((m) => m.name),
      ),
  )
  const readingRef = useRef<HTMLElement>(null)
  const { counts } = data

  /**
   * Setting the reach threshold rebuilds the hidden set rather than filtering on
   * top of it. Filtering on top was the bug: the set opened having hidden every
   * motif under four songs, so lowering the threshold could never bring one back.
   */
  const applyMinSongs = useCallback((n: number) => {
    setMinSongs(n)
    setHidden(new Set(data.motifs.filter((m) => m.appearanceCount < n).map((m) => m.name)))
  }, [])

  // Both sketches point at the same motif: the spine picks it, the reading
  // shows it. `follow` carries the reader down when the pick meant "read this",
  // and stays put when it meant "just let me hear it".
  const onSelect = useCallback((name: string, follow: boolean) => {
    setSelected(name)
    if (follow) {
      const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      readingRef.current?.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' })
    }
  }, [])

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
            Prior charts of this score show where it quotes itself. These show{' '}
            <b>what changed when it did</b>: every return is set against the motif's first
            statement, and the words that survived the trip are inked in{' '}
            <b className="thread-word">red thread</b>. Every mark is anchored to a real
            second of the recording — click anything to hear it. Escape stops.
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
          title="The threads"
          note={`Every motif is a thread stitched through the recording, drawn on the album's own clock — ${clock(data.albumSeconds)} end to end, so a song is as wide as it is long. Each stitch is one statement. The staircase down the left is Act I laying material in; the tight weave on the right is Act II spending it; the unstitched stretches are the songs that quote nothing. Click a stitch to hear it, or pull a thread — click its name — to read it below.`}
        >
          <Threads data={data} tip={tip} selected={selected} onSelect={onSelect} />
        </Sketch>

        <Sketch
          n="II"
          title="What changed on the way back"
          sref={readingRef}
          note="The thread you pulled, statement by statement. The words in red are the motif — what each return still shares with the first statement — and the ink around them is everything the new song wraps around it. This is the figure neither prior version could make: it needs the motif windows and the line-level alignment in the same place. Arrow keys step between motifs."
        >
          <Diffs data={data} selected={selected} onSelect={onSelect} />
        </Sketch>

        <Sketch
          n="III"
          title="The line map"
          wide
          note="Songs are stations along the running order, earliest at the left; each motif is a coloured route drawn through the songs it is stated in, so a line between two stations says those two songs share that material. There is a row per motif and no two lines ever share one — they meet only at the instant they cross — and at every song the routes stopping there are gathered into adjacent rows, so a junction is one solid block rather than something the eye has to collect. Within the block the stops are stacked in the order the song states them, so reading a junction downwards is reading that song in sequence. The gathering is what moves the lines: a block settles wherever it disturbs the others least, and everything not stopping keeps its order and slides past. The routes drawn are the motifs the stepper's threshold lets through. Click a stop to hear it and hold its motif; click a station or its name — songs are set in italic — to see everything that one song holds. Clicking the bare paper lets go."
        >
          <Lines data={data} onSelect={onSelect}
                 hidden={hidden} minSongs={minSongs} onMinSongs={applyMinSongs} />
        </Sketch>

        <footer className="colophon">
          <p>
            Motifs from <code>data/motifs/catalogue.json</code>, seeded from The Pudding
            (MIT) and hand-edited from there. Line timings from <code>scripts/align.py</code>;
            this bundle from <code>scripts/build_viz_data.py</code>, which refuses to write if
            a catalogue window names an unknown song or runs past the end of its track. The
            colour channel is spent on exactly one thing: madder red marks the motif itself —
            the thread in the spine, the words that came back. Everything else is iron gall.
          </p>
        </footer>
      </main>

      <Tip tip={tip.tip} />
    </>
  )
}
