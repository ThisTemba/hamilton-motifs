import { useState } from 'react'
import { useAudio } from '../audio'
import { motifLabel } from '../labels'
import { AppearanceTip, byFirstAppearance, cueOf, useMeasure } from '../lib'
import type { TipApi } from '../lib'
import type { MotifData } from '../types'

const GUTTER = 232 // motif names — widest label measures 207px at 13.5px
const ROW = 17
const TOP = 8 // the first row's ascenders need somewhere to go
const RIGHT_PAD = 10
const LEADER = 12 // between the baseline and the rotated song names
const FOOT = 196 // the rotated song names themselves
const TITLE_MAX = 26
const LABEL_GAP = 13 // rotated labels this close would overprint
const MIN_PLOT = 980

/**
 * Sketch I — every motif stitched through the album.
 *
 * The axis is the recording's own clock, not one column per song: a song is as
 * wide as it is long, so the staircase of first statements and the Act II
 * pile-up sit where they actually sound. Each motif is a thread — a hairline
 * from its first statement to its last — and each statement is a stitch on it.
 * Following a thread (hover, or the selection below) inks it in madder red,
 * which is the one colour this page spends and the one thing it means: the
 * motif itself.
 *
 * Every stitch is the same size. How often a motif repeats inside one song is a
 * detail of that song, not a comparison across the spine, so it lives in the
 * tooltip ("1 of 8 in this song") rather than in the mark.
 */
export default function Threads({
  data,
  tip,
  selected,
  onSelect,
}: {
  data: MotifData
  tip: TipApi
  selected: string
  /** Chosen a motif; `follow` asks the page to carry the reader to it. */
  onSelect: (name: string, follow: boolean) => void
}) {
  const audio = useAudio()
  const [ref, width] = useMeasure()
  const [hot, setHot] = useState<string | null>(null)

  const rows = byFirstAppearance(data.motifs)
  const songs = data.songs
  const plotW = Math.max(width, MIN_PLOT)
  const x = (t: number) => GUTTER + (t / data.albumSeconds) * (plotW - GUTTER - RIGHT_PAD)
  const height = rows.length * ROW
  const cy = (r: number) => r * ROW + ROW / 2
  const footTop = height + 4

  const actTwoStart = songs.find((s) => s.act === 2)?.albumStart

  // Song names live at the foot, rotated as before — but on a real time axis
  // the short interludes are narrower than a line of type, so labels are dodged
  // apart and a leader ties each back to the seconds it names.
  const centers = songs.map((s) => x(s.albumStart + s.duration / 2))
  const labelAt = dodge(centers, LABEL_GAP, plotW - 6)

  return (
    <div className="plot" ref={ref}>
      <svg width={plotW} height={TOP + height + LEADER + FOOT} role="img"
           aria-label="Every motif as a thread stitched through the album, on the recording's own clock">
        <g transform={`translate(0, ${TOP})`}>
        {songs.map((s, i) => (
          <rect key={s.slug} x={x(s.albumStart)} y={0}
                width={x(s.albumStart + s.duration) - x(s.albumStart)} height={height}
                fill={i % 2 ? 'var(--rule-soft)' : 'transparent'} opacity={0.35} />
        ))}

        {actTwoStart !== undefined && (
          <line x1={x(actTwoStart)} x2={x(actTwoStart)} y1={-4} y2={footTop + LEADER + FOOT - 12}
                stroke="var(--ink-3)" strokeWidth={1} />
        )}

        {rows.map((m, r) => {
          const on = hot === m.name || (selected === m.name && !hot)
          const dim = hot !== null && hot !== m.name
          const first = m.appearances[0]
          const last = m.appearances[m.appearances.length - 1]
          return (
            <g key={m.name}
               onPointerEnter={() => setHot(m.name)}
               onPointerLeave={() => setHot(null)}>
              <rect x={0} y={r * ROW} width={plotW} height={ROW}
                    fill={on ? 'var(--paper-3)' : 'transparent'} />
              <text className={`row-label mark${on ? ' on' : ''}`} x={GUTTER - 12} y={cy(r) + 4}
                    textAnchor="end"
                    onClick={() => {
                      onSelect(m.name, true)
                      audio.play(m.appearances.map((a) => cueOf(m.name, a)))
                    }}>
                {motifLabel(m.name)}
                <title>
                  {`Read “${motifLabel(m.name)}” below and hear all ${m.appearanceCount} statements in order`}
                </title>
              </text>

              {m.appearanceCount > 1 && (
                <line x1={x(first.albumStart)} x2={x(last.albumStart)} y1={cy(r)} y2={cy(r)}
                      stroke={on ? 'var(--thread)' : 'var(--rule)'}
                      strokeWidth={1} opacity={on ? 0.9 : dim ? 0.25 : 0.6} />
              )}

              {m.appearances.map((a) => {
                const sx = x(a.albumStart)
                const sounding = audio.isCurrent(a.clip.file)
                return (
                  <g key={a.slug}>
                    {/* A running stitch: short and slanted, the way thread
                        crosses paper. */}
                    <line x1={sx - 1.8} y1={cy(r) + 4.2} x2={sx + 1.8} y2={cy(r) - 4.2}
                          stroke={sounding || on ? 'var(--thread)' : 'var(--mark)'}
                          strokeWidth={sounding ? 2.8 : on ? 2.1 : 1.5}
                          strokeLinecap="round"
                          opacity={dim ? 0.3 : 1} />
                    {/* The hit target is wider than the stitch. */}
                    <rect className="mark" x={sx - 5} y={r * ROW} width={10} height={ROW}
                          fill="transparent"
                          onPointerMove={(e) => tip.show(e, <AppearanceTip motif={m.name} a={a} />)}
                          onPointerLeave={tip.hide}
                          onClick={() => {
                            onSelect(m.name, false)
                            audio.play([cueOf(m.name, a)])
                          }}>
                      <title>{`Play ${motifLabel(m.name)} in ${a.title}`}</title>
                    </rect>
                  </g>
                )
              })}
            </g>
          )
        })}

        <line className="axis-line" x1={GUTTER} x2={plotW - RIGHT_PAD} y1={footTop} y2={footTop} />

        {songs.map((s, i) => (
          <g key={s.slug}>
            {Math.abs(labelAt[i] - centers[i]) > 2 && (
              <line x1={centers[i]} y1={footTop + 1} x2={labelAt[i]} y2={footTop + LEADER - 2}
                    stroke="var(--rule)" strokeWidth={0.8} />
            )}
            <text className="song-label"
                  transform={`rotate(-90 ${labelAt[i]} ${footTop + LEADER + 2})`}
                  x={labelAt[i]} y={footTop + LEADER + 2}>
              {s.title.length > TITLE_MAX ? `${s.title.slice(0, TITLE_MAX - 1)}…` : s.title}
              <title>{`${s.track}. ${s.title}`}</title>
            </text>
          </g>
        ))}

        <text className="tick-label" x={GUTTER} y={footTop + LEADER + FOOT - 8}>ACT I</text>
        {actTwoStart !== undefined && (
          <text className="tick-label" x={x(actTwoStart) + 6} y={footTop + LEADER + FOOT - 8}>
            ACT II
          </text>
        )}

        </g>
      </svg>
    </div>
  )
}

/**
 * Spread label positions until none are closer than `gap`, without letting the
 * last run past `right`. Targets are already sorted; the total always fits,
 * because 46 labels at 13px need less room than the plot is wide.
 */
function dodge(targets: number[], gap: number, right: number): number[] {
  const pos = [...targets]
  for (let i = 1; i < pos.length; i++) pos[i] = Math.max(pos[i], pos[i - 1] + gap)
  pos[pos.length - 1] = Math.min(pos[pos.length - 1], right)
  for (let i = pos.length - 2; i >= 0; i--) pos[i] = Math.min(pos[i], pos[i + 1] - gap)
  return pos
}
