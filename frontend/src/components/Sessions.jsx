import { useState } from 'react'
import ListingState from './ListingState.jsx'

const statuses = {
  completed: 'Completed',
  in_progress: 'In progress',
  missing_start: 'Missing start',
}
const wattHours = new Intl.NumberFormat('en', { maximumFractionDigits: 0 })

export default function Sessions({ request, onRefresh }) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const query = search.trim().toLowerCase()

  return (
    <section aria-label="Session listing">
      <p>All ingested events</p>
      <ListingState title="Sessions" request={request} onRetry={onRefresh}>
        {({ sessions }) => {
          const rows = sessions.filter(session =>
            (!status || session.status === status) &&
            (session.session_id.toLowerCase().includes(query) ||
              session.charger_id.toLowerCase().includes(query)))

          return (
            <>
              <div className="listing-filters">
                <label>Search session or charger ID
                  <input type="search" value={search} onChange={event => setSearch(event.target.value)} />
                </label>
                <div>
                  <label htmlFor="session-status">Status</label>
                  <select id="session-status" value={status} onChange={event => setStatus(event.target.value)}>
                    <option value="">All statuses</option>
                    {Object.entries(statuses).map(([value, label]) => (
                      <option key={value} value={value}>{label}</option>
                    ))}
                  </select>
                </div>
              </div>
              <p role="status">{rows.length} of {sessions.length} sessions</p>
              {rows.length ? (
                <div className="listing-table" tabIndex={0} role="region" aria-label="All ingested sessions">
                  <table aria-label="All ingested sessions">
                    <thead><tr>
                      <th scope="col">Session ID</th>
                      <th scope="col">Charger ID</th>
                      <th scope="col">Status</th>
                      <th scope="col" className="energy-cell">Energy (Wh)</th>
                    </tr></thead>
                    <tbody>{rows.map(session => (
                      <tr key={session.session_id}>
                        <th scope="row">{session.session_id}</th>
                        <td>{session.charger_id}</td>
                        <td><span className={`status-label ${session.status}`}>
                          {statuses[session.status]}
                        </span></td>
                        <td className="energy-cell">{session.energy_wh === null
                          ? 'Unavailable'
                          : wattHours.format(session.energy_wh)}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : <p className="notice">No sessions match these filters.</p>}
            </>
          )
        }}
      </ListingState>
    </section>
  )
}
