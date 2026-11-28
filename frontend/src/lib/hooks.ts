import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryKey,
} from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { apiFetch, errorMessage, type ApiOptions } from '@/lib/api'

export function useApiQuery<T>(
  key: QueryKey,
  path: string | null,
  opts?: { refetchInterval?: number },
) {
  return useQuery({
    queryKey: key,
    queryFn: () => apiFetch<T>(path!),
    enabled: !!path,
    placeholderData: keepPreviousData,
    refetchInterval: opts?.refetchInterval,
  })
}

/** POST/PUT/PATCH/DELETE with toast feedback and cache invalidation. */
export function useApiAction<TBody = unknown, TResult = unknown>(
  build: (body: TBody) => { path: string; method?: ApiOptions['method']; body?: unknown },
  opts: { success?: string | ((r: TResult) => string); invalidate?: QueryKey[] } = {},
) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: TBody) => {
      const req = build(body)
      return apiFetch<TResult>(req.path, { method: req.method ?? 'POST', body: req.body })
    },
    onSuccess: (r) => {
      if (opts.success)
        toast.success(typeof opts.success === 'function' ? opts.success(r) : opts.success)
      for (const key of opts.invalidate ?? []) void qc.invalidateQueries({ queryKey: key })
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
}

export function rupeesToPaise(v: string | number): number {
  return Math.round(Number(v) * 100)
}

export function paiseToRupees(v: number): number {
  return Math.round(v) / 100
}

/** Tracks whether the viewport has scrolled past a threshold, using hysteresis to avoid flicker. */
export function useScrolled(enterY = 36, exitY = 12): boolean {
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const onScroll = () => {
      const y = window.scrollY
      setScrolled((prev) => (prev ? y > exitY : y > enterY))
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [enterY, exitY])

  return scrolled
}
