import { formatDistanceToNow, parseISO } from 'date-fns'
import { Bell } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { notificationLink, useMarkRead, useNotifications } from '@/features/notifications/api'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

export function NotificationBell() {
  const user = useAuthStore((s) => s.user)
  const role = user?.role
  const userId = user?.id
  const { data } = useNotifications(10)
  const markRead = useMarkRead()
  const navigate = useNavigate()
  const seen = useRef<Set<string> | null>(null)

  // Reset tracking when switching accounts or logging out/in.
  useEffect(() => {
    seen.current = null
  }, [userId])

  // Toast new incoming booking alerts ONLY for hotel partners in real-time.
  // Never toast for guests (guests see bookings in "My Bookings"), and never toast existing/past notifications on login.
  useEffect(() => {
    if (!data || role !== 'hotel') return
    if (seen.current === null) {
      seen.current = new Set(data.items.map((n) => n.id))
      return
    }
    for (const n of data.items) {
      if (!seen.current.has(n.id)) {
        seen.current.add(n.id)
        if (!n.read_at && n.type === 'new_booking') {
          toast.info(n.title, { description: n.body })
        }
      }
    }
  }, [data, role])

  const unread = data?.unread ?? 0
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative size-8 rounded-full"
          aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}
        >
          <Bell />
          {unread ? (
            <span className="bg-destructive absolute top-1 right-1 flex min-w-3.5 items-center justify-center rounded-full px-1 text-[9px] font-bold text-white">
              {unread > 9 ? '9+' : unread}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between border-b px-4 py-3">
          <span className="font-semibold">Notifications</span>
          {unread ? (
            <button
              type="button"
              className="text-primary text-xs font-semibold"
              onClick={() => markRead.mutate('all')}
            >
              Mark all read
            </button>
          ) : null}
        </div>
        <div className="max-h-96 overflow-y-auto">
          {data?.items.length ? (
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
                  'hover:bg-muted block w-full border-b px-4 py-3 text-left last:border-0',
                  !n.read_at && 'bg-primary/5',
                )}
              >
                <div className="flex items-start gap-2">
                  {!n.read_at ? (
                    <span className="bg-primary mt-1.5 size-2 shrink-0 rounded-full" />
                  ) : (
                    <span className="size-2 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <div className="text-sm font-semibold">{n.title}</div>
                    {n.body ? (
                      <div className="text-muted-foreground line-clamp-2 text-xs">{n.body}</div>
                    ) : null}
                    <div className="text-muted-foreground mt-0.5 text-[11px]">
                      {formatDistanceToNow(parseISO(n.created_at), { addSuffix: true })}
                    </div>
                  </div>
                </div>
              </button>
            ))
          ) : (
            <p className="text-muted-foreground px-4 py-8 text-center text-sm">
              You’re all caught up.
            </p>
          )}
        </div>
        <Link
          to="/notifications"
          className="text-primary block border-t px-4 py-2 text-center text-xs font-semibold"
        >
          See all
        </Link>
      </PopoverContent>
    </Popover>
  )
}
