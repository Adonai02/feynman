import { PHASE_LABEL } from '../api'
import type { Mode, Session, StudyEvent } from '../types'

/** Everything the study screen shows is derived from the event log, so a reload replays it exactly. */

export type StepState = 'done' | 'skipped' | 'current' | 'todo'

export interface Step {
  phase: string
  label: string
  sub: string
  state: StepState
}

/** A main-channel event with its position in the log (stable key, unlock checks). */
export interface Indexed {
  e: StudyEvent
  i: number
}

export interface Segment {
  key: string
  phase: string
  label: string
  summary: string
  events: Indexed[]
  current: boolean
}

/** Shown in place of a concept's name while its review is unanswered: naming the idea is part of the recall. */
export const REVIEW_TITLE = 'Review · from memory'

export interface ConceptBlock {
  key: string
  /** The real name. Use `title` for display: it stays hidden during an unresolved review. */
  name: string | null
  title: string | null
  conceptId: number | null
  review: boolean
  /** A graded check of this concept has its final result. */
  resolved: boolean
  /** The last final result of a graded (not background) check in this block. */
  result: StudyEvent | null
  style: string | null
  segments: Segment[]
  done: StudyEvent | null
  current: boolean
}

export interface CheckInfo {
  used: number
  closed: boolean
}

export interface OpenCheck {
  kind: string
  concept: string | null
  attempt: number
}

export interface SimItem {
  simId: number
  title: string
  prediction: string
  at: number
}

export interface SideThread {
  thread: number
  title: string
  events: StudyEvent[]
}

export interface PlanEntry {
  conceptId: number
  label: string
  /** The name is withheld (an unresolved review). */
  hidden: boolean
}

export interface Lesson {
  concept: StudyEvent | null
  /** Header title for the current concept; never the name of an unresolved review. */
  title: string | null
  /** "Review 2 of 5" while the current concept is a review. */
  position: string | null
  review: boolean
  plan: PlanEntry[]
  /** For each final check_result (by event index): the concept's pass count before it, when the log shows it. */
  priorPasses: Record<number, number | null>
  phase: string | null
  blocks: ConceptBlock[]
  steps: Step[]
  checks: Record<number, CheckInfo>
  openCheck: OpenCheck | null
  sims: SimItem[]
  ended: boolean
}

export function phaseLabel(phase: string, mode: Mode): string {
  if (mode === 'want_to' && phase === 'PROBE') return 'Open problem'
  if (mode === 'want_to' && phase === 'CHECK') return 'Explain it back'
  return PHASE_LABEL[phase] ?? phase
}

function stepSub(phase: string, mode: Mode, hasSim: boolean, open: OpenCheck | null, review = false): string {
  switch (phase) {
    case 'PREREQ_CHECK':
      return 'A quick question on what this builds on'
    case 'PROBE':
      return mode === 'want_to' ? 'Have a go before the explanation' : 'A quick prediction'
    case 'EXPLAIN':
      return 'Short, grounded in the course'
    case 'EXAMPLES':
      return hasSim ? 'Try it on the right' : 'Worked, then faded'
    case 'CHECK':
      if (review) return open ? `From memory · attempt ${open.attempt} of 2` : 'From memory · graded'
      return open ? `Graded · attempt ${open.attempt} of 2` : 'Graded · 2 attempts'
    case 'DIAGNOSE':
      return review ? 'Only what you missed' : 'A worked example, then back to examples'
    case 'FORMAL':
      return mode === 'want_to' ? 'As deep as you like' : 'Required for the exam'
    case 'MAKE_SOMETHING':
      return 'Explain, write or build'
    default:
      return ''
  }
}

const clip = (s: string, n = 110) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s)

function plain(md: string): string {
  return md
    .replace(/\[[\w.-]{1,24} p\.\d+(?:[–-]\d+)?\]/g, '')
    .replace(/\$\$?([^$]*)\$\$?/g, '$1')
    .replace(/\\([a-zA-Z]+)/g, '$1')
    .replace(/[*_`#>]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function summarize(phase: string, events: Indexed[]): string {
  const result = [...events].reverse().find(({ e }) => e.type === 'check_result')?.e
  if (result) {
    const verdict = result.passed ? 'Passed' : result.final ? 'Not yet' : 'One more try'
    return `${verdict} · ${Math.round(result.score * 100)}%`
  }
  const learner = events.find(({ e }) => e.type === 'message' && e.role === 'learner')?.e
  if (phase === 'PROBE' && learner) return `You: “${clip(plain(learner.text), 90)}”`
  const tutor = events.find(({ e }) => e.type === 'message' && e.role !== 'learner')?.e
  if (tutor) {
    // First sentence, or two when the first is just "Right." or similar.
    const sentences = plain(tutor.text).split(/(?<=[.?!])\s/)
    return clip(sentences[0].length < 30 ? sentences.slice(0, 2).join(' ') : sentences[0])
  }
  return `${events.length} ${events.length === 1 ? 'event' : 'events'}`
}

export function deriveLesson(main: StudyEvent[], session: Session): Lesson {
  const mode = session.mode
  const blocks: ConceptBlock[] = []
  const checks: Record<number, CheckInfo> = {}
  const simsById = new Map<number, SimItem>()
  let concept: StudyEvent | null = null
  let phase: string | null = session.tutor?.phase ?? null
  let lastCheck: { at: number; e: StudyEvent } | null = null
  let visited = new Set<string>()
  let ended = Boolean(session.ended_at)
  const priorPasses: Record<number, number | null> = {}
  const passesByConcept = new Map<string, number>()

  const newBlock = (key: string, e: StudyEvent | null): ConceptBlock => ({
    key,
    name: e?.name ?? null,
    title: null,
    conceptId: e?.concept_id ?? null,
    review: Boolean(e?.review),
    resolved: false,
    result: null,
    style: e?.style ?? null,
    segments: [],
    done: null,
    current: false,
  })
  const block = () => {
    if (blocks.length === 0) blocks.push(newBlock('pre', null))
    return blocks[blocks.length - 1]
  }
  const startSegment = (b: ConceptBlock, p: string, at: number) => {
    const last = b.segments[b.segments.length - 1]
    if (last && last.events.length === 0) {
      last.phase = p
      return
    }
    b.segments.push({ key: `${b.key}-${at}`, phase: p, label: '', summary: '', events: [], current: false })
  }

  for (const [i, e] of main.entries()) {
    switch (e.type) {
      case 'concept_started': {
        concept = e
        phase = e.phase
        visited = new Set([e.phase])
        const b = newBlock(`c${i}`, e)
        blocks.push(b)
        startSegment(b, e.phase, i)
        continue
      }
      case 'phase':
        phase = e.phase
        visited.add(e.phase)
        startSegment(block(), e.phase, i)
        continue
      case 'concept_done':
        phase = 'DONE'
        block().done = e
        continue
      case 'session_done':
        ended = true
        continue
      case 'check_started':
        lastCheck = { at: i, e }
        checks[i] = { used: 0, closed: false }
        break
      case 'check_result':
        if (lastCheck) {
          const info = checks[lastCheck.at]
          info.used = e.attempt_no ?? info.used + 1
          info.closed = Boolean(e.final)
        }
        if (e.final) {
          priorPasses[i] = passesByConcept.get(e.concept) ?? null
          if (typeof e.spaced_passes === 'number') passesByConcept.set(e.concept, e.spaced_passes)
          if (e.kind !== 'diagnostic') {
            block().resolved = true
            block().result = e
          }
        }
        break
      case 'simulation':
        simsById.set(e.sim_id, { simId: e.sim_id, title: e.title, prediction: e.prediction_prompt, at: i })
        break
    }
    const b = block()
    if (b.segments.length === 0) startSegment(b, phase ?? 'PROBE', i)
    b.segments[b.segments.length - 1].events.push({ e, i })
  }

  // Once the session is over nothing is left to recall, so names are shown.
  const hidden = (b: ConceptBlock) => b.review && !b.resolved && !ended
  for (const b of blocks) {
    b.title = hidden(b) ? REVIEW_TITLE : b.name
    for (const s of b.segments) {
      s.label =
        s.phase === 'PREREQ_CHECK' && s.events[0]?.e.concept && !b.review
          ? `Background check · ${s.events[0].e.concept}`
          : b.review && s.phase === 'CHECK'
            ? 'Recall'
            : phaseLabel(s.phase, mode)
      s.summary = summarize(s.phase, s.events)
    }
  }
  const lastBlock = blocks[blocks.length - 1]
  if (lastBlock && !lastBlock.done && !ended) lastBlock.current = true
  // A finished phase stays open until the learner has replied after it, so what just
  // arrived (a check result, the last examples) is read before it folds away.
  let lastLearner = -1
  main.forEach((e, i) => {
    if (e.type === 'message' && e.role === 'learner') lastLearner = i
  })
  const lastSeg = lastBlock?.segments[lastBlock.segments.length - 1]
  for (const b of blocks) {
    for (const s of b.segments) {
      const end = s.events.length ? s.events[s.events.length - 1].i : -1
      s.current = (s === lastSeg && !ended) || end > lastLearner
    }
  }

  let openCheck: OpenCheck | null = null
  if (lastCheck && !checks[lastCheck.at].closed && !ended) {
    const { e, at } = lastCheck
    openCheck = { kind: e.kind, concept: e.concept ?? null, attempt: checks[at].used + 1 }
  } else if (!lastCheck && session.tutor?.open_check) {
    const oc = session.tutor.open_check
    openCheck = { kind: oc.kind, concept: oc.concept, attempt: oc.attempts + 1 }
  }

  const sims = [...simsById.values()].sort((a, b) => a.at - b.at)
  const conceptSims = concept ? sims.filter((s) => s.at > main.indexOf(concept as StudyEvent)) : sims

  // The session plan as the rail shows it. A review keeps its name back until its check is resolved.
  // Before a concept starts, the proposal says whether it is a review.
  const proposedKind = new Map((session.proposed_plan?.items ?? []).map((it) => [it.concept_id, it.kind]))
  const chosen = session.chosen_plan ?? []
  const entries = chosen.map((p) => {
    const b = [...blocks].reverse().find((x) => x.conceptId === p.concept_id)
    const review = b ? b.review : proposedKind.get(p.concept_id) === 'review'
    return { p, review, hidden: review && !ended && !(b?.resolved ?? false) }
  })
  const reviewTotal = entries.filter((x) => x.review).length
  let reviewNo = 0
  let position: string | null = null
  const plan: PlanEntry[] = entries.map(({ p, review, hidden: h }) => {
    if (review) reviewNo += 1
    const place = `Review ${reviewNo} of ${reviewTotal}`
    if (review && concept && p.concept_id === concept.concept_id) position = place
    return { conceptId: p.concept_id, label: h ? `${place} · from memory` : p.name, hidden: h }
  })
  const review = Boolean(concept?.review)

  return {
    concept,
    title: lastBlock && concept ? lastBlock.title : (concept?.name ?? null),
    position: review ? (position ?? 'Review') : null,
    review,
    plan,
    priorPasses,
    phase,
    blocks,
    steps: phase ? buildSteps(phase, mode, visited, conceptSims.length > 0, openCheck, review) : [],
    checks,
    openCheck,
    sims,
    ended,
  }
}

/** A review is a question from memory, then a repair only if it was missed (plus whatever the repair led to). */
function reviewSteps(phase: string, mode: Mode, visited: Set<string>, hasSim: boolean, open: OpenCheck | null): Step[] {
  const order = ['CHECK', 'DIAGNOSE', 'EXPLAIN', 'EXAMPLES', 'FORMAL', 'MAKE_SOMETHING'].filter(
    (p) => p === 'CHECK' || p === phase || visited.has(p),
  )
  return order.map((p) => ({
    phase: p,
    label: p === 'CHECK' ? 'Recall' : phaseLabel(p, mode),
    sub: stepSub(p, mode, hasSim, open, true),
    // The repair can loop back to the question, so position in the list says nothing about what is done.
    state: p === phase ? 'current' : phase === 'DONE' || visited.has(p) ? 'done' : 'todo',
  }))
}

function buildSteps(
  phase: string,
  mode: Mode,
  visited: Set<string>,
  hasSim: boolean,
  open: OpenCheck | null,
  review = false,
): Step[] {
  if (review) return reviewSteps(phase, mode, visited, hasSim, open)
  const order =
    mode === 'want_to'
      ? ['PROBE', 'EXPLAIN', 'EXAMPLES', 'CHECK', 'FORMAL', 'MAKE_SOMETHING']
      : ['PROBE', 'EXPLAIN', 'EXAMPLES', 'CHECK', 'FORMAL']
  if (visited.has('PREREQ_CHECK') || phase === 'PREREQ_CHECK') order.unshift('PREREQ_CHECK')
  if (phase === 'DIAGNOSE') order.splice(order.indexOf('CHECK') + 1, 0, 'DIAGNOSE')
  const cur = phase === 'DONE' ? order.length : order.indexOf(phase)
  return order.map((p, i) => {
    const state: StepState = i < cur ? (visited.has(p) ? 'done' : 'skipped') : i === cur ? 'current' : 'todo'
    const optional = mode === 'want_to' && p === 'FORMAL' && state !== 'current'
    return {
      phase: p,
      label: phaseLabel(p, mode) + (optional ? ' (optional)' : ''),
      sub: stepSub(p, mode, hasSim, open),
      state,
    }
  })
}

/** Side chat events grouped by thread. Events from before threads existed belong to thread 1. */
export function sideThreads(side: StudyEvent[]): SideThread[] {
  const byThread = new Map<number, SideThread>()
  for (const e of side) {
    const n = typeof e.thread === 'number' ? e.thread : 1
    let t = byThread.get(n)
    if (!t) {
      t = { thread: n, title: '', events: [] }
      byThread.set(n, t)
    }
    t.events.push(e)
    if (!t.title && e.type === 'message' && e.role === 'learner') t.title = clip(e.text, 60)
  }
  return [...byThread.values()].sort((a, b) => a.thread - b.thread)
}
