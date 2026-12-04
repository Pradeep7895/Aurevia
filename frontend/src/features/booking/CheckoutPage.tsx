import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Loader2, Lock, Tag, Timer } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { Field, FormError } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { MockPaymentDialog } from '@/features/booking/MockPaymentDialog'
import { usePayment } from '@/features/booking/usePayment'
import { QuoteSummary } from '@/features/hotel/HotelPage'
import { useHotel } from '@/features/hotels/api'
import type { Quote } from '@/features/hotels/types'
import { ApiError, apiFetch, errorMessage } from '@/lib/api'
import { formatINR, longDate } from '@/lib/format'
import type { RazorpayOptions } from '@/lib/razorpay'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'
import { clearDraft, loadDraft } from '@/stores/checkout'

const schema = z.object({
  name: z.string().trim().min(2, 'Enter the guest’s name'),
  email: z.string().trim().email('Enter a valid email'),
  phone: z
    .string()
    .trim()
    .regex(/^\+?[0-9\s-]{10,17}$/, 'Enter a valid phone number'),
  traveller_type: z.string(),
  want_gst: z.boolean(),
  gstin: z.string().trim().toUpperCase(),
  company_name: z.string().trim(),
  accept: z.literal(true, { message: 'Please accept the policies to continue' }),
})
type Values = z.infer<typeof schema>

interface CheckoutResponse {
  booking_code: string
  status: string
  amount_payable_now: number
  total: number
  hold_expires_at: string | null
  razorpay: RazorpayOptions | null
}

function useCountdown(until: string | null) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!until) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [until])
  if (!until) return null
  return Math.max(0, Math.floor((new Date(until).getTime() - now) / 1000))
}

export function CheckoutPage() {
  const draft = useMemo(() => loadDraft(), [])
  const user = useAuthStore((s) => s.user)
  const setUser = useAuthStore((s) => s.setUser)
  const navigate = useNavigate()
  const [option, setOption] = useState<'full' | 'part' | 'pay_at_hotel'>('full')
  const [coupon, setCoupon] = useState('')
  const [appliedCoupon, setAppliedCoupon] = useState<string | null>(null)
  const [usePoints, setUsePoints] = useState(false)
  const points = user?.loyalty_points ?? 0
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState<CheckoutResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const idemKey = useRef(crypto.randomUUID())
  const { pay, mockOrder, resolveMock } = usePayment()
  const secondsLeft = useCountdown(pending?.hold_expires_at ?? null)

  const { data: hotel } = useHotel(draft?.hotel.slug ?? '', null)
  const body = draft
    ? {
        hotel_id: draft.hotel.id,
        check_in: draft.check_in,
        check_out: draft.check_out,
        rooms: draft.rooms,
        addons: draft.addons,
        coupon_code: appliedCoupon,
        payment_option: option,
        use_points: usePoints,
      }
    : null
  const quote = useQuery({
    queryKey: ['checkout-quote', body],
    queryFn: () => apiFetch<Quote>('/api/v1/pricing/quote', { method: 'POST', body }),
    enabled: !!body,
    retry: false,
  })

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: user?.full_name ?? '',
      email: user?.email ?? '',
      phone: user?.phone ?? '',
      traveller_type: '',
      want_gst: false,
      gstin: '',
      company_name: '',
    },
  })

  if (!draft) return <Navigate to="/search" replace />

  const runPayment = async (res: CheckoutResponse) => {
    if (!res.razorpay) return
    const outcome = await pay(res.razorpay)
    if (outcome === 'paid') {
      clearDraft()
      toast.success('Payment received. Your booking is confirmed!')
      navigate(`/bookings/${res.booking_code}?new=1`)
    } else {
      toast.info('Payment not completed. Your room is held until the timer runs out.')
    }
  }

  const submit = async (v: Values) => {
    setError(null)
    if (v.want_gst && (!/^[0-9]{2}[A-Z0-9]{13}$/.test(v.gstin) || v.company_name.length < 2)) {
      setError('Enter a valid GSTIN and company name, or untick the GST invoice option.')
      return
    }
    setBusy(true)
    try {
      const res = await apiFetch<CheckoutResponse>('/api/v1/bookings/checkout', {
        method: 'POST',
        body: {
          ...body,
          guest: { name: v.name, email: v.email, phone: v.phone.replace(/[\s-]/g, '') },
          gst_details: v.want_gst ? { gstin: v.gstin, company_name: v.company_name } : null,
          special_requests: draft.special_requests || null,
          request_tags: draft.request_tags,
          traveller_type: v.traveller_type || null,
          idempotency_key: idemKey.current,
          accept_policies: true,
        },
      })
      setPending(res)
      const spent = quote.data?.points_used ?? 0
      if (user && spent)
        setUser({ ...user, loyalty_points: Math.max(0, user.loyalty_points - spent) })
      if (res.status === 'confirmed') {
        clearDraft()
        toast.success('Booking confirmed! Pay at the hotel.')
        navigate(`/bookings/${res.booking_code}?new=1`)
        return
      }
      await runPayment(res)
    } catch (e) {
      setError(errorMessage(e))
      if (e instanceof ApiError && e.status === 409) idemKey.current = crypto.randomUUID()
    } finally {
      setBusy(false)
    }
  }

  const expired = secondsLeft === 0
  const errors = form.formState.errors

  return (
    <div className="mx-auto w-full max-w-[1600px] px-4 py-8 sm:px-6 lg:px-10">
      <Link
        to={`/hotels/${draft.hotel.slug}?ci=${draft.check_in}&co=${draft.check_out}`}
        className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft className="size-4" /> Back to {draft.hotel.name}
      </Link>
      <h1 className="text-2xl font-bold tracking-tight">Confirm and pay</h1>
      {pending && pending.status === 'pending_payment' ? (
        <div
          className={cn(
            'mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3',
            expired ? 'border-destructive/40 bg-destructive/5' : 'border-warning/40 bg-warning/10',
          )}
          role="status"
        >
          <span className="flex items-center gap-2 text-sm font-medium">
            <Timer className="size-4" />
            {expired
              ? 'Your hold expired. Check availability again to book.'
              : `Room held for ${Math.floor((secondsLeft ?? 0) / 60)}:${String((secondsLeft ?? 0) % 60).padStart(2, '0')} · booking ${pending.booking_code}`}
          </span>
          {expired ? (
            <Button
              size="sm"
              variant="outline"
              onClick={() =>
                navigate(`/hotels/${draft.hotel.slug}?ci=${draft.check_in}&co=${draft.check_out}`)
              }
            >
              Check availability
            </Button>
          ) : (
            <Button size="sm" onClick={() => void runPayment(pending)}>
              Pay {formatINR(pending.amount_payable_now)}
            </Button>
          )}
        </div>
      ) : null}
      <form
        onSubmit={form.handleSubmit(submit)}
        noValidate
        className="mt-6 grid gap-6 lg:grid-cols-[1fr_380px] xl:grid-cols-[1fr_420px]"
      >
        <div className="grid min-w-0 content-start gap-6">
          <FormError message={error} />
          <Card>
            <CardHeader>
              <CardTitle>Guest details</CardTitle>
            </CardHeader>
            <CardContent className="grid items-start gap-4 sm:grid-cols-2">
              <Field label="Full name" htmlFor="name" error={errors.name?.message}>
                <Input id="name" autoComplete="name" {...form.register('name')} />
              </Field>
              <Field label="Phone" htmlFor="phone" error={errors.phone?.message}>
                <Input id="phone" type="tel" autoComplete="tel" {...form.register('phone')} />
              </Field>
              <Field
                label="Email"
                htmlFor="email"
                error={errors.email?.message}
                hint="Your voucher is sent here"
              >
                <Input id="email" type="email" autoComplete="email" {...form.register('email')} />
              </Field>
              <Field label="Trip type (optional)" htmlFor="traveller_type">
                <Select
                  value={form.watch('traveller_type') || ''}
                  onValueChange={(val) =>
                    form.setValue('traveller_type', val === 'none' ? '' : val, {
                      shouldValidate: true,
                    })
                  }
                >
                  <SelectTrigger id="traveller_type" className="w-full">
                    <SelectValue placeholder="Choose…" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">Choose…</SelectItem>
                    <SelectItem value="solo">Solo</SelectItem>
                    <SelectItem value="couple">Couple</SelectItem>
                    <SelectItem value="family">Family</SelectItem>
                    <SelectItem value="group">Friends / group</SelectItem>
                    <SelectItem value="business">Business</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
              <label className="flex items-center gap-2 text-sm sm:col-span-2">
                <Checkbox
                  checked={form.watch('want_gst')}
                  onCheckedChange={(c) => form.setValue('want_gst', !!c)}
                />
                I need a GST invoice for my business
              </label>
              {form.watch('want_gst') ? (
                <>
                  <Field label="GSTIN" htmlFor="gstin">
                    <Input id="gstin" className="uppercase" {...form.register('gstin')} />
                  </Field>
                  <Field label="Company name" htmlFor="company_name">
                    <Input id="company_name" {...form.register('company_name')} />
                  </Field>
                </>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>How would you like to pay?</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3">
              {[
                {
                  value: 'full' as const,
                  title: 'Pay in full now',
                  text: 'UPI, cards, netbanking or wallets via Razorpay.',
                  show: true,
                },
                {
                  value: 'part' as const,
                  title: `Pay ${hotel?.part_pay_pct ?? 25}% now`,
                  text: 'Pay the rest at the hotel.',
                  show: !!hotel?.part_pay,
                },
                {
                  value: 'pay_at_hotel' as const,
                  title: 'Pay at hotel',
                  text: 'Nothing to pay now. Booking confirmed instantly.',
                  show: !!hotel?.pay_at_hotel,
                },
              ]
                .filter((o) => o.show)
                .map((o) => (
                  <label
                    key={o.value}
                    className={cn(
                      'flex cursor-pointer items-start gap-3 rounded-xl border p-3',
                      option === o.value && 'border-primary bg-primary/5',
                    )}
                  >
                    <input
                      type="radio"
                      name="payment_option"
                      value={o.value}
                      checked={option === o.value}
                      onChange={() => setOption(o.value)}
                      className="accent-primary mt-1"
                      disabled={!!pending}
                    />
                    <span>
                      <span className="block text-sm font-semibold">{o.title}</span>
                      <span className="text-muted-foreground block text-xs">{o.text}</span>
                    </span>
                  </label>
                ))}
            </CardContent>
          </Card>

          <Card>
            <CardContent className="grid gap-3 pt-6 text-sm">
              <p className="font-semibold">Cancellation policy</p>
              <p className="text-muted-foreground">{quote.data?.cancellation.description ?? '…'}</p>
              {hotel?.policies.id_proof ? (
                <p className="text-muted-foreground">{hotel.policies.id_proof}</p>
              ) : null}
              <label className="flex items-start gap-2">
                <Checkbox
                  checked={form.watch('accept') === true}
                  onCheckedChange={(c) =>
                    form.setValue('accept', c === true ? true : (false as unknown as true), {
                      shouldValidate: true,
                    })
                  }
                />
                <span>I agree to the hotel’s house rules and the cancellation policy.</span>
              </label>
              {errors.accept ? (
                <p className="text-destructive text-xs" role="alert">
                  {errors.accept.message}
                </p>
              ) : null}
            </CardContent>
          </Card>
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start">
          <Card>
            <CardContent className="grid gap-4 pt-6">
              <div className="flex gap-3">
                {draft.hotel.photo ? (
                  <img src={draft.hotel.photo} alt="" className="size-16 rounded-lg object-cover" />
                ) : null}
                <div className="min-w-0">
                  <div className="truncate font-bold">{draft.hotel.name}</div>
                  <div className="text-muted-foreground text-sm">{draft.hotel.city}</div>
                  <div className="text-muted-foreground text-xs">
                    {longDate(draft.check_in)} → {longDate(draft.check_out)}
                  </div>
                </div>
              </div>
              {quote.isPending ? (
                <Loader2 className="text-muted-foreground mx-auto size-5 animate-spin" />
              ) : quote.error ? (
                <p className="text-destructive text-sm" role="alert">
                  {errorMessage(quote.error)}
                </p>
              ) : quote.data ? (
                <QuoteSummary quote={quote.data} />
              ) : null}
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Tag className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2" />
                  <Input
                    value={coupon}
                    onChange={(e) => setCoupon(e.target.value.toUpperCase())}
                    placeholder="Coupon code"
                    className="pl-9"
                    aria-label="Coupon code"
                    disabled={!!pending}
                  />
                </div>
                <Button
                  type="button"
                  variant="outline"
                  disabled={!coupon || !!pending}
                  onClick={() => setAppliedCoupon(coupon)}
                >
                  Apply
                </Button>
              </div>
              {appliedCoupon && quote.error ? (
                <button
                  type="button"
                  className="text-primary text-left text-xs font-semibold"
                  onClick={() => {
                    setAppliedCoupon(null)
                    setCoupon('')
                  }}
                >
                  Remove coupon
                </button>
              ) : null}
              {points > 0 ? (
                <label className="flex items-center gap-2 text-sm">
                  <Checkbox
                    checked={usePoints}
                    onCheckedChange={(c) => setUsePoints(c === true)}
                    disabled={!!pending}
                  />
                  <span>
                    Use my {points.toLocaleString('en-IN')} loyalty points{' '}
                    <span className="text-muted-foreground">(1 point = ₹1 off)</span>
                  </span>
                </label>
              ) : null}
              {quote.data && option !== 'full' ? (
                <div className="bg-muted/60 rounded-lg p-3 text-sm">
                  <div className="flex justify-between font-semibold">
                    <span>Pay now</span>
                    <span>{formatINR(quote.data.payable_now)}</span>
                  </div>
                  <div className="text-muted-foreground flex justify-between text-xs">
                    <span>Due at hotel</span>
                    <span>{formatINR(quote.data.due_at_hotel)}</span>
                  </div>
                </div>
              ) : null}
              <Button type="submit" size="lg" disabled={busy || !quote.data || !!pending}>
                {busy ? <Loader2 className="animate-spin" /> : <Lock />}
                {option === 'pay_at_hotel'
                  ? 'Confirm booking'
                  : `Pay ${quote.data ? formatINR(quote.data.payable_now) : ''}`}
              </Button>
              <p className="text-muted-foreground text-center text-xs">
                Payments are processed securely by Razorpay. We never see your card details.
              </p>
            </CardContent>
          </Card>
        </aside>
      </form>
      <MockPaymentDialog order={mockOrder} onResult={resolveMock} />
    </div>
  )
}
