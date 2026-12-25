import { useState } from 'react'
import type { Line, PatchFile } from './api'

const WORDS = { add: 'Added: ', del: 'Removed: ', same: '', gap: '' }

/** Shift code left by the indentation every line in its block shares, so long lines wrap less. */
function sharedIndent(lines: Line[]) {
  const depths = lines.filter((l) => l.text.trim()).map((l) => l.text.length - l.text.trimStart().length)
  return depths.length ? Math.min(...depths) : 0
}

export function Text({ line, indent }: { line: Line; indent: number }) {
  if (!line.parts) return <>{line.text.slice(indent)}</>
  let skip = indent
  return <>{line.parts.map(([text, changed], i) => {
    const cut = text.slice(skip)
    skip = Math.max(0, skip - text.length)
    return changed && cut.trim() ? <mark key={i}>{cut}</mark> : cut
  })}</>
}

export function FileDiff({ file }: { file: PatchFile }) {
  const [around, setAround] = useState(false)
  const context = file.lines.some((l) => l.kind === 'same' && l.text.trim())
  const lines = around ? file.lines : file.lines.filter((l) => l.kind !== 'same')
  const indents: number[] = []
  lines.forEach((line, i) => {
    const end = lines.findIndex((l, j) => j > i && l.kind === 'gap')
    indents.push(line.kind === 'gap' || i === 0 ? sharedIndent(lines.slice(i + 1, end < 0 ? undefined : end)) : indents[i - 1])
  })
  return (
    <figure className="diff">
      <figcaption>{file.path}{context && <button className="text" aria-expanded={around} onClick={() => setAround(!around)}>{around ? 'Only changed lines' : 'Show nearby lines'}</button>}</figcaption>
      <ol>
        {lines.map((line, i) => line.kind === 'gap' ? (i ? <li key={i} className="gap" aria-hidden="true" /> : null) : (
          <li key={i} className={line.kind}>
            <span className="number" aria-hidden="true">{line.kind === 'del' ? line.old : line.new}</span>
            <span className="sign" aria-hidden="true">{line.kind === 'add' ? '+' : line.kind === 'del' ? '−' : ''}</span>
            <code><span className="hidden">{WORDS[line.kind]}</span><Text line={line} indent={indents[i]} /></code>
          </li>
        ))}
      </ol>
    </figure>
  )
}
