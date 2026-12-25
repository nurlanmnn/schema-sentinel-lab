import { useEffect, useState } from 'react'
import { call, link, RUNTIMES, type Run } from './api'

const WORDS = { done: 'done', running: 'running', waiting: 'waiting', failed: 'stopped here' }

export function RunPage({ run, onRun }: { run: Run | null; onRun: (run: Run) => void }) {
  const [cases, setCases] = useState<string[]>([])
  const [chosen, setChosen] = useState('telemetry-units')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { document.title = 'Start a run | Schema Sentinel'; call<string[]>('cases').then(setCases, (e: Error) => setError(e.message)) }, [])
  const running = run?.state === 'running'

  async function start() {
    setBusy(true); setError(null)
    try { onRun(await call<Run>('run', { case: chosen })) } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  const done = run ? run.stages.filter((s) => s.state === 'done').length : 0

  return (
    <div className="run">
      <header className="hero">
        <div className="hero-main">
          <h1>{run ? run.case : 'Start a run'}</h1>
          <p>{!run ? 'Pick a change. The tool finds the affected code, drafts a patch, then builds and tests it in all three languages.'
            : running ? `Running for ${Math.floor(run.seconds)} seconds.`
            : run.state === 'passed' ? `Finished in ${Math.round(run.seconds)} seconds. The patch is ready for your review.`
            : `Stopped after ${Math.round(run.seconds)} seconds.`}</p>
          {run?.state === 'passed' && <a className="go" href={link(run.id)}>Review the patch</a>}
        </div>
        {run && (
          <div className="route">
            <div className="route-lines" aria-hidden="true" style={{ ['--done' as string]: Math.max(0, done - (done === run.stages.length ? 1 : 0.5)) / (run.stages.length - 1) }}>
              {RUNTIMES.map((r) => <i key={r} className={r} />)}
            </div>
            <ol>{run.stages.map((s) => <li key={s.key} className={s.state} aria-current={s.state === 'running' ? 'step' : undefined}><b>{s.label}</b><span>{WORDS[s.state]}</span></li>)}</ol>
          </div>
        )}
      </header>
      <div className="rows">
        {run?.state === 'failed' && run.error && <div className="note bad" role="alert"><b>The run did not finish.</b><pre>{run.error}</pre></div>}
        <form className="starter" onSubmit={(e) => { e.preventDefault(); void start() }}>
          <label htmlFor="case">Change to run</label>
          <div>
            <select id="case" value={chosen} disabled={running || !cases.length} onChange={(e) => setChosen(e.target.value)}>
              {cases.map((c) => <option key={c}>{c}</option>)}
            </select>
            <button className="solid" disabled={running || busy || !cases.length}>{running ? 'Running' : busy ? 'Starting' : run ? 'Run this change' : 'Start the run'}</button>
          </div>
          {error && <small className="missing" role="alert">{error}</small>}
          <p>These runs use fixed recipes, not the AI model. One runs at a time, usually for 10 to 20 seconds.</p>
        </form>
      </div>
    </div>
  )
}
