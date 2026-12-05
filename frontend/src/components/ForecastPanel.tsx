import PauseRoundedIcon from '@mui/icons-material/PauseRounded'
import PlayArrowRoundedIcon from '@mui/icons-material/PlayArrowRounded'
import {
  Box,
  FormControlLabel,
  IconButton,
  Paper,
  Slider,
  Stack,
  Switch,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material'
import { useEffect, useState } from 'react'
import type { Heatmap } from '../api/types'
import { formatTimeLong } from '../lib/format'
import { HEAT_VARIABLES, type HeatVariable } from '../lib/heatmap'
import { RISK_COLOR, RISK_KEYS, RISK_LABEL } from '../lib/risk'

const MAX_HOUR = 48
const MARKS = [0, 12, 24, 36, 48].map((h) => ({ value: h, label: `+${h}h` }))

/** Legend labels written as in the brief's threshold table. */
const LEGEND: Record<HeatVariable, string[]> = {
  risk: RISK_KEYS.map((k) => RISK_LABEL[k]),
  wind: ['<25 mph', '25–34', '35–44', '45–54', '≥55 mph'],
  rain: ['<0.10 in/h', '0.10–0.25', '0.25–0.50', '0.50–1.00', '>1.00'],
  snow: ['<0.5 in/h', '0.5–1.0', '1.0–2.0', '2.0–3.0', '>3.0'],
}

interface Props {
  heatmap: Heatmap
  hour: number
  onHourChange: (hour: number) => void
  variable: HeatVariable
  onVariableChange: (v: HeatVariable) => void
  visible: boolean
  onVisibleChange: (v: boolean) => void
}

export function ForecastPanel({
  heatmap,
  hour,
  onHourChange,
  variable,
  onVariableChange,
  visible,
  onVisibleChange,
}: Props) {
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!playing) return
    const timer = window.setInterval(() => {
      onHourChange(hour >= MAX_HOUR ? 0 : hour + 1)
    }, 350)
    return () => window.clearInterval(timer)
  }, [playing, hour, onHourChange])

  const time = heatmap.hours[Math.min(hour, heatmap.hours.length - 1)]?.time ?? heatmap.start

  return (
    <Paper
      elevation={3}
      sx={{
        px: 2,
        pt: 1.25,
        pb: 0.5,
        borderRadius: 3,
        bgcolor: 'rgba(255,255,255,0.96)',
        backdropFilter: 'blur(6px)',
      }}
    >
      <Stack direction="row" spacing={1.5} useFlexGap sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
        <IconButton
          size="small"
          color="primary"
          onClick={() => setPlaying((p) => !p)}
          aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
          sx={{ bgcolor: 'primary.main', color: '#fff', '&:hover': { bgcolor: 'primary.dark' } }}
        >
          {playing ? <PauseRoundedIcon /> : <PlayArrowRoundedIcon />}
        </IconButton>
        <Box sx={{ minWidth: 190 }}>
          <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.2 }}>
            Corridor forecast · departure +{hour} h
          </Typography>
          <Typography variant="subtitle2" sx={{ lineHeight: 1.3 }}>
            {formatTimeLong(time)}
          </Typography>
        </Box>
        <Box sx={{ flex: 1 }} />
        <ToggleButtonGroup
          size="small"
          exclusive
          value={variable}
          onChange={(_, v) => v && onVariableChange(v)}
          aria-label="Heatmap variable"
        >
          {HEAT_VARIABLES.map((v) => (
            <ToggleButton key={v.key} value={v.key} sx={{ px: 1.25, py: 0.25 }}>
              {v.label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        <FormControlLabel
          sx={{ mr: 0 }}
          control={
            <Switch size="small" checked={visible} onChange={(e) => onVisibleChange(e.target.checked)} />
          }
          label={<Typography variant="caption">Heatmap</Typography>}
        />
      </Stack>

      <Box sx={{ px: 1 }}>
        <Slider
          value={hour}
          min={0}
          max={MAX_HOUR}
          step={1}
          marks={MARKS}
          onChange={(_, v) => {
            setPlaying(false)
            onHourChange(v as number)
          }}
          valueLabelDisplay="auto"
          valueLabelFormat={(v) => `+${v} h`}
          aria-label="Forecast hour after departure"
          size="small"
        />
      </Box>

      <Stack direction="row" spacing={0.5} sx={{ pb: 0.75 }}>
        {LEGEND[variable].map((label, i) => (
          <Box key={label} sx={{ flex: 1, minWidth: 0 }}>
            <Box sx={{ height: 6, borderRadius: 3, bgcolor: RISK_COLOR[RISK_KEYS[i]] }} />
            <Typography variant="caption" color="text.secondary" noWrap component="div" sx={{ fontSize: 11 }}>
              {label}
            </Typography>
          </Box>
        ))}
      </Stack>
    </Paper>
  )
}
