import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, formatDate } from '../api'
import { ConfirmButton } from '../components/ConfirmButton'
import { OpenSessions } from '../components/OpenSessions'
import { useOpenSessions } from '../components/useOpenSessions'
import { MaterialsTab } from './MaterialsTab'
import { ProgressTab } from './ProgressTab'
import { SyllabusTab } from './SyllabusTab'
import type { Course, Mode } from '../types'

type Tab = 'materials' | 'syllabus' | 'progress'

export function CoursePage() {
  const { courseId } = useParams()
  const id = Number(courseId)
  const [params, setParams] = useSearchParams()
  const [course, setCourse] = useState<Course | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const openSessions = useOpenSessions(id)
  const navigate = useNavigate()

  const load = useCallback(() => api<Course>(`/courses/${id}`).then(setCourse, (e) => setError(e.message)), [id])
  useEffect(() => {
    load()
  }, [load])

  if (error) return <p className="error-text">{error}</p>
  if (!course) return <p className="muted">Loading…</p>

  const defaultTab: Tab = course.has_materials ? 'materials' : 'syllabus'
  const tab = (params.get('tab') as Tab) || defaultTab
  const tabs: Tab[] = course.has_materials ? ['materials', 'syllabus', 'progress'] : ['syllabus', 'progress']

  async function patch(fields: { exam_date?: string | null; default_mode?: Mode }) {
    try {
      setCourse(await api<Course>(`/courses/${id}`, { method: 'PATCH', json: fields }))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function remove() {
    try {
      await api(`/courses/${id}`, { method: 'DELETE' })
      navigate('/')
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <Link to="/" className="muted small">
            ← Courses
          </Link>
          <h1>{course.name}</h1>
          <div className="meta-row">
            {editing ? (
              <input
                type="date"
                defaultValue={course.exam_date ?? ''}
                autoFocus
                onBlur={(e) => {
                  setEditing(false)
                  patch({ exam_date: e.target.value || null })
                }}
              />
            ) : (
              <button className="btn link" onClick={() => setEditing(true)}>
                {course.exam_date ? `Exam ${formatDate(course.exam_date)}` : 'Set exam date'}
              </button>
            )}
            <span className="muted">·</span>
            <div className="segmented" role="group" aria-label="Default mode">
              {(['have_to', 'want_to'] as Mode[]).map((m) => (
                <button key={m} className={course.default_mode === m ? 'on' : ''} onClick={() => patch({ default_mode: m })}>
                  {m === 'have_to' ? 'Have to study' : 'Want to study'}
                </button>
              ))}
            </div>
          </div>
        </div>
        <Link to={`/courses/${id}/plan`} className={`btn large${openSessions.length ? '' : ' primary'}`}>
          {openSessions.length ? 'New session' : 'Study'}
        </Link>
      </div>

      <OpenSessions sessions={openSessions} />

      <nav className="tabs">
        {tabs.map((t) => (
          <button key={t} className={tab === t ? 'on' : ''} onClick={() => setParams({ tab: t })}>
            {t === 'materials' ? 'Materials' : t === 'syllabus' ? 'Syllabus' : 'Progress'}
          </button>
        ))}
      </nav>

      {tab === 'materials' && <MaterialsTab course={course} onChange={load} />}
      {tab === 'syllabus' && <SyllabusTab course={course} />}
      {tab === 'progress' && <ProgressTab course={course} />}

      <div className="page-end">
        <ConfirmButton
          label="Delete course"
          confirmLabel="Delete this course for good"
          note="This removes the syllabus, your progress, all sessions and the PDFs. It cannot be undone."
          onConfirm={remove}
        />
      </div>
    </div>
  )
}
