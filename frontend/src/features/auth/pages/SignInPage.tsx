import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { Field, FormError } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { AuthDivider, GoogleSignInButton } from '@/features/auth/GoogleSignInButton'
import { ApiError, apiFetch, errorMessage } from '@/lib/api'
import { homePathFor, useAuthStore } from '@/stores/auth'

const schema = z.object({
  email: z.string().trim().min(3, 'Enter your email'),
  password: z.string().min(1, 'Enter your password'),
})
type Values = z.infer<typeof schema>

export function safeNextRedirect(next: string | null): string | null {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) {
    return null
  }
  return next
}

export function SignInPage() {
  const login = useAuthStore((s) => s.login)
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [error, setError] = useState<string | null>(null)
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema) })

  const onSubmit = async (values: Values) => {
    setError(null)
    setUnverifiedEmail(null)
    try {
      const user = await login(values.email, values.password)
      toast.dismiss()
      toast.success(`Welcome back, ${user.full_name.split(' ')[0]}!`)
      const safeNext = safeNextRedirect(params.get('next'))
      navigate(safeNext ?? homePathFor(user.role), { replace: true })
    } catch (e) {
      if (e instanceof ApiError && e.code === 'EMAIL_NOT_VERIFIED') setUnverifiedEmail(values.email)
      setError(errorMessage(e))
    }
  }

  const resend = async () => {
    if (!unverifiedEmail) return
    try {
      await apiFetch('/api/v1/auth/resend-verification', {
        method: 'POST',
        body: { email: unverifiedEmail },
      })
      toast.success('Verification link sent. Check your inbox.')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <AuthLayout
      title="Sign in"
      subtitle={
        <>
          New here?{' '}
          <Link to="/signup" className="text-primary font-semibold hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
        <FormError message={error} />
        {unverifiedEmail ? (
          <Button type="button" variant="outline" onClick={resend}>
            Resend verification email
          </Button>
        ) : null}
        <Field label="Email" htmlFor="email" error={errors.email?.message}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            aria-invalid={!!errors.email}
            {...register('email')}
          />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            aria-invalid={!!errors.password}
            {...register('password')}
          />
        </Field>
        <div className="-mt-1 text-right">
          <Link to="/forgot-password" className="text-primary text-sm font-medium hover:underline">
            Forgot password?
          </Link>
        </div>
        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? <Loader2 className="animate-spin" /> : null}
          Sign in
        </Button>
      </form>
      <AuthDivider />
      <GoogleSignInButton next={safeNextRedirect(params.get('next'))} disabled={isSubmitting} />
    </AuthLayout>
  )
}
