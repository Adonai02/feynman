import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, formatDate, MASTERY_LABEL } from '../api'
import type { Course, Mastery } from '../types'

const ORDER: Mastery[] = ['mastered', 'passed_once', 'learning', 'unseen']

export function Home() {
  const [courses, setCourses] = useState<Course[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [examDate, setExamDate] = useState('')
  const [topic, setTopic] = useState('')
  const [drafting, setDrafting] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    api<Course[]>('/courses').then(setCourses, (e) => setError(e.message))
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
                  <p className="muted small">
                    {c.exam_date ? `Exam ${formatDate(c.exam_date)}` : c.has_materials ? 'No exam date' : 'Open topic'} ·{' '}
                    {total} concepts
                  </p>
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

      <section className="card">
        <h2>New course</h2>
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
