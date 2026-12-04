import { MessageCircleQuestion } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { longDate } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'
import { useAuthStore } from '@/stores/auth'

export interface HotelQuestion {
  id: string
  question: string
  answer: string | null
  asked_by: string
  created_at: string
  answered_at: string | null
  is_hidden: boolean
}

/** Public Q&A: guests ask, the hotel answers, answered questions show here for everyone. */
export function QuestionsSection({ hotelId }: { hotelId: string }) {
  const user = useAuthStore((s) => s.user)
  const [text, setText] = useState('')
  const [sent, setSent] = useState(false)
  const { data, isPending } = useApiQuery<HotelQuestion[]>(
    ['hotel-questions', hotelId],
    `/api/v1/hotels/${hotelId}/questions`,
  )
  const ask = useApiAction<void>(
    () => ({ path: `/api/v1/hotels/${hotelId}/questions`, body: { question: text.trim() } }),
    { success: 'Question sent. The hotel’s answer will appear here.' },
  )

  return (
    <section aria-labelledby="questions-title" className="scroll-mt-24">
      <h2 id="questions-title" className="text-xl font-bold tracking-tight">
        Questions & answers
      </h2>
      <p className="text-muted-foreground text-sm">Answered by the hotel.</p>
      {isPending ? (
        <Skeleton className="mt-4 h-24 rounded-xl" />
      ) : data?.length ? (
        <ul className="mt-4 divide-y">
          {data.map((q) => (
            <li key={q.id} className="py-4 text-sm">
              <p className="font-semibold">Q: {q.question}</p>
              <p className="mt-1">A: {q.answer}</p>
              <p className="text-muted-foreground mt-1 text-xs">
                Asked by {q.asked_by} · answered {longDate(q.answered_at ?? q.created_at)}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground mt-4 flex items-center gap-2 text-sm">
          <MessageCircleQuestion className="size-4" /> No questions answered yet.
        </p>
      )}

      {user?.role === 'guest' ? (
        sent ? (
          <p className="text-success mt-4 text-sm" role="status">
            Thanks! You’ll get a notification when the hotel answers.
          </p>
        ) : (
          <form
            className="mt-4 grid gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              ask.mutate(undefined, {
                onSuccess: () => {
                  setText('')
                  setSent(true)
                },
              })
            }}
          >
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={500}
              placeholder="Ask about parking, early check-in, nearby places…"
              aria-label="Your question for the hotel"
            />
            <Button
              type="submit"
              variant="outline"
              className="justify-self-start"
              disabled={text.trim().length < 10 || ask.isPending}
            >
              Ask the hotel
            </Button>
          </form>
        )
      ) : !user ? (
        <p className="text-muted-foreground mt-4 text-sm">
          <Link to="/signin" className="text-primary font-semibold">
            Sign in
          </Link>{' '}
          to ask the hotel a question.
        </p>
      ) : null}
    </section>
  )
}
