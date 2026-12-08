/**
 * Browser-side Open-Meteo fetch, used when the server's free quota is exhausted.
 *
 * Open-Meteo limits free use per IP address. Cloud servers share outgoing IPs
 * with many other apps, so the server can be refused while each visitor's own
 * browser still has quota. In that case the API answers 409 with the exact
 * points and days it needs; this module fetches them and the plan is retried
 * with the data attached. The risk logic still runs on the server.
 */

const OPEN_METEO_URL = 'https://api.open-meteo.com/v1/forecast'
const BATCH_SIZE = 100
const PARALLEL = 3

export interface WeatherRequest {
  first_date: string
  last_date: string
  points: [number, number][]
}

export interface ClientPointWeather {
  lat: number
  lon: number
  wind_mph: number[]
  gust_mph: number[]
  rain_in: number[]
  snow_in: number[]
}

interface OpenMeteoLocation {
  hourly: Record<'wind_speed_10m' | 'wind_gusts_10m' | 'rain' | 'showers' | 'snowfall', (number | null)[]>
}

const clean = (values: (number | null)[]) => values.map((v) => (v == null || v < 0 ? 0 : v))

async function fetchBatch(points: [number, number][], req: WeatherRequest): Promise<ClientPointWeather[]> {
  const params = new URLSearchParams({
    latitude: points.map((p) => p[0].toFixed(2)).join(','),
    longitude: points.map((p) => p[1].toFixed(2)).join(','),
    hourly: 'wind_speed_10m,wind_gusts_10m,rain,showers,snowfall',
    wind_speed_unit: 'mph',
    precipitation_unit: 'inch',
    timezone: 'GMT',
    start_date: req.first_date,
    end_date: req.last_date,
  })
  const resp = await fetch(`${OPEN_METEO_URL}?${params}`)
  if (!resp.ok) {
    const body = await resp.json().catch(() => null)
    throw new Error(`Weather forecast unavailable (${body?.reason ?? resp.status}).`)
  }
  const data = await resp.json()
  const locations: OpenMeteoLocation[] = Array.isArray(data) ? data : [data]
  return locations.map((loc, i) => {
    const rain = clean(loc.hourly.rain)
    const showers = clean(loc.hourly.showers)
    return {
      lat: points[i][0],
      lon: points[i][1],
      wind_mph: clean(loc.hourly.wind_speed_10m),
      gust_mph: clean(loc.hourly.wind_gusts_10m),
      rain_in: rain.map((r, k) => Math.round((r + showers[k]) * 1000) / 1000),
      snow_in: clean(loc.hourly.snowfall),
    }
  })
}

export async function fetchForecasts(req: WeatherRequest): Promise<ClientPointWeather[]> {
  const batches: [number, number][][] = []
  for (let i = 0; i < req.points.length; i += BATCH_SIZE) batches.push(req.points.slice(i, i + BATCH_SIZE))
  const results: ClientPointWeather[][] = new Array(batches.length)
  let next = 0
  const worker = async () => {
    while (next < batches.length) {
      const i = next++
      results[i] = await fetchBatch(batches[i], req)
    }
  }
  await Promise.all(Array.from({ length: Math.min(PARALLEL, batches.length) }, worker))
  return results.flat()
}
