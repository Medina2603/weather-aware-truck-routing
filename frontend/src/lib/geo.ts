import type { RoutePlan } from '../api/types'

/** Truck position after `elapsed` seconds of driving, interpolated along the route. */
export function positionAt(route: RoutePlan, elapsed: number): [number, number] {
  const { coordinates: coords, elapsed_seconds: t } = route.geometry
  if (elapsed <= t[0]) return coords[0]
  if (elapsed >= t[t.length - 1]) return coords[coords.length - 1]
  let lo = 0
  let hi = t.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (t[mid] <= elapsed) lo = mid
    else hi = mid
  }
  const span = t[hi] - t[lo]
  const f = span > 0 ? (elapsed - t[lo]) / span : 0
  return [
    coords[lo][0] + f * (coords[hi][0] - coords[lo][0]),
    coords[lo][1] + f * (coords[hi][1] - coords[lo][1]),
  ]
}

export function boundsOf(routes: RoutePlan[]): [[number, number], [number, number]] {
  let w = Infinity
  let s = Infinity
  let e = -Infinity
  let n = -Infinity
  for (const r of routes) {
    for (const [lon, lat] of r.geometry.coordinates) {
      if (lon < w) w = lon
      if (lon > e) e = lon
      if (lat < s) s = lat
      if (lat > n) n = lat
    }
  }
  return [
    [w, s],
    [e, n],
  ]
}
