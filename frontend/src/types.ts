export type Mode = 'have_to' | 'want_to'
export type Mastery = 'unseen' | 'learning' | 'passed_once' | 'mastered'
export type Confidence = 'low' | 'medium' | 'high'

export interface Health {
  ok?: boolean
  gemini_key_set: boolean
  gemini_key_source: 'env' | 'app' | null
}

/** One row of GET /today: what there is to do in a course right now. */
export interface TodayRow {
  course_id: number
  name: string
  mode: Mode
  exam_date: string | null
  due: number
  due_names: string[]
  new_ready: number
  next_new: string | null
  next_due_at: string | null
  concepts: number
  resume: { session_id: number; concept: string | null; last_event_at: string | null } | null
  last_check_at: string | null
}

export interface KeyIdea {
  idea: string
  shown: boolean
}

export interface Course {
  id: number
  name: string
  exam_date: string | null
  default_mode: Mode
  has_materials: number
  created_at: string
  mastery_counts?: Partial<Record<Mastery, number>>
  documents?: DocumentRow[]
}

export interface DocumentRow {
  id: number
  filename: string
  short_name: string
  page_count: number | null
  status: 'pending' | 'processing' | 'ready' | 'failed'
  progress: string | null
  error: string | null
}

export interface ConceptState {
  mastery: Mastery
  due_at: string | null
  last_review_at: string | null
}

export interface Concept {
  id: number
  name: string
  summary: string
  source: 'pdf' | 'web' | 'llm' | 'learner'
  position: number
  reviewed_by_learner: boolean
  prereq_ids: number[]
  external_prereqs: string[]
  page_ids: number[]
  pages: { id: number; label: string | null }[]
  sources: { url: string; title: string | null }[]
  harvested_questions: string[]
  sim_idea: string | null
  sim_status: 'ready' | 'building' | 'failed' | 'none'
  state: ConceptState
}

export interface PlanItem {
  concept_id: number
  name: string
  kind: 'review' | 'new'
  minutes: number
  mastery: Mastery
  due_at: string | null
}

export interface Proposal {
  mode: Mode
  practice?: boolean
  budget_minutes: number
  total_minutes: number
  items: PlanItem[]
  overdue_count: number
  exam_date: string | null
}

export interface StudyEvent {
  type: string
  [key: string]: any // eslint-disable-line @typescript-eslint/no-explicit-any
}

export interface StoredEvent {
  id: number
  channel: 'main' | 'side'
  type: string
  payload: StudyEvent
  created_at: string
}

export interface Session {
  id: number
  course_id: number
  mode: Mode
  proposed_plan: Proposal
  chosen_plan: { concept_id: number; name: string }[] | null
  current_index: number
  started_at: string | null
  ended_at: string | null
  events: StoredEvent[]
  tutor: {
    concept_id: number
    phase: string
    style: string
    awaiting_learner: boolean
    can_retry: boolean
    open_check: { kind: string; concept: string | null; attempts: number } | null
  } | null
}

export interface SessionSummary {
  id: number
  mode: Mode
  concepts: string[]
  current_index: number
  started_at: string
  ended_at: string | null
  created_at: string
  last_event_at: string | null
  cost_usd?: number | null
  checks?: number
  checks_passed?: number
}

export interface Page {
  id: number
  label: string
  page_no: number
  text: string
  figure_description: string | null
  image_url: string
}

export interface ProgressRow {
  id: number
  name: string
  mastery: Mastery
  spaced_passes?: number | null
  due_at: string | null
  last_review_at: string | null
  recent_errors: { failure_type: string; description: string; created_at: string }[]
  last_check: {
    id: number
    score: number
    passed: number
    learner_override: number | null
    uncertain?: number | boolean | null
    confidence?: Confidence | null
    created_at: string
  } | null
}

export interface Tangent {
  id: number
  text: string
  status: string
  created_at: string
}
