import { Box, Card, CardActionArea, Chip, Stack, Typography } from '@mui/material'
import type { RoutePlan } from '../api/types'
import { formatDuration, formatMiles, formatTime } from '../lib/format'
import { RISK_COLOR, RISK_LABEL } from '../lib/risk'
import { RiskBar } from './RiskBar'

interface Props {
  route: RoutePlan
  selected: boolean
  onSelect: (id: string) => void
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.3 }}>
        {label}
      </Typography>
      <Typography variant="body2" noWrap sx={{ fontWeight: 600 }}>
        {value}
      </Typography>
    </Box>
  )
}

export function RouteCard({ route, selected, onSelect }: Props) {
  const m = route.risk.miles_by_level
  const flagged = (['no_travel', 'severe', 'high'] as const).filter((k) => m[k] > 0)
  return (
    <Card
      variant="outlined"
      sx={{
        borderWidth: 2,
        borderColor: selected ? 'primary.main' : 'divider',
        transition: 'border-color 120ms',
      }}
    >
      <CardActionArea onClick={() => onSelect(route.id)} sx={{ p: 1.5 }} aria-pressed={selected}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 0.5 }}>
          <Box className="route-letter">{route.id}</Box>
          <Typography variant="subtitle2" noWrap sx={{ flex: 1, minWidth: 0 }}>
            {route.via.length ? `via ${route.via.join(', ')}` : route.name}
          </Typography>
          {route.recommended && <Chip size="small" color="success" label="Recommended" />}
        </Stack>

        <Box sx={{ display: 'grid', gridTemplateColumns: '1.1fr 0.9fr 1.2fr', gap: 1, my: 1 }}>
          <Stat label="Drive time" value={formatDuration(route.duration_seconds)} />
          <Stat label="Distance" value={formatMiles(route.distance_miles)} />
          <Stat label="Arrival" value={formatTime(route.arrival)} />
        </Box>

        <RiskBar miles={m} />

        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap', mt: 1 }} useFlexGap>
          <Typography variant="caption" color="text.secondary">
            Worst:{' '}
            <Box component="span" sx={{ color: RISK_COLOR[route.risk.max_level], fontWeight: 700 }}>
              {RISK_LABEL[route.risk.max_level]}
            </Box>
          </Typography>
          <Typography variant="caption" color="text.secondary">
            · Avg risk {route.risk.average.toFixed(2)} / 4
          </Typography>
          {flagged.map((k) => (
            <Typography key={k} variant="caption" sx={{ color: RISK_COLOR[k], fontWeight: 600 }}>
              · {formatMiles(m[k])} {RISK_LABEL[k]}
            </Typography>
          ))}
        </Stack>
        {route.provider === 'osrm' && (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>
            Detour from OSRM (car network, times capped at 65 mph for trucks)
          </Typography>
        )}
      </CardActionArea>
    </Card>
  )
}
