import { useState } from 'react'
import { Link } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { ErrorState, StatusBadge } from '@/components/states'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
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
import { Pager } from '@/features/hotel-dashboard/BookingsPage'
import { dateTime, formatINR } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

interface PaymentsData {
  items: {
    id: string
    booking_code: string
    amount: number
    status: string
    purpose: string
    method: string | null
    order_id: string
    error: string | null
    created_at: string
  }[]
  total: number
  page: number
  page_size: number
  refunds: {
    id: string
    booking_code: string
    amount: number
    status: string
    reason: string
    error: string | null
    created_at: string
  }[]
}

export function PaymentsPage() {
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const { data, isPending, error, refetch } = useApiQuery<PaymentsData>(
    ['admin-payments', status, page],
    `/api/v1/admin/payments?page=${page}${status ? `&status=${status}` : ''}`,
  )
  return (
    <>
      <PageHeader
        title="Payments & refunds"
        description="Razorpay orders, captured payments, failures and refunds."
      />
      <div className="mb-4">
        <Select
          value={status || 'all'}
          onValueChange={(val) => {
            setStatus(val === 'all' ? '' : val)
            setPage(1)
          }}
        >
          <SelectTrigger className="h-10 min-w-[160px]" aria-label="Status">
            <SelectValue placeholder="All payments" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            <SelectItem value="all">All payments</SelectItem>
            <SelectItem value="captured">Captured</SelectItem>
            <SelectItem value="created">Created (unpaid)</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending || !data ? (
        <Skeleton className="h-80" />
      ) : (
        <div className="grid gap-6">
          <div className="bg-card overflow-hidden rounded-xl border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Booking</TableHead>
                  <TableHead>Order</TableHead>
                  <TableHead>Method</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>When</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((p) => (
                  <TableRow key={p.id}>
                    <TableCell>
                      <Link
                        to={`/admin/bookings/${p.booking_code}`}
                        className="font-mono text-xs font-semibold hover:underline"
                      >
                        {p.booking_code}
                      </Link>
                    </TableCell>
                    <TableCell className="text-muted-foreground font-mono text-xs">
                      {p.order_id}
                    </TableCell>
                    <TableCell>{p.method ?? '—'}</TableCell>
                    <TableCell>
                      <StatusBadge status={p.status} />
                      {p.error ? <div className="text-destructive text-xs">{p.error}</div> : null}
                    </TableCell>
                    <TableCell className="text-xs">{dateTime(p.created_at)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatINR(p.amount)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager data={data} page={page} setPage={setPage} />
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Recent refunds</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {data.refunds.length ? (
                data.refunds.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap justify-between gap-2 rounded-lg border px-3 py-2"
                  >
                    <span>
                      <Link
                        to={`/admin/bookings/${r.booking_code}`}
                        className="font-mono text-xs font-semibold hover:underline"
                      >
                        {r.booking_code}
                      </Link>{' '}
                      · {r.reason}
                      {r.error ? <span className="text-destructive"> · {r.error}</span> : null}
                    </span>
                    <span className="flex items-center gap-2">
                      <StatusBadge status={r.status} />{' '}
                      <span className="tabular-nums">{formatINR(r.amount)}</span>
                    </span>
                  </div>
                ))
              ) : (
                <p className="text-muted-foreground">No refunds yet.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </>
  )
}
