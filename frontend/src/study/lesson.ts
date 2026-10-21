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

export interface ConceptBlock {
  key: string
  name: string | null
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

export interface Lesson {
  concept: StudyEvent | null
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

function stepSub(phase: string, mode: Mode, hasSim: boolean, open: OpenCheck | null): string {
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
      return open ? `Graded · attempt ${open.attempt} of 2` : 'Graded · 2 attempts'
    case 'DIAGNOSE':
      return 'A worked example, then back to examples'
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

  const block = () => {
    if (blocks.length === 0) blocks.push({ key: 'pre', name: null, style: null, segments: [], done: null, current: false })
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
        const b: ConceptBlock = { key: `c${i}`, name: e.name, style: e.style ?? null, segments: [], done: null, current: false }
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
        break
      case 'simulation':
        simsById.set(e.sim_id, { simId: e.sim_id, title: e.title, prediction: e.prediction_prompt, at: i })
        break
    }
    const b = block()
    if (b.segments.length === 0) startSegment(b, phase ?? 'PROBE', i)
    b.segments[b.segments.length - 1].events.push({ e, i })
  }

  for (const b of blocks) {
    for (const s of b.segments) {
      s.label = s.phase === 'PREREQ_CHECK' && s.events[0]?.e.concept ? `Background check · ${s.events[0].e.concept}` : phaseLabel(s.phase, mode)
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
  return {
    concept,
    phase,
    blocks,
    steps: phase ? buildSteps(phase, mode, visited, conceptSims.length > 0, openCheck) : [],
    checks,
    openCheck,
    sims,
    ended,
  }
}

function buildSteps(phase: string, mode: Mode, visited: Set<string>, hasSim: boolean, open: OpenCheck | null): Step[] {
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
