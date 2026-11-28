import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { apiFetch, errorMessage } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'

export interface WishlistItem {
  hotel_id: string
  slug: string
  name: string
  city: string
  star_category: number
  rating_avg: number
  rating_count: number
  photo: string | null
  added_at: string
}

export function useWishlist() {
  const user = useAuthStore((s) => s.user)
  return useQuery({
    queryKey: ['wishlist'],
    queryFn: () => apiFetch<WishlistItem[]>('/api/v1/wishlist'),
    enabled: user?.role === 'guest',
  })
}

export function useToggleWishlist() {
  const qc = useQueryClient()
  const user = useAuthStore((s) => s.user)
  return useMutation({
    mutationFn: async ({ hotelId, saved }: { hotelId: string; saved: boolean }) => {
      if (!user) throw new Error('Sign in to save hotels.')
      await apiFetch(`/api/v1/wishlist/${hotelId}`, { method: saved ? 'DELETE' : 'POST' })
      return !saved
    },
    onSuccess: (nowSaved) => {
      void qc.invalidateQueries({ queryKey: ['wishlist'] })
      toast.success(nowSaved ? 'Saved to your wishlist' : 'Removed from wishlist')
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
}
