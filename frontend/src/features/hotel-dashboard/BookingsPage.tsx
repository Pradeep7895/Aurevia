import { CalendarCheck } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { RiskBadge } from '@/components/risk-badge'
import { EmptyState, ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { BookingSummary } from '@/features/booking/types'
import { formatINR, shortDate, STATUS_LABEL } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

export interface Paged<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export function Pager({
  data,
  page,
  setPage,
}: {
  data: { total: number; page_size: number }
  page: number
  setPage: (p: number) => void
}) {
  const pages = Math.max(1, Math.ceil(data.total / data.page_size))
  if (pages <= 1) return null
  return (
    <div className="mt-4 flex items-center justify-end gap-2 text-sm">
      <span className="text-muted-foreground">
        Page {page} of {pages}
      </span>
      <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>
        Previous
      </Button>
      <Button
        size="sm"
        variant="outline"
        disabled={page >= pages}
        onClick={() => setPage(page + 1)}
      >
        Next
      </Button>
    </div>
  )
}

export function BookingTable({
  items,
  onOpen,
  showHotel,
}: {
  items: BookingSummary[]
  onOpen: (code: string) => void
  showHotel?: boolean
}) {
  return (
    <div className="bg-card overflow-hidden rounded-xl border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Booking</TableHead>
            <TableHead>Guest</TableHead>
            {showHotel ? <TableHead>Hotel</TableHead> : null}
            <TableHead>Stay</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="text-right">Total</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((b) => (
            <TableRow
              key={b.code}
              className="cursor-pointer"
              onClick={() => onOpen(b.code)}
              tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && onOpen(b.code)}
            >
              <TableCell className="font-mono text-xs font-semibold">{b.code}</TableCell>
              <TableCell>
                <span className="flex flex-wrap items-center gap-1.5">
                  {b.guest_name ?? '—'} <RiskBadge risk={b.guest_risk} />
                </span>
              </TableCell>
              {showHotel ? <TableCell>{b.hotel_name}</TableCell> : null}
              <TableCell className="whitespace-nowrap">
                {shortDate(b.check_in)} → {shortDate(b.check_out)}
              </TableCell>
              <TableCell>
                <StatusBadge status={b.status} />
              </TableCell>
              <TableCell className="text-right tabular-nums">{formatINR(b.total)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

export function HotelBookingsPage() {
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
    ['hotel-bookings', status, search, page],
    `/api/v1/hotel/bookings?${qs}`,
  )

  return (
    <>
      <PageHeader
        title="Bookings"
        description="Every confirmed, in-house and past booking for your property."
      />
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
            placeholder="Search code or guest"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-64"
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
          <SelectTrigger className="h-10 min-w-[170px]" aria-label="Status">
            <SelectValue placeholder="All statuses" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            <SelectItem value="all">All statuses</SelectItem>
            {[
              'confirmed',
              'checked_in',
              'checked_out',
              'completed',
              'cancelled_by_guest',
              'cancelled_by_hotel',
              'no_show',
            ].map((s) => (
              <SelectItem key={s} value={s}>
                {STATUS_LABEL[s]}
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
          <BookingTable items={data.items} onOpen={(code) => navigate(`/hotel/bookings/${code}`)} />
          <Pager data={data} page={page} setPage={setPage} />
        </>
      ) : (
        <EmptyState
          icon={CalendarCheck}
          title="No bookings yet"
          description="Bookings appear here as soon as guests pay."
        />
      )}
    </>
  )
}
