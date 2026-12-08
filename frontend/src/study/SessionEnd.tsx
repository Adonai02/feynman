import { motion } from 'motion/react'
import { Link } from 'react-router-dom'
import { formatDate, PASSES_NEEDED, relativeDue } from '../api'
import { rise } from '../motion'
import type { ConceptBlock } from './lesson'

function outcome(b: ConceptBlock): string {
  const r = b.result
  if (!r) return 'Not finished'
  const needed: number = r.passes_needed ?? PASSES_NEEDED
  const passes = typeof r.spaced_passes === 'number' ? r.spaced_passes : null
  if (r.mastery === 'mastered') return 'Passed · mastered'
  const count = passes === null ? '' : ` · pass ${Math.min(passes, needed)} of ${needed}`
  return `${r.passed ? 'Passed' : 'Not yet'}${count}`
}

/** What the session came to, read from its event log: each concept's result and when it comes back. */
export function SessionEnd({ blocks, courseId }: { blocks: ConceptBlock[]; courseId: number }) {
  const rows = blocks
    .filter((b) => b.name)
    .map((b) => ({ key: b.key, name: b.name, result: outcome(b), passed: b.result?.passed, due: (b.done?.due_at ?? b.result?.due_at ?? null) as string | null }))
  const next = rows
    .map((r) => r.due)
    .filter((d): d is string => Boolean(d))
    .sort((a, b) => new Date(a).getTime() - new Date(b).getTime())[0]

  return (
    <motion.section className="session-end card stack" aria-label="Session summary" variants={rise} initial="hidden" animate="shown">
      <h2>Session finished</h2>
      {rows.length > 0 && (
        <ul className="plan-list">
          {rows.map((r) => (
            <li key={r.key} className="summary-row">
              <span className="grow">
                <strong>{r.name}</strong>
                <span className="muted small"> · {r.result}</span>
              </span>
              <span className="muted small">{r.due ? `comes back ${relativeDue(r.due).replace('due now', 'now')}` : ''}</span>
            </li>
          ))}
        </ul>
      )}
      {next && (
        <p className="muted small">
          Next review: {formatDate(next)} ({relativeDue(next)})
        </p>
      )}
      <div className="toolbar">
        <Link to={`/courses/${courseId}`} className="btn">
          Back to course
        </Link>
        <Link to="/" className="btn primary">
          Today
        </Link>
      </div>
    </motion.section>
  )
}
