import { Box, Tooltip } from '@mui/material'
import type { RiskKey } from '../api/types'
import { formatMiles } from '../lib/format'
import { RISK_COLOR, RISK_KEYS, RISK_LABEL } from '../lib/risk'

/** Stacked bar of miles per risk level. */
export function RiskBar({ miles, height = 8 }: { miles: Record<RiskKey, number>; height?: number }) {
  const total = RISK_KEYS.reduce((sum, k) => sum + miles[k], 0) || 1
  return (
    <Box sx={{ display: 'flex', height, borderRadius: height, overflow: 'hidden', bgcolor: 'grey.200' }}>
      {RISK_KEYS.filter((k) => miles[k] > 0).map((k) => (
        <Tooltip key={k} title={`${RISK_LABEL[k]}: ${formatMiles(miles[k])}`}>
          <Box sx={{ width: `${(miles[k] / total) * 100}%`, bgcolor: RISK_COLOR[k] }} />
        </Tooltip>
      ))}
    </Box>
  )
}
