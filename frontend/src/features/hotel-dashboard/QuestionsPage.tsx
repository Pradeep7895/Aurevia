import { EyeOff, MessageCircleQuestion } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import type { HotelQuestion } from '@/features/hotel/QuestionsSection'
import { longDate } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'

function QuestionCard({ q }: { q: HotelQuestion }) {
  const [text, setText] = useState(q.answer ?? '')
  const [editing, setEditing] = useState(!q.answer)
  const save = useApiAction<void>(
    () => ({
      path: `/api/v1/hotel/questions/${q.id}/answer`,
      method: 'PUT',
      body: { answer: text },
    }),
    { success: 'Answer published', invalidate: [['hotel-inbox-questions']] },
  )
  const hide = useApiAction<void>(() => ({ path: `/api/v1/hotel/questions/${q.id}/hide` }), {
    success: 'Question hidden',
    invalidate: [['hotel-inbox-questions']],
  })
  return (
    <Card>
      <CardContent className="grid gap-3 pt-6 text-sm">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <p className="font-semibold">{q.question}</p>
          <span className="flex items-center gap-2">
            {q.is_hidden ? <Badge variant="outline">Hidden</Badge> : null}
            {!q.answer ? <Badge variant="warning">Needs an answer</Badge> : null}
          </span>
        </div>
        <p className="text-muted-foreground text-xs">
          {q.asked_by} · {longDate(q.created_at)}
        </p>
        {editing ? (
          <div className="grid gap-2">
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={1000}
              placeholder="Your answer is shown publicly on your hotel page."
              aria-label={`Answer to: ${q.question}`}
            />
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                disabled={text.trim().length < 2 || save.isPending}
                onClick={() => save.mutate(undefined, { onSuccess: () => setEditing(false) })}
              >
                Publish answer
              </Button>
              {q.answer ? (
                <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
              ) : null}
            </div>
          </div>
        ) : (
          <div className="bg-muted/60 rounded-lg p-3">
            <span className="font-semibold">Your answer: </span>
            {q.answer}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          {!editing ? (
            <Button size="sm" variant="outline" onClick={() => setEditing(true)}>
              Edit answer
            </Button>
          ) : null}
          {!q.is_hidden ? (
            <Button
              size="sm"
              variant="ghost"
              disabled={hide.isPending}
              onClick={() => hide.mutate(undefined)}
            >
              <EyeOff /> Hide (spam or off-topic)
            </Button>
          ) : null}
        </div>
      </CardContent>
    </Card>
  )
}

export function QuestionsPage() {
  const { data, isPending, error, refetch } = useApiQuery<HotelQuestion[]>(
    ['hotel-inbox-questions'],
    '/api/v1/hotel/questions',
  )
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  if (isPending || !data) return <Skeleton className="h-96" />
  const open = data.filter((q) => !q.answer).length
  return (
    <>
      <PageHeader
        title="Questions"
        description={`Guests' questions from your hotel page. Answers are public.${open ? ` ${open} waiting for an answer.` : ''}`}
      />
      {data.length ? (
        <div className="grid gap-4">
          {data.map((q) => (
            <QuestionCard key={q.id} q={q} />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={MessageCircleQuestion}
          title="No questions yet"
          description="Guests can ask from your hotel page."
        />
      )}
    </>
  )
}
