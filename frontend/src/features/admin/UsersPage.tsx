import { Users } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { EmptyState, ErrorState, StatusBadge } from '@/components/states'
import { Badge } from '@/components/ui/badge'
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
import { type Paged, Pager } from '@/features/hotel-dashboard/BookingsPage'
import { longDate } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'
import { useAuthStore } from '@/stores/auth'

interface UserRow {
  id: string
  email: string
  full_name: string
  phone: string | null
  role: string
  status: string
  email_verified: boolean
  created_at: string
}

export function UsersPage() {
  const me = useAuthStore((s) => s.user)
  const [role, setRole] = useState('')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const qs = new URLSearchParams({
    page: String(page),
    ...(role ? { role } : {}),
    ...(search ? { q: search } : {}),
  })
  const { data, isPending, error, refetch } = useApiQuery<Paged<UserRow>>(
    ['admin-users', role, search, page],
    `/api/v1/admin/users?${qs}`,
  )
  const update = useApiAction<{ id: string; body: Record<string, unknown> }>(
    ({ id, body }) => ({ path: `/api/v1/admin/users/${id}`, method: 'PATCH', body }),
    { success: 'User updated', invalidate: [['admin-users']] },
  )

  return (
    <>
      <PageHeader title="Users" description="Guests, hotel partners and Super Admin." />
      <div className="mb-4 flex flex-wrap gap-2">
        <Select
          value={role || 'all'}
          onValueChange={(val) => {
            setRole(val === 'all' ? '' : val)
            setPage(1)
          }}
        >
          <SelectTrigger className="h-10 min-w-[150px]" aria-label="Role">
            <SelectValue placeholder="All roles" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            <SelectItem value="all">All roles</SelectItem>
            <SelectItem value="guest">Guests</SelectItem>
            <SelectItem value="hotel">Hotel partners</SelectItem>
            <SelectItem value="admin">Admins</SelectItem>
          </SelectContent>
        </Select>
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
            placeholder="Name, email or phone"
            className="w-64"
            aria-label="Search users"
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
                  <TableHead>User</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Joined</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>
                      <div className="font-semibold">{u.full_name}</div>
                      <div className="text-muted-foreground text-xs">
                        {u.email}
                        {u.email_verified ? '' : ' · unverified'}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="capitalize">
                        {u.role}
                      </Badge>
                    </TableCell>
                    <TableCell>{longDate(u.created_at)}</TableCell>
                    <TableCell>
                      <StatusBadge status={u.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      {u.id !== me?.id ? (
                        u.status === 'active' ? (
                          <Button
                            size="sm"
                            variant="outline"
                            className="text-destructive"
                            onClick={() =>
                              confirm(`Suspend ${u.email}?`) &&
                              update.mutate({ id: u.id, body: { status: 'suspended' } })
                            }
                          >
                            Suspend
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => update.mutate({ id: u.id, body: { status: 'active' } })}
                          >
                            Reactivate
                          </Button>
                        )
                      ) : (
                        <span className="text-muted-foreground text-xs">You</span>
                      )}
                      {!u.email_verified ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() =>
                            update.mutate({ id: u.id, body: { email_verified: true } })
                          }
                        >
                          Verify
                        </Button>
                      ) : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Pager data={data} page={page} setPage={setPage} />
        </>
      ) : (
        <EmptyState icon={Users} title="No users found" />
      )}
    </>
  )
}
