import { CalendarCheck } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import type { BookingSummary } from '@/features/booking/types'
import { BookingTable, type Paged, Pager } from '@/features/hotel-dashboard/BookingsPage'
import { shortDate, STATUS_LABEL } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'

interface CancelRequest {
  id: string
  booking_code: string
  hotel: string
  guest: string | null
  check_in: string
  reason: string
  created_at: string
}

export function AdminBookingsPage() {
  const navigate = useNavigate()
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const qs = new URLSearchParams({
    page: String(page),
    ...(status ? { status } : {}),
    ...(search ? { q: search } : {}),
  })
  const { data, isPending, error, refetch } = useApiQuery<Paged<BookingSummary>>(
    ['admin-bookings', status, search, page],
    `/api/v1/admin/bookings?${qs}`,
  )
  const requests = useApiQuery<CancelRequest[]>(
    ['cancel-requests'],
    '/api/v1/admin/cancel-requests',
  )
  const decide = useApiAction<{ id: string; approve: boolean }>(
    ({ id, approve }) => ({ path: `/api/v1/admin/cancel-requests/${id}`, body: { approve } }),
    {
      success: 'Decision recorded',
      invalidate: [['cancel-requests'], ['admin-bookings'], ['admin-stats']],
    },
  )

  return (
    <>
      <PageHeader title="Bookings" description="Every booking on the platform." />
      {requests.data?.length ? (
        <Card className="border-warning/40 mb-6">
          <CardHeader>
            <CardTitle className="text-base">Hotel cancellation requests</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3">
            {requests.data.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-lg border p-3 text-sm"
              >
                <div>
                  <div className="font-semibold">
                    {r.hotel} · {r.booking_code} · {r.guest}
                  </div>
                  <div className="text-muted-foreground text-xs">
                    Check-in {shortDate(r.check_in)}
                  </div>
                  <p className="mt-1">{r.reason}</p>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => decide.mutate({ id: r.id, approve: true })}
                  >
                    Approve & refund guest
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => decide.mutate({ id: r.id, approve: false })}
                  >
                    Reject
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
      <div className="mb-4 flex flex-wrap gap-2">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            setSearch(q)
            setPage(1)
          }}
        >
          <Input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Code, hotel, guest name or email"
            className="w-72"
            aria-label="Search bookings"
          />
          <Button type="submit" variant="outline">
            Search
          </Button>
        </form>
        <Select
          value={status || 'all'}
          onValueChange={(val) => {
            setStatus(val === 'all' ? '' : val)
            setPage(1)
          }}
        >
          <SelectTrigger className="h-10 min-w-[160px]" aria-label="Status">
            <SelectValue placeholder="All statuses" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            <SelectItem value="all">All statuses</SelectItem>
            {Object.entries(STATUS_LABEL).map(([k, v]) => (
              <SelectItem key={k} value={k}>
                {v}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending ? (
        <Skeleton className="h-80" />
      ) : data?.items.length ? (
        <>
          <BookingTable
            items={data.items}
            onOpen={(code) => navigate(`/admin/bookings/${code}`)}
            showHotel
          />
          <Pager data={data} page={page} setPage={setPage} />
        </>
      ) : (
        <EmptyState icon={CalendarCheck} title="No bookings found" />
      )}
    </>
  )
}
