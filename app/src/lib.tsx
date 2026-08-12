import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import type { Cue } from './audio'
import { motifLabel } from './labels'
import type { Appearance } from './types'

/**
 * The things a pointer can land on that mean "carry on" rather than "enough":
 * the actual controls, and nothing else. Putting the pointer down anywhere else
 * — bare paper, prose, the margins, the blank of a plate — stops the sound and
 * clears whatever a chart was showing.
 *
 * Exempting whole regions instead meant the blank paper inside a chart swallowed
 * the click, which is exactly where a reader clicks to mean enough.
 */
export const CONTROLS = 'button, select, a, input, label, .mark, .player'

/** Point the player at this appearance's clip. */
export function cueOf(motif: string, a: Appearance): Cue {
  return {
    motif: motifLabel(motif),
    title: a.title,
    file: a.clip.file,
    duration: a.clip.duration,
  }
}

/** 4512.3 -> "1:15:12" */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const r = s % 60
  return h
    ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`
    : `${m}:${String(r).padStart(2, '0')}`
}

export function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

/** Acts are numbered the way a playbill numbers them. */
export function actLabel(act: number): string {
  return `Act ${({ 1: 'I', 2: 'II' } as Record<number, string>)[act] ?? act}`
}

/** Container width, so each SVG draws at the size it is actually given. */
export function useMeasure(): [RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(900)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    ro.observe(el)
    setWidth(el.clientWidth)
    return () => ro.disconnect()
  }, [])
  return [ref, width]
}

export interface TipState {
  x: number
  y: number
  content: ReactNode
}

export interface TipApi {
  tip: TipState | null
  show: (e: { clientX: number; clientY: number }, content: ReactNode) => void
  hide: () => void
}

/**
 * One tooltip for the whole page. Marks call show() on pointer enter and hide()
 * on leave; scrolling dismisses it so it never strands over the wrong mark.
 */
export function useTip(): TipApi {
  const [tip, setTip] = useState<TipState | null>(null)
  const show = useCallback<TipApi['show']>((e, content) => {
    setTip({ x: e.clientX, y: e.clientY, content })
  }, [])
  const hide = useCallback(() => setTip(null), [])
  useEffect(() => {
    if (!tip) return
    const onScroll = () => setTip(null)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [tip])
  return { tip, show, hide }
}

export function Tip({ tip }: { tip: TipState | null }) {
  if (!tip) return null
  const flipX = tip.x > window.innerWidth - 340
  const flipY = tip.y > window.innerHeight - 170
  return (
    <div
      className="tip"
      style={{
        left: flipX ? undefined : tip.x + 14,
        right: flipX ? window.innerWidth - tip.x + 14 : undefined,
        top: flipY ? undefined : tip.y + 14,
        bottom: flipY ? window.innerHeight - tip.y + 14 : undefined,
      }}
    >
      {tip.content}
    </div>
  )
}

/** How many times the motif sounds in this song, when it is more than once. */
export function extrasNote(a: Appearance): string | null {
  return a.occurrenceCount > 1 ? `1 of ${a.occurrenceCount} in this song` : null
}

/** The tooltip body shared by every chart that points at one appearance. */
export function AppearanceTip({ motif, a }: { motif: string; a: Appearance }) {
  const line = a.lines[0]
  const more = extrasNote(a)
  return (
    <>
      <p className="tip-title">{motifLabel(motif)}</p>
      <p className="tip-meta">
        {pad2(a.track)} {a.title} · {clock(a.start)}–{clock(a.end)}
        {a.speakers.length ? ` · ${a.speakers.join(' · ')}` : ''}
        {more ? ` · ${more}` : ''}
      </p>
      {line && <p className="tip-line">“{line.text}”</p>}
      <p className="tip-cue">Click to hear it</p>
    </>
  )
}


/**
 * The order every view lists motifs in: when the show first states them.
 *
 * Both sections read as one list only if they agree on this, so the rule lives
 * here rather than being re-decided per chart.
 */
export function byFirstAppearance<T extends { firstAlbumStart: number }>(motifs: T[]): T[] {
  return [...motifs].sort((a, b) => a.firstAlbumStart - b.firstAlbumStart)
}
