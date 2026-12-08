import type { Place, Plan, PlanRequest } from './types'
import { fetchForecasts, type WeatherRequest } from './weather'

export class ApiError extends Error {}

async function parse<T>(resp: Response): Promise<T> {
  const body = await resp.json().catch(() => null)
  if (!resp.ok) {
    throw new ApiError(errorMessage(body) ?? `Request failed (${resp.status})`)
  }
  return body as T
}

/** Flattens DRF error bodies ({detail} or {field: [msgs]}) into one sentence. */
function errorMessage(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null
  const record = body as Record<string, unknown>
  if (typeof record.detail === 'string') return record.detail
  const parts = Object.entries(record).map(([field, value]) => {
    const text = Array.isArray(value) ? value.join(' ') : JSON.stringify(value)
    return field === 'non_field_errors' ? text : `${field.replace('_', ' ')}: ${text}`
  })
  return parts.join(' · ') || null
}

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const resp = await fetch(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal })
  return (await parse<{ results: Place[] }>(resp)).results
}

function postPlan(body: unknown): Promise<Response> {
  return fetch('/api/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function fetchPlan(request: PlanRequest): Promise<Plan> {
  const resp = await postPlan(request)
  if (resp.status === 409) {
    // The server's weather quota is used up: fetch the forecasts it asks for
    // from this browser and send them along (see api/weather.ts).
    const { weather_request: weatherRequest } = (await resp.json()) as { weather_request: WeatherRequest }
    const points = await fetchForecasts(weatherRequest)
    const weather = {
      first_date: weatherRequest.first_date,
      last_date: weatherRequest.last_date,
      points,
    }
    return parse<Plan>(await postPlan({ ...request, weather }))
  }
  return parse<Plan>(resp)
}
