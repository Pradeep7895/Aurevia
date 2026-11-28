import { MessageSquareQuote, Sparkles } from 'lucide-react'
import { useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { PageHeader } from '@/app/DashboardLayout'
import { RatingPill } from '@/components/rating'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import type { Review } from '@/features/hotels/types'
import { longDate, titleCase } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'

interface HotelReviews {
  items: Review[]
  total: number
  rating_avg: number
  rating_count: number
  sub_ratings: Record<string, number>
  trend: { month: string; avg: number; count: number }[]
  ai_summary: { summary?: string; pros?: string[]; cons?: string[] } | null
}

function ReplyBox({ review }: { review: Review }) {
  const [text, setText] = useState(review.reply?.body ?? '')
  const [open, setOpen] = useState(false)
  const save = useApiAction<void>(
    () => ({
      path: `/api/v1/hotel/reviews/${review.id}/reply`,
      method: 'PUT',
      body: { body: text },
    }),
    { success: 'Reply saved', invalidate: [['hotel-reviews']] },
  )
  if (!open) {
    return (
      <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
        <MessageSquareQuote /> {review.reply ? 'Edit reply' : 'Reply publicly'}
      </Button>
    )
  }
  return (
    <div className="grid gap-2">
      <Textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Thank the guest and address any concerns."
        aria-label="Reply"
      />
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={text.trim().length < 5 || save.isPending}
          onClick={() => save.mutate(undefined, { onSuccess: () => setOpen(false) })}
        >
          Publish reply
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </div>
  )
}

export function HotelReviewsPage() {
  const [unanswered, setUnanswered] = useState(false)
  const { data, isPending, error, refetch } = useApiQuery<HotelReviews>(
    ['hotel-reviews', unanswered],
    `/api/v1/hotel/reviews?unanswered=${unanswered}`,
  )
  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  if (isPending || !data) return <Skeleton className="h-96" />
  return (
    <>
      <PageHeader
        title="Reviews"
        description="Verified reviews from guests who stayed."
        actions={<RatingPill rating={data.rating_avg} count={data.rating_count} />}
      />
      <div className="mb-6 grid gap-4 lg:grid-cols-[1fr_320px]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Rating trend</CardTitle>
          </CardHeader>
          <CardContent className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.trend} margin={{ left: -20, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }} />
                <YAxis domain={[1, 5]} tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }} />
                <Tooltip
                  contentStyle={{
                    background: 'var(--popover)',
                    border: '1px solid var(--border)',
                    borderRadius: 8,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="avg"
                  stroke="var(--primary)"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  name="Average"
                />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-1.5 text-base">
              <Sparkles className="text-primary size-4" /> Summary
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm">
            <p>{data.ai_summary?.summary ?? 'A summary appears once you have reviews.'}</p>
            {Object.entries(data.sub_ratings).map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <span className="text-muted-foreground">{titleCase(k)}</span>
                <span className="font-semibold tabular-nums">{v.toFixed(1)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
      <label className="mb-4 flex items-center gap-2 text-sm">
        <Checkbox checked={unanswered} onCheckedChange={(c) => setUnanswered(!!c)} /> Only reviews
        without a reply
      </label>
      {data.items.length ? (
        <div className="grid gap-4">
          {data.items.map((r) => (
            <Card key={r.id}>
              <CardContent className="grid gap-3 pt-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2">
                    <span className="bg-primary text-primary-foreground rounded-md px-1.5 py-0.5 text-xs font-bold">
                      {r.overall}.0
                    </span>
                    <span className="font-semibold">{r.title}</span>
                  </span>
                  <span className="text-muted-foreground text-xs">
                    {r.author} · {longDate(r.created_at)}
                    {r.status === 'hidden' ? ' · hidden by moderation' : ''}
                  </span>
                </div>
                <p className="text-sm">{r.body}</p>
                {r.reply ? (
                  <div className="bg-muted/60 rounded-lg p-3 text-sm">
                    <span className="font-semibold">Your reply: </span>
                    {r.reply.body}
                  </div>
                ) : null}
                <ReplyBox review={r} />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={MessageSquareQuote}
          title="No reviews here"
          description="Guests can review after they check out."
        />
      )}
    </>
  )
}
