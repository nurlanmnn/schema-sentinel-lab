import { useCallback, useEffect, useRef, useState } from 'react'
import { labelOf, Skeleton } from './App'
import { call, link, NAMES, RUNTIMES, type Choice, type Detail, type Review, type Runtime, type State, type Summary } from './api'
import { FileDiff, Text } from './Diff'
import { Lines } from './Lines'
import { RolloutNote } from './RolloutNote'

const query = (id: string) => '?id=' + encodeURIComponent(id)
const EXTRA = { schema: 'Schema change', generated: 'Generated code', tests: 'Test changes', other: 'Other files' } as const

/** Seconds this change was on screen and in use. Stops after a minute without input. */
function useActiveTime(id: string) {
  const seconds = useRef(Number(localStorage.getItem('time:' + id)) || 0)
  useEffect(() => {
    let last = Date.now()
    const touch = () => { last = Date.now() }
    const events = ['pointermove', 'keydown', 'scroll', 'pointerdown'] as const
    events.forEach((name) => addEventListener(name, touch, { passive: true }))
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible' || Date.now() - last > 60_000) return
      seconds.current += 1
      localStorage.setItem('time:' + id, String(seconds.current))
    }, 1000)
    return () => { clearInterval(timer); events.forEach((name) => removeEventListener(name, touch)) }
  }, [id])
  return seconds
}

/** Round for reading, but never so far that two different test values look the same. */
function digits(values: unknown[]) {
  const numbers = [...new Set(values.filter((v) => typeof v === 'number'))]
  let precision = 6
  while (precision < 17 && new Set(numbers.map((n) => Number(n.toPrecision(precision)))).size < numbers.length) precision += 1
  return precision
}

function show(value: unknown, precision: number) {
  if (typeof value === 'number') return String(Number(value.toPrecision(precision)))
  return typeof value === 'string' ? value : JSON.stringify(value)
}

export function ChangePage({ id, next, onDecision }: { id: string; next: Summary | null; onDecision: () => void }) {
  const [change, setChange] = useState<Detail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => {
    setError(null)
    call<Detail>('change' + query(id)).then(setChange, (e: Error) => setError(e.message))
  }, [id])
  useEffect(load, [load])
  useEffect(() => { document.title = change ? `${change.case} | Schema Sentinel` : 'Schema Sentinel' }, [change])

  if (error) return <div className="blank"><h1>This change could not be opened</h1><p>{error}</p><button className="solid" onClick={load}>Try again</button></div>
  if (!change) return <Skeleton />
  return <Loaded change={change} next={next} onReview={(review) => {
    // Answers can arrive out of order. The longer history is the newer one.
    setChange((now) => now && review.history.length >= now.review.history.length ? { ...now, review } : now)
    onDecision()
  }} />
}

function Loaded({ change, next, onReview }: { change: Detail; next: Summary | null; onReview: (review: Review) => void }) {
  const time = useActiveTime(change.id)
  const [name, setName] = useState(localStorage.getItem('reviewer') ?? '')
  const decided = RUNTIMES.filter((r) => change.review.runtimes[r] && !change.review.stale)
  const [read, setRead] = useState(decided.length > 0)
  const [meaning, setMeaning] = useState(decided.length > 0)
  const [missing, setMissing] = useState<{ field: string; text: string } | null>(null)
  const board = useRef<HTMLDivElement>(null)
  const { outcome } = change.review
  const choices = change.review.stale ? {} : change.review.runtimes
  const approved = RUNTIMES.filter((r) => choices[r]?.decision === 'approve').length

  async function decide(runtime: Runtime, decision: Choice['decision'], reason: string) {
    const gap = !name.trim() ? ['reviewer', 'Enter your name before you decide.']
      : !read ? ['read', 'Tick this once you have read the complete patch.']
      : decision === 'approve' && change.meaning_flagged && !meaning ? ['meaning', 'Tick this once you have checked the new meaning.'] : null
    if (gap) {
      setMissing({ field: gap[0], text: gap[1] })
      document.getElementById(gap[0])?.focus()
      return
    }
    setMissing(null)
    onReview(await call<Review>('decision' + query(change.id), {
      runtime, decision, reason, reviewer: name, acknowledged: read, evidence: change.evidence, meaning_checked: meaning, active_seconds: time.current,
    }))
  }

  const several = change.events.length > 1
  const removed = !several && /(removed|retired)$/.test(change.events[0]?.category ?? '')
  const heading = change.title.after ?? change.case
  const size = Math.max(heading.length, change.title.before?.length ?? 0)
  const schemaLines = change.title.before ? [] : change.shared.schema.flatMap((f) => f.lines)
    .filter((l) => (l.kind === 'add' || l.kind === 'del') && l.text.trim() && !l.text.trim().startsWith('//'))
  const precision = Math.max(digits(change.samples?.rows.map((r) => r.input) ?? []), digits(change.samples?.rows.map((r) => r.value) ?? []))
  const problem = (field: string) => missing?.field === field && <small className="missing" id={field + '-help'} role="alert">{missing.text}</small>

  return (
    <div className="change" ref={board}>
      <header className="hero">
        <div className="hero-main">
          <h1 className={size > 26 ? 'tiny' : size > 16 ? 'small' : undefined}>
            {change.title.before && <><del>{change.title.before}</del>{' '}</>}
            {removed ? <del>{heading}</del> : <span>{heading}</span>}
          </h1>
          {schemaLines.length > 0 && schemaLines.length <= 6 && (
            <ul className="schema" aria-label="Changed schema lines">
              {schemaLines.map((l, i) => <li key={i} className={l.kind}><span className="hidden">{l.kind === 'del' ? 'Before: ' : 'After: '}</span><Text line={l} indent={l.text.length - l.text.trimStart().length} /></li>)}
            </ul>
          )}
          <p>
            <b>{labelOf(change.label)}.</b> {change.message ? `${change.message.split('.').pop()}${change.field_number && !several ? `, field ${change.field_number}` : ''}. ` : ''}
            {several ? `${change.events.length} changes in one edit:` : change.events[0] ? sentence(change.events[0].reason) : ''}
          </p>
          {several && (
            <ul className="changes">
              {change.events.map((e, i) => (
                <li key={i}><b>{e.title.before ? `${e.title.before} → ${e.title.after}` : e.title.after}{e.field_number ? `, field ${e.field_number}` : ''}.</b> {labelOf(e.label)}. {sentence(e.reason)}</li>
              ))}
            </ul>
          )}
          <p>{change.source === 'model' ? 'Drafted by the AI model.' : change.source === 'recipe' ? 'Drafted by a fixed recipe, not the AI model.' : 'No patch was drafted.'}</p>
        </div>
        {change.samples && (
          <table className="values">
            <caption>All three languages decoded {change.samples.field} as</caption>
            <tbody>
              {change.samples.rows.map((row, i) => (
                <tr key={i}>
                  {change.samples!.rows.some((r) => r.input !== null) && <td>{row.input !== null && `Sent ${show(row.input, precision)}`}</td>}<th scope="row">{show(row.value, precision)}</th>
                  <td><span className={row.flag ? 'flag on' : 'flag'}>{change.samples!.flag === 'speeding' ? (row.flag ? 'speeding' : 'not speeding') : row.flag ? 'in stock' : 'not in stock'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="total" data-total aria-live="polite">
          {outcome === 'approved' ? 'All 3 approved' : outcome === 'rejected' ? 'Rejected' : !change.eligible ? 'Can’t be approved' : `${approved} of 3 approved`}
        </div>
      </header>
      <Lines board={board} choices={choices} />

      <div className="rows">
        {change.review.stale && <div className="note"><b>The evidence changed after your last decision.</b> Those decisions no longer count. Review this change again.</div>}
        {change.comment_changes.map((c) => (
          <div className="note" key={c.element}>
            <b>The meaning of {c.element.split('.').pop()} changed.</b> The comment said “{c.old_comment}” Now it says “{c.new_comment}”
          </div>
        ))}
        {change.rollout && <RolloutNote rollout={change.rollout} />}
        {!change.eligible && (
          <div className="note bad">
            <b>{change.source === 'none' ? 'No patch was drafted, so this can only be rejected.' : 'This patch did not pass its checks, so it can only be rejected.'}</b>
            {change.error && <pre>{briefError(change.error)}</pre>}
          </div>
        )}
        {outcome !== 'pending' ? (
          <div className="after">
            <p><b>{outcome === 'approved' ? 'Every language is approved.' : 'One rejection rejects the whole change.'}</b> Saved on this computer. Nothing was applied or merged.</p>
            {next && <a className="solid" href={link(next.id)}>Review the next change</a>}
          </div>
        ) : (
          <form className="reviewer" onSubmit={(e) => e.preventDefault()}>
            <label className="name">Your name
              <input id="reviewer" autoComplete="name" maxLength={120} value={name} aria-invalid={missing?.field === 'reviewer'} aria-describedby="reviewer-help"
                onChange={(e) => { setName(e.target.value); localStorage.setItem('reviewer', e.target.value); setMissing(null) }} />
              {problem('reviewer')}
            </label>
            <label className="tick"><input type="checkbox" id="read" checked={read} aria-describedby="read-help" onChange={(e) => { setRead(e.target.checked); setMissing(null) }} />
              <span>I read the complete patch and its checks{problem('read')}</span></label>
            {change.meaning_flagged && change.eligible && (
              <label className="tick"><input type="checkbox" id="meaning" checked={meaning} aria-describedby="meaning-help" onChange={(e) => { setMeaning(e.target.checked); setMissing(null) }} />
                <span>I checked that the code matches the new meaning{problem('meaning')}</span></label>
            )}
          </form>
        )}

        {RUNTIMES.map((runtime) => (
          <RuntimeRow key={runtime} runtime={runtime} change={change} choice={choices[runtime]} decide={decide}
            undo={async () => onReview(await call<Review>('undo' + query(change.id), { runtime }))} />
        ))}

        <section className="rest" aria-label="Rest of the patch">
          {(Object.keys(EXTRA) as (keyof typeof EXTRA)[]).filter((k) => change.shared[k].length).map((k) => (
            <details key={k} open={k === 'schema'}>
              <summary>{EXTRA[k]} <span>{count(change.shared[k].length, 'file')}</span></summary>
              {change.shared[k].map((f) => <FileDiff key={f.path} file={f} />)}
            </details>
          ))}
          <div className="facts">
            {change.intended_behavior && <div><h2>Intended behavior</h2><p>{change.intended_behavior}</p></div>}
            {change.rationale && <div><h2>The model’s explanation</h2><p>{change.rationale}</p>{change.confidence !== null && <p>It rated its own confidence at {Math.round(change.confidence * 100)}%. That is a claim, not a test result.</p>}</div>}
            <div><h2>Shared checks</h2><p>{change.unit.state === 'passed' ? `${change.unit.passed} unit tests passed for the whole project${change.unit.skipped ? ` and ${change.unit.skipped} were skipped` : ''}.` : change.unit.state === 'failed' ? 'The project’s unit tests failed.' : 'The project’s unit tests were not reached.'}{' '}
              {change.has_log && <a href={'/api/log' + query(change.id)} target="_blank" rel="noreferrer">Open the full log</a>}</p></div>
          </div>
        </section>
      </div>
    </div>
  )
}

/** The compiler repeats itself; keep the distinct error lines. The full log has the rest. */
function briefError(text: string) {
  const lines = text.replace(/^command failed \(\d+\): /, '').split('\n').map((l) => l.replace(/ \[[^\]]+\]$/, '').trim()).filter(Boolean)
  const errors = lines.filter((l) => /error/i.test(l) && !/^\d+ Error/.test(l))
  return [...new Set(errors.length ? errors : lines)].slice(0, 3).join('\n')
}

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1) + '.'
const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function Check({ state, children }: { state: State; children: string }) {
  return (
    <li className={state}>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d={state === 'passed' ? 'M3 8.5l3.2 3.2L13 4.8' : state === 'failed' ? 'M4 4l8 8M12 4l-8 8' : 'M3.5 8h9'} /></svg>
      {children}
    </li>
  )
}

function RuntimeRow({ runtime, change, choice, decide, undo }: {
  runtime: Runtime; change: Detail; choice?: Choice
  decide: (runtime: Runtime, decision: Choice['decision'], reason: string) => Promise<void>; undo: () => Promise<void>
}) {
  const name = NAMES[runtime]
  const { files, sites, build, trip, behavior } = change.runtimes[runtime]
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const act = async (work: () => Promise<void>) => {
    setBusy(true); setError(null)
    try { await work(); return true } catch (e) { setError((e as Error).message); return false } finally { setBusy(false) }
  }
  const edited = sites.filter((s) => s.edited).length

  return (
    <section className={`language ${runtime}`} data-runtime={runtime} aria-labelledby={runtime + '-name'}>
      <div className="who">
        <h2 id={runtime + '-name'}>{name}</h2>
        <ul>
          <Check state={build}>{{ none: 'No build step', passed: 'Build passed', failed: 'Build failed', not_run: 'Build not reached' }[build]}</Check>
          <Check state={trip.state}>{trip.state === 'not_run' ? 'Round trips not reached' : `${trip.passed} of ${trip.total} round trips`}</Check>
          <Check state={behavior.state}>{behavior.state === 'not_run' ? 'Behavior not checked' : behavior.state === 'failed' ? 'Behavior check failed' : behavior.per_runtime ? `${behavior.per_runtime} of ${behavior.per_runtime} behavior checks` : 'Behavior check passed'}</Check>
        </ul>
        {sites.length > 0 && <p title={sites.map((s) => `${s.path}:${s.line}${s.edited ? ' (edited)' : ''}`).join('\n')}>{count(sites.length, 'place')} to check, {edited} edited</p>}
      </div>
      <div className="patch">
        {files.length ? files.map((f) => <FileDiff key={f.path} file={f} />)
          : <p className="untouched">{change.source === 'none' || (!change.eligible && !Object.values(change.runtimes).some((r) => r.files.length)) ? 'There is no patch to show.' : <>No handwritten {name} code had to change. {trip.state === 'passed' && 'It still ran and passed with the new schema.'}</>}</p>}
      </div>
      <div className="act">
        {choice ? (
          <>
            <strong>{choice.decision === 'approve' ? 'Approved' : 'Rejected'}</strong>
            <span>by {choice.reviewer}</span>
            {choice.reason && <q>{choice.reason}</q>}
            <button className="text" disabled={busy} onClick={() => void act(undo)}>Undo<span className="hidden"> {name} decision</span></button>
          </>
        ) : rejecting ? (
          <form onSubmit={(e) => { e.preventDefault(); void act(() => decide(runtime, 'reject', reason)).then((ok) => { if (ok) { setRejecting(false); setReason('') } }) }}>
            <label>Why reject {name}?<textarea autoFocus required maxLength={4000} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <button className="danger" disabled={busy || !reason.trim()}>{busy ? 'Saving' : `Reject ${name}`}</button>
            <button type="button" className="text" onClick={() => setRejecting(false)}>Cancel</button>
          </form>
        ) : (
          <>
            {change.eligible && <button className="solid" disabled={busy} onClick={() => void act(() => decide(runtime, 'approve', ''))}>{busy ? 'Saving' : `Approve ${name}`}</button>}
            <button className="outline" disabled={busy} onClick={() => setRejecting(true)}>Reject<span className="hidden"> {name}</span></button>
          </>
        )}
        {error && <small className="missing" role="alert">{error}</small>}
      </div>
    </section>
  )
}

