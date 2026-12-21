import Icon from './Icon.jsx'

export default function ListingState({ title, request, onRetry, children }) {
  const { data, error } = request
  const name = title.toLowerCase()
  if (data?.[name]?.length) return children(data)

  return (
    <div className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>
      <span className="symbol"><Icon name={error ? 'Error' : title} /></span>
      {error ? (
        <>
          <strong>{error}</strong>
          <button onClick={onRetry}>Try again</button>
        </>
      ) : data ? (
        <>
          <strong>No {name} yet</strong>
          <p>Refresh after {name === 'chargers' ? 'charger' : 'session'} events arrive.</p>
        </>
      ) : <strong>Loading {name}…</strong>}
    </div>
  )
}
