import { NAMES, RUNTIMES, type Order, type Rollout } from './api'

const ADVICE: Record<Order, [string, string]> = {
  'Readers first': ['Update readers first', 'Update every service that reads these messages before any service sends the new kind.'],
  'Senders first': ['Update senders first', 'Update every service that sends these messages before any service reads them with the new code.'],
  'Not gradually': ['Don’t run old and new services together', 'Update everything at once with no old messages waiting, or add a new field and move over in steps.'],
  'Any order': ['No rollout problem found', 'Old and new services understood each other in these tests. A few test messages can’t prove that every order is safe.'],
}
const WHO = { new: 'New services', old: 'Old services' } as const

const score = (wrong: number, total: number) => wrong ? `${wrong} of ${total} answers wrong` : `none of ${total} answers wrong`

export function RolloutNote({ rollout }: { rollout: Rollout }) {
  if (rollout.status !== 'tested') {
    return (
      <section className="note rollout">
        <h2>Rollout not tested</h2>
        <p>Nobody has checked whether old and new services can run side by side with this patch.
          {rollout.status === 'other_patch' && ` The same schema change was tested with a different patch. The result there was: ${ADVICE[rollout.rollout][0].toLowerCase()}.`}</p>
      </section>
    )
  }
  const [title, action] = ADVICE[rollout.rollout]
  return (
    <section className={rollout.rollout === 'Any order' ? 'note rollout' : 'note rollout warn'}>
      <h2>{title}</h2>
      <p>{action}</p>
      {rollout.effect && <p>{rollout.effect}</p>}
      <ul>
        <li>Old services reading new messages: <b>{score(rollout.wrong.old, rollout.readings.old)}</b></li>
        <li>New services reading old messages: <b>{score(rollout.wrong.new, rollout.readings.new)}</b></li>
      </ul>
      {rollout.mistakes.length > 0 && (
        <details>
          <summary>Show the wrong answers</summary>
          <div className="scroll" tabIndex={0} role="region" aria-label="Wrong answers">
            <table>
              <thead><tr><th scope="col">Read by</th><th scope="col">Message</th><th scope="col">Should be</th><th scope="col">Answer</th></tr></thead>
              <tbody>
                {rollout.mistakes.map((m, i) => (
                  <tr key={i}>
                    <td>{WHO[m.reader]}{m.runtimes.length < RUNTIMES.length && `, ${m.runtimes.map((r) => NAMES[r]).join(' and ')} only`}</td>
                    <td>{m.message}</td><td>{m.should}</td><td>{m.said}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  )
}
