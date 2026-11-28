import { Building2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { type Paged, Pager } from '@/features/hotel-dashboard/BookingsPage'
import { useApiQuery } from '@/lib/hooks'
import { cn } from '@/lib/utils'

interface Row {
  id: string
  name: string
  city: string
  star_category: number
  status: string
  owner_name: string
  owner_email: string
  rating_avg: number
  rating_count: number
  rooms: number
  featured: boolean
  commission_pct: number | null
}

const STATUSES = ['', 'pending', 'approved', 'draft', 'rejected', 'suspended']

export function AdminHotelsPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? ''
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const qs = new URLSearchParams({
    page: String(page),
    ...(status ? { status } : {}),
    ...(search ? { q: search } : {}),
  })
  const { data, isPending, error, refetch } = useApiQuery<Paged<Row>>(
    ['admin-hotels', status, search, page],
    `/api/v1/admin/hotels?${qs}`,
  )

  return (
    <>
      <PageHeader title="Hotels" description="Approve new listings and manage live hotels." />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg border p-0.5">
          {STATUSES.map((s) => (
            <button
              key={s || 'all'}
              type="button"
              onClick={() => {
                setParams(s ? { status: s } : {})
                setPage(1)
              }}
              className={cn(
                'rounded-md px-3 py-1.5 text-sm font-medium capitalize',
                status === s ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
              )}
            >
              {s || 'All'}
            </button>
          ))}
        </div>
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
            placeholder="Name, city or owner email"
            className="w-64"
            aria-label="Search hotels"
          />
          <Button type="submit" variant="outline">
            Search
          </Button>
        </form>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending ? (
        <Skeleton className="h-80" />
      ) : data?.items.length ? (
        <>
          <div className="bg-card overflow-hidden rounded-xl border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Hotel</TableHead>
                  <TableHead>Owner</TableHead>
                  <TableHead>Rooms</TableHead>
                  <TableHead>Rating</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((h) => (
                  <TableRow
                    key={h.id}
                    className="cursor-pointer"
                    tabIndex={0}
                    onClick={() => navigate(`/admin/hotels/${h.id}`)}
                    onKeyDown={(e) => e.key === 'Enter' && navigate(`/admin/hotels/${h.id}`)}
                  >
                    <TableCell>
                      <div className="font-semibold">{h.name}</div>
                      <div className="text-muted-foreground text-xs">
                        {h.city} · {h.star_category}★{h.featured ? ' · featured' : ''}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div>{h.owner_name}</div>
                      <div className="text-muted-foreground text-xs">{h.owner_email}</div>
                    </TableCell>
                    <TableCell>{h.rooms}</TableCell>
                    <TableCell>
                      {h.rating_count ? `${h.rating_avg.toFixed(1)} (${h.rating_count})` : '—'}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={h.status} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager data={data} page={page} setPage={setPage} />
        </>
      ) : (
        <EmptyState icon={Building2} title="No hotels here" />
      )}
    </>
  )
}
