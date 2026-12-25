import { useEffect, useState, type RefObject } from 'react'
import { RUNTIMES, type Choice, type Runtime } from './api'

type Shape = { width: number; height: number; paths: string[] }

/** One line per language, from its row up to the approval count. It fills when a person approves. */
export function Lines({ board, choices }: { board: RefObject<HTMLDivElement | null>; choices: Partial<Record<Runtime, Choice>> }) {
  const [shape, setShape] = useState<Shape | null>(null)
  useEffect(() => {
    const root = board.current
    if (!root) return
    const measure = () => {
      const frame = root.getBoundingClientRect()
      const total = root.querySelector('[data-total]')!.getBoundingClientRect()
      const paths = RUNTIMES.map((runtime, i) => {
        const row = root.querySelector(`[data-runtime=${runtime}]`)!.getBoundingClientRect()
        const x = row.left - frame.left + 14 + i * 22
        const y = total.top - frame.top + total.height / 2 + (i - 1) * 22
        return `M${x} ${row.top - frame.top + 20}V${y + 30}Q${x} ${y} ${x + 30} ${y}H${total.left - frame.left + 30}`
      })
      setShape({ width: frame.width, height: frame.height, paths })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(root)
    root.querySelectorAll('[data-runtime], [data-total], .hero').forEach((element) => observer.observe(element))
    return () => observer.disconnect()
  }, [board])
  if (!shape) return null
  return (
    <svg className="lines" width={shape.width} height={shape.height} aria-hidden="true">
      {RUNTIMES.map((runtime, i) => (
        <g key={runtime} className={`${runtime} ${choices[runtime]?.decision ?? 'waiting'}`}>
          <path className="track" d={shape.paths[i]} />
          <path className="fill" d={shape.paths[i]} pathLength={1} />
        </g>
      ))}
    </svg>
  )
}
