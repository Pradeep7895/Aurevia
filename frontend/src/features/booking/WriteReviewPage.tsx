import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { Field, FormError } from '@/components/form'
import { StarInput } from '@/components/rating'
import { ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useBooking } from '@/features/booking/BookingDetailPage'
import { apiFetch, errorMessage } from '@/lib/api'
import { longDate } from '@/lib/format'

const CATEGORIES = [
  ['cleanliness', 'Cleanliness'],
  ['location', 'Location'],
  ['staff', 'Staff'],
  ['comfort', 'Comfort'],
  ['value', 'Value for money'],
  ['food', 'Food (optional)'],
] as const

export function WriteReviewPage() {
  const { code = '' } = useParams()
  const navigate = useNavigate()
  const { data: b, isPending, error } = useBooking(code)
  const [scores, setScores] = useState<Record<string, number>>({
    overall: 0,
    cleanliness: 0,
    location: 0,
    staff: 0,
    comfort: 0,
    value: 0,
    food: 0,
  })
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [photos, setPhotos] = useState<File[]>([])
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (isPending)
    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <Skeleton className="h-96" />
      </div>
    )
  if (error || !b)
    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <ErrorState error={error} />
      </div>
    )

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErr(null)
    const required = ['overall', 'cleanliness', 'location', 'staff', 'comfort', 'value']
    if (required.some((k) => !scores[k])) return setErr('Please rate every category.')
    if (title.trim().length < 3) return setErr('Add a short title.')
    if (body.trim().length < 20) return setErr('Tell us a bit more (at least 20 characters).')
    setBusy(true)
    try {
      const review = await apiFetch<{ id: string; held_for_review?: boolean }>('/api/v1/reviews', {
        method: 'POST',
        body: { booking_code: b.code, ...scores, food: scores.food || null, title, body },
      })
      for (const file of photos.slice(0, 5)) {
        const fd = new FormData()
        fd.append('file', file)
        await apiFetch(`/api/v1/reviews/${review.id}/photos`, { method: 'POST', body: fd })
      }
      toast.success(
        review.held_for_review
          ? 'Thanks for your review! It will appear once our team has checked it.'
          : 'Thanks for your review! You earned 50 points.',
      )
      navigate(`/hotels/${b.hotel_slug}#reviews`)
    } catch (e2) {
      setErr(errorMessage(e2))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <h1 className="text-2xl font-bold tracking-tight">Review your stay</h1>
      <p className="text-muted-foreground text-sm">
        {b.hotel_name} · {longDate(b.check_in)} – {longDate(b.check_out)}
      </p>
      <Card className="mt-6">
        <CardContent className="pt-6">
          <form onSubmit={submit} className="grid gap-5" noValidate>
            <FormError message={err} />
            <div className="bg-muted/50 rounded-xl p-4">
              <StarInput
                label="Overall"
                value={scores.overall ?? 0}
                onChange={(v) => setScores({ ...scores, overall: v })}
              />
            </div>
            <div className="grid gap-3">
              {CATEGORIES.map(([key, label]) => (
                <StarInput
                  key={key}
                  label={label}
                  value={scores[key] ?? 0}
                  onChange={(v) => setScores({ ...scores, [key]: v })}
                />
              ))}
            </div>
            <Field label="Title" htmlFor="title">
              <Input
                id="title"
                maxLength={150}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Sum it up in a few words"
              />
            </Field>
            <Field label="Your review" htmlFor="body" hint={`${body.length}/4000`}>
              <Textarea
                id="body"
                rows={6}
                maxLength={4000}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder="What did you like? What could be better?"
              />
            </Field>
            <Field label="Photos (optional, up to 5)" htmlFor="photos">
              <Input
                id="photos"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                multiple
                onChange={(e) => setPhotos(Array.from(e.target.files ?? []).slice(0, 5))}
              />
            </Field>
            <Button type="submit" size="lg" disabled={busy}>
              {busy ? <Loader2 className="animate-spin" /> : null} Submit review
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
