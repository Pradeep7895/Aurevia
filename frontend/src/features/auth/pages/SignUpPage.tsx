import { zodResolver } from '@hookform/resolvers/zod'
import { Building2, Loader2, MailCheck, UserRound } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useSearchParams } from 'react-router'
import { z } from 'zod'

import { Field, FormError } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { AuthDivider, GoogleSignInButton } from '@/features/auth/GoogleSignInButton'
import { apiFetch, errorMessage, fieldErrors } from '@/lib/api'
import { BRAND } from '@/lib/brand'
import { cn } from '@/lib/utils'

const password = z
  .string()
  .min(8, 'At least 8 characters')
  .regex(/[A-Za-z]/, 'Include a letter')
  .regex(/[0-9]/, 'Include a number')
const phone = z
  .string()
  .trim()
  .regex(/^\+?[0-9\s-]{10,17}$/, 'Enter a valid phone number')

const guestSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter your name'),
  email: z.string().trim().email('Enter a valid email'),
  phone: phone.or(z.literal('')).optional(),
  password,
})

const hotelSchema = guestSchema.extend({
  phone,
  hotel_name: z.string().trim().min(2, 'Enter the property name'),
  city: z.string().trim().min(2, 'Enter the city'),
  address_line: z.string().trim().optional(),
  gstin: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[0-9]{2}[A-Z0-9]{13}$/, 'GSTIN has 15 characters')
    .or(z.literal(''))
    .optional(),
  registration_number: z.string().trim().optional(),
})

type GuestValues = z.infer<typeof guestSchema>
type HotelValues = z.infer<typeof hotelSchema>
type Role = 'guest' | 'hotel'

function RoleTab({
  active,
  onClick,
  icon: Icon,
  title,
  text,
}: {
  active: boolean
  onClick: () => void
  icon: typeof UserRound
  title: string
  text: string
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        'flex items-start gap-3 rounded-xl border p-3 text-left transition-colors',
        active ? 'border-primary bg-primary/5 ring-primary/20 ring-2' : 'hover:bg-muted',
      )}
    >
      <Icon className={cn('mt-0.5 size-5', active ? 'text-primary' : 'text-muted-foreground')} />
      <span>
        <span className="block text-sm font-semibold">{title}</span>
        <span className="text-muted-foreground block text-xs">{text}</span>
      </span>
    </button>
  )
}

export function SignUpPage() {
  const [params] = useSearchParams()
  const [role, setRole] = useState<Role>(params.get('role') === 'hotel' ? 'hotel' : 'guest')
  const [done, setDone] = useState<string | null>(null)

  if (done) {
    return (
      <AuthLayout title="Check your inbox">
        <div className="bg-card rounded-xl border p-6 text-center">
          <MailCheck className="text-primary mx-auto size-10" />
          <p className="mt-4 text-sm">{done}</p>
          <p className="text-muted-foreground mt-2 text-xs">
            In development, emails arrive in Mailpit at localhost:8025.
          </p>
          <Button asChild className="mt-6 w-full">
            <Link to="/signin">Go to sign in</Link>
          </Button>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle={
        <>
          Already have one?{' '}
          <Link to="/signin" className="text-primary font-semibold hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <div role="tablist" aria-label="Account type" className="mb-6 grid grid-cols-2 gap-3">
        <RoleTab
          active={role === 'guest'}
          onClick={() => setRole('guest')}
          icon={UserRound}
          title="Guest"
          text="Find and book stays"
        />
        <RoleTab
          active={role === 'hotel'}
          onClick={() => setRole('hotel')}
          icon={Building2}
          title={BRAND.products.partner.name}
          text="List your property"
        />
      </div>
      {role === 'guest' ? <GuestForm onDone={setDone} /> : <HotelForm onDone={setDone} />}
      <AuthDivider />
      <GoogleSignInButton />
      {role === 'hotel' ? (
        <p className="text-muted-foreground mt-2 text-center text-xs">
          Google sign-up registers a Guest account. Existing partners can link Google in Profile
          settings.
        </p>
      ) : null}
    </AuthLayout>
  )
}

function GuestForm({ onDone }: { onDone: (msg: string) => void }) {
  const [error, setError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<GuestValues>({ resolver: zodResolver(guestSchema) })

  const onSubmit = async (values: GuestValues) => {
    setError(null)
    try {
      const res = await apiFetch<{ message: string }>('/api/v1/auth/register/guest', {
        method: 'POST',
        body: { ...values, phone: values.phone || null },
      })
      onDone(res.message)
    } catch (e) {
      const fe = fieldErrors(e)
      Object.entries(fe).forEach(([k, v]) => setFieldError(k as keyof GuestValues, { message: v }))
      if (!Object.keys(fe).length) setError(errorMessage(e))
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
      <FormError message={error} />
      <Field label="Full name" htmlFor="full_name" error={errors.full_name?.message}>
        <Input id="full_name" autoComplete="name" {...register('full_name')} />
      </Field>
      <Field label="Email" htmlFor="email" error={errors.email?.message}>
        <Input id="email" type="email" autoComplete="email" {...register('email')} />
      </Field>
      <Field label="Phone (optional)" htmlFor="phone" error={errors.phone?.message}>
        <Input id="phone" type="tel" autoComplete="tel" {...register('phone')} />
      </Field>
      <Field
        label="Password"
        htmlFor="password"
        error={errors.password?.message}
        hint="At least 8 characters with letters and numbers"
      >
        <Input
          id="password"
          type="password"
          autoComplete="new-password"
          {...register('password')}
        />
      </Field>
      <Button type="submit" size="lg" disabled={isSubmitting}>
        {isSubmitting ? <Loader2 className="animate-spin" /> : null}
        Create account
      </Button>
    </form>
  )
}

function HotelForm({ onDone }: { onDone: (msg: string) => void }) {
  const [error, setError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<HotelValues>({ resolver: zodResolver(hotelSchema) })

  const onSubmit = async (values: HotelValues) => {
    setError(null)
    try {
      const res = await apiFetch<{ message: string }>('/api/v1/auth/register/hotel', {
        method: 'POST',
        body: {
          ...values,
          gstin: values.gstin || null,
          registration_number: values.registration_number || null,
        },
      })
      onDone(res.message)
    } catch (e) {
      const fe = fieldErrors(e)
      Object.entries(fe).forEach(([k, v]) => setFieldError(k as keyof HotelValues, { message: v }))
      if (!Object.keys(fe).length) setError(errorMessage(e))
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
      <FormError message={error} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Your name" htmlFor="full_name" error={errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" {...register('full_name')} />
        </Field>
        <Field label="Phone" htmlFor="phone" error={errors.phone?.message}>
          <Input id="phone" type="tel" autoComplete="tel" {...register('phone')} />
        </Field>
      </div>
      <Field label="Work email" htmlFor="email" error={errors.email?.message}>
        <Input id="email" type="email" autoComplete="email" {...register('email')} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Property name" htmlFor="hotel_name" error={errors.hotel_name?.message}>
          <Input id="hotel_name" {...register('hotel_name')} />
        </Field>
        <Field label="City" htmlFor="city" error={errors.city?.message}>
          <Input id="city" autoComplete="address-level2" {...register('city')} />
        </Field>
      </div>
      <Field label="Address" htmlFor="address_line" error={errors.address_line?.message}>
        <Input id="address_line" autoComplete="street-address" {...register('address_line')} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="GSTIN (optional)" htmlFor="gstin" error={errors.gstin?.message}>
          <Input id="gstin" className="uppercase" {...register('gstin')} />
        </Field>
        <Field
          label="Registration no. (optional)"
          htmlFor="registration_number"
          error={errors.registration_number?.message}
        >
          <Input id="registration_number" {...register('registration_number')} />
        </Field>
      </div>
      <Field
        label="Password"
        htmlFor="password"
        error={errors.password?.message}
        hint="At least 8 characters with letters and numbers"
      >
        <Input
          id="password"
          type="password"
          autoComplete="new-password"
          {...register('password')}
        />
      </Field>
      <p className="text-muted-foreground text-xs">
        After verifying your email you’ll add photos, rooms and documents. Your listing goes live
        once our team approves it.
      </p>
      <Button type="submit" size="lg" disabled={isSubmitting}>
        {isSubmitting ? <Loader2 className="animate-spin" /> : null}
        Create partner account
      </Button>
    </form>
  )
}
