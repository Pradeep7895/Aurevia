import { BedDouble, DoorOpen, IndianRupee, LogIn, LogOut, ScanLine, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { PageHeader } from '@/app/DashboardLayout'
import { Stat } from '@/components/stat'
import { RiskBadge } from '@/components/risk-badge'
import { ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import type { BookingSummary } from '@/features/booking/types'
import { QrScanner } from '@/features/hotel-dashboard/QrScanner'
import { apiFetch, errorMessage } from '@/lib/api'
import { formatINR, longDate, shortDate } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

interface Today {
  date: string
  arrivals: BookingSummary[]
  departures: BookingSummary[]
  in_house: BookingSummary[]
  overdue_arrivals: BookingSummary[]
  new_bookings: BookingSummary[]
  stats: {
    total_rooms: number
    occupied_tonight: number
    occupancy_pct: number
    tonight_revenue: number
    dirty_rooms: number
    arrivals: number
    departures: number
    in_house: number
  }
}

function List({ title, items, empty }: { title: string; items: BookingSummary[]; empty: string }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">
          {title} <span className="text-muted-foreground font-normal">({items.length})</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-1 pt-2">
        {items.length ? (
          items.map((b) => (
            <Link
              key={b.code}
              to={`/hotel/bookings/${b.code}`}
              className="hover:bg-muted flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm"
            >
              <span className="min-w-0">
                <span className="flex items-center gap-1.5">
                  <span className="truncate font-semibold">{b.guest_name ?? 'Guest'}</span>
                  <RiskBadge risk={b.guest_risk} />
                </span>
                <span className="text-muted-foreground block text-xs">
                  {b.code} · {shortDate(b.check_in)} → {shortDate(b.check_out)} · {b.rooms_count}{' '}
                  room{b.rooms_count === 1 ? '' : 's'}
                </span>
              </span>
              <StatusBadge status={b.status} />
            </Link>
          ))
        ) : (
          <p className="text-muted-foreground px-2 py-3 text-sm">{empty}</p>
        )}
      </CardContent>
    </Card>
  )
}

export function TodayPage() {
  const navigate = useNavigate()
  const { data, isPending, error, refetch } = useApiQuery<Today>(
    ['hotel-today'],
    '/api/v1/hotel/dashboard/today',
    { refetchInterval: 60_000 },
  )
  const [code, setCode] = useState('')
  const [scanning, setScanning] = useState(false)

  const lookup = async (token: string) => {
    try {
      const res = await apiFetch<{ code: string }>('/api/v1/hotel/verify-token', {
        method: 'POST',
        body: { token },
      })
      navigate(`/hotel/bookings/${res.code}`)
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  if (isPending || !data) return <Skeleton className="h-96" />
  const s = data.stats

  return (
    <>
      <PageHeader title="Today" description={longDate(data.date)} />
      <Card className="mb-6">
        <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
          <form
            className="flex flex-1 gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (code.trim()) void lookup(code.trim())
            }}
          >
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="Booking code, e.g. HMS-AB12CD"
              aria-label="Booking code"
            />
            <Button type="submit">Find</Button>
          </form>
          <Button variant="outline" onClick={() => setScanning(true)}>
            <ScanLine /> Scan voucher QR
          </Button>
        </CardContent>
      </Card>
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Occupancy tonight"
          value={`${s.occupancy_pct}%`}
          hint={`${s.occupied_tonight} of ${s.total_rooms} rooms`}
          icon={BedDouble}
        />
        <Stat label="Tonight’s revenue" value={formatINR(s.tonight_revenue)} icon={IndianRupee} />
        <Stat
          label="Arrivals / departures"
          value={`${s.arrivals} / ${s.departures}`}
          hint={`${s.in_house} guests in house`}
          icon={DoorOpen}
        />
        <Stat label="Rooms to clean" value={s.dirty_rooms} icon={Sparkles} />
      </div>
      <div className="grid gap-4 min-[1850px]:grid-cols-4 lg:grid-cols-2">
        <List title="Arrivals today" items={data.arrivals} empty="No arrivals today." />
        <List title="Departures" items={data.departures} empty="No departures due." />
        <List title="In house" items={data.in_house} empty="No guests checked in." />
        <List title="New bookings (24 h)" items={data.new_bookings} empty="No new bookings." />
        {data.overdue_arrivals.length ? (
          <List
            title="Didn’t arrive (mark no-show or check in)"
            items={data.overdue_arrivals}
            empty=""
          />
        ) : null}
      </div>
      <div className="text-muted-foreground mt-6 flex gap-4 text-xs">
        <span className="flex items-center gap-1">
          <LogIn className="size-3.5" /> Check guests in from their booking page
        </span>
        <span className="flex items-center gap-1">
          <LogOut className="size-3.5" /> Collect any balance before check-out
        </span>
      </div>
      <QrScanner
        open={scanning}
        onClose={() => setScanning(false)}
        onResult={(text) => {
          setScanning(false)
          void lookup(text)
        }}
      />
    </>
  )
}
