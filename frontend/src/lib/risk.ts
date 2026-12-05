import type { RiskKey } from '../api/types'

export const RISK_KEYS: RiskKey[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const RISK_LABEL: Record<RiskKey, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
}

export const RISK_COLOR: Record<RiskKey, string> = {
  low: '#2e9d57',
  moderate: '#e8b80c',
  high: '#f07c13',
  severe: '#d32f2f',
  no_travel: '#6a1b9a',
}

export const RISK_SCORE: Record<RiskKey, number> = {
  low: 0,
  moderate: 1,
  high: 2,
  severe: 3,
  no_travel: 4,
}

/** Thresholds from the brief, used for legends and colour scales. */
export const THRESHOLDS = {
  wind: { unit: 'mph', bounds: [25, 35, 45, 55] },
  rain: { unit: 'in/h', bounds: [0.1, 0.25, 0.5, 1.0] },
  snow: { unit: 'in/h', bounds: [0.5, 1.0, 2.0, 3.0] },
} as const

export function riskColorByScore(score: number): string {
  return RISK_COLOR[RISK_KEYS[Math.max(0, Math.min(4, Math.round(score)))]]
}
