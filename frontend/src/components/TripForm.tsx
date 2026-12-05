import SwapVertIcon from '@mui/icons-material/SwapVert'
import {
  Box,
  Button,
  Chip,
  CircularProgress,
  IconButton,
  InputAdornment,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from '@mui/material'
import { type FormEvent, useState } from 'react'
import type { Place, PlanRequest } from '../api/types'
import { nextFullHour, toLocalInputValue } from '../lib/format'
import { PlaceAutocomplete } from './PlaceAutocomplete'

const EXAMPLES: { label: string; origin: Place; destination: Place }[] = [
  {
    label: 'Chicago → Denver',
    origin: { label: 'Chicago, Illinois, United States', lat: 41.8781, lon: -87.6298 },
    destination: { label: 'Denver, Colorado, United States', lat: 39.7392, lon: -104.9903 },
  },
  {
    label: 'Seattle → Salt Lake City',
    origin: { label: 'Seattle, Washington, United States', lat: 47.6062, lon: -122.3321 },
    destination: { label: 'Salt Lake City, Utah, United States', lat: 40.7608, lon: -111.891 },
  },
  {
    label: 'Dallas → Atlanta',
    origin: { label: 'Dallas, Texas, United States', lat: 32.7767, lon: -96.797 },
    destination: { label: 'Atlanta, Georgia, United States', lat: 33.749, lon: -84.388 },
  },
]

const INTERVALS = [10, 25, 50] as const
type Interval = (typeof INTERVALS)[number]

interface Props {
  loading: boolean
  hasPlan: boolean
  onSubmit: (request: PlanRequest) => void
}

export function TripForm({ loading, hasPlan, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(EXAMPLES[0].origin)
  const [destination, setDestination] = useState<Place | null>(EXAMPLES[0].destination)
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextFullHour()))
  const [load, setLoad] = useState('42000')
  const [interval, setInterval] = useState<Interval>(25)

  const loadNumber = Number(load)
  const loadError = load === '' || Number.isNaN(loadNumber) || loadNumber < 0 || loadNumber > 80000
  const departureDate = new Date(departure)
  const departureError = Number.isNaN(departureDate.getTime())
  const canSubmit = origin && destination && !loadError && !departureError && !loading

  const build = (overrides: Partial<PlanRequest> = {}): PlanRequest | null => {
    if (!origin || !destination || loadError || departureError) return null
    return {
      origin,
      destination,
      departure: departureDate.toISOString(),
      load_lb: loadNumber,
      interval_miles: interval,
      ...overrides,
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const request = build()
    if (request) onSubmit(request)
  }

  const changeInterval = (value: Interval | null) => {
    if (!value) return
    setInterval(value)
    // Routes are cached server-side, so re-sampling at a new interval is quick.
    const request = hasPlan ? build({ interval_miles: value }) : null
    if (request) onSubmit(request)
  }

  return (
    <Box component="form" onSubmit={submit} noValidate>
      <Stack spacing={1.5}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <Stack spacing={1.5} sx={{ flex: 1, minWidth: 0 }}>
            <PlaceAutocomplete
              key={`o-${origin?.label}`}
              label="Origin"
              value={origin}
              onChange={setOrigin}
              iconColor="#2e9d57"
            />
            <PlaceAutocomplete
              key={`d-${destination?.label}`}
              label="Destination"
              value={destination}
              onChange={setDestination}
              iconColor="#d32f2f"
            />
          </Stack>
          <Tooltip title="Swap origin and destination">
            <IconButton
              aria-label="Swap origin and destination"
              onClick={() => {
                setOrigin(destination)
                setDestination(origin)
              }}
            >
              <SwapVertIcon />
            </IconButton>
          </Tooltip>
        </Stack>

        <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: 'wrap' }}>
          {EXAMPLES.map((ex) => (
            <Chip
              key={ex.label}
              size="small"
              variant="outlined"
              label={ex.label}
              onClick={() => {
                setOrigin(ex.origin)
                setDestination(ex.destination)
              }}
            />
          ))}
        </Stack>

        <Stack direction="row" spacing={1.5}>
          <TextField
            label="Departure"
            type="datetime-local"
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
            error={departureError}
            slotProps={{ inputLabel: { shrink: true } }}
            sx={{ flex: 1.35 }}
          />
          <TextField
            label="Load weight"
            type="number"
            value={load}
            onChange={(e) => setLoad(e.target.value)}
            error={loadError}
            slotProps={{
              htmlInput: { min: 0, max: 80000, step: 1000 },
              input: { endAdornment: <InputAdornment position="end">lb</InputAdornment> },
            }}
            sx={{ flex: 1 }}
          />
        </Stack>

        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', justifyContent: 'space-between' }}>
          <Box>
            <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.2 }}>
              Weather checkpoint every
            </Typography>
          </Box>
          <ToggleButtonGroup
            size="small"
            exclusive
            value={interval}
            onChange={(_, v) => changeInterval(v)}
            aria-label="Checkpoint interval"
          >
            {INTERVALS.map((i) => (
              <ToggleButton key={i} value={i} sx={{ px: 1.5, py: 0.4 }}>
                {i} mi
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Stack>

        <Button
          type="submit"
          variant="contained"
          size="large"
          disabled={!canSubmit}
          startIcon={loading ? <CircularProgress size={18} color="inherit" /> : null}
        >
          {loading ? 'Planning routes…' : 'Find safest route'}
        </Button>
      </Stack>
    </Box>
  )
}
