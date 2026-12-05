import { Box } from '@mui/material'
import {
  type GeoJSONSource,
  type ImageSource,
  type Map as MapLibreMap,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { memo, useEffect, useMemo, useRef, useState } from 'react'
import type { Checkpoint, Plan, RoutePlan } from '../api/types'
import { formatMiles, formatTime } from '../lib/format'
import { boundsOf, positionAt } from '../lib/geo'
import { type HeatVariable, heatmapCorners, renderHeatmap } from '../lib/heatmap'
import { maplibregl } from '../lib/maplibre'
import { RISK_COLOR, RISK_LABEL } from '../lib/risk'

const STYLE_URL = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json'
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

const riskColorExpr = [
  'match',
  ['get', 'level'],
  'low',
  RISK_COLOR.low,
  'moderate',
  RISK_COLOR.moderate,
  'high',
  RISK_COLOR.high,
  'severe',
  RISK_COLOR.severe,
  'no_travel',
  RISK_COLOR.no_travel,
  '#888',
] as unknown as maplibregl.ExpressionSpecification

interface Props {
  plan: Plan | null
  selectedRouteId: string | null
  onSelectRoute: (id: string) => void
  forecastHour: number
  heatVariable: HeatVariable
  showHeatmap: boolean
}

function routesGeoJSON(routes: RoutePlan[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: routes.map((r) => ({
      type: 'Feature',
      properties: { route: r.id },
      geometry: { type: 'LineString', coordinates: r.geometry.coordinates },
    })),
  }
}

function segmentsGeoJSON(routes: RoutePlan[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((r) =>
      r.risk_segments.map((s) => ({
        type: 'Feature' as const,
        properties: { route: r.id, level: s.level },
        geometry: { type: 'LineString' as const, coordinates: s.coordinates },
      })),
    ),
  }
}

function checkpointsGeoJSON(routes: RoutePlan[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((r) =>
      r.checkpoints.map((cp) => ({
        type: 'Feature' as const,
        properties: { route: r.id, index: cp.index, level: cp.risk.level },
        geometry: { type: 'Point' as const, coordinates: [cp.lon, cp.lat] },
      })),
    ),
  }
}

function checkpointPopupHtml(route: RoutePlan, cp: Checkpoint): string {
  const w = cp.weather
  const r = cp.risk
  const row = (label: string, value: string, level: string) =>
    `<tr><td>${label}</td><td>${value}</td><td><span class="lvl" style="background:${
      RISK_COLOR[level as keyof typeof RISK_COLOR]
    }"></span>${RISK_LABEL[level as keyof typeof RISK_LABEL]}</td></tr>`
  return `
    <div class="cp-popup">
      <div class="cp-head">
        <span class="badge" style="background:${RISK_COLOR[r.level]}">${RISK_LABEL[r.level]}</span>
        <b>Route ${route.id}</b> · mile ${cp.mile.toFixed(0)}
      </div>
      <div class="cp-eta">ETA ${formatTime(cp.eta)}</div>
      <table>
        ${row('Wind', `${w.wind_mph.toFixed(0)} mph <small>(gust ${w.gust_mph.toFixed(0)})</small>`, r.wind)}
        ${row('Rain', `${w.rain_in_hr.toFixed(2)} in/h`, r.rain)}
        ${row('Snow', `${w.snow_in_hr.toFixed(2)} in/h`, r.snow)}
      </table>
      ${r.load_adjusted ? '<div class="cp-note">Wind level raised by the load-weight rule.</div>' : ''}
      <div class="cp-note">Represents ${formatMiles(cp.covers_miles)} of road.</div>
    </div>`
}

function badgeElement(text: string, className: string): HTMLDivElement {
  const el = document.createElement('div')
  el.className = className
  el.textContent = text
  return el
}

function MapViewInner({
  plan,
  selectedRouteId,
  onSelectRoute,
  forecastHour,
  heatVariable,
  showHeatmap,
}: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const canvasRef = useRef<HTMLCanvasElement>(document.createElement('canvas'))
  const truckMarkers = useRef<Map<string, maplibregl.Marker>>(new Map())
  const staticMarkers = useRef<maplibregl.Marker[]>([])
  const planRef = useRef<Plan | null>(plan)
  const onSelectRef = useRef(onSelectRoute)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    planRef.current = plan
    onSelectRef.current = onSelectRoute
  }, [plan, onSelectRoute])

  // --- map initialisation (once)
  useEffect(() => {
    const map = new maplibregl.Map({
      container: container.current!,
      style: STYLE_URL,
      center: [-96, 38.5],
      zoom: 3.6,
      attributionControl: { compact: true },
    })
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right')

    map.on('load', () => {
      const firstSymbol = map.getStyle().layers.find((l) => l.type === 'symbol')?.id
      for (const id of ['routes', 'segments', 'checkpoints']) {
        map.addSource(id, { type: 'geojson', data: EMPTY })
      }
      map.addLayer(
        {
          id: 'routes-other',
          type: 'line',
          source: 'routes',
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': '#4a5a6a', 'line-width': 4, 'line-opacity': 0.45 },
        },
        firstSymbol,
      )
      map.addLayer({
        id: 'routes-hit',
        type: 'line',
        source: 'routes',
        paint: { 'line-color': '#000', 'line-width': 18, 'line-opacity': 0 },
      })
      map.addLayer({
        id: 'route-casing',
        type: 'line',
        source: 'routes',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#0b2530', 'line-width': 9, 'line-opacity': 0.9 },
        filter: ['==', ['get', 'route'], ''],
      })
      map.addLayer({
        id: 'route-risk',
        type: 'line',
        source: 'segments',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': riskColorExpr, 'line-width': 5.5 },
        filter: ['==', ['get', 'route'], ''],
      })
      map.addLayer({
        id: 'checkpoints-other',
        type: 'circle',
        source: 'checkpoints',
        paint: {
          'circle-radius': 3,
          'circle-color': riskColorExpr,
          'circle-opacity': 0.6,
          'circle-stroke-width': 1,
          'circle-stroke-color': '#fff',
          'circle-stroke-opacity': 0.6,
        },
      })
      map.addLayer({
        id: 'checkpoints-selected',
        type: 'circle',
        source: 'checkpoints',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 4.5, 9, 7.5],
          'circle-color': riskColorExpr,
          'circle-stroke-width': 2,
          'circle-stroke-color': '#fff',
        },
        filter: ['==', ['get', 'route'], ''],
      })

      map.on('click', 'checkpoints-selected', (e: MapLayerMouseEvent) => {
        const f = e.features?.[0]
        const current = planRef.current
        if (!f || !current) return
        const route = current.routes.find((r) => r.id === f.properties.route)
        const cp = route?.checkpoints[Number(f.properties.index)]
        if (!route || !cp) return
        new maplibregl.Popup({ closeButton: true, maxWidth: '280px', className: 'cp-popup-wrap' })
          .setLngLat([cp.lon, cp.lat])
          .setHTML(checkpointPopupHtml(route, cp))
          .addTo(map)
      })
      map.on('click', (e) => {
        if (map.queryRenderedFeatures(e.point, { layers: ['checkpoints-selected'] }).length) return
        const hit = map.queryRenderedFeatures(e.point, { layers: ['routes-hit'] })[0]
        if (hit) onSelectRef.current(String(hit.properties.route))
      })
      for (const layer of ['checkpoints-selected', 'routes-hit']) {
        map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
        map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
      }
      setReady(true)
    })
    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // --- new plan: data sources, markers, heatmap source, camera
  const routes = useMemo(() => plan?.routes ?? [], [plan])
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    ;(map.getSource('routes') as GeoJSONSource).setData(routesGeoJSON(routes))
    ;(map.getSource('segments') as GeoJSONSource).setData(segmentsGeoJSON(routes))
    ;(map.getSource('checkpoints') as GeoJSONSource).setData(checkpointsGeoJSON(routes))

    staticMarkers.current.forEach((m) => m.remove())
    staticMarkers.current = []
    truckMarkers.current.forEach((m) => m.remove())
    truckMarkers.current.clear()
    if (map.getLayer('heat')) map.removeLayer('heat')
    if (map.getSource('heat')) map.removeSource('heat')
    if (!plan) return

    const { origin, destination } = plan.request
    staticMarkers.current = [
      new maplibregl.Marker({ element: badgeElement('', 'pin pin-origin') }).setLngLat([
        origin.lon,
        origin.lat,
      ]),
      new maplibregl.Marker({ element: badgeElement('', 'pin pin-dest') }).setLngLat([
        destination.lon,
        destination.lat,
      ]),
    ]
    staticMarkers.current.forEach((m) => m.addTo(map))
    for (const r of routes) {
      const el = badgeElement(r.id, 'truck')
      el.title = `Route ${r.id}: truck position at the selected forecast hour`
      el.addEventListener('click', () => onSelectRef.current(r.id))
      truckMarkers.current.set(
        r.id,
        new maplibregl.Marker({ element: el }).setLngLat(r.geometry.coordinates[0]).addTo(map),
      )
    }

    const firstRouteLayer = 'routes-other'
    map.addSource('heat', {
      type: 'image',
      coordinates: heatmapCorners(plan.heatmap),
    } as maplibregl.ImageSourceSpecification)
    map.addLayer(
      {
        id: 'heat',
        type: 'raster',
        source: 'heat',
        paint: { 'raster-opacity': 0.8, 'raster-resampling': 'linear', 'raster-fade-duration': 0 },
      },
      firstRouteLayer,
    )
    map.fitBounds(boundsOf(routes), { padding: { top: 60, bottom: 210, left: 60, right: 60 }, duration: 900 })
  }, [plan, routes, ready])

  // --- selected route styling
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    const id = selectedRouteId ?? ''
    map.setFilter('routes-other', ['!=', ['get', 'route'], id])
    map.setFilter('route-casing', ['==', ['get', 'route'], id])
    map.setFilter('route-risk', ['==', ['get', 'route'], id])
    map.setFilter('checkpoints-selected', ['==', ['get', 'route'], id])
    map.setFilter('checkpoints-other', ['!=', ['get', 'route'], id])
    truckMarkers.current.forEach((m, rid) => m.getElement().classList.toggle('truck-selected', rid === id))
  }, [selectedRouteId, ready, plan])

  // --- heatmap frame (cheap: one pixel per cell, uploaded as a texture)
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready || !plan) return
    const source = map.getSource('heat') as ImageSource | undefined
    if (!source) return
    map.setLayoutProperty('heat', 'visibility', showHeatmap ? 'visible' : 'none')
    if (!showHeatmap) return
    renderHeatmap(plan.heatmap, forecastHour, heatVariable, canvasRef.current)
    source.updateImage({ image: canvasRef.current, coordinates: heatmapCorners(plan.heatmap) })
  }, [plan, forecastHour, heatVariable, showHeatmap, ready])

  // --- trucks at the selected forecast hour
  useEffect(() => {
    if (!plan) return
    const offset =
      (new Date(plan.heatmap.start).getTime() - new Date(plan.request.departure).getTime()) / 1000
    const elapsed = forecastHour * 3600 + offset
    for (const r of plan.routes) {
      const marker = truckMarkers.current.get(r.id)
      if (!marker) continue
      marker.setLngLat(positionAt(r, elapsed))
      const el = marker.getElement()
      el.classList.toggle('truck-idle', elapsed <= 0 || elapsed >= r.duration_seconds)
    }
  }, [plan, forecastHour, ready])

  return <Box ref={container} sx={{ position: 'absolute', inset: 0 }} />
}

export const MapView = memo(MapViewInner)
