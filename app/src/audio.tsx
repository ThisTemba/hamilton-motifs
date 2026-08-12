import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'
import type { ReactNode } from 'react'
import { CONTROLS } from './lib'

/**
 * One thing to play: a clip cut at build time to exactly the phrase wanted.
 *
 * There is no start or end here, and the player never seeks. The lead-in and
 * tail were baked into the file by scripts/build_clips.py, and every lyric
 * timing in the bundle is already rebased onto it, so a clip plays from zero
 * and stops when it runs out. That is also what lets the album stay off the
 * server: what ships is twenty minutes of excerpts, not 345 MB of records.
 */
export interface Cue {
  motif: string
  title: string
  /** Path under public/, e.g. "clips/my-shot--my-shot.mp3". */
  file: string
  duration: number
}

export interface AudioApi {
  /** Play these cues back to back. */
  play: (cues: Cue[]) => void
  stop: () => void
  queue: Cue[]
  index: number
  playing: boolean
  /** Position within the current clip, which is also lyric-line time. */
  time: number
  /** True when this exact clip is the one sounding right now. */
  isCurrent: (file: string) => boolean
  error: string | null
}

const Ctx = createContext<AudioApi | null>(null)

export function useAudio(): AudioApi {
  const api = useContext(Ctx)
  if (!api) throw new Error('useAudio must be used inside <AudioProvider>')
  return api
}

export function AudioProvider({ children }: { children: ReactNode }) {
  const elRef = useRef<HTMLAudioElement | null>(null)
  // Bumped on every play/stop so a slow load from an abandoned cue cannot
  // resurrect itself after the user has clicked something else.
  const tokenRef = useRef(0)

  const [queue, setQueue] = useState<Cue[]>([])
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [error, setError] = useState<string | null>(null)

  if (!elRef.current && typeof Audio !== 'undefined') {
    elRef.current = new Audio()
    elRef.current.preload = 'auto'
  }

  const stop = useCallback(() => {
    tokenRef.current += 1
    elRef.current?.pause()
    setQueue([])
    setIndex(0)
    setPlaying(false)
    setTime(0)
  }, [])

  const play = useCallback((cues: Cue[]) => {
    if (!cues.length) return
    tokenRef.current += 1
    setError(null)
    setQueue(cues)
    setIndex(0)
  }, [])

  // Load and play whenever the cue changes. A clip is its own file, so this is
  // a src swap and nothing more — no seeking, no Range requests, no waiting for
  // metadata before jumping to an offset.
  useEffect(() => {
    const el = elRef.current
    const cue = queue[index]
    if (!el || !cue) return
    const token = ++tokenRef.current

    const advance = () => {
      if (token !== tokenRef.current) return
      if (index + 1 < queue.length) {
        setIndex(index + 1)
      } else {
        setPlaying(false)
        setQueue([])
        setIndex(0)
        setTime(0)
      }
    }
    const onError = () => {
      if (token !== tokenRef.current) return
      setError(`No clip for “${cue.motif}” in ${cue.title}. Run scripts/build_clips.py.`)
      setPlaying(false)
    }

    el.addEventListener('ended', advance)
    el.addEventListener('error', onError)
    el.src = import.meta.env.BASE_URL + cue.file
    setTime(0)
    el.play().then(
      () => token === tokenRef.current && setPlaying(true),
      () => token === tokenRef.current && setError('Playback was blocked by the browser.'),
    )

    return () => {
      el.removeEventListener('ended', advance)
      el.removeEventListener('error', onError)
    }
  }, [queue, index])

  // Followed closely enough for the lyric panel to keep up — timeupdate fires
  // far too coarsely to mark the line being sung.
  useEffect(() => {
    const el = elRef.current
    if (!el || !playing) return
    let frame = 0
    const tick = () => {
      setTime(el.currentTime)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, index])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') stop()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [stop])

  /**
   * Putting the pointer down anywhere that isn't a control puts the excerpt down
   * too — the same thought as Escape, for readers who never reach for Escape.
   *
   * The exemption is deliberately narrow — see CONTROLS. A mark, a button, a
   * menu: those start or steer playback and must not cancel it. Everything else
   * stops it, blank plate included.
   */
  useEffect(() => {
    if (!playing) return
    const onDown = (e: PointerEvent) => {
      const el = e.target as Element | null
      if (!el?.closest?.(CONTROLS)) stop()
    }
    window.addEventListener('pointerdown', onDown)
    return () => window.removeEventListener('pointerdown', onDown)
  }, [playing, stop])

  const api = useMemo<AudioApi>(
    () => ({
      play,
      stop,
      queue,
      index,
      playing,
      time,
      error,
      isCurrent: (file) => Boolean(playing && queue[index]?.file === file),
    }),
    [play, stop, queue, index, playing, time, error],
  )

  return <Ctx.Provider value={api}>{children}</Ctx.Provider>
}
