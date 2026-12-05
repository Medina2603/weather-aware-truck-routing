import PlaceIcon from '@mui/icons-material/Place'
import { Autocomplete, Box, InputAdornment, TextField, Typography } from '@mui/material'
import { useEffect, useState } from 'react'
import { searchPlaces } from '../api/client'
import type { Place } from '../api/types'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  iconColor: string
}

/**
 * Place search with debounced requests; stale responses are aborted.
 * The parent remounts it (via `key`) when the value is set from outside.
 */
export function PlaceAutocomplete({ label, value, onChange, iconColor }: Props) {
  const [input, setInput] = useState(value?.label ?? '')
  const [results, setResults] = useState<Place[]>([])
  const [loading, setLoading] = useState(false)

  const query = input.trim()
  const searching = query.length >= 3 && query !== value?.label
  const options = searching ? results : value ? [value] : []

  useEffect(() => {
    if (!searching) return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      setLoading(true)
      try {
        setResults(await searchPlaces(query, controller.signal))
      } catch {
        if (!controller.signal.aborted) setResults([])
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }, 300)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [query, searching])

  return (
    <Autocomplete
      value={value}
      inputValue={input}
      options={options}
      loading={loading}
      filterOptions={(x) => x}
      getOptionLabel={(o) => o.label}
      isOptionEqualToValue={(a, b) => a.lat === b.lat && a.lon === b.lon}
      noOptionsText={input.trim().length < 3 ? 'Type at least 3 characters' : 'No places found'}
      onInputChange={(_, v) => setInput(v)}
      onChange={(_, v) => onChange(v)}
      renderOption={(props, option) => {
        const { key, ...rest } = props as typeof props & { key: string }
        const [name, ...rest2] = option.label.split(', ')
        return (
          <Box component="li" key={key} {...rest} sx={{ display: 'block !important' }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>
              {name}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {rest2.join(', ')}
            </Typography>
          </Box>
        )
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          slotProps={{
            ...params.slotProps,
            input: {
              ...params.slotProps.input,
              startAdornment: (
                <InputAdornment position="start">
                  <PlaceIcon fontSize="small" sx={{ color: iconColor }} />
                </InputAdornment>
              ),
            },
          }}
        />
      )}
    />
  )
}
