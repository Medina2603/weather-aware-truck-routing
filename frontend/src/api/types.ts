export type RiskKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type Condition = 'wind' | 'rain' | 'snow'

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface PlanRequest {
  origin: Place
  destination: Place
  departure: string // ISO 8601 with offset
  load_lb: number
  interval_miles: 10 | 25 | 50
}

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  elapsed_seconds: number
  covers_miles: number
  weather: { wind_mph: number; gust_mph: number; rain_in_hr: number; snow_in_hr: number }
  risk: {
    level: RiskKey
    wind: RiskKey
    rain: RiskKey
    snow: RiskKey
    load_adjusted: boolean
    drivers: Condition[]
  }
}

export interface RiskSegment {
  level: RiskKey
  from_mile: number
  to_mile: number
  coordinates: [number, number][]
}

export interface RoutePlan {
  id: string
  name: string
  via: string[]
  provider: 'valhalla' | 'osrm' | string
  rank: number
  recommended: boolean
  distance_miles: number
  duration_seconds: number
  departure: string
  arrival: string
  risk: { max_level: RiskKey; average: number; miles_by_level: Record<RiskKey, number> }
  geometry: { coordinates: [number, number][]; elapsed_seconds: number[] }
  risk_segments: RiskSegment[]
  checkpoints: Checkpoint[]
}

export interface HeatmapHour {
  time: string
  risk: number[]
  wind_mph: number[]
  rain_in_hr: number[]
  snow_in_hr: number[]
}

export interface Heatmap {
  start: string
  grid: {
    west: number
    south: number
    east: number
    north: number
    cell_deg: number
    cols: number
    rows: number
  }
  cells: [number, number][] // [col, row], row 0 = south edge
  hours: HeatmapHour[]
}

export interface Plan {
  request: {
    origin: { lat: number; lon: number }
    destination: { lat: number; lon: number }
    departure: string
    load_lb: number
    interval_miles: number
  }
  recommendation: {
    route_id: string
    reasons: { versus: string; criterion: string | null }[]
    warning: string | null
  }
  routes: RoutePlan[]
  heatmap: Heatmap
}
