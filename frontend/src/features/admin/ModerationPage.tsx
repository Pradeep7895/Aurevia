import { ShieldCheck } from 'lucide-react'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { dateTime } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'

interface Reported {
  report_id: string
  review_id: string
  hotel: string
  reason: string
  title: string
  body: string
  overall: number
  status: string
  created_at: string
}

export function ModerationPage() {
  const { data, isPending, error, refetch } = useApiQuery<Reported[]>(
    ['reported'],
    '/api/v1/admin/reviews/reported',
  )
  const moderate = useApiAction<{ id: string; action: string }>(
    ({ id, action }) => ({ path: `/api/v1/admin/reviews/${id}/moderate`, body: { action } }),
    { success: 'Review updated', invalidate: [['reported'], ['admin-stats']] },
  )
  return (
    <>
      <PageHeader
        title="Review moderation"
        description="Reviews guests reported as fake, abusive or off-topic."
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending ? (
        <Skeleton className="h-60" />
      ) : data?.length ? (
        <div className="grid gap-4">
          {data.map((r) => (
            <Card key={r.report_id}>
              <CardContent className="grid gap-2 pt-6 text-sm">
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-semibold">
                    {r.hotel} · {r.overall}★ “{r.title}”
                  </span>
                  <span className="text-muted-foreground text-xs">
                    Reported {dateTime(r.created_at)}
                  </span>
                </div>
                <p>{r.body}</p>
                <p className="bg-warning/10 rounded-lg p-2">
                  <span className="font-semibold">Report: </span>
                  {r.reason}
                </p>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => moderate.mutate({ id: r.review_id, action: 'hide' })}
                  >
                    Hide review
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => moderate.mutate({ id: r.review_id, action: 'dismiss' })}
                  >
                    Keep (dismiss report)
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={ShieldCheck}
          title="Nothing to review"
          description="Reported reviews show up here."
        />
      )}
    </>
  )
}
