import { subDays } from 'date-fns'
import { Bot, Building2, CalendarCheck, IndianRupee, Percent, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { PageHeader } from '@/app/DashboardLayout'
import { Stat } from '@/components/stat'
import { ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { formatINR, shortDate, STATUS_LABEL, toISODate } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

interface Stats {
  totals: {
    bookings: number
    gmv: number
    commission: number
    cancellation_rate: number
    active_hotels: number
    pending_hotels: number
    new_users: number
    chatbot_bookings: number
    pending_cancel_requests: number
    reported_reviews: number
  }
  series: { date: string; bookings: number; gmv: number }[]
  top_hotels: { hotel_id: string; name: string; city: string; gmv: number }[]
  top_cities: { city: string; gmv: number }[]
  status_breakdown: Record<string, number>
}

export function OverviewPage() {
  const [start, setStart] = useState(() => toISODate(subDays(new Date(), 29)))
  const [end, setEnd] = useState(() => toISODate(new Date()))
  const { data, isPending, error, refetch } = useApiQuery<Stats>(
    ['admin-stats', start, end],
    `/api/v1/admin/stats?start=${start}&end=${end}`,
  )

  return (
    <>
      <PageHeader
        title="Overview"
        description="Platform performance at a glance."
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
          </>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <>
          {data.totals.pending_hotels ||
          data.totals.pending_cancel_requests ||
          data.totals.reported_reviews ? (
            <div className="mb-6 flex flex-wrap gap-2">
              {data.totals.pending_hotels ? (
                <Link to="/admin/hotels?status=pending">
                  <Badge variant="warning">
                    {data.totals.pending_hotels} hotel(s) awaiting approval
                  </Badge>
                </Link>
              ) : null}
              {data.totals.pending_cancel_requests ? (
                <Link to="/admin/bookings">
                  <Badge variant="warning">
                    {data.totals.pending_cancel_requests} hotel cancellation request(s)
                  </Badge>
                </Link>
              ) : null}
              {data.totals.reported_reviews ? (
                <Link to="/admin/moderation">
                  <Badge variant="warning">{data.totals.reported_reviews} reported review(s)</Badge>
                </Link>
              ) : null}
            </div>
          ) : null}
          <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3 min-[1800px]:grid-cols-6">
            <Stat
              label="Gross booking value"
              value={formatINR(data.totals.gmv)}
              icon={IndianRupee}
            />
            <Stat
              label="Commission earned"
              value={formatINR(data.totals.commission)}
              icon={IndianRupee}
            />
            <Stat
              label="Bookings"
              value={data.totals.bookings}
              hint={`${data.totals.chatbot_bookings} via assistant`}
              icon={CalendarCheck}
            />
            <Stat
              label="Cancellation rate"
              value={`${data.totals.cancellation_rate}%`}
              icon={Percent}
            />
            <Stat
              label="Live hotels"
              value={data.totals.active_hotels}
              hint={`${data.totals.pending_hotels} pending`}
              icon={Building2}
            />
            <Stat label="New users" value={data.totals.new_users} icon={UserPlus} />
          </div>
          <div className="grid gap-6 lg:grid-cols-[1fr_320px] xl:grid-cols-[1fr_380px]">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Daily bookings</CardTitle>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.series} margin={{ left: -20, right: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis
                      dataKey="date"
                      tickFormatter={(d: string) => shortDate(d).slice(4)}
                      tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                    />
                    <Tooltip
                      contentStyle={{
                        background: 'var(--popover)',
                        border: '1px solid var(--border)',
                        borderRadius: 8,
                      }}
                    />
                    <Bar
                      dataKey="bookings"
                      fill="var(--primary)"
                      radius={[4, 4, 0, 0]}
                      name="Bookings"
                    />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
            <div className="grid content-start gap-6">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Top hotels</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-2 text-sm">
                  {data.top_hotels.length ? (
                    data.top_hotels.map((h) => (
                      <Link
                        key={h.hotel_id}
                        to={`/admin/hotels/${h.hotel_id}`}
                        className="flex justify-between gap-2 hover:underline"
                      >
                        <span className="truncate">
                          {h.name} <span className="text-muted-foreground">· {h.city}</span>
                        </span>
                        <span className="font-semibold tabular-nums">{formatINR(h.gmv)}</span>
                      </Link>
                    ))
                  ) : (
                    <p className="text-muted-foreground">No bookings in this range.</p>
                  )}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Bookings by status</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-1 text-sm">
                  {Object.entries(data.status_breakdown).map(([s, n]) => (
                    <div key={s} className="flex justify-between">
                      <span className="text-muted-foreground">{STATUS_LABEL[s] ?? s}</span>
                      <span className="font-semibold">{n}</span>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>
          </div>
          <p className="text-muted-foreground mt-4 flex items-center gap-1 text-xs">
            <Bot className="size-3.5" /> Assistant bookings are counted when the booking’s source is
            the chatbot.
          </p>
        </>
      )}
    </>
  )
}
