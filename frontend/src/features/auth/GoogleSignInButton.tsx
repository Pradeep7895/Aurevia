import { Loader2 } from 'lucide-react'
import { useState } from 'react'

import { apiFetch, errorMessage } from '@/lib/api'
import { cn } from '@/lib/utils'

function GoogleMark() {
  return (
    <svg viewBox="0 0 24 24" className="size-4.5 shrink-0" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3.01h3.87c2.26-2.08 3.56-5.15 3.56-8.66Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3.01c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.11A11.99 11.99 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.28A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.38-2.28V6.61H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.39l4-3.11Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.77c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A11.99 11.99 0 0 0 1.28 6.61l4 3.11C6.23 6.88 8.88 4.77 12 4.77Z"
      />
    </svg>
  )
}

export function AuthDivider() {
  return (
    <div className="relative my-5 flex items-center" role="separator">
      <div className="border-border flex-1 border-t" />
      <span className="text-muted-foreground px-3 text-xs font-medium tracking-wider uppercase">
        OR
      </span>
      <div className="border-border flex-1 border-t" />
    </div>
  )
}

export function GoogleSignInButton({
  intent = 'login',
  next = null,
  label = 'Continue with Google',
  disabled = false,
  className,
}: {
  intent?: 'login' | 'link'
  next?: string | null
  label?: string
  disabled?: boolean
  className?: string
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const start = async () => {
    setError(null)
    setBusy(true)
    try {
      const res = await apiFetch<{ authorization_url: string }>('/api/v1/auth/google/authorize', {
        method: 'POST',
        body: { intent, next },
        skipRefresh: intent === 'login',
      })
      window.location.assign(res.authorization_url)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-2">
      <button
        type="button"
        onClick={start}
        disabled={disabled || busy}
        className={cn(
          'inline-flex h-11 w-full items-center justify-center gap-3 rounded-lg border border-[#747775]/60 bg-white px-4 text-sm font-medium text-[#1f1f1f] shadow-xs transition-colors',
          'focus-visible:ring-brand-gold hover:bg-[#f8fafc] focus-visible:ring-2 focus-visible:outline-none',
          'disabled:cursor-not-allowed disabled:opacity-60',
          className,
        )}
      >
        {busy ? <Loader2 className="size-4 animate-spin text-[#1f1f1f]" /> : <GoogleMark />}
        <span>{label}</span>
      </button>
      {error ? (
        <p role="alert" className="text-destructive text-center text-xs">
          {error}
        </p>
      ) : null}
    </div>
  )
}
