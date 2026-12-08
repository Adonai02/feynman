import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, daysUntil, formatDate, MASTERY_LABEL, relativeDue, timeAgo } from '../api'
import type { Course, Mastery, TodayRow } from '../types'

const ORDER: Mastery[] = ['mastered', 'passed_once', 'learning', 'unseen']

// What fits a normal session; more than this is simply left for another day.
const REVIEWS_PER_DAY = 5
const MINUTES_PER_REVIEW = 8
const MINUTES_PER_NEW = 15

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`
const aboutMinutes = (m: number) => `about ${Math.max(5, Math.round(m / 5) * 5)} min`

interface TodayAction {
  row: TodayRow
  label: string
  detail: string
  to: string
}

/** One thing to do per course: resume, else review, else start the next new concept. */
function actionFor(row: TodayRow): TodayAction | null {
  if (row.concepts === 0) return null
  if (row.resume) {
    return {
      row,
      label: 'Resume',
      detail: `Session in progress · last active ${timeAgo(row.resume.last_event_at)}`,
      to: `/sessions/${row.resume.session_id}`,
    }
  }
  if (row.due > 0) {
    const n = Math.min(row.due, REVIEWS_PER_DAY)
    const count = row.due > REVIEWS_PER_DAY ? `Reviews are due · ${n} of them today` : plural(n, 'review', 'reviews')
    return { row, label: 'Review', detail: `${count} · ${aboutMinutes(n * MINUTES_PER_REVIEW)}`, to: `/courses/${row.course_id}/plan` }
  }
  if (row.new_ready > 0) {
    return {
      row,
      label: 'Start',
      detail: `${row.next_new ? `Next: ${row.next_new}` : 'A new concept'} · ${aboutMinutes(MINUTES_PER_NEW)}`,
      to: `/courses/${row.course_id}/plan`,
    }
  }
  return null
}

function whenDue(iso: string): string {
  const ms = new Date(iso).getTime() - Date.now()
  if (ms <= 0) return 'now'
  if (Math.round(ms / 86_400_000) === 0) return 'later today'
  return `${relativeDue(iso)} (${formatDate(iso)})`
}

function Today({ rows }: { rows: TodayRow[] }) {
  const active = rows.filter((r) => r.concepts > 0)
  if (active.length === 0) return null
  const actions = active.map(actionFor).filter((a): a is TodayAction => a !== null)
  const nextDue = active
    .map((r) => r.next_due_at)
    .filter((d): d is string => Boolean(d))
    .sort((a, b) => new Date(a).getTime() - new Date(b).getTime())[0]

  return (
    <section>
      <div className="section-head">
        <h2>Today</h2>
      </div>
      {actions.length === 0 ? (
        <div className="card">
          <strong>Nothing is due today.</strong>
          <p className="muted today-quiet">
            {nextDue
              ? `The next review comes due ${whenDue(nextDue)}.`
              : 'No reviews are scheduled yet. Open a course to pick something to study.'}
          </p>
        </div>
      ) : (
        <ul className="plan-list card today-list">
          {actions.map((a, i) => (
            <li key={a.row.course_id} className="today-row">
              <span className="grow">
                <strong>{a.row.name}</strong>
                <span className="muted small today-detail">{a.detail}</span>
              </span>
              <Link to={a.to} className={`btn ${i === 0 ? 'primary' : ''}`}>
                {a.label}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Progress toward a finite goal: how much is mastered, and with an exam, how much is left and how long there is. */
function goalLine(c: Course, mastered: number, total: number): string {
  if (total === 0) return c.has_materials ? 'No concepts yet' : 'Open topic · no concepts yet'
  const base = `${mastered} of ${total} mastered`
  const days = daysUntil(c.exam_date)
  if (days === null) return base
  const exam = days === 0 ? 'exam today' : `exam in ${plural(days, 'day', 'days')}`
  return `${base} · ${total - mastered} to go · ${exam}`
}

export function Home() {
  const [courses, setCourses] = useState<Course[] | null>(null)
  const [today, setToday] = useState<TodayRow[]>([])
  const [error, setError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [examDate, setExamDate] = useState('')
  const [topic, setTopic] = useState('')
  const [drafting, setDrafting] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    api<Course[]>('/courses').then(setCourses, (e) => setError(e.message))
    api<TodayRow[]>('/today').then(setToday, () => {})
  }, [])

  async function createCourse(e: FormEvent) {
    e.preventDefault()
    setError(null)
    try {
      const c = await api<Course>('/courses', { method: 'POST', json: { name, exam_date: examDate || null } })
      navigate(`/courses/${c.id}`)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function createTopic(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setDrafting(true)
    try {
      const c = await api<Course>('/topics', { method: 'POST', json: { request: topic } })
      navigate(`/courses/${c.id}?tab=syllabus`)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setDrafting(false)
    }
  }

  return (
    <div className="stack-lg">
      <section className="hero">
        <h1>What are we learning today?</h1>
        <form className="topic-form" onSubmit={createTopic}>
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Explain quantum mechanics to me…"
            aria-label="Topic to explore"
          />
          <button className="btn primary" disabled={topic.trim().length < 3 || drafting}>
            {drafting ? 'Drafting a syllabus…' : 'Explore'}
          </button>
        </form>
        <p className="muted small">
          Curious about something with no course materials? Feynman drafts a short syllabus from the web, and you edit it
          before studying.
        </p>
      </section>

      {error && <p className="error-text">{error}</p>}

      <Today rows={today} />

      <section>
        <div className="section-head">
          <h2>Courses</h2>
        </div>
        {courses === null ? (
          <p className="muted">Loading…</p>
        ) : courses.length === 0 ? (
          <p className="muted">No courses yet. Create one below and upload its slides.</p>
        ) : (
          <div className="card-grid">
            {courses.map((c) => {
              const total = ORDER.reduce((n, m) => n + (c.mastery_counts?.[m] ?? 0), 0)
              return (
                <Link key={c.id} to={`/courses/${c.id}`} className="card course-card">
                  <div className="course-card-head">
                    <h3>{c.name}</h3>
                    <span className={`pill ${c.default_mode}`}>{c.default_mode === 'have_to' ? 'Have to' : 'Want to'}</span>
                  </div>
                  <p className="muted small">{goalLine(c, c.mastery_counts?.mastered ?? 0, total)}</p>
                  {total > 0 && (
                    <div className="mastery-bar" aria-label="Mastery breakdown">
                      {ORDER.map((m) =>
                        c.mastery_counts?.[m] ? (
                          <span
                            key={m}
                            className={`seg ${m}`}
                            style={{ flex: c.mastery_counts[m] }}
                            title={`${MASTERY_LABEL[m]}: ${c.mastery_counts[m]}`}
                          />
                        ) : null,
                      )}
                    </div>
                  )}
                </Link>
              )
            })}
          </div>
        )}
      </section>

      <section className="card new-course">
        <h3>New course</h3>
        <form className="row-form" onSubmit={createCourse}>
          <label>
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Planning, Search & Reasoning" />
          </label>
          <label>
            <span>
              Exam date <span className="muted">(optional)</span>
            </span>
            <input type="date" value={examDate} onChange={(e) => setExamDate(e.target.value)} />
          </label>
          <button className="btn primary" disabled={!name.trim()}>
            Create
          </button>
        </form>
        <p className="muted small">With an exam date the course defaults to "have to" mode and reviews are scheduled before the exam.</p>
      </section>
    </div>
  )
}
