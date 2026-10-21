import { useEffect, useMemo, useState } from 'react'
import { api, MASTERY_LABEL } from '../api'
import { SlideViewer, type SlideRef } from '../components/SlideViewer'
import type { Concept, Course } from '../types'

interface Draft {
  key: string
  name: string
  summary: string
  prereq_keys: string[]
  external_prereqs: string[]
  sim_idea: string
  concept?: Concept
}

let newCounter = 0

const SIM_STATUS = { ready: 'simulation built', building: 'building…', failed: 'last build failed', none: '' }

function toDraft(c: Concept): Draft {
  return {
    key: String(c.id),
    name: c.name,
    summary: c.summary,
    prereq_keys: c.prereq_ids.map(String),
    external_prereqs: c.external_prereqs,
    sim_idea: c.sim_idea ?? '',
    concept: c,
  }
}

export function SyllabusTab({ course }: { course: Course }) {
  const [concepts, setConcepts] = useState<Concept[] | null>(null)
  const [drafts, setDrafts] = useState<Draft[]>([])
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [slide, setSlide] = useState<SlideRef | null>(null)

  useEffect(() => {
    api<Concept[]>(`/courses/${course.id}/concepts`).then(
      (cs) => {
        setConcepts(cs)
        setDrafts(cs.map(toDraft))
      },
      (e) => setError(e.message),
    )
  }, [course.id])

  const names = useMemo(() => Object.fromEntries(drafts.map((d) => [d.key, d.name])), [drafts])
  const reviewed = concepts !== null && concepts.length > 0 && concepts.every((c) => c.reviewed_by_learner)

  function update(key: string, patch: Partial<Draft>) {
    setDrafts((ds) => ds.map((d) => (d.key === key ? { ...d, ...patch } : d)))
    setDirty(true)
  }

  function move(index: number, delta: number) {
    setDrafts((ds) => {
      const next = [...ds]
      const [item] = next.splice(index, 1)
      next.splice(Math.max(0, Math.min(next.length, index + delta)), 0, item)
      return next
    })
    setDirty(true)
  }

  function remove(key: string) {
    setDrafts((ds) =>
      ds.filter((d) => d.key !== key).map((d) => ({ ...d, prereq_keys: d.prereq_keys.filter((k) => k !== key) })),
    )
    setDirty(true)
  }

  function add() {
    const key = `new-${++newCounter}`
    setDrafts((ds) => [...ds, { key, name: '', summary: '', prereq_keys: [], external_prereqs: [], sim_idea: '' }])
    setOpen(key)
    setDirty(true)
  }

  async function save(accept: boolean) {
    setError(null)
    if (drafts.some((d) => !d.name.trim())) {
      setError('Every concept needs a name.')
      return
    }
    setSaving(true)
    try {
      const cs = await api<Concept[]>(`/courses/${course.id}/concepts`, {
        method: 'PUT',
        json: {
          accept,
          concepts: drafts.map((d) => ({
            key: d.key,
            name: d.name,
            summary: d.summary,
            prereq_keys: d.prereq_keys,
            external_prereqs: d.external_prereqs,
            sim_idea: d.sim_idea.trim() || null,
          })),
        },
      })
      setConcepts(cs)
      setDrafts(cs.map(toDraft))
      setDirty(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  if (concepts === null) return error ? <p className="error-text">{error}</p> : <p className="muted">Loading…</p>

  return (
    <div className="stack">
      <div className="toolbar">
        <p className="muted small grow">
          {reviewed
            ? 'You reviewed this list. Edit it any time; study sessions follow this order.'
            : 'Extracted automatically. Check the concepts, their order and prerequisites, then accept the list.'}
        </p>
        <button className="btn" onClick={add}>
          Add concept
        </button>
        <button className="btn" disabled={!dirty || saving} onClick={() => save(false)}>
          Save draft
        </button>
        <button className="btn primary" disabled={saving || (!dirty && reviewed)} onClick={() => save(true)}>
          {reviewed ? 'Save' : 'Accept list'}
        </button>
      </div>
      {error && <p className="error-text">{error}</p>}
      {drafts.length === 0 && (
        <p className="muted">
          No concepts yet. {course.has_materials ? 'Upload PDFs in Materials, or add concepts by hand.' : 'Add one.'}
        </p>
      )}

      <ol className="concept-list">
        {drafts.map((d, i) => {
          const isOpen = open === d.key
          const others = drafts.filter((o) => o.key !== d.key)
          return (
            <li key={d.key} className={`concept ${isOpen ? 'open' : ''}`}>
              <div className="concept-row">
                <span className="concept-index">{i + 1}</span>
                <button className="concept-name" onClick={() => setOpen(isOpen ? null : d.key)}>
                  <strong>{d.name || 'Untitled concept'}</strong>
                  {d.prereq_keys.length > 0 && (
                    <span className="muted small"> · needs {d.prereq_keys.map((k) => names[k]).join(', ')}</span>
                  )}
                </button>
                {d.concept && (
                  <span className={`pill m-${d.concept.state.mastery}`}>{MASTERY_LABEL[d.concept.state.mastery]}</span>
                )}
                <div className="row-actions">
                  <button className="icon-btn" onClick={() => move(i, -1)} disabled={i === 0} aria-label="Move up">
                    ↑
                  </button>
                  <button
                    className="icon-btn"
                    onClick={() => move(i, 1)}
                    disabled={i === drafts.length - 1}
                    aria-label="Move down"
                  >
                    ↓
                  </button>
                  <button className="icon-btn" onClick={() => remove(d.key)} aria-label="Remove">
                    ×
                  </button>
                </div>
              </div>
              {isOpen && (
                <div className="concept-edit">
                  <label>
                    Name
                    <input value={d.name} onChange={(e) => update(d.key, { name: e.target.value })} />
                  </label>
                  <label>
                    Summary
                    <textarea rows={2} value={d.summary} onChange={(e) => update(d.key, { summary: e.target.value })} />
                  </label>
                  <div>
                    <span className="label">Prerequisites</span>
                    <div className="chips">
                      {others.length === 0 && <span className="muted small">No other concepts.</span>}
                      {others.map((o) => {
                        const on = d.prereq_keys.includes(o.key)
                        return (
                          <button
                            key={o.key}
                            className={`chip ${on ? 'on' : ''}`}
                            onClick={() =>
                              update(d.key, {
                                prereq_keys: on ? d.prereq_keys.filter((k) => k !== o.key) : [...d.prereq_keys, o.key],
                              })
                            }
                          >
                            {o.name || 'Untitled'}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                  <label>
                    Simulation idea{' '}
                    <span className="muted">
                      (what the learner changes and watches; leave empty if nothing can be manipulated
                      {d.concept && d.concept.sim_status !== 'none' ? ` · ${SIM_STATUS[d.concept.sim_status]}` : ''})
                    </span>
                    <textarea rows={2} value={d.sim_idea} onChange={(e) => update(d.key, { sim_idea: e.target.value })} />
                  </label>
                  <label>
                    Assumed background{' '}
                    <span className="muted">(comma-separated; checked with a quick question before teaching)</span>
                    <input
                      defaultValue={d.external_prereqs.join(', ')}
                      onBlur={(e) =>
                        update(d.key, {
                          external_prereqs: e.target.value
                            .split(',')
                            .map((s) => s.trim())
                            .filter(Boolean),
                        })
                      }
                    />
                  </label>
                  {d.concept && d.concept.pages.length > 0 && (
                    <div>
                      <span className="label">Slides</span>
                      <div className="chips">
                        {d.concept.pages.map((p) => (
                          <button key={p.id} className="chip" onClick={() => setSlide({ pageId: p.id })}>
                            {p.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {d.concept && d.concept.sources.length > 0 && (
                    <div>
                      <span className="label">Sources</span>
                      <ul className="plain small">
                        {d.concept.sources.map((s) => (
                          <li key={s.url}>
                            <a href={s.url} target="_blank" rel="noreferrer">
                              {s.title || s.url}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {d.concept && d.concept.harvested_questions.length > 0 && (
                    <div>
                      <span className="label">Lecturer's questions</span>
                      <ul className="plain small">
                        {d.concept.harvested_questions.map((q) => (
                          <li key={q}>{q}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ol>
      <SlideViewer slide={slide} onClose={() => setSlide(null)} />
    </div>
  )
}
