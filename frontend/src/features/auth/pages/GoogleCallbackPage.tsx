import { zodResolver } from '@hookform/resolvers/zod'
import { AlertCircle, Link2, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { Field, FormError } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { safeNextRedirect } from '@/features/auth/pages/SignInPage'
import type { AuthResponse } from '@/features/auth/types'
import { ApiError, apiFetch, errorMessage } from '@/lib/api'
import { homePathFor, useAuthStore } from '@/stores/auth'

type GoogleAuthOut = AuthResponse & {
  next_path?: string | null
  linked?: boolean
}

type LinkPrompt = {
  link_token: string
  email: string
  next: string | null
}

const linkSchema = z.object({
  password: z.string().min(1, 'Enter your AUREVIA password'),
})

export function GoogleCallbackPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const completeSession = useAuthStore((s) => s.completeSession)
  const startedRef = useRef(false)

  // Errors visible straight from the URL are derived during render, not set from the effect.
  const oauthError = params.get('error')
  const paramError = oauthError
    ? oauthError === 'access_denied'
      ? 'Google sign-in was cancelled. You can try again or sign in with your email.'
      : 'Google authentication could not be completed. Please try again.'
    : !params.get('code') || !params.get('state')
      ? 'Invalid Google callback parameters. Please start sign-in again.'
      : null
  const [requestError, setError] = useState<string | null>(null)
  const error = paramError ?? requestError
  const [linkPrompt, setLinkPrompt] = useState<LinkPrompt | null>(null)
  const [linkError, setLinkError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof linkSchema>>({ resolver: zodResolver(linkSchema) })

  useEffect(() => {
    if (startedRef.current || paramError) return
    startedRef.current = true
    const code = params.get('code')
    const state = params.get('state')

    apiFetch<GoogleAuthOut>('/api/v1/auth/google/callback', {
      method: 'POST',
      body: { code, state },
      skipRefresh: true,
    })
      .then((res) => {
        const user = completeSession(res)
        toast.dismiss()
        toast.success(
          res.linked ? 'Google account linked!' : `Welcome, ${user.full_name.split(' ')[0]}!`,
        )
        const next = safeNextRedirect(res.next_path ?? null)
        navigate(next ?? homePathFor(user.role), { replace: true })
      })
      .catch((e) => {
        if (e instanceof ApiError && e.code === 'ACCOUNT_LINK_REQUIRED') {
          const details = e.details as Partial<LinkPrompt> | undefined
          if (details?.link_token && details?.email) {
            setLinkPrompt({
              link_token: details.link_token,
              email: details.email,
              next: details.next ?? null,
            })
            return
          }
        }
        setError(errorMessage(e))
      })
  }, [completeSession, navigate, params, paramError])

  const submitLink = async (values: z.infer<typeof linkSchema>) => {
    if (!linkPrompt) return
    setLinkError(null)
    try {
      const res = await apiFetch<GoogleAuthOut>('/api/v1/auth/google/link', {
        method: 'POST',
        body: { link_token: linkPrompt.link_token, password: values.password },
        skipRefresh: true,
      })
      const user = completeSession(res)
      toast.dismiss()
      toast.success('Google account linked!')
      const next = safeNextRedirect(res.next_path ?? linkPrompt.next)
      navigate(next ?? homePathFor(user.role), { replace: true })
    } catch (e) {
      setLinkError(errorMessage(e))
    }
  }

  if (linkPrompt) {
    return (
      <AuthLayout
        title="Link your Google account"
        subtitle={`An AUREVIA account already exists for ${linkPrompt.email}. Confirm your password once to enable Google Sign-In.`}
      >
        <form onSubmit={handleSubmit(submitLink)} className="grid gap-4" noValidate>
          <FormError message={linkError} />
          <div className="bg-muted/40 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs">
            <Link2 className="text-primary size-4 shrink-0" />
            <span>Your existing role, stays, and hotel access will remain unchanged.</span>
          </div>
          <Field label="AUREVIA password" htmlFor="password" error={errors.password?.message}>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              {...register('password')}
            />
          </Field>
          <Button type="submit" size="lg" disabled={isSubmitting}>
            {isSubmitting ? <Loader2 className="animate-spin" /> : null}
            Confirm & link Google
          </Button>
          <Button variant="outline" asChild>
            <Link to="/signin">Back to sign in</Link>
          </Button>
        </form>
      </AuthLayout>
    )
  }

  if (error) {
    return (
      <AuthLayout title="Google sign-in failed">
        <div className="bg-card grid gap-4 rounded-xl border p-6 text-center">
          <AlertCircle className="text-destructive mx-auto size-9" />
          <p className="text-sm">{error}</p>
          <div className="grid gap-2 sm:grid-cols-2">
            <Button asChild>
              <Link to="/signin">Back to sign in</Link>
            </Button>
            <Button variant="outline" asChild>
              <Link to="/signup">Create an account</Link>
            </Button>
          </div>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Signing you in" subtitle="Verifying your Google account with AUREVIA…">
      <div className="bg-card flex flex-col items-center gap-3 rounded-xl border p-8 text-center">
        <Loader2 className="text-primary size-8 animate-spin" />
        <p className="text-muted-foreground text-sm">Just a moment…</p>
      </div>
    </AuthLayout>
  )
}
