import { useState } from 'react'
import ListingState from './ListingState.jsx'
import SnapshotControls from './SnapshotControls.jsx'

export default function Chargers({ request, at, onSelectTime, onRefresh }) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const query = search.trim().toLowerCase()

  return (
    <section aria-label="Charger listing">
      <SnapshotControls at={at} effectiveTime={request.data?.at} onSelectTime={onSelectTime} />
      <ListingState title="Chargers" request={request} onRetry={onRefresh}>
        {({ chargers }) => {
          const rows = chargers.filter(charger =>
            charger.charger_id.toLowerCase().includes(query) && (!status || charger.status === status))

          return (
            <>
              <div className="listing-filters">
                <label>Search charger ID
                  <input type="search" value={search} onChange={event => setSearch(event.target.value)} />
                </label>
                <div>
                  <label htmlFor="charger-status">Status</label>
                  <select id="charger-status" value={status} onChange={event => setStatus(event.target.value)}>
                    <option value="">All statuses</option>
                    <option value="online">Online</option>
                    <option value="offline">Offline</option>
                  </select>
                </div>
              </div>
              <p role="status">{rows.length} of {chargers.length} chargers</p>
              {rows.length ? (
                <div className="listing-table" tabIndex={0} role="region" aria-label="Chargers at selected time">
                  <table aria-label="Chargers at selected time">
                    <thead><tr>
                      <th scope="col">Charger ID</th>
                      <th scope="col">Status</th>
                      <th scope="col">Last heartbeat (UTC)</th>
                      <th scope="col">First seen (UTC)</th>
                    </tr></thead>
                    <tbody>{rows.map(charger => (
                      <tr key={charger.charger_id}>
                        <th scope="row">{charger.charger_id}</th>
                        <td><span className={`status-label ${charger.status}`}>
                          {charger.status === 'online' ? 'Online' : 'Offline'}
                        </span></td>
                        <td>{charger.last_heartbeat
                          ? <time dateTime={charger.last_heartbeat}>{charger.last_heartbeat}</time>
                          : 'No heartbeat by this time'}</td>
                        <td><time dateTime={charger.first_seen}>{charger.first_seen}</time></td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              ) : <p className="notice">No chargers match these filters.</p>}
            </>
          )
        }}
      </ListingState>
    </section>
  )
}
