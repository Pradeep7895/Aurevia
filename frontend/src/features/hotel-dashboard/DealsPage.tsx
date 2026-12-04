import { TicketPercent } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { EmptyState, ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useApiAction, useApiQuery } from '@/lib/hooks'

interface Deal {
  id: string
  name: string
  discount_pct: number
  description: string
  is_active: boolean
}

const EMPTY = {
  name: '',
  discount_pct: '10',
  min_days_ahead: '',
  max_days_ahead: '',
  min_nights: '',
  stay_from: '',
  stay_to: '',
}
const PRESETS = [
  { label: 'Early bird', values: { name: 'Early bird', discount_pct: '15', min_days_ahead: '30' } },
  {
    label: 'Last minute',
    values: { name: 'Last minute', discount_pct: '10', max_days_ahead: '3' },
  },
  { label: 'Long stay', values: { name: 'Long stay', discount_pct: '12', min_nights: '5' } },
]

const num = (v: string) => (v.trim() ? Number(v) : null)

export function DealsPage() {
  const [form, setForm] = useState(EMPTY)
  const { data, isPending, error, refetch } = useApiQuery<Deal[]>(
    ['hotel-deals'],
    '/api/v1/hotel/deals',
  )
  const create = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/deals',
      body: {
        name: form.name.trim(),
        discount_pct: Number(form.discount_pct),
        min_days_ahead: num(form.min_days_ahead),
        max_days_ahead: num(form.max_days_ahead),
        min_nights: num(form.min_nights),
        stay_from: form.stay_from || null,
        stay_to: form.stay_to || null,
      },
    }),
    { success: 'Deal is live', invalidate: [['hotel-deals']] },
  )
  const end = useApiAction<string>(
    (id) => ({ path: `/api/v1/hotel/deals/${id}`, method: 'DELETE' }),
    {
      success: 'Deal ended',
      invalidate: [['hotel-deals']],
    },
  )
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }))

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  return (
    <>
      <PageHeader
        title="Deals"
        description="Automatic discounts guests get at checkout, no code needed. If several apply, the biggest one wins."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
        <div className="grid content-start gap-4">
          {isPending || !data ? (
            <Skeleton className="h-40" />
          ) : data.length ? (
            data.map((d) => (
              <Card key={d.id}>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-6">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">{d.name}</span>
                      <Badge variant={d.is_active ? 'success' : 'outline'}>
                        {d.is_active ? 'Live' : 'Ended'}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground text-sm">{d.description}</p>
                  </div>
                  {d.is_active ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={end.isPending}
                      onClick={() => end.mutate(d.id)}
                    >
                      End deal
                    </Button>
                  ) : null}
                </CardContent>
              </Card>
            ))
          ) : (
            <EmptyState
              icon={TicketPercent}
              title="No deals yet"
              description="Create one to fill quiet dates or reward early planners."
            />
          )}
        </div>

        <Card className="self-start">
          <CardHeader>
            <CardTitle className="text-base">New deal</CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-4"
              onSubmit={(e) => {
                e.preventDefault()
                create.mutate(undefined, { onSuccess: () => setForm(EMPTY) })
              }}
            >
              <div className="flex flex-wrap gap-2">
                {PRESETS.map((p) => (
                  <Button
                    key={p.label}
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setForm({ ...EMPTY, ...p.values })}
                  >
                    {p.label}
                  </Button>
                ))}
              </div>
              <div className="grid grid-cols-[1fr_96px] gap-3">
                <Field label="Name" htmlFor="deal-name">
                  <Input id="deal-name" value={form.name} onChange={set('name')} maxLength={80} />
                </Field>
                <Field label="% off" htmlFor="deal-pct">
                  <Input
                    id="deal-pct"
                    type="number"
                    min={1}
                    max={50}
                    value={form.discount_pct}
                    onChange={set('discount_pct')}
                  />
                </Field>
              </div>
              <p className="text-muted-foreground text-xs">
                Conditions (optional). Every one you fill in must hold.
              </p>
              <div className="grid grid-cols-2 items-end gap-3">
                <Field label="Book at least … days ahead" htmlFor="deal-min-ahead">
                  <Input
                    id="deal-min-ahead"
                    type="number"
                    min={1}
                    value={form.min_days_ahead}
                    onChange={set('min_days_ahead')}
                  />
                </Field>
                <Field label="Check in within … days" htmlFor="deal-max-ahead">
                  <Input
                    id="deal-max-ahead"
                    type="number"
                    min={0}
                    value={form.max_days_ahead}
                    onChange={set('max_days_ahead')}
                  />
                </Field>
                <Field label="Minimum nights" htmlFor="deal-nights">
                  <Input
                    id="deal-nights"
                    type="number"
                    min={2}
                    value={form.min_nights}
                    onChange={set('min_nights')}
                  />
                </Field>
                <span />
                <Field label="Check-in from" htmlFor="deal-from">
                  <Input
                    id="deal-from"
                    type="date"
                    value={form.stay_from}
                    onChange={set('stay_from')}
                  />
                </Field>
                <Field label="Check-in until" htmlFor="deal-to">
                  <Input id="deal-to" type="date" value={form.stay_to} onChange={set('stay_to')} />
                </Field>
              </div>
              <Button type="submit" disabled={form.name.trim().length < 2 || create.isPending}>
                Start deal
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
