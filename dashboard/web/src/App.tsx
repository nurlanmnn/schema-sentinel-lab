import { useCallback, useEffect, useState } from 'react'
import { ChangePage } from './ChangePage'
import { RunPage } from './RunPage'
import { call, link, RUNTIMES, type Run, type Summary } from './api'

const LABELS: Record<string, string> = { 'safe-additive': 'Safe, additive', renaming: 'Renaming', breaking: 'Breaking', 'needs-human-review': 'Needs a person' }
export const labelOf = (label: string) => LABELS[label] ?? label.replaceAll(/[-_]/g, ' ')

/** Runs started here carry a timestamp in their folder name. */
const STAMP = /-\d{8}-\d{6}$/

type Filter = 'open' | 'decided' | 'all'
const FILTERS: [Filter, string][] = [['open', 'To review'], ['decided', 'Decided'], ['all', 'All']]

function progress(item: Summary) {
  if (item.review.outcome === 'approved') return 'Approved'
  if (item.review.outcome === 'rejected') return 'Rejected'
  if (item.review.stale) return 'Changed'
  if (!item.eligible) return 'Failed'
  return `${RUNTIMES.filter((r) => item.review.runtimes[r]).length} of 3`
}

function useRoute() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  if (hash.startsWith('#/run')) return { page: 'run' as const, id: null }
  return { page: 'change' as const, id: hash.startsWith('#/change/') ? decodeURIComponent(hash.slice(9)) : null }
}

export function App() {
  const route = useRoute()
  const [items, setItems] = useState<Summary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [run, setRun] = useState<Run | null>(null)
  const [filter, setFilter] = useState<Filter>('open')
  const [search, setSearch] = useState('')
  const [menu, setMenu] = useState(false)

  const refresh = useCallback(() => call<Summary[]>('changes').then((next) => { setItems(next); setError(null) }, (e: Error) => setError(e.message)), [])
  useEffect(() => { void refresh() }, [refresh])
  useEffect(() => { call<Run | null>('run').then(setRun, () => {}) }, [])

  const running = run?.state === 'running'
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => call<Run>('run').then((next) => {
      setRun(next)
      if (next.state !== 'running') void refresh()
    }, () => {}), 700)
    return () => clearInterval(timer)
  }, [running, refresh])
  useEffect(() => { setMenu(false); scrollTo(0, 0) }, [route.page, route.id])
  const loaded = items !== null
  useEffect(() => { document.querySelector('.changes [aria-current]')?.scrollIntoView({ block: 'nearest' }) }, [loaded, route.id])

  const suites = new Map<string, Summary[]>()
  for (const item of items ?? []) suites.set(item.suite, [...(suites.get(item.suite) ?? []), item])
  const ordered = [...suites].sort((a, b) => Math.max(...b[1].map((i) => i.finished)) - Math.max(...a[1].map((i) => i.finished)))
  const flat = ordered.flatMap(([, group]) => group)
  const id = route.id ?? flat.find((i) => i.review.outcome === 'pending')?.id ?? flat[0]?.id ?? null
  const matches = (item: Summary) =>
    (filter === 'all' || (filter === 'open') === (item.review.outcome === 'pending') || item.id === id) &&
    `${item.case} ${item.title.before ?? ''} ${item.title.after ?? ''} ${item.label} ${item.rollout?.status === 'tested' ? item.rollout.rollout : ''}`.toLowerCase().includes(search.trim().toLowerCase())
  const groups = ordered.map(([name, group]) => [name, group.filter(matches)] as const).filter(([, group]) => group.length)
  const open = flat.filter((i) => i.review.outcome === 'pending')
  const position = flat.findIndex((i) => i.id === id)
  const next = [...flat.slice(position + 1), ...flat.slice(0, Math.max(position, 0))].find((i) => i.review.outcome === 'pending') ?? null

  return (
    <div className="app">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to the change</a>
      <nav className={menu ? 'rail open' : 'rail'} aria-label="Changes">
        <div className="rail-top">
          <a className="brand" href="#/">Schema Sentinel</a>
          <button className="menu" aria-expanded={menu} aria-controls="changes" onClick={() => setMenu(!menu)}>{menu ? 'Close' : 'Changes'}</button>
        </div>
        <a className="start" href="#/run" aria-current={route.page === 'run' ? 'page' : undefined}>
          {running ? `Running, ${Math.floor(run.seconds)} s` : 'Start a run'}
        </a>
        <div className="changes" id="changes">
          <input type="search" aria-label="Search changes" placeholder="Search changes" value={search} onChange={(e) => setSearch(e.target.value)} />
          <div className="filters" role="group" aria-label="Show">
            {FILTERS.map(([key, text]) => (
              <button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>{text}{key === 'open' && items ? ` ${open.length}` : ''}</button>
            ))}
          </div>
          {items === null && !error && <div className="rail-wait" role="status">Loading changes</div>}
          {items !== null && groups.length === 0 && <p className="rail-empty">{search ? 'No change matches that search.' : filter === 'decided' ? 'Nothing decided yet.' : 'Nothing left to review.'}</p>}
          {groups.map(([name, group]) => (
            <section key={name}>
              <h2>{name === 'dashboard-runs' ? 'Started here' : name}</h2>
              <ul>
                {group.map((item) => (
                  <li key={item.id}>
                    <a href={link(item.id)} aria-current={route.page === 'change' && item.id === id ? 'page' : undefined}>
                      <strong>{item.case.replace(STAMP, '')}</strong><span>{labelOf(item.label)}{STAMP.test(item.case) && `, ran at ${new Date(item.finished * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`}</span><em>{progress(item)}</em>
                      {item.rollout && <small>Rollout: {item.rollout.status === 'tested' ? item.rollout.rollout.toLowerCase() : 'not tested'}</small>}
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </nav>
      <main id="main" tabIndex={-1}>
        {route.page === 'run' ? <RunPage run={run} onRun={setRun} />
          : error ? <div className="blank"><h1>Changes could not be loaded</h1><p>{error}</p><button className="solid" onClick={() => void refresh()}>Try again</button></div>
          : items && !id ? <div className="blank"><h1>No changes yet</h1><p>Start a run to draft and test a patch. It takes about 20 seconds, and the result appears here for review.</p><a className="solid" href="#/run">Start a run</a></div>
          : id ? <ChangePage key={id} id={id} next={next} onDecision={refresh} />
          : <Skeleton />}
      </main>
    </div>
  )
}

export function Skeleton() {
  return <div className="skeleton" role="status" aria-label="Loading the change"><div className="hero" /><div className="rows"><i /><i /><i /></div></div>
}
