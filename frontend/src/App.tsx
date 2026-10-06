import { useEffect, useState } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { api } from './api'
import { CoursePage } from './pages/CoursePage'
import { Home } from './pages/Home'
import { PlanPage } from './pages/PlanPage'
import { StudyPage } from './pages/StudyPage'

interface Health {
  ok: boolean
  gemini_key_set: boolean
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [down, setDown] = useState(false)

  useEffect(() => {
    api<Health>('/health').then(setHealth, () => setDown(true))
  }, [])

  return (
    <div className="app">
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-mark">F</span> Feynman
        </Link>
      </header>
      {down && <div className="banner error">The backend is not reachable. Start it with <code>make dev</code>.</div>}
      {health && !health.gemini_key_set && (
        <div className="banner warn">
          <code>GEMINI_API_KEY</code> is not set. Add it to <code>.env</code> and restart the backend.
        </div>
      )}
      <main className="content">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/courses/:courseId" element={<CoursePage />} />
          <Route path="/courses/:courseId/plan" element={<PlanPage />} />
          <Route path="/sessions/:sessionId" element={<StudyPage />} />
        </Routes>
      </main>
    </div>
  )
}
