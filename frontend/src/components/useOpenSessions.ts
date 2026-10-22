import { useEffect, useState } from 'react'
import { api } from '../api'
import type { SessionSummary } from '../types'

/** Started sessions of a course that haven't ended, newest first. */
export function useOpenSessions(courseId: number): SessionSummary[] {
  const [open, setOpen] = useState<SessionSummary[]>([])
  useEffect(() => {
    let live = true
    api<SessionSummary[]>(`/courses/${courseId}/sessions`).then(
      (rows) => live && setOpen(rows.filter((s) => !s.ended_at)),
      () => {},
    )
    return () => {
      live = false
    }
  }, [courseId])
  return open
}
