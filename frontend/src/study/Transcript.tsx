import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { MASTERY_LABEL, relativeDue } from '../api'
import { Markdown } from '../components/Markdown'
import { collapse, rise, stagger } from '../motion'
import type { StudyEvent } from '../types'
import { CheckCard, ResultCard, Sources } from './Cards'
import { ChevronDown, Panel, Trend } from './icons'
import type { CheckInfo, ConceptBlock, Lesson, Segment } from './lesson'

interface Handlers {
  onCite: (shortName: string, pageNo: number) => void
  onOverride: (checkId: number, passed: boolean) => void
  onOpenSim: (simId: number) => void
  overrides: Record<number, string>
}

const STYLE_NOTE: Record<string, string> = {
  worked_example: 'Worked examples first: some of what this builds on is still shaky.',
  diagnose_prereqs_first: 'Starting with a quick background check.',
}

/**
 * The lesson, grouped by concept and phase. Finished phases collapse into one-line summaries
 * (click to reopen); the current phase is shown in full. Events loaded with the page appear
 * as they are; events that stream in afterwards rise in, staggered when several arrive at once.
 */
export function Transcript({ lesson, ...h }: { lesson: Lesson } & Handlers) {
  const maxIndex = Math.max(-1, ...lesson.blocks.flatMap((b) => b.segments.flatMap((s) => s.events.map((x) => x.i))))
  // Events present when the page loads don't animate; later ones do.
  const seen = useRef<number | null>(null)
  if (seen.current === null) seen.current = maxIndex + 1
  const firstNew = seen.current
  useEffect(() => {
    seen.current = maxIndex + 1
  }, [maxIndex])
  const delayFor = (i: number) => (i >= firstNew ? stagger(i - firstNew) : null)

  return (
    <div className="transcript" aria-live="polite">
      {lesson.blocks.map((b) => (
        <BlockView key={b.key} block={b} checks={lesson.checks} delayFor={delayFor} {...h} />
      ))}
    </div>
  )
}

function BlockView({
  block,
  checks,
  delayFor,
  ...h
}: { block: ConceptBlock; checks: Record<number, CheckInfo>; delayFor: (i: number) => number | null } & Handlers) {
  return (
    <div className="concept-block">
      {!block.current && block.name && <h2 className="concept-title">{block.name}</h2>}
      {block.style && STYLE_NOTE[block.style] && <p className="note">{STYLE_NOTE[block.style]}</p>}
      {block.segments.map((s) => (
        <SegmentView key={s.key} seg={s} checks={checks} delayFor={delayFor} {...h} />
      ))}
      <AnimatePresence initial={false}>
        {block.done && (
          <motion.span className="event-chip concept-done" variants={rise} initial="hidden" animate="shown" custom={0.2}>
            Finished · {MASTERY_LABEL[block.done.mastery]}
            {block.done.due_at && ` · next review ${relativeDue(block.done.due_at)}`}
          </motion.span>
        )}
      </AnimatePresence>
    </div>
  )
}

function SegmentView({
  seg,
  checks,
  delayFor,
  ...h
}: { seg: Segment; checks: Record<number, CheckInfo>; delayFor: (i: number) => number | null } & Handlers) {
  const [expanded, setExpanded] = useState(false)
  const showBody = seg.current || expanded
  return (
    <div className={`seg ${expanded && !seg.current ? 'open' : ''}`}>
      <AnimatePresence initial={false}>
        {!seg.current && (
          <motion.div key="summary" variants={collapse} initial="hidden" animate="shown" exit="gone" style={{ overflow: 'hidden' }}>
            <button className="seg-summary" aria-expanded={expanded} onClick={() => setExpanded((x) => !x)}>
              <strong>{seg.label}</strong>
              <span className="seg-text">{seg.summary}</span>
              <ChevronDown className="chev" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence initial={false}>
        {showBody && (
          <motion.div key="body" className="seg-body" variants={collapse} initial="hidden" animate="shown" exit="gone">
            <div className="seg-body-inner">
              {seg.events.map(({ e, i }) => {
                const delay = delayFor(i)
                return (
                  <motion.div
                    key={i}
                    className="event"
                    variants={rise}
                    custom={delay ?? 0}
                    initial={delay === null ? false : 'hidden'}
                    animate="shown"
                  >
                    <EventView e={e} i={i} info={checks[i]} {...h} />
                  </motion.div>
                )
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function EventView({ e, info, onCite, onOverride, onOpenSim, overrides }: { e: StudyEvent; i: number; info?: CheckInfo } & Handlers) {
  switch (e.type) {
    case 'message':
      return e.role === 'learner' ? (
        <div className="msg learner">
          <p className="pre">{e.text}</p>
        </div>
      ) : (
        <div className="msg tutor">
          <Markdown text={e.text} onCite={onCite} />
        </div>
      )
    case 'check_started':
      return <CheckCard e={e} info={info} />
    case 'check_result':
      return <ResultCard e={e} overrideNote={overrides[e.check_id]} onOverride={onOverride} />
    case 'simulation':
      return (
        <button className="event-chip" onClick={() => onOpenSim(e.sim_id)}>
          <Panel size={14} /> Simulation · {e.title} · open on the right
        </button>
      )
    case 'sim_report':
      return (
        <p className="event-chip right">
          <Trend /> Shared {e.count} simulation {e.count === 1 ? 'action' : 'actions'}
        </p>
      )
    case 'tangent':
      return <p className="note">Saved for later: {e.text}</p>
    case 'sources':
      return <Sources sources={e.sources} />
    case 'error':
      return <p className="error-text small">Something went wrong: {e.message}</p>
    default:
      return null
  }
}
