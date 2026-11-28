import { zodResolver } from '@hookform/resolvers/zod'
import { CheckCircle2, CircleAlert, Loader2, MailCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { Field, FormError } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { apiFetch, errorMessage } from '@/lib/api'

export function ForgotPasswordPage() {
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<{ email: string }>({
    resolver: zodResolver(z.object({ email: z.string().trim().email('Enter a valid email') })),
  })

  const onSubmit = async ({ email }: { email: string }) => {
    setError(null)
    try {
      await apiFetch('/api/v1/auth/forgot-password', { method: 'POST', body: { email } })
      setSent(true)
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <AuthLayout
      title="Forgot your password?"
      subtitle="Enter your email and we’ll send you a reset link."
    >
      {sent ? (
        <div className="bg-card rounded-xl border p-6 text-center">
          <MailCheck className="text-primary mx-auto size-10" />
          <p className="mt-4 text-sm">If an account exists for that email, a link is on its way.</p>
          <Button asChild variant="outline" className="mt-6 w-full">
            <Link to="/signin">Back to sign in</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
          <FormError message={error} />
          <Field label="Email" htmlFor="email" error={errors.email?.message}>
            <Input id="email" type="email" autoComplete="email" {...register('email')} />
          </Field>
          <Button type="submit" size="lg" disabled={isSubmitting}>
            {isSubmitting ? <Loader2 className="animate-spin" /> : null}
            Send reset link
          </Button>
          <Link to="/signin" className="text-primary text-center text-sm font-medium">
            Back to sign in
          </Link>
        </form>
      )}
    </AuthLayout>
  )
}

const resetSchema = z
  .object({
    password: z
      .string()
      .min(8, 'At least 8 characters')
      .regex(/[A-Za-z]/, 'Include a letter')
      .regex(/[0-9]/, 'Include a number'),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { message: 'Passwords don’t match', path: ['confirm'] })

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token') ?? ''
  const [error, setError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema) })

  const onSubmit = async ({ password }: { password: string }) => {
    setError(null)
    try {
      await apiFetch('/api/v1/auth/reset-password', { method: 'POST', body: { token, password } })
      toast.success('Password updated. Please sign in.')
      navigate('/signin', { replace: true })
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  return (
    <AuthLayout title="Choose a new password">
      {!token ? (
        <FormError message="This reset link is missing its token. Request a new one." />
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
          <FormError message={error} />
          <Field label="New password" htmlFor="password" error={errors.password?.message}>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              {...register('password')}
            />
          </Field>
          <Field label="Confirm password" htmlFor="confirm" error={errors.confirm?.message}>
            <Input
              id="confirm"
              type="password"
              autoComplete="new-password"
              {...register('confirm')}
            />
          </Field>
          <Button type="submit" size="lg" disabled={isSubmitting}>
            {isSubmitting ? <Loader2 className="animate-spin" /> : null}
            Update password
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [state, setState] = useState<'loading' | 'ok' | 'error'>(token ? 'loading' : 'error')
  const [message, setMessage] = useState('This verification link is missing its token.')
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true
    apiFetch<{ message: string }>('/api/v1/auth/verify-email', { method: 'POST', body: { token } })
      .then((r) => {
        setMessage(r.message)
        setState('ok')
      })
      .catch((e: unknown) => {
        setMessage(errorMessage(e))
        setState('error')
      })
  }, [token])

  return (
    <AuthLayout title="Email verification">
      <div className="bg-card rounded-xl border p-6 text-center" aria-live="polite">
        {state === 'loading' ? (
          <Loader2 className="text-primary mx-auto size-10 animate-spin" />
        ) : state === 'ok' ? (
          <CheckCircle2 className="text-success mx-auto size-10" />
        ) : (
          <CircleAlert className="text-destructive mx-auto size-10" />
        )}
        <p className="mt-4 text-sm">{state === 'loading' ? 'Verifying…' : message}</p>
        {state !== 'loading' ? (
          <Button asChild className="mt-6 w-full">
            <Link to="/signin">Go to sign in</Link>
          </Button>
        ) : null}
      </div>
    </AuthLayout>
  )
}
