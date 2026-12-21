import { useEffect, useState } from 'react'
import { getChargers, getSessions } from './api.js'
import Icon from './components/Icon.jsx'
import Dashboard from './components/Dashboard.jsx'
import Chargers from './components/Chargers.jsx'
import Sessions from './components/Sessions.jsx'

const pages = ['Dashboard', 'Chargers', 'Sessions']

function currentPage() {
  return pages.find(page => location.hash === '#' + page.toLowerCase()) ?? 'Dashboard'
}

function useListing(load, revision, at) {
  const [request, setRequest] = useState({})

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    load(signal, at)
      .then(data => {
        if (!signal.aborted) setRequest({ data, revision, at })
      })
      .catch(error => {
        if (signal.aborted) return
        const message = error instanceof TypeError
          ? 'Cannot reach the API. Check the server and API address.'
          : error.message
        setRequest({ error: message, revision, at })
      })
    return () => controller.abort()
  }, [load, revision, at])

  return request.revision === revision && request.at === at ? request : {}
}

export default function App() {
  const [page, setPage] = useState(currentPage)
  const [revision, setRevision] = useState(0)
  const [at, setAt] = useState(null)
  const [snapshotRevision, setSnapshotRevision] = useState(0)
  const chargers = useListing(getChargers, revision + snapshotRevision, at)
  const sessions = useListing(getSessions, revision)
  const refresh = () => setRevision(value => value + 1)
  function selectTime(time) {
    setAt(time)
    setSnapshotRevision(value => value + 1)
  }

  useEffect(() => {
    const navigate = () => setPage(currentPage())
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
            <rect width="36" height="36" rx="10" fill="#58e3c0" />
            <path d="M20 5 8 20h9l-2 11 13-16h-9z" fill="#10243d" />
          </svg>
          Charger Monitor
        </div>
        <nav aria-label="Main">
          {pages.map(item => (
            <a key={item} href={'#' + item.toLowerCase()}
              aria-current={page === item ? 'page' : undefined}>
              <Icon name={item} />{item}
            </a>
          ))}
        </nav>
      </aside>
      <main>
        <header>
          <h1>{page}</h1>
          <button onClick={refresh}><Icon name="Refresh" />Refresh</button>
        </header>
        {page === 'Dashboard' ? (
          <Dashboard chargers={chargers} sessions={sessions} at={at}
            onSelectTime={selectTime} onRefresh={refresh} />
        ) : page === 'Chargers' ? (
          <Chargers request={chargers} at={at} onSelectTime={selectTime} onRefresh={refresh} />
        ) : (
          <Sessions request={sessions} onRefresh={refresh} />
        )}
      </main>
    </div>
  )
}
