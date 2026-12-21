const paths = {
  Dashboard: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  Chargers: 'M3 21h13 M5 21V5a2 2 0 0 1 2-2h5a2 2 0 0 1 2 2v16 M8 7h3 M14 11h1a2 2 0 0 1 2 2v3a2 2 0 0 0 4 0V8l-3-3',
  Sessions: 'M4 6a10 10 0 1 1-1 10 M3 2v5h5 M12 7v5l4 2',
  Refresh: 'M20 10a8 8 0 0 0-14-4L3 9 M3 4v5h5 M4 14a8 8 0 0 0 14 4l3-3 M21 20v-5h-5',
  Error: 'M12 3 2 21h20z M12 9v5 M12 17v.1',
  Check: 'M5 12l5 5L20 7',
}

export default function Icon({ name }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  )
}
