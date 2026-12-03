import { useCallback, useEffect, useRef, useState } from 'react'

import { apiFetch, apiUrl } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'
import { useLocationStore } from '@/stores/location'

export type Card = { card: string; data: Record<string, unknown> }
export type ChatItem =
  | { role: 'user'; content: string }
  | { role: 'assistant'; content: string }
  | { role: 'card'; card: Card }
export type Interrupt = { type: 'payment' | 'cancel' | 'confirm'; booking_code: string }

const THREAD_KEY_PREFIX = 'hms-chat-thread'

function keyFor(userId: string | undefined): string {
  return userId ? `${THREAD_KEY_PREFIX}:${userId}` : `${THREAD_KEY_PREFIX}:anon`
}

function readThread(userId: string | undefined): string | null {
  try {
    return localStorage.getItem(keyFor(userId))
  } catch {
    return null
  }
}

function writeThread(userId: string | undefined, id: string | null) {
  try {
    const key = keyFor(userId)
    if (id) localStorage.setItem(key, id)
    else localStorage.removeItem(key)
  } catch {
    /* ignore */
  }
}

async function* sse(response: Response): AsyncGenerator<{ event: string; data: unknown }> {
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx: number
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const raw = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      let event = 'message'
      let data = ''
      for (const line of raw.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7)
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      yield { event, data: data ? JSON.parse(data) : null }
    }
  }
}

export function useChat() {
  const userId = useAuthStore((s) => s.user?.id)
  const [threadId, setThreadId] = useState<string | null>(() => readThread(userId))
  const [items, setItems] = useState<ChatItem[]>([])
  const [status, setStatus] = useState<string | null>(null)
  const [streaming, setStreaming] = useState(false)
  const [interrupt, setInterrupt] = useState<Interrupt | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [available, setAvailable] = useState<boolean | null>(null)
  const loadedFor = useRef<string | null>(null)
  const prevUserId = useRef<string | undefined>(userId)

  useEffect(() => {
    if (prevUserId.current === userId) return
    prevUserId.current = userId
    loadedFor.current = null
    setItems([])
    setInterrupt(null)
    setError(null)
    setThreadId(readThread(userId))
  }, [userId])

  useEffect(() => {
    apiFetch<{ available: boolean }>('/api/v1/chat/status')
      .then((r) => setAvailable(r.available))
      .catch(() => setAvailable(false))
  }, [])

  // load history of the remembered thread
  useEffect(() => {
    if (!threadId || loadedFor.current === threadId || !available) return
    loadedFor.current = threadId
    apiFetch<{ messages: ChatItem[]; pending_interrupt: Interrupt | null }>(
      `/api/v1/chat/threads/${threadId}`,
    )
      .then((r) => {
        setItems(r.messages)
        setInterrupt(r.pending_interrupt)
      })
      .catch(() => {
        writeThread(userId, null)
        setThreadId(null)
      })
  }, [threadId, available, userId])

  const ensureThread = async () => {
    if (threadId) return threadId
    const t = await apiFetch<{ id: string }>('/api/v1/chat/threads', { method: 'POST' })
    writeThread(userId, t.id)
    loadedFor.current = t.id
    setThreadId(t.id)
    return t.id
  }

  const run = useCallback(
    async (path: (id: string) => string, body: Record<string, unknown>) => {
      setError(null)
      setStreaming(true)
      setStatus('Thinking…')
      try {
        const id = await ensureThread()
        const coords = useLocationStore.getState().coords
        const send = () => {
          const token = useAuthStore.getState().accessToken
          return fetch(apiUrl(path(id)), {
            method: 'POST',
            credentials: 'include',
            headers: {
              'Content-Type': 'application/json',
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            body: JSON.stringify({ ...body, lat: coords?.lat ?? null, lng: coords?.lng ?? null }),
          })
        }
        let res = await send()
        if (res.status === 401 && (await useAuthStore.getState().refresh())) res = await send()
        if (!res.ok) {
          const err = (await res.json().catch(() => null)) as {
            error?: { message?: string }
          } | null
          throw new Error(err?.error?.message ?? 'The assistant is unavailable right now.')
        }
        let assistantIndex = -1
        for await (const { event, data } of sse(res)) {
          const d = data as Record<string, unknown>
          if (event === 'token') {
            setStatus(null)
            setItems((cur) => {
              const next = [...cur]
              if (assistantIndex >= 0 && next[assistantIndex]?.role === 'assistant') {
                const prev = next[assistantIndex] as { role: 'assistant'; content: string }
                next[assistantIndex] = { role: 'assistant', content: prev.content + String(d.text) }
              } else {
                assistantIndex = next.length
                next.push({ role: 'assistant', content: String(d.text) })
              }
              return next
            })
          } else if (event === 'tool_start') {
            setStatus(String(d.text))
            assistantIndex = -1
          } else if (event === 'ui') {
            assistantIndex = -1
            setItems((cur) => [...cur, { role: 'card', card: d as unknown as Card }])
          } else if (event === 'interrupt') {
            setInterrupt(d as unknown as Interrupt)
          } else if (event === 'error') {
            setError(String(d.message))
          }
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Something went wrong.')
      } finally {
        setStreaming(false)
        setStatus(null)
      }
    },
    [threadId], // eslint-disable-line react-hooks/exhaustive-deps
  )

  const send = (text: string) => {
    setItems((cur) => [...cur, { role: 'user', content: text }])
    return run((id) => `/api/v1/chat/threads/${id}/messages`, { content: text })
  }

  const resume = (result: 'paid' | 'cancelled' | 'confirm' | 'decline') => {
    setInterrupt(null)
    return run((id) => `/api/v1/chat/threads/${id}/resume`, { result })
  }

  const reset = () => {
    writeThread(userId, null)
    loadedFor.current = null
    setThreadId(null)
    setItems([])
    setInterrupt(null)
    setError(null)
  }

  const open = (id: string) => {
    writeThread(userId, id)
    loadedFor.current = null
    setItems([])
    setThreadId(id)
  }

  return {
    threadId,
    items,
    status,
    streaming,
    interrupt,
    error,
    available,
    send,
    resume,
    reset,
    open,
  }
}
