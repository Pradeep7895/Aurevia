import { Bell } from 'lucide-react'
import { useNavigate } from 'react-router'

import { EmptyState } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { notificationLink, useMarkRead, useNotifications } from '@/features/notifications/api'
import { dateTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

export function NotificationsPage() {
  const { data, isPending } = useNotifications(100)
  const markRead = useMarkRead()
  const role = useAuthStore((s) => s.user?.role)
  const navigate = useNavigate()
  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold tracking-tight">Notifications</h1>
        {data?.unread ? (
          <Button variant="outline" size="sm" onClick={() => markRead.mutate('all')}>
            Mark all read
          </Button>
        ) : null}
      </div>
      <div className="mt-6 grid gap-2">
        {isPending ? (
          <Skeleton className="h-60" />
        ) : data?.items.length ? (
          data.items.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => {
                if (!n.read_at) markRead.mutate(n.id)
                const link = notificationLink(n, role)
                if (link) navigate(link)
              }}
              className={cn(
                'bg-card hover:border-primary rounded-xl border p-4 text-left',
                !n.read_at && 'border-primary/40',
              )}
            >
              <div className="flex justify-between gap-3">
                <span className="font-semibold">{n.title}</span>
                <span className="text-muted-foreground text-xs whitespace-nowrap">
                  {dateTime(n.created_at)}
                </span>
              </div>
              {n.body ? <p className="text-muted-foreground mt-1 text-sm">{n.body}</p> : null}
            </button>
          ))
        ) : (
          <EmptyState icon={Bell} title="No notifications yet" />
        )}
      </div>
    </div>
  )
}
