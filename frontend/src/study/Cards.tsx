import { MASTERY_LABEL, relativeDue } from '../api'
import { Markdown } from '../components/Markdown'
import { FAILURE_LABEL } from '../pages/ProgressTab'
import type { StudyEvent } from '../types'
import { Check, Close, Retry } from './icons'
import type { CheckInfo } from './lesson'

const CHECK_LABEL: Record<string, string> = { quiz: 'Check · from memory', explain_back: 'Explain it back' }

export function CheckCard({ e, info }: { e: StudyEvent; info: CheckInfo | undefined }) {
  const used = info?.used ?? 0
  const open = info ? !info.closed : false
  return (
    <section className="check-card" aria-label="Check">
      <div className="check-head">
        <span>{e.kind === 'diagnostic' ? `Background check · ${e.concept}` : (CHECK_LABEL[e.kind] ?? 'Check')}</span>
        {e.kind !== 'diagnostic' && (
          <span className="attempts" aria-label={open ? `Attempt ${used + 1} of 2` : `${used} of 2 attempts used`}>
            {open && `Attempt ${used + 1} of 2`}
            <i className={used >= 1 || open ? 'used' : ''} />
            <i className={used >= 2 || (open && used >= 1) ? 'used' : ''} />
          </span>
        )}
      </div>
      <Markdown text={e.question} />
    </section>
  )
}

export function ResultCard({
  e,
  overrideNote,
  onOverride,
}: {
  e: StudyEvent
  overrideNote?: string
  onOverride: (checkId: number, passed: boolean) => void
}) {
  const cls = e.passed ? 'pass' : e.final ? 'fail' : 'retry'
  return (
    <section className={`result-card ${cls}`} aria-label="Check result">
      <div className="result-head">
        <span className="result-icon">{e.passed ? <Check /> : e.final ? <Close size={12} /> : <Retry size={12} />}</span>
        <strong>{e.passed ? 'Passed' : e.final ? 'Not yet' : 'Not quite — one more try'}</strong>
        <span className="muted small">
          {Math.round(e.score * 100)}%{e.failure_type && ` · ${FAILURE_LABEL[e.failure_type] ?? e.failure_type}`}
        </span>
      </div>
      {e.final && (
        <span className="result-meta">
          {e.concept} is now <strong>{MASTERY_LABEL[e.mastery]?.toLowerCase()}</strong>
          {e.due_at && <> · review {relativeDue(e.due_at)}</>} ·{' '}
          {overrideNote ?? (
            <button className="btn link small" onClick={() => onOverride(e.check_id, !e.passed)}>
              Disagree? Count as {e.passed ? 'failed' : 'passed'}
            </button>
          )}
        </span>
      )}
    </section>
  )
}

export function Sources({ sources }: { sources: { url: string; title: string | null }[] }) {
  return (
    <div className="sources">
      Sources:{' '}
      {sources.map((s, i) => (
        <span key={s.url}>
          {i > 0 && ' · '}
          <a href={s.url} target="_blank" rel="noreferrer">
            {s.title || new URL(s.url).hostname}
          </a>
        </span>
      ))}
    </div>
  )
}
