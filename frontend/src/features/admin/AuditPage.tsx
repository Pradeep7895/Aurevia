import { ScrollText } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState } from '@/components/states'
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
import { dateTime } from '@/lib/format'
import { useApiQuery } from '@/lib/hooks'

interface Log {
  id: string
  actor: string | null
  action: string
  entity: string
  entity_id: string | null
  before: unknown
  after: unknown
  ip: string | null
  at: string
}

export function AuditPage() {
  const [q, setQ] = useState('')
  const [action, setAction] = useState('')
  const [page, setPage] = useState(1)
  const { data, isPending, error, refetch } = useApiQuery<Paged<Log>>(
    ['audit', action, page],
    `/api/v1/admin/audit-logs?page=${page}${action ? `&action=${encodeURIComponent(action)}` : ''}`,
  )
  return (
    <>
      <PageHeader title="Audit log" description="Who changed what, and when." />
      <form
        className="mb-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          setAction(q)
          setPage(1)
        }}
      >
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Filter by action, e.g. refund, approve"
          className="w-72"
          aria-label="Filter actions"
        />
        <Button type="submit" variant="outline">
          Filter
        </Button>
      </form>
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
                  <TableHead>When</TableHead>
                  <TableHead>Who</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((l) => (
                  <TableRow key={l.id}>
                    <TableCell className="text-xs whitespace-nowrap">{dateTime(l.at)}</TableCell>
                    <TableCell className="text-xs">
                      {l.actor ?? 'system'}
                      {l.ip ? <div className="text-muted-foreground">{l.ip}</div> : null}
                    </TableCell>
                    <TableCell>
                      <div className="font-mono text-xs font-semibold">{l.action}</div>
                      <div className="text-muted-foreground text-xs">
                        {l.entity} {l.entity_id?.slice(0, 8)}
                      </div>
                    </TableCell>
                    <TableCell
                      className="text-muted-foreground max-w-md truncate font-mono text-xs"
                      title={JSON.stringify({ before: l.before, after: l.after })}
                    >
                      {l.after ? JSON.stringify(l.after) : '—'}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager data={data} page={page} setPage={setPage} />
        </>
      ) : (
        <EmptyState icon={ScrollText} title="No entries" />
      )}
    </>
  )
}
