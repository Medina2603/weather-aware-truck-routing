import type { Heatmap, HeatmapHour } from '../api/types'
import { RISK_COLOR, RISK_KEYS, THRESHOLDS } from './risk'

export type HeatVariable = 'risk' | 'wind' | 'rain' | 'snow'

export const HEAT_VARIABLES: { key: HeatVariable; label: string }[] = [
  { key: 'risk', label: 'Risk' },
  { key: 'wind', label: 'Wind' },
  { key: 'rain', label: 'Rain' },
  { key: 'snow', label: 'Snow' },
]

const RGB = RISK_KEYS.map((k) => hexToRgb(RISK_COLOR[k]))

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

/**
 * Maps a raw value onto the 0..4 risk scale, piecewise-linearly between the
 * brief's thresholds, so the colour of a wind/rain/snow value matches the
 * colour of the risk level it produces.
 */
export function toScore(value: number, bounds: readonly number[]): number {
  if (value <= 0) return 0
  let lower = 0
  for (let i = 0; i < bounds.length; i++) {
    if (value < bounds[i]) return i + (value - lower) / (bounds[i] - lower)
    lower = bounds[i]
  }
  return 4
}

function scoresFor(hour: HeatmapHour, variable: HeatVariable): number[] {
  switch (variable) {
    case 'risk':
      return hour.risk
    case 'wind':
      return hour.wind_mph.map((v) => toScore(v, THRESHOLDS.wind.bounds))
    case 'rain':
      return hour.rain_in_hr.map((v) => toScore(v, THRESHOLDS.rain.bounds))
    case 'snow':
      return hour.snow_in_hr.map((v) => toScore(v, THRESHOLDS.snow.bounds))
  }
}

function colorAt(score: number, discrete: boolean): [number, number, number, number] {
  const s = Math.max(0, Math.min(4, score))
  if (discrete) {
    const [r, g, b] = RGB[Math.round(s)]
    return [r, g, b, s < 0.5 ? 60 : 175]
  }
  const i = Math.min(3, Math.floor(s))
  const t = s - i
  const [r1, g1, b1] = RGB[i]
  const [r2, g2, b2] = RGB[i + 1]
  // Calm weather stays faint so the basemap shows through; bad weather is opaque.
  const alpha = 45 + Math.min(1, s) * 135
  return [r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t, alpha]
}

/** One pixel per grid cell; MapLibre's linear resampling smooths it on the GPU. */
export function renderHeatmap(
  heatmap: Heatmap,
  hourIndex: number,
  variable: HeatVariable,
  canvas: HTMLCanvasElement,
): void {
  const { cols, rows } = heatmap.grid
  if (canvas.width !== cols || canvas.height !== rows) {
    canvas.width = cols
    canvas.height = rows
  }
  const ctx = canvas.getContext('2d')!
  const image = ctx.createImageData(cols, rows)
  const hour = heatmap.hours[Math.max(0, Math.min(heatmap.hours.length - 1, hourIndex))]
  const scores = scoresFor(hour, variable)
  heatmap.cells.forEach(([col, row], i) => {
    const y = rows - 1 - row // canvas y grows downwards, grid rows grow northwards
    const o = (y * cols + col) * 4
    const [r, g, b, a] = colorAt(scores[i], variable === 'risk')
    image.data[o] = r
    image.data[o + 1] = g
    image.data[o + 2] = b
    image.data[o + 3] = a
  })
  ctx.putImageData(image, 0, 0)
}

export function heatmapCorners(
  heatmap: Heatmap,
): [[number, number], [number, number], [number, number], [number, number]] {
  const { west, east, north, south } = heatmap.grid
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ]
}
