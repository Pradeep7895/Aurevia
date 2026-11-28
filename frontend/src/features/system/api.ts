import { useQuery } from '@tanstack/react-query'

import { apiFetch } from '@/lib/api'

export interface Health {
  status: 'ok' | 'degraded'
  env: string
  db: 'ok' | 'error'
  redis: 'ok' | 'error'
  extensions: Record<string, boolean>
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    // 503 still carries a useful body ("degraded"), so don't throw on it.
    queryFn: () => apiFetch<Health>('/api/v1/health', { acceptStatus: [503] }),
    refetchInterval: 15_000,
    retry: false,
  })
}
