/**
 * Thin fetch wrapper. All server calls go through here (via TanStack Query hooks in features/*).
 * Errors follow the backend shape: {"error": {"code", "message", "details"?}}.
 * On a 401 it asks the auth layer to refresh the session once, then retries.
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details?: unknown

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

type TokenProvider = () => string | null
type RefreshHandler = () => Promise<boolean>

let getAccessToken: TokenProvider = () => null
let refreshHandler: RefreshHandler | null = null
let refreshInFlight: Promise<boolean> | null = null

export function setAccessTokenProvider(provider: TokenProvider) {
  getAccessToken = provider
}

export function setRefreshHandler(handler: RefreshHandler) {
  refreshHandler = handler
}

export interface ApiOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  /** Non-2xx statuses whose JSON body should be returned instead of thrown. */
  acceptStatus?: number[]
  /** Skip the automatic refresh-and-retry on 401 (used by auth endpoints). */
  skipRefresh?: boolean
}

export function apiUrl(path: string) {
  return `${BASE_URL}${path}`
}

async function rawFetch(path: string, options: ApiOptions): Promise<Response> {
  const { body, headers, acceptStatus: _a, skipRefresh: _s, ...init } = options
  const finalHeaders = new Headers(headers)
  finalHeaders.set('Accept', 'application/json')
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders.set('Content-Type', 'application/json')
  }
  const token = getAccessToken()
  if (token) finalHeaders.set('Authorization', `Bearer ${token}`)
  try {
    return await fetch(apiUrl(path), {
      ...init,
      headers: finalHeaders,
      credentials: 'include',
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Could not reach the server. Check your connection.')
  }
}

async function refreshOnce(): Promise<boolean> {
  if (!refreshHandler) return false
  refreshInFlight ??= refreshHandler().finally(() => {
    refreshInFlight = null
  })
  return refreshInFlight
}

export async function apiFetch<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const { acceptStatus = [], skipRefresh = false } = options
  let res = await rawFetch(path, options)

  if (res.status === 401 && !skipRefresh && getAccessToken()) {
    if (await refreshOnce()) res = await rawFetch(path, options)
  }

  const data: unknown = res.status === 204 ? null : await res.json().catch(() => null)
  if (res.ok || acceptStatus.includes(res.status)) return data as T

  const err = (data as { error?: { code?: string; message?: string; details?: unknown } } | null)
    ?.error
  throw new ApiError(
    res.status,
    err?.code ?? 'HTTP_ERROR',
    err?.message ?? `Request failed (${res.status})`,
    err?.details,
  )
}

/** Download a file (PDF, ICS) that needs the auth header. */
export async function apiDownload(path: string, filename: string): Promise<void> {
  let res = await rawFetch(path, {})
  if (res.status === 401 && (await refreshOnce())) res = await rawFetch(path, {})
  if (!res.ok) throw new ApiError(res.status, 'DOWNLOAD_FAILED', 'Could not download the file.')
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

/** Human message for any thrown error. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Something went wrong.'
}

/** Field errors from a 422 response, keyed by field name. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.code !== 'VALIDATION_ERROR') return {}
  const out: Record<string, string> = {}
  for (const d of (error.details as { loc: (string | number)[]; msg: string }[]) ?? []) {
    const field = d.loc[d.loc.length - 1]
    if (typeof field === 'string') out[field] = d.msg.replace(/^Value error, /, '')
  }
  return out
}
