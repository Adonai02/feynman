import type { StudyEvent } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let message = `${res.status} ${res.statusText}`
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') message = body.detail
    else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join('; ')
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, message)
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init
  const res = await fetch(`/api${path}`, {
    ...rest,
    headers: json !== undefined ? { 'Content-Type': 'application/json', ...rest.headers } : rest.headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
  if (!res.ok) throw await parseError(res)
  return res.json() as Promise<T>
}

/** POST that returns a Server-Sent Events stream; calls onEvent for each event. */
export async function stream(path: string, body: unknown, onEvent: (e: StudyEvent) => void): Promise<void> {
  const res = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok || !res.body) throw await parseError(res)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const chunk = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      for (const line of chunk.split('\n')) {
        if (line.startsWith('data: ')) onEvent(JSON.parse(line.slice(6)))
      }
    }
  }
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso)
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function relativeDue(iso: string | null | undefined): string {
  if (!iso) return '—'
  const days = Math.round((new Date(iso).getTime() - Date.now()) / 86_400_000)
  if (days <= 0) return 'due now'
  if (days === 1) return 'tomorrow'
  return `in ${days} days`
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return '—'
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hours = Math.round(mins / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return days === 1 ? 'yesterday' : `${days} days ago`
}

export const MASTERY_LABEL: Record<string, string> = {
  unseen: 'Not studied',
  learning: 'Learning',
  passed_once: 'Passed once',
  mastered: 'Mastered',
}

export const PHASE_LABEL: Record<string, string> = {
  PREREQ_CHECK: 'Background check',
  PROBE: 'Predict',
  EXPLAIN: 'Explain',
  EXAMPLES: 'Examples',
  CHECK: 'Check',
  DIAGNOSE: 'Repair',
  FORMAL: 'Formal version',
  MAKE_SOMETHING: 'Make something',
  DONE: 'Done',
}
