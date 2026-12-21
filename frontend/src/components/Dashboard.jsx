import ListingState from './ListingState.jsx'
import SnapshotControls from './SnapshotControls.jsx'

const energyFormat = new Intl.NumberFormat('en', {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})

function Metrics({ items }) {
  return (
    <dl className="metrics">
      {items.map(([label, value]) => (
        <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
      ))}
    </dl>
  )
}

function ChargerMetrics({ chargers }) {
  const offline = chargers.filter(charger => charger.status === 'offline')
  return (
    <>
      <Metrics items={[
        ['Known chargers', chargers.length],
        ['Online', chargers.length - offline.length],
        ['Offline', offline.length],
      ]} />
      <h3>Offline chargers</h3>
      {offline.length ? (
        <ul className="offline-list">
          {offline.map(charger => (
            <li key={charger.charger_id}>
              <strong>{charger.charger_id}</strong>
              <span>{charger.last_heartbeat ?? 'No heartbeat by this time'}</span>
            </li>
          ))}
        </ul>
      ) : <p>All known chargers are online at this snapshot.</p>}
    </>
  )
}

function SessionMetrics({ sessions }) {
  let completed = 0
  let inProgress = 0
  let missingStart = 0
  for (const session of sessions) {
    if (session.status === 'completed') completed += session.energy_wh
    if (session.status === 'in_progress') inProgress += session.energy_wh
    if (session.status === 'missing_start') missingStart += 1
  }
  return <Metrics items={[
    ['Completed energy', energyFormat.format(completed / 1000) + ' kWh'],
    ['In-progress energy', energyFormat.format(inProgress / 1000) + ' kWh'],
    ['Missing starts', missingStart],
  ]} />
}

export default function Dashboard({ chargers, sessions, at, onSelectTime, onRefresh }) {
  return (
    <div className="dashboard">
      <section>
        <h2>Charger snapshot</h2>
        <SnapshotControls at={at} effectiveTime={chargers.data?.at} onSelectTime={onSelectTime} />
        <ListingState title="Chargers" request={chargers} onRetry={onRefresh}>
          {data => <ChargerMetrics chargers={data.chargers} />}
        </ListingState>
      </section>
      <section>
        <h2>Session energy</h2>
        <p>All ingested events</p>
        <ListingState title="Sessions" request={sessions} onRetry={onRefresh}>
          {data => <SessionMetrics sessions={data.sessions} />}
        </ListingState>
      </section>
    </div>
  )
}
