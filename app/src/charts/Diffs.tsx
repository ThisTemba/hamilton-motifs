import { useState } from 'react'
import { useAudio } from '../audio'
import Cast from './Cast'
import { motifLabel } from '../labels'
import { actLabel, byFirstAppearance, clock, cueOf, extrasNote, pad2 } from '../lib'
import type { Appearance, MotifData } from '../types'

/**
 * Sketch II — the recurring lyric, every time the show says it.
 *
 * The words in full ink are the motif: phrases this statement shares with the
 * motif's first, marked wherever they appear. Everything the song wraps around
 * them recedes. Play the set back to back and you hear the same line arrive in
 * several different arguments.
 */
export default function Diffs({ data }: { data: MotifData }) {
  const audio = useAudio()
  // Every motif the grid above shows, in the same order, so the two sections
  // are the same list read two ways. A motif that only ever lands once still
  // gets a panel — that it never comes back is worth being able to see.
  const candidates = byFirstAppearance(data.motifs)
  const [name, setName] = useState(
    candidates.find((m) => m.name === 'how does a')?.name ?? candidates[0].name,
  )
  const motif = candidates.find((m) => m.name === name) ?? candidates[0]
  const label = motifLabel(motif.name)
  const allCues = motif.appearances.map((a) => cueOf(motif.name, a))
  const runningAll = audio.queue.length === allCues.length && audio.queue[0]?.motif === label

  // Forty-one motifs laid out as chips ran to five rows and were no easier to
  // search than a list. The grid above is the overview; this is just the dial
  // that points at one of them, plus arrows for reading straight through.
  const at = candidates.findIndex((m) => m.name === motif.name)
  const step = (by: number) => {
    const next = candidates[(at + by + candidates.length) % candidates.length]
    setName(next.name)
  }

  return (
    <>
      <div className="picker">
        <button className="step" onClick={() => step(-1)} aria-label="Previous motif">◀</button>

        <label className="pick">
          <span className="sr-only">Motif</span>
          <select value={motif.name} onChange={(e) => setName(e.target.value)}>
            {candidates.map((m) => (
              <option key={m.name} value={m.name}>
                {motifLabel(m.name)} — {m.appearanceCount}{' '}
                {m.appearanceCount === 1 ? 'song' : 'songs'}
              </option>
            ))}
          </select>
        </label>

        <button className="step" onClick={() => step(1)} aria-label="Next motif">▶</button>

        <span className="pick-count">
          {at + 1} of {candidates.length}
        </span>

        <button className="play-all" onClick={() => (runningAll ? audio.stop() : audio.play(allCues))}>
          {runningAll ? '■ Stop' : `▶ Play all ${motif.appearanceCount} in order`}
        </button>
      </div>

      <div className="diff-list">
        {motif.appearances.map((a, i) => (
          <Row key={i} motif={motif.name} a={a} />
        ))}
      </div>
    </>
  )
}

function Row({ motif, a }: { motif: string; a: Appearance }) {
  const audio = useAudio()
  const sounding = audio.isCurrent(a.clip.file)
  const more = extrasNote(a)

  // The line under the needle is the last one to have started — it holds until
  // the next one begins rather than ending with its own last word, so the mark
  // doesn't blink out in the breath between lines. Before the first line has
  // started (the cue's lead-in) it waits on that first line.
  const liveIndex = sounding
    ? Math.max(0, a.lines.findLastIndex((l) => audio.time >= l.start))
    : -1

  return (
    <article className={`diff-row${sounding ? ' sounding' : ''}`}>
      <div className="diff-meta">
        <span className="t">{a.title}</span>
        <button className="play" onClick={() => (sounding ? audio.stop() : audio.play([cueOf(motif, a)]))}
                aria-label={sounding
                  ? `Stop ${motifLabel(motif)} in ${a.title}`
                  : `Play ${motifLabel(motif)} in ${a.title}`}>
          {sounding ? '■' : '▶'} {clock(a.start)}
        </button>
        <span className="m">
          {pad2(a.track)} · {actLabel(a.act)}
          {more && <><br />{more}</>}
        </span>
      </div>
      <p className="diff-text">
        {a.lines.map((l, j) => {
          const live = j === liveIndex
          // Name the singer only when it changes, the way a libretto does.
          const took = j === 0 || a.lines[j - 1].speaker !== l.speaker
          return (
            <span key={j} className={`diff-line${live ? ' live' : ''}`}>
              <i className="who">{took ? l.speaker : ''}</i>
              {/* Plain lyric, no emphasis. `l.parts` still carries the
                  recurring-phrase marking if it earns a treatment later. */}
              <span className="say">{l.text}</span>
            </span>
          )
        })}
      </p>
      <Cast cast={a.cast} singing={a.lines[liveIndex]?.cast ?? []} idle={!sounding} />
    </article>
  )
}
