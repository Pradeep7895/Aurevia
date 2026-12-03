import { useQueryClient } from '@tanstack/react-query'
import { Flag, MessageSquareQuote, Sparkles, ThumbsUp } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { RatingPill, Stars } from '@/components/rating'
import { EmptyState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useReviews } from '@/features/hotels/api'
import type { HotelDetail, Review } from '@/features/hotels/types'
import { apiFetch, errorMessage } from '@/lib/api'
import { longDate, titleCase } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

const SUB_LABELS: Record<string, string> = {
  cleanliness: 'Cleanliness',
  location: 'Location',
  staff: 'Staff',
  comfort: 'Comfort',
  value: 'Value for money',
  food: 'Food',
}

function ReviewCard({ review, onHelpful }: { review: Review; onHelpful: () => void }) {
  const user = useAuthStore((s) => s.user)
  const report = async () => {
    const reason = window.prompt('Why are you reporting this review?')
    if (!reason || reason.trim().length < 5) return
    try {
      await apiFetch(`/api/v1/reviews/${review.id}/report`, { method: 'POST', body: { reason } })
      toast.success('Thanks, our team will take a look.')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }
  return (
    <article className="border-b py-5 last:border-0">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="bg-primary text-primary-foreground rounded-md px-1.5 py-0.5 text-xs font-bold">
              {review.overall}.0
            </span>
            <h4 className="font-semibold">{review.title}</h4>
          </div>
          <p className="text-muted-foreground mt-1 text-xs">
            {review.author}
            {review.traveller_type ? ` · ${titleCase(review.traveller_type)} trip` : ''} ·{' '}
            {longDate(review.created_at)} · Verified stay
          </p>
        </div>
      </div>
      <p className="mt-3 text-sm leading-relaxed whitespace-pre-line">{review.body}</p>
      {review.photos.length ? (
        <div className="mt-3 flex gap-2">
          {review.photos.map((p) => (
            <img
              key={p}
              src={p}
              alt=""
              className="size-20 rounded-lg object-cover"
              loading="lazy"
            />
          ))}
        </div>
      ) : null}
      {review.reply ? (
        <div className="bg-muted/60 mt-3 rounded-lg p-3 text-sm">
          <div className="mb-1 flex items-center gap-1 text-xs font-semibold">
            <MessageSquareQuote className="size-3.5" /> Response from the hotel
          </div>
          {review.reply.body}
        </div>
      ) : null}
      <div className="mt-3 flex items-center gap-3">
        <Button
          variant="ghost"
          size="sm"
          onClick={onHelpful}
          disabled={user?.role !== 'guest'}
          aria-pressed={review.helpful_by_me}
        >
          <ThumbsUp className={cn(review.helpful_by_me && 'fill-current')} /> Helpful (
          {review.helpful_count})
        </Button>
        {user?.role === 'guest' ? (
          <Button variant="ghost" size="sm" onClick={report}>
            <Flag /> Report
          </Button>
        ) : null}
      </div>
    </article>
  )
}

export function ReviewsSection({ hotel }: { hotel: HotelDetail }) {
  const [sort, setSort] = useState('recent')
  const [rating, setRating] = useState<number | undefined>()
  const [traveller, setTraveller] = useState<string | undefined>()
  const [page, setPage] = useState(1)
  const qc = useQueryClient()
  const { data, isPending } = useReviews(hotel.id, {
    sort,
    rating,
    traveller_type: traveller,
    page,
  })
  const summary = hotel.ai_review_summary

  const helpful = async (id: string) => {
    try {
      await apiFetch(`/api/v1/reviews/${id}/helpful`, { method: 'POST' })
      void qc.invalidateQueries({ queryKey: ['reviews', hotel.id] })
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <section id="reviews" aria-labelledby="reviews-title" className="scroll-mt-24">
      <h2 id="reviews-title" className="text-xl font-bold tracking-tight">
        Guest reviews
      </h2>
      {hotel.rating_count === 0 ? (
        <div className="mt-4">
          <EmptyState
            icon={MessageSquareQuote}
            title="No reviews yet"
            description="Reviews appear after guests complete a stay."
          />
        </div>
      ) : (
        <div className="mt-4 grid gap-6 lg:grid-cols-[280px_1fr]">
          <div className="grid content-start gap-4">
            <RatingPill rating={hotel.rating_avg} count={hotel.rating_count} />
            <div className="grid gap-2">
              {Object.entries(hotel.sub_ratings).map(([k, v]) => (
                <div key={k} className="grid gap-1 text-sm">
                  <div className="flex justify-between">
                    <span>{SUB_LABELS[k] ?? k}</span>
                    <span className="font-semibold tabular-nums">{v.toFixed(1)}</span>
                  </div>
                  <Progress value={(v / 5) * 100} className="h-1.5" />
                </div>
              ))}
            </div>
            {data ? (
              <div className="grid gap-1">
                {[5, 4, 3, 2, 1].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => {
                      setRating(rating === n ? undefined : n)
                      setPage(1)
                    }}
                    aria-pressed={rating === n}
                    className={cn(
                      'flex items-center gap-2 rounded px-1 text-xs',
                      rating === n && 'bg-primary/10',
                    )}
                  >
                    <Stars count={1} /> {n}
                    <span className="bg-muted h-1.5 flex-1 overflow-hidden rounded-full">
                      <span
                        className="bg-accent block h-full"
                        style={{
                          width: `${((data.distribution[String(n)] ?? 0) / Math.max(1, hotel.rating_count)) * 100}%`,
                        }}
                      />
                    </span>
                    <span className="text-muted-foreground w-6 text-right tabular-nums">
                      {data.distribution[String(n)] ?? 0}
                    </span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          <div>
            {summary?.summary ? (
              <div className="border-primary/20 bg-primary/5 mb-4 rounded-2xl border p-4">
                <div className="text-primary mb-1 flex items-center gap-1.5 text-xs font-bold tracking-wide uppercase">
                  <Sparkles className="size-3.5" /> What guests say
                </div>
                <p className="text-sm">{summary.summary}</p>
                <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
                  {summary.pros?.map((p) => (
                    <span
                      key={p}
                      className="bg-success/15 text-success rounded-full px-2 py-0.5 font-medium"
                    >
                      + {p}
                    </span>
                  ))}
                  {summary.cons?.map((c) => (
                    <span
                      key={c}
                      className="bg-destructive/10 text-destructive rounded-full px-2 py-0.5 font-medium"
                    >
                      − {c}
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <Select value={sort} onValueChange={(val) => setSort(val)}>
                <SelectTrigger
                  size="sm"
                  className="h-8 min-w-[135px] text-xs font-medium"
                  aria-label="Sort reviews"
                >
                  <SelectValue placeholder="Sort reviews" />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="recent">Most recent</SelectItem>
                  <SelectItem value="helpful">Most helpful</SelectItem>
                  <SelectItem value="highest">Highest rated</SelectItem>
                  <SelectItem value="lowest">Lowest rated</SelectItem>
                </SelectContent>
              </Select>
              <Select
                value={traveller ?? 'all'}
                onValueChange={(val) => {
                  setTraveller(val === 'all' ? undefined : val)
                  setPage(1)
                }}
              >
                <SelectTrigger
                  size="sm"
                  className="h-8 min-w-[135px] text-xs font-medium"
                  aria-label="Traveller type"
                >
                  <SelectValue placeholder="All travellers" />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="all">All travellers</SelectItem>
                  {['solo', 'couple', 'family', 'group', 'business'].map((t) => (
                    <SelectItem key={t} value={t}>
                      {titleCase(t)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="mt-2">
              {isPending ? (
                <Skeleton className="mt-4 h-40" />
              ) : data?.items.length ? (
                data.items.map((r) => (
                  <ReviewCard key={r.id} review={r} onHelpful={() => void helpful(r.id)} />
                ))
              ) : (
                <p className="text-muted-foreground py-6 text-sm">
                  No reviews match these filters.
                </p>
              )}
            </div>
            {data && data.total > data.page * data.page_size ? (
              <Button variant="outline" onClick={() => setPage(page + 1)}>
                More reviews
              </Button>
            ) : null}
          </div>
        </div>
      )}
    </section>
  )
}
