import { useState } from 'react'

export default function SnapshotControls({ at, effectiveTime, onSelectTime }) {
  const [draft, setDraft] = useState(at?.slice(0, -1) ?? '')

  function applyTime(event) {
    event.preventDefault()
    if (draft) onSelectTime(draft + 'Z')
  }

  function showLatest() {
    setDraft('')
    onSelectTime(null)
  }

  return (
    <>
      <form className="snapshot-form" onSubmit={applyTime}>
        <label htmlFor="snapshot-time">Snapshot time (UTC)</label>
        <div className="snapshot-controls">
          <input id="snapshot-time" type="datetime-local" step="1" required
            value={draft} onChange={event => setDraft(event.target.value)} />
          <button type="submit">Apply</button>
          <button type="button" className="secondary" onClick={showLatest}>Latest</button>
        </div>
      </form>
      {effectiveTime && <p>{at ? 'Historical snapshot' : 'Latest event'} · {effectiveTime}</p>}
    </>
  )
}
