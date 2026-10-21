import { MotionConfig } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link, Route, Routes, useLocation } from 'react-router-dom'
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
  // The study screen is full height and has its own rail instead of the top bar.
  const studying = useLocation().pathname.startsWith('/sessions/')

  useEffect(() => {
    api<Health>('/health').then(setHealth, () => setDown(true))
  }, [])

  const banners = (
    <>
      {down && <div className="banner error">The backend is not reachable. Start it with <code>make dev</code>.</div>}
      {health && !health.gemini_key_set && (
        <div className="banner warn">
          <code>GEMINI_API_KEY</code> is not set. Add it to <code>.env</code> and restart the backend.
        </div>
      )}
    </>
  )

  return (
    <MotionConfig reducedMotion="user">
      {studying ? (
        <div className="app full">
          {banners}
          <Routes>
            <Route path="/sessions/:sessionId" element={<StudyPage />} />
          </Routes>
        </div>
      ) : (
        <div className="app">
          <header className="topbar">
            <Link to="/" className="brand">
              <span className="brand-mark">F</span> Feynman
            </Link>
          </header>
          {banners}
          <main className="content">
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/courses/:courseId" element={<CoursePage />} />
              <Route path="/courses/:courseId/plan" element={<PlanPage />} />
            </Routes>
          </main>
        </div>
      )}
    </MotionConfig>
  )
}
