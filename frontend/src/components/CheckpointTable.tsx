import {
  Box,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tooltip,
  Typography,
} from '@mui/material'
import type { RoutePlan } from '../api/types'
import { formatTime } from '../lib/format'
import { RISK_COLOR, RISK_LABEL } from '../lib/risk'

/** Every checkpoint of the selected route with its ETA and the weather expected then. */
export function CheckpointTable({ route }: { route: RoutePlan }) {
  return (
    <Box>
      <Typography variant="subtitle2" sx={{ mb: 0.5 }}>
        Route {route.id} checkpoints ({route.checkpoints.length})
      </Typography>
      <TableContainer sx={{ maxHeight: 320, border: 1, borderColor: 'divider', borderRadius: 2 }}>
        <Table size="small" stickyHeader sx={{ '& td, & th': { px: 1, py: 0.5, fontSize: 12.5 } }}>
          <TableHead>
            <TableRow>
              <TableCell>Mile</TableCell>
              <TableCell>ETA</TableCell>
              <TableCell>Risk</TableCell>
              <TableCell align="right">Wind</TableCell>
              <TableCell align="right">Rain</TableCell>
              <TableCell align="right">Snow</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {route.checkpoints.map((cp) => (
              <TableRow key={cp.index} hover>
                <TableCell>{cp.mile.toFixed(0)}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{formatTime(cp.eta)}</TableCell>
                <TableCell>
                  <Tooltip
                    title={
                      cp.risk.drivers.length
                        ? `Driven by ${cp.risk.drivers.join(' & ')}${cp.risk.load_adjusted ? ' (load rule applied)' : ''}`
                        : 'No hazardous conditions'
                    }
                  >
                    <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', gap: 0.5 }}>
                      <Box
                        sx={{ width: 9, height: 9, borderRadius: '50%', bgcolor: RISK_COLOR[cp.risk.level] }}
                      />
                      {RISK_LABEL[cp.risk.level]}
                    </Box>
                  </Tooltip>
                </TableCell>
                <TableCell align="right">{cp.weather.wind_mph.toFixed(0)} mph</TableCell>
                <TableCell align="right">{cp.weather.rain_in_hr.toFixed(2)}</TableCell>
                <TableCell align="right">{cp.weather.snow_in_hr.toFixed(2)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography variant="caption" color="text.secondary">
        Rain and snow in inches per hour. Weather is read at the truck's ETA at each checkpoint.
      </Typography>
    </Box>
  )
}
