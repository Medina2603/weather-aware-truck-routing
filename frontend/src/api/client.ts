import type { Place, Plan, PlanRequest } from './types'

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

export async function fetchPlan(request: PlanRequest): Promise<Plan> {
  const resp = await fetch('/api/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })
  return parse<Plan>(resp)
}
