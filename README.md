# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route based on **weather**, **load weight** and **travel time**.

- **Live app:** https://weather-aware-truck-routing-cn2f.onrender.com (free Render instance: the first request after it has been idle can take about a minute while it wakes up)
- **Walkthrough (Loom):** https://www.loom.com/share/b5ae2fabc94747349c0b7f89d68d2b31

Enter an origin, a destination, a departure time and the load weight. The app finds three routes, checks the forecast at regular checkpoints at the time the truck is expected to reach each one, scores every checkpoint with the risk and load rules, and recommends a route. The map shows the routes, checkpoints (risk, ETA, weather), each route's summary, and a weather heatmap of the corridor with a 0–48 h forecast slider.

## How it works

```
Browser (React + MUI + MapLibre)
   │  POST /api/plan/   { origin, destination, departure, load_lb, interval_miles }
   ▼
Django + DRF
   ├─ routes      Valhalla (truck profile, gross weight) → OSRM fallback
   ├─ checkpoints every 10 / 25 / 50 mi along each route, with the ETA at each one
   ├─ weather     Open-Meteo hourly forecast, one batched call for checkpoints + corridor grid
   ├─ risk        thresholds + load rules per checkpoint, miles per level per route
   ├─ ranking     No Travel → Severe → High miles → average risk → drive time
   └─ heatmap     corridor grid × 49 hours (departure +0 … +48 h), risk computed per cell and hour
```

Every response is computed on the server, so the rules live in one place (`backend/routing/domain/`). The frontend only draws the result. Moving the forecast slider never calls the API.

### 1. Three route options
`routing/services/routing_provider.py`, `routing/services/alternatives.py`

- **Valhalla** (public FOSSGIS server) with the `truck` costing model, so truck restrictions apply. The gross vehicle weight is sent to it: 35,000 lb tare plus the load.
- Routing engines only return alternatives when they find good ones, and for long trips they often return one or two. To always offer three routes, the app also asks for routes through a **detour point** on each side of the straight origin–destination line, at 15% and then 30% of its length. A candidate is kept only if **less than 80% of it overlaps** a route already chosen and it is **at most 60% slower** than the fastest one.
- If Valhalla fails, **OSRM** is used. The public Valhalla server rejects multi-stop requests over 1,500 km, so long detours also go to OSRM. OSRM only has a car profile, so its segment times are capped at **65 mph** for a truck. These routes are labelled in the UI.

### 2. Checkpoints and ETAs
`routing/domain/checkpoints.py`, `routing/domain/route.py`

- There is a checkpoint at the origin, then every *N* miles (10, 25 or 50, chosen in the UI), and one at the destination.
- The ETA comes from the routing engine's own timing, not from an average speed. Each maneuver's time (Valhalla), or each segment's time (OSRM), is spread over the polyline's vertices by distance. A checkpoint's ETA is then interpolated from those times, so slow urban stretches and fast interstates are both reflected.

### 3. Weather at the ETA
`routing/services/weather.py`

- **Open-Meteo** hourly forecast, requested in the rules' units: wind in mph, rain and snowfall in inches.
- **Wind** is the sustained 10 m wind speed. Gusts are shown but not scored. It is interpolated linearly between the two hours around the ETA.
- **Rain** is liquid precipitation (`rain + showers`), so the snow's water equivalent is not counted twice. **Snow** is `snowfall`. Both are amounts over the preceding hour, so the hour that contains the ETA gives the rate in in/h.
- **Quota fallback:** Open-Meteo's free tier is limited per IP address, and cloud hosts share outgoing IPs with many other apps, so the server can be refused (HTTP 429) while each visitor still has quota. In that case `/api/plan/` answers `409` with the exact points and days it needs. The browser fetches them from Open-Meteo and sends the plan again with the forecasts attached. The risk rules still run on the server, and forecasts sent by a client are used only for that request, never written to the shared cache.
- All checkpoints and heatmap cells are fetched in batched multi-location requests (up to 100 locations per call, run in parallel). Locations are snapped to a 0.05° grid (about 3.5 mi), which is finer than the weather models but lets nearby points and repeated requests share one cached forecast.

### 4. Risk rules
`routing/domain/risk.py`

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/h | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/h | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

- **Boundaries:** each band includes its lower bound (0.25 in/h of rain is High, 35 mph is High). Severe rain and snow include their upper bound, because the brief defines No Travel as *strictly greater than* 1.00 / 3.0.
- **Load rules** apply to wind: ≥55 mph is No Travel for any load; 45–54 mph with more than 30,000 lb is No Travel; 35–44 mph with more than 40,000 lb is Severe. Checkpoints raised by a load rule are flagged in the UI.
- A checkpoint's level is the **worst** of wind (after the load rules), rain and snow.

### 5. Route summary and recommendation
`routing/domain/scoring.py`

- **Miles per level:** each checkpoint stands for the road from halfway to the previous checkpoint to halfway to the next one. These stretches add up to exactly the route length.
- **Average risk:** a distance-weighted mean of the level scores, from 0 (Low) to 4 (No Travel).
- **Ranking**, compared in this order:
  1. fewest **No Travel** miles
  2. fewest **Severe** miles
  3. fewest **High** miles
  4. lowest **average risk** (2 decimals)
  5. shortest **drive time**

  The brief's list starts at Severe. No Travel is compared first because it is worse than Severe, and a route with any No Travel stretch should never beat one without. The UI explains the result by naming the first criterion that separates the winner from each other route. If even the best route has Severe or No Travel miles, it shows a warning to delay departure.

### 6. Corridor heatmap and forecast slider
`routing/services/corridor.py`, `frontend/src/lib/heatmap.ts`

- A lat/lon grid covers the routes' bounding box. Only cells near a route are kept, and the cell size grows with the trip so there are at most 150 cells.
- The API returns 49 hourly frames (departure hour +0 … +48 h): risk level, wind, rain and snow for every cell. The risk includes the load rules.
- The frontend draws a frame as a tiny image with **one pixel per cell**. MapLibre uploads it as a texture and smooths it on the GPU (`raster-resampling: linear`). Moving the slider redraws about 150 pixels, so the animation stays smooth even on long trips.
- The heatmap can show **risk, wind, rain or snow**. The colour scales use the same thresholds as the risk table, so colours always mean the same thing. Truck markers show where each truck would be at the selected hour.

## Performance

- **Server cache** (Django cache API): routes are cached for 6 h per trip and weight class, forecasts for 1 h per location and day window, place searches for 24 h. Changing the checkpoint interval re-uses the cached routes, so only new weather is fetched. Set `REDIS_URL` to use Redis; otherwise an in-process cache is used.
- **Payload:** route polylines are simplified (Ramer–Douglas–Peucker, about 90 m tolerance) and responses are gzipped. A 1,000-mile plan is about 40–80 KB over the wire.
- **Map:** all routes, risk segments and checkpoints go into three GeoJSON sources. Selecting a route only changes layer filters. The heatmap is one raster texture.
- The plan endpoint is rate-limited (30 requests/min per IP) to protect the free API quotas.

## Project layout

```
backend/                     Django 5 + DRF (Python 3.12, managed with uv)
  config/                    settings, urls (serves the built frontend in production)
  routing/domain/            pure logic, no I/O: risk, checkpoints, scoring, geometry
  routing/services/          third-party APIs, route alternatives, corridor grid, planner
  routing/tests/             pytest: thresholds, load rules, ETAs, ranking, API
frontend/                    React 19 + TypeScript + Vite + MUI + MapLibre GL
  src/api/                   typed API client
  src/components/            form, route cards, checkpoint table, map, forecast panel
  src/lib/                   heatmap renderer, risk colours, formatting
Dockerfile                   one image: builds the frontend, serves it and the API with gunicorn
```

## Running locally

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 20 or newer. No API keys are needed.

```bash
# API on :8000
cd backend
uv sync
uv run python manage.py runserver

# Frontend on :5173 (proxies /api to :8000)
cd frontend
npm install
npm run dev
```

Tests and linting:

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm run typecheck && npm run lint
```

Production image:

```bash
docker build -t truck-routing .
docker run -p 8000:8000 -e DJANGO_SECRET_KEY=change-me -e DJANGO_ALLOWED_HOSTS=localhost truck-routing
```

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev key (only with `DJANGO_DEBUG=1`) | required in production |
| `DJANGO_DEBUG` | `1` (`0` in the Docker image) | |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | comma-separated |
| `REDIS_URL` | — | use Redis instead of the in-process cache |
| `OPEN_METEO_API_KEY` | — | Open-Meteo commercial key, for higher quotas |
| `VALHALLA_URL`, `OSRM_URL`, `PHOTON_URL`, `OPEN_METEO_URL` | public servers | point to self-hosted instances |
| `PLAN_RATE_LIMIT` | `30/min` | DRF throttle for `/api/plan/` |

## API

`POST /api/plan/`

```json
{
  "origin": { "lat": 41.8781, "lon": -87.6298, "label": "Chicago" },
  "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver" },
  "departure": "2026-12-05T08:00:00-06:00",
  "load_lb": 42000,
  "interval_miles": 25
}
```

The response contains `routes[]` (geometry with elapsed time per vertex, risk-coloured segments, checkpoints with ETA, weather and per-condition levels, miles per level, average risk, rank), `recommendation` (`route_id`, the deciding criterion against each other route, and a warning if needed) and `heatmap` (grid and 49 hourly frames).

`GET /api/geocode/?q=denver` searches places (Open-Meteo geocoder, with Photon / OpenStreetMap as a fallback for addresses). `GET /api/health/` is a liveness check.

Validation: departure from 1 h in the past up to 7 days ahead (the forecast range), load from 0 to 80,000 lb, interval of 10, 25 or 50 miles.

## Assumptions and limitations

- Weather comes from forecasts, so its accuracy drops with lead time. Departures are limited to the next 7 days.
- Drive times have no driver breaks or hours-of-service rest; the ETA is driving time only.
- Sustained wind is scored, not gusts (the brief gives one wind figure; sustained wind is the standard measure). Gusts are shown for context.
- The free public services have fair-use limits. Open-Meteo allows about 600 locations per minute and 10,000 per day; a 1,000-mile plan at 10-mile checkpoints uses about 450. Caching absorbs repeat requests, and `OPEN_METEO_API_KEY` or self-hosted routing remove the limits.
- Routing covers wherever the OpenStreetMap-based engines have roads; the app was tested on US trips.
