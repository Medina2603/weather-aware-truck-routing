import LocalShippingOutlinedIcon from '@mui/icons-material/LocalShippingOutlined'
import { Alert, Box, LinearProgress, Paper, Stack, Typography } from '@mui/material'
import { useMutation } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { fetchPlan } from './api/client'
import type { Plan, PlanRequest } from './api/types'
import { CheckpointTable } from './components/CheckpointTable'
import { ForecastPanel } from './components/ForecastPanel'
import { MapView } from './components/MapView'
import { Recommendation } from './components/Recommendation'
import { RouteCard } from './components/RouteCard'
import { RulesInfo } from './components/RulesInfo'
import { TripForm } from './components/TripForm'
import type { HeatVariable } from './lib/heatmap'

const SIDEBAR_WIDTH = 430

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null)
  const [forecastHour, setForecastHour] = useState(0)
  const [heatVariable, setHeatVariable] = useState<HeatVariable>('risk')
  const [showHeatmap, setShowHeatmap] = useState(true)

  const planMutation = useMutation({
    mutationFn: fetchPlan,
    onSuccess: (data) => {
      setPlan(data)
      setSelectedRouteId(data.recommendation.route_id)
    },
  })

  const submit = useCallback(
    (request: PlanRequest) => {
      setForecastHour(0)
      planMutation.mutate(request)
    },
    [planMutation],
  )

  const selected = plan?.routes.find((r) => r.id === selectedRouteId) ?? null

  return (
    <Box
      sx={{
        height: '100dvh',
        display: 'flex',
        flexDirection: { xs: 'column', md: 'row' },
        bgcolor: 'background.default',
      }}
    >
      <Paper
        square
        sx={{
          width: { xs: '100%', md: SIDEBAR_WIDTH },
          flexShrink: 0,
          borderRight: { md: 1 },
          borderColor: { md: 'divider' },
          overflowY: 'auto',
          maxHeight: { xs: '55dvh', md: '100%' },
          order: { xs: 2, md: 1 },
        }}
      >
        <Stack spacing={2} sx={{ p: 2.5 }}>
          <Stack direction="row" spacing={1.25} sx={{ alignItems: 'center' }}>
            <Box className="logo">
              <LocalShippingOutlinedIcon fontSize="small" />
            </Box>
            <Box>
              <Typography variant="h6" sx={{ lineHeight: 1.15 }}>
                Weather-Aware Truck Routing
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Three routes, scored by forecast weather at the truck's ETA
              </Typography>
            </Box>
          </Stack>

          <TripForm loading={planMutation.isPending} hasPlan={plan !== null} onSubmit={submit} />

          {planMutation.isError && <Alert severity="error">{planMutation.error.message}</Alert>}

          {plan && (
            <>
              <Recommendation plan={plan} />
              <Stack spacing={1.25}>
                {[...plan.routes]
                  .sort((a, b) => a.rank - b.rank)
                  .map((r) => (
                    <RouteCard
                      key={r.id}
                      route={r}
                      selected={r.id === selectedRouteId}
                      onSelect={setSelectedRouteId}
                    />
                  ))}
              </Stack>
              {selected && <CheckpointTable route={selected} />}
            </>
          )}
          <RulesInfo />
          <Typography variant="caption" color="text.secondary">
            Routing: Valhalla truck profile (OSRM fallback) · Weather: Open-Meteo hourly forecast · Places:
            Open-Meteo, Photon · Map © OpenStreetMap contributors, © CARTO
          </Typography>
        </Stack>
      </Paper>

      <Box sx={{ position: 'relative', flex: 1, minHeight: { xs: '45dvh', md: 0 }, order: { xs: 1, md: 2 } }}>
        <MapView
          plan={plan}
          selectedRouteId={selectedRouteId}
          onSelectRoute={setSelectedRouteId}
          forecastHour={forecastHour}
          heatVariable={heatVariable}
          showHeatmap={showHeatmap}
        />
        {planMutation.isPending && (
          <LinearProgress sx={{ position: 'absolute', top: 0, left: 0, right: 0, zIndex: 2 }} />
        )}
        {!plan && !planMutation.isPending && (
          <Paper
            elevation={3}
            sx={{ position: 'absolute', top: 16, left: 16, p: 1.5, maxWidth: 320, borderRadius: 3 }}
          >
            <Typography variant="subtitle2">Plan a trip</Typography>
            <Typography variant="body2" color="text.secondary">
              Pick an origin, destination, departure time and load, then compare three routes by weather risk.
            </Typography>
          </Paper>
        )}
        {plan && (
          <Box
            sx={{
              position: 'absolute',
              left: 12,
              right: 12,
              bottom: 28,
              zIndex: 1,
              maxWidth: 820,
              mx: 'auto',
            }}
          >
            <ForecastPanel
              heatmap={plan.heatmap}
              hour={forecastHour}
              onHourChange={setForecastHour}
              variable={heatVariable}
              onVariableChange={setHeatVariable}
              visible={showHeatmap}
              onVisibleChange={setShowHeatmap}
            />
          </Box>
        )}
      </Box>
    </Box>
  )
}
