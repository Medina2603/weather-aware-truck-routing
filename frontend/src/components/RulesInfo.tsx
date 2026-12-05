import ExpandMoreIcon from '@mui/icons-material/ExpandMore'
import { Accordion, AccordionDetails, AccordionSummary, Box, Typography } from '@mui/material'

export function RulesInfo() {
  return (
    <Accordion disableGutters variant="outlined" sx={{ borderRadius: 2, '&:before': { display: 'none' } }}>
      <AccordionSummary expandIcon={<ExpandMoreIcon />}>
        <Typography variant="subtitle2">How routes are scored</Typography>
      </AccordionSummary>
      <AccordionDetails sx={{ pt: 0 }}>
        <Typography variant="body2" color="text.secondary" component="div">
          <Box component="ul" sx={{ pl: 2, m: 0, '& li': { mb: 0.5 } }}>
            <li>
              Weather is forecast at each checkpoint for the hour the truck is expected there. A checkpoint
              takes the worst of its wind, rain and snow levels.
            </li>
            <li>
              Load rules: wind ≥ 55 mph is No Travel; 45–54 mph with more than 30,000 lb is No Travel; 35–44
              mph with more than 40,000 lb is Severe.
            </li>
            <li>
              Each checkpoint covers the road halfway to its neighbours, which gives the miles per level.
            </li>
            <li>
              The recommended route has the fewest No Travel, then Severe, then High miles, then the lowest
              average risk (0 Low … 4 No Travel), then the shortest drive time.
            </li>
          </Box>
        </Typography>
      </AccordionDetails>
    </Accordion>
  )
}
