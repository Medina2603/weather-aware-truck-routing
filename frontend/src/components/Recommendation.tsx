import { Alert, AlertTitle } from '@mui/material'
import type { Plan } from '../api/types'

export function Recommendation({ plan }: { plan: Plan }) {
  const { route_id, reasons, warning } = plan.recommendation
  const why = reasons
    .filter((r) => r.criterion)
    .map((r) => `${r.criterion} than ${r.versus}`)
    .join('; ')
  return (
    <Alert severity={warning ? 'warning' : 'success'} variant="outlined" sx={{ bgcolor: 'background.paper' }}>
      <AlertTitle sx={{ mb: 0.25 }}>Take Route {route_id}</AlertTitle>
      {why ? `It has ${why}.` : 'All routes score the same.'}
      {warning && <div style={{ marginTop: 4, fontWeight: 600 }}>{warning}</div>}
    </Alert>
  )
}
