import { subDays } from 'date-fns'
import { BedDouble, Download, IndianRupee, Percent, TrendingUp } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { PageHeader } from '@/app/DashboardLayout'
import { Stat } from '@/components/stat'
import { ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { apiDownload, errorMessage } from '@/lib/api'
import { formatINR, shortDate, toISODate } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

interface Earnings {
  totals: {
    gross: number
    commission: number
    net: number
    bookings: number
    room_nights_sold: number
    adr: number
    occupancy_pct: number
    revpar: number
  }
  series: { date: string; gross: number; commission: number; net: number; bookings: number }[]
  payouts: {
    period_start: string
    period_end: string
    amount: number
    status: string
    reference: string | null
  }[]
}

export function EarningsPage() {
  const [start, setStart] = useState(() => toISODate(subDays(new Date(), 29)))
  const [end, setEnd] = useState(() => toISODate(new Date()))
  const { data, isPending, error, refetch } = useApiQuery<Earnings>(
    ['earnings', start, end],
    `/api/v1/hotel/reports/earnings?start=${start}&end=${end}`,
  )

  return (
    <>
      <PageHeader
        title="Earnings"
        description="Revenue, commission and key hotel metrics."
        actions={
          <>
            <Input
              type="date"
              value={start}
              max={end}
              onChange={(e) => setStart(e.target.value)}
              aria-label="From"
              className="w-40"
            />
            <Input
              type="date"
              value={end}
              min={start}
              onChange={(e) => setEnd(e.target.value)}
              aria-label="To"
              className="w-40"
            />
            <Button
              variant="outline"
              onClick={() =>
                apiDownload(
                  `/api/v1/hotel/reports/earnings.csv?start=${start}&end=${end}`,
                  `earnings-${start}-${end}.csv`,
                ).catch((e) => toast.error(errorMessage(e)))
              }
            >
              <Download /> CSV
            </Button>
          </>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat
              label="Net to you"
              value={formatINR(data.totals.net)}
              hint={`Gross ${formatINR(data.totals.gross)} · commission ${formatINR(data.totals.commission)}`}
              icon={IndianRupee}
            />
            <Stat
              label="Occupancy"
              value={`${data.totals.occupancy_pct}%`}
              hint={`${data.totals.room_nights_sold} room-nights sold`}
              icon={BedDouble}
            />
            <Stat
              label="ADR"
              value={formatINR(data.totals.adr)}
              hint="Average daily rate"
              icon={TrendingUp}
            />
            <Stat
              label="RevPAR"
              value={formatINR(data.totals.revpar)}
              hint={`${data.totals.bookings} bookings`}
              icon={Percent}
            />
          </div>
          <Card className="mb-6">
            <CardHeader>
              <CardTitle className="text-base">Daily revenue</CardTitle>
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={data.series.map((d) => ({ ...d, gross: d.gross / 100, net: d.net / 100 }))}
                  margin={{ left: 0, right: 8 }}
                >
                  <defs>
                    <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="var(--primary)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis
                    dataKey="date"
                    tickFormatter={(d: string) => shortDate(d).slice(4)}
                    tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                    tickFormatter={(v: number) => `₹${v >= 1000 ? `${Math.round(v / 1000)}k` : v}`}
                  />
                  <Tooltip
                    formatter={(v) => `₹${Number(v).toLocaleString('en-IN')}`}
                    contentStyle={{
                      background: 'var(--popover)',
                      border: '1px solid var(--border)',
                      borderRadius: 8,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="gross"
                    stroke="var(--primary)"
                    fill="url(#g)"
                    strokeWidth={2}
                    name="Gross"
                  />
                  <Area
                    type="monotone"
                    dataKey="net"
                    stroke="var(--accent)"
                    fillOpacity={0}
                    strokeWidth={2}
                    name="Net"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Payouts</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {data.payouts.length ? (
                data.payouts.map((p) => (
                  <div
                    key={p.period_start}
                    className="flex justify-between rounded-lg border px-3 py-2"
                  >
                    <span>
                      {shortDate(p.period_start)} – {shortDate(p.period_end)}
                    </span>
                    <span className="flex items-center gap-2 font-semibold">
                      {formatINR(p.amount)} <StatusBadge status={p.status} />
                    </span>
                  </div>
                ))
              ) : (
                <p className="text-muted-foreground">
                  Payouts are settled monthly. Your first settlement report will appear here.
                </p>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </>
  )
}
