const baseUrl = import.meta.env.API_URL.replace(/\/+$/, '')

async function getListing(resource, signal, at) {
  const url = new URL(`${baseUrl}/${resource}`)
  if (at != null) url.searchParams.set('at', at)

  const response = await fetch(url, { signal })
  if (!response.ok) {
    throw new Error(`Could not load ${resource} (HTTP ${response.status}).`)
  }
  const data = await response.json()
  if (!Array.isArray(data?.[resource])) {
    throw new Error(`Unexpected response for ${resource}.`)
  }
  return data
}

export function getChargers(signal, at) {
  return getListing('chargers', signal, at)
}

export function getSessions(signal) {
  return getListing('sessions', signal)
}
