import raw from './motifs.json'
import type { MotifData } from '../types'

// The bundle's shape is guaranteed by scripts/build_viz_data.py, not by the
// compiler — TypeScript only sees an anonymous literal here. Assert it once, at
// this boundary, so every consumer downstream is properly typed.
export const data = raw as unknown as MotifData
