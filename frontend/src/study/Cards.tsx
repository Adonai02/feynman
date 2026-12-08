import { useState } from 'react'
import { MASTERY_LABEL, PASSES_NEEDED, relativeDue } from '../api'
import { Markdown } from '../components/Markdown'
import { ReasonField } from '../components/ReasonField'
import { FAILURE_LABEL } from '../pages/ProgressTab'
import type { KeyIdea, StudyEvent } from '../types'
import { Check, Close, Retry } from './icons'
import type { CheckInfo } from './lesson'

const CHECK_LABEL: Record<string, string> = { quiz: 'Check · from memory', explain_back: 'Explain it back' }

export function CheckCard({ e, info, review = false }: { e: StudyEvent; info: CheckInfo | undefined; review?: boolean }) {
  const used = info?.used ?? 0
  const open = info ? !info.closed : false
  // In a review the concept is never named here: working out which idea is asked for is part of the recall.
  const label =
    e.kind === 'diagnostic'
      ? review
        ? 'Background check'
        : `Background check · ${e.concept}`
      : review
        ? 'Recall · from memory'
        : (CHECK_LABEL[e.kind] ?? 'Check')
  return (
    <section className="check-card" aria-label="Check">
      <div className="check-head">
        <span>{label}</span>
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

/** Where the concept stands after a final result: passes on separate days, out of the number needed. */
function SpacedProgress({ e, prior }: { e: StudyEvent; prior: number | null }) {
  const needed: number = e.passes_needed ?? PASSES_NEEDED
  if (typeof e.spaced_passes !== 'number') return <strong>{MASTERY_LABEL[e.mastery] ?? e.mastery}</strong>
  const n = Math.min(e.spaced_passes, needed)
  // A pass on the same day as the last one leaves the count where it was.
  const notCounted = Boolean(e.passed) && n < needed && (e.counted === false || (prior !== null && e.spaced_passes === prior))
  const text =
    e.mastery === 'mastered' || n >= needed
      ? 'Mastered'
      : notCounted
        ? 'Passed · counts toward mastery on a later day'
        : e.passed
          ? `Pass ${n} of ${needed} on separate days`
          : `${n} of ${needed} passes on separate days`
  return (
    <span className="spaced">
      <span className="spaced-dots" aria-hidden="true">
        {Array.from({ length: needed }, (_, i) => (
          <i key={i} className={i < n ? 'on' : ''} />
        ))}
      </span>
      <strong>{text}</strong>
    </span>
  )
}

export function ResultCard({
  e,
  prior = null,
  overrideNote,
  onOverride,
}: {
  e: StudyEvent
  /** The concept's pass count before this result, when the session's log shows it. */
  prior?: number | null
  overrideNote?: string
  onOverride: (checkId: number, passed: boolean, reason: string) => Promise<void> | void
}) {
  const [disputing, setDisputing] = useState(false)
  const cls = e.passed ? 'pass' : e.final ? 'fail' : 'retry'
  const ideas: KeyIdea[] | null = e.final && Array.isArray(e.key_ideas) && e.key_ideas.length ? e.key_ideas : null
  const calibration = !e.final
    ? null
    : e.confidence === 'high' && !e.passed
      ? 'You were certain, and this was not right: worth a careful look.'
      : e.confidence === 'low' && e.passed
        ? 'You were unsure, and you were right.'
        : null
  return (
    <section className={`result-card ${cls}`} aria-label="Check result">
      <div className="result-head">
        <span className="result-icon">{e.passed ? <Check /> : e.final ? <Close size={12} /> : <Retry size={12} />}</span>
        <strong>{e.passed ? 'Passed' : e.final ? 'Not yet' : 'Not quite — one more try'}</strong>
        <span className="muted small">
          {Math.round(e.score * 100)}%{e.failure_type && ` · ${FAILURE_LABEL[e.failure_type] ?? e.failure_type}`}
        </span>
      </div>
      {calibration && <p className="result-note">{calibration}</p>}
      {ideas && (
        <div className="key-ideas">
          <span className="label">What your answer showed</span>
          <ul>
            {ideas.map((k, i) => (
              <li key={i} className={k.shown ? 'shown' : 'missing'}>
                <span className="mark" aria-hidden="true">
                  {k.shown ? <Check size={11} /> : <Close size={9} />}
                </span>
                <span className="sr-only">{k.shown ? 'Shown: ' : 'Missing: '}</span>
                <span>{k.idea}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {e.final && (
        <span className="result-meta">
          {e.concept} · <SpacedProgress e={e} prior={prior} />
          {e.due_at && <> · review {relativeDue(e.due_at)}</>}
        </span>
      )}
      {e.final && (
        <div className="result-meta">
          {overrideNote ??
            (disputing ? (
              <ReasonField
                prompt={e.passed ? 'Why should this count as a fail?' : 'Why should this count as a pass?'}
                submitLabel={`Count as ${e.passed ? 'failed' : 'passed'}`}
                onSubmit={(reason) => onOverride(e.check_id, !e.passed, reason)}
                onCancel={() => setDisputing(false)}
              />
            ) : (
              <>
                {e.uncertain && 'This grade was close. If you think it is wrong, say so. '}
                <button className="btn link small" onClick={() => setDisputing(true)}>
                  Disagree? Count as {e.passed ? 'failed' : 'passed'}
                </button>
              </>
            ))}
        </div>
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
