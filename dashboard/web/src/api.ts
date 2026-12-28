export const RUNTIMES = ['python', 'typescript', 'csharp'] as const
export type Runtime = (typeof RUNTIMES)[number]
export const NAMES: Record<Runtime, string> = { python: 'Python', typescript: 'TypeScript', csharp: 'C#' }

export type State = 'passed' | 'failed' | 'not_run' | 'none'
export type Choice = { decision: 'approve' | 'reject'; reviewer: string; reason: string; at: string }
export type Review = { outcome: 'pending' | 'approved' | 'rejected'; stale: boolean; runtimes: Partial<Record<Runtime, Choice>>; active_seconds: number; history: unknown[] }
export type Order = 'Any order' | 'Readers first' | 'Senders first' | 'Not gradually'
export type Rollout =
  | { status: 'untested' } | { status: 'other_patch'; rollout: Order }
  | {
    status: 'tested'; rollout: Order; effect: string; readings: Record<'new' | 'old', number>; wrong: Record<'new' | 'old', number>
    mistakes: { reader: 'new' | 'old'; message: string; should: string; said: string; runtimes: Runtime[] }[]
  }
export type Summary = {
  id: string; suite: string; case: string; finished: number; title: { before: string | null; after: string | null }
  category: string | null; label: string; meaning_flagged: boolean; validation: string; source: 'model' | 'recipe' | 'none'
  eligible: boolean; evidence: string | null; review: Review; rollout: Rollout | null
}
export type Line = { kind: 'same' | 'add' | 'del' | 'gap'; old?: number; new?: number; text: string; parts?: [string, boolean][] }
export type PatchFile = { path: string; added: number; removed: number; lines: Line[]; marks: { before: string; after: string; line: number }[] }
export type RuntimeEvidence = {
  files: PatchFile[]; sites: { path: string; line: number; edited: boolean }[]; build: State
  trip: { state: State; passed: number; total: number }; behavior: { state: State; per_runtime: number | null }
}
export type Detail = Summary & {
  message: string | null; field_number: number | null; events: { category: string; label: string; reason: string; title: { before: string | null; after: string | null }; field_number: number | null }[]; unsupported: unknown[]
  comment_changes: { element: string; old_comment: string; new_comment: string }[]; intended_behavior: string | null
  rationale: string | null; confidence: number | null; error: string | null; unit: { state: State; passed: number | null; skipped: number }; has_log: boolean
  samples: { field: string; flag: 'speeding' | 'in_stock'; rows: { input: number | null; value: unknown; flag: boolean }[] } | null
  runtimes: Record<Runtime, RuntimeEvidence>; shared: Record<'schema' | 'generated' | 'tests' | 'other', PatchFile[]>
}
export type Run = {
  case: string; id: string; state: 'running' | 'passed' | 'failed'; seconds: number; error: string | null
  stages: { key: string; label: string; state: 'done' | 'running' | 'waiting' | 'failed' }[]
}

export async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch('/api/' + path, body === undefined ? undefined : {
      method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
    })
  } catch {
    throw new Error('The dashboard server is not answering. Start it again with run_dashboard.py, then reload.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `The server returned an error (${response.status}).`)
  return data as T
}

export const link = (id: string) => '#/change/' + encodeURIComponent(id)
