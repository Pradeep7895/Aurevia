import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { paiseToRupees, rupeesToPaise, useApiAction, useApiQuery } from '@/lib/hooks'

interface Settings {
  commission_pct: number
  hold_minutes: number
  gst_slabs: { max_tariff: number | null; rate_pct: number }[]
  addon_gst_pct: number
  bayesian_c: number
  review_window_days: number
  no_show_cutoff_hour: number
  max_rooms_per_booking: number
  convenience_fee: number
}

export function SettingsPage() {
  const { data, isPending, error, refetch } = useApiQuery<Settings>(
    ['admin-settings'],
    '/api/v1/admin/settings',
  )
  const [edited, setF] = useState<Settings | null>(null)
  const f = edited ?? data ?? null
  const save = useApiAction<Partial<Settings>>(
    (body) => ({ path: '/api/v1/admin/settings', method: 'PUT', body }),
    { success: 'Settings saved', invalidate: [['admin-settings']] },
  )

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  if (isPending || !f) return <Skeleton className="h-96" />
  const num = (k: keyof Settings) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setF({ ...f, [k]: Number(e.target.value.replace(/[^\d.]/g, '')) || 0 })

  return (
    <>
      <PageHeader
        title="Settings"
        description="Platform-wide business rules. Changes are recorded in the audit log."
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Bookings & commission</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            <Field label="Default commission (%)" htmlFor="s-comm">
              <Input id="s-comm" value={f.commission_pct} onChange={num('commission_pct')} />
            </Field>
            <Field label="Room hold at checkout (minutes)" htmlFor="s-hold">
              <Input id="s-hold" value={f.hold_minutes} onChange={num('hold_minutes')} />
            </Field>
            <Field label="No-show cutoff (hour, day after arrival)" htmlFor="s-ns">
              <Input
                id="s-ns"
                value={f.no_show_cutoff_hour}
                onChange={num('no_show_cutoff_hour')}
              />
            </Field>
            <Field label="Max rooms per booking" htmlFor="s-mr">
              <Input
                id="s-mr"
                value={f.max_rooms_per_booking}
                onChange={num('max_rooms_per_booking')}
              />
            </Field>
            <div className="sm:col-span-2">
              <Button
                onClick={() =>
                  save.mutate({
                    commission_pct: f.commission_pct,
                    hold_minutes: f.hold_minutes,
                    no_show_cutoff_hour: f.no_show_cutoff_hour,
                    max_rooms_per_booking: f.max_rooms_per_booking,
                  })
                }
              >
                Save
              </Button>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Reviews & ranking</CardTitle>
            <CardDescription>
              Bayesian C: how many “average” reviews each hotel starts with when ranking.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            <Field label="Bayesian C" htmlFor="s-bc">
              <Input id="s-bc" value={f.bayesian_c} onChange={num('bayesian_c')} />
            </Field>
            <Field label="Review window (days after check-out)" htmlFor="s-rw">
              <Input id="s-rw" value={f.review_window_days} onChange={num('review_window_days')} />
            </Field>
            <div className="sm:col-span-2">
              <Button
                onClick={() =>
                  save.mutate({
                    bayesian_c: f.bayesian_c,
                    review_window_days: f.review_window_days,
                  })
                }
              >
                Save
              </Button>
            </div>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>GST slabs</CardTitle>
            <CardDescription>
              Room GST depends on the per-night tariff. Verify these against current GST rules
              before launch.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3">
            {f.gst_slabs.map((s, i) => (
              <div key={i} className="grid grid-cols-[1fr_120px_auto] items-end gap-2">
                <Field
                  label={
                    i === f.gst_slabs.length - 1
                      ? 'Tariff above previous slab'
                      : 'Tariff up to (₹ / night)'
                  }
                  htmlFor={`gst-${i}`}
                >
                  <Input
                    id={`gst-${i}`}
                    disabled={s.max_tariff === null}
                    value={s.max_tariff === null ? 'No limit' : paiseToRupees(s.max_tariff)}
                    onChange={(e) =>
                      setF({
                        ...f,
                        gst_slabs: f.gst_slabs.map((x, j) =>
                          j === i
                            ? {
                                ...x,
                                max_tariff: rupeesToPaise(
                                  e.target.value.replace(/[^\d.]/g, '') || 0,
                                ),
                              }
                            : x,
                        ),
                      })
                    }
                  />
                </Field>
                <Field label="GST %" htmlFor={`gstp-${i}`}>
                  <Input
                    id={`gstp-${i}`}
                    value={s.rate_pct}
                    onChange={(e) =>
                      setF({
                        ...f,
                        gst_slabs: f.gst_slabs.map((x, j) =>
                          j === i ? { ...x, rate_pct: Number(e.target.value) || 0 } : x,
                        ),
                      })
                    }
                  />
                </Field>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Remove slab"
                  disabled={f.gst_slabs.length <= 1 || s.max_tariff === null}
                  onClick={() => setF({ ...f, gst_slabs: f.gst_slabs.filter((_, j) => j !== i) })}
                >
                  <Trash2 />
                </Button>
              </div>
            ))}
            <div className="grid grid-cols-[1fr_120px] items-end gap-2 sm:w-1/2">
              <Field label="GST on add-ons (%)" htmlFor="s-ag">
                <Input id="s-ag" value={f.addon_gst_pct} onChange={num('addon_gst_pct')} />
              </Field>
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  setF({
                    ...f,
                    gst_slabs: [
                      ...f.gst_slabs.slice(0, -1),
                      { max_tariff: 100000, rate_pct: 0 },
                      f.gst_slabs.at(-1)!,
                    ],
                  })
                }
              >
                <Plus /> Add slab
              </Button>
              <Button
                size="sm"
                onClick={() =>
                  save.mutate({
                    gst_slabs: [...f.gst_slabs].sort(
                      (a, b) => (a.max_tariff ?? Infinity) - (b.max_tariff ?? Infinity),
                    ),
                    addon_gst_pct: f.addon_gst_pct,
                  })
                }
              >
                Save GST
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
