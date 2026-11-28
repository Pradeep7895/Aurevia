import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'

export interface Notification {
  id: string
  type: string
  title: string
  body: string
  data: Record<string, string>
  read_at: string | null
  created_at: string
}

export function useNotifications(limit = 20) {
  const user = useAuthStore((s) => s.user)
  return useQuery({
    queryKey: ['notifications', user?.id, limit],
    queryFn: () =>
      apiFetch<{ items: Notification[]; unread: number }>(`/api/v1/notifications?limit=${limit}`),
    enabled: !!user,
    refetchInterval: 30_000,
  })
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string | 'all') =>
      apiFetch(
        id === 'all' ? '/api/v1/notifications/read-all' : `/api/v1/notifications/${id}/read`,
        { method: 'POST' },
      ),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['notifications'] }),
  })
}

export function notificationLink(n: Notification, role: string | undefined): string | null {
  const code = n.data.code
  if (code)
    return role === 'hotel'
      ? `/hotel/bookings/${code}`
      : role === 'admin'
        ? `/admin/bookings/${code}`
        : `/bookings/${code}`
  if (n.data.hotel_id && role === 'admin') return `/admin/hotels/${n.data.hotel_id}`
  if (n.data.hotel_slug) return `/hotels/${n.data.hotel_slug}`
  if (n.type === 'new_review' && role === 'hotel') return '/hotel/reviews'
  if (n.type.startsWith('hotel_') && role === 'hotel') return '/hotel/property'
  if (n.type === 'review_reported') return '/admin/moderation'
  return null
}
