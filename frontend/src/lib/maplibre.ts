import * as maplibregl from 'maplibre-gl'
// MapLibre v6 finds its worker next to its own module at runtime, which bundlers
// cannot see. Let Vite bundle the worker and hand MapLibre the resulting URL.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

maplibregl.setWorkerUrl(workerUrl)

export { maplibregl }
