import { useQueryClient } from '@tanstack/react-query'
import {
  CheckCircle2,
  Circle,
  FileUp,
  ImagePlus,
  Loader2,
  LocateFixed,
  Send,
  Trash2,
} from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { HotelMap } from '@/components/map'
import { ErrorState, StatusBadge } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import type { Me } from '@/features/auth/types'
import type { Amenity, HotelProfile, Onboarding } from '@/features/hotel-dashboard/types'
import { apiFetch, errorMessage } from '@/lib/api'
import { titleCase } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'
import { useAuthStore } from '@/stores/auth'

const STEPS: Record<string, string> = {
  profile: 'Description & address',
  location: 'Map location',
  photos: 'At least 3 photos',
  floor_bands: 'Floor bands',
  room_types: 'A room type',
  rooms: 'Rooms',
  rate_plans: 'A rate plan',
  documents: 'A business document',
}

function ProfileForm({ hotel }: { hotel: HotelProfile }) {
  const [f, setF] = useState(() => ({
    ...hotel,
    check_in_time: hotel.check_in_time.slice(0, 5),
    check_out_time: hotel.check_out_time.slice(0, 5),
  }))
  const save = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/profile',
      method: 'PUT',
      body: {
        name: f.name,
        description: f.description,
        star_category: Number(f.star_category),
        property_type: f.property_type,
        address_line: f.address_line,
        city: f.city,
        state: f.state,
        pincode: f.pincode,
        contact_phone: f.contact_phone || null,
        contact_email: f.contact_email || null,
        check_in_time: f.check_in_time,
        check_out_time: f.check_out_time,
        policies: f.policies,
        couple_friendly: f.couple_friendly,
        local_id_accepted: f.local_id_accepted,
        pet_friendly: f.pet_friendly,
        accessible: f.accessible,
        gstin: f.gstin || null,
        registration_number: f.registration_number || null,
        weekend_multiplier_pct: Number(f.weekend_multiplier_pct),
      },
    }),
    { success: 'Profile saved', invalidate: [['hotel-profile'], ['onboarding']] },
  )
  const text =
    (k: keyof typeof f) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setF({ ...f, [k]: e.target.value })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Property profile</CardTitle>
        <CardDescription>Shown to guests on your hotel page.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <Field label="Property name" htmlFor="p-name">
          <Input id="p-name" value={f.name} onChange={text('name')} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Stars" htmlFor="p-star">
            <Select
              value={String(f.star_category)}
              onValueChange={(val) => setF({ ...f, star_category: Number(val) })}
            >
              <SelectTrigger id="p-star" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {[1, 2, 3, 4, 5].map((n) => (
                  <SelectItem key={n} value={String(n)}>
                    {n}★
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Type" htmlFor="p-type">
            <Select
              value={f.property_type}
              onValueChange={(val) => setF({ ...f, property_type: val })}
            >
              <SelectTrigger id="p-type" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {['hotel', 'resort', 'homestay', 'hostel', 'villa', 'apartment'].map((t) => (
                  <SelectItem key={t} value={t}>
                    {titleCase(t)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
        </div>
        <Field
          label="Description"
          htmlFor="p-desc"
          className="sm:col-span-2"
          hint="At least 30 characters"
        >
          <Textarea id="p-desc" rows={4} value={f.description} onChange={text('description')} />
        </Field>
        <Field label="Address" htmlFor="p-addr" className="sm:col-span-2">
          <Input id="p-addr" value={f.address_line} onChange={text('address_line')} />
        </Field>
        <Field label="City" htmlFor="p-city">
          <Input id="p-city" value={f.city} onChange={text('city')} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="State" htmlFor="p-state">
            <Input id="p-state" value={f.state} onChange={text('state')} />
          </Field>
          <Field label="PIN code" htmlFor="p-pin">
            <Input id="p-pin" value={f.pincode} onChange={text('pincode')} />
          </Field>
        </div>
        <Field label="Front desk phone" htmlFor="p-phone">
          <Input id="p-phone" value={f.contact_phone ?? ''} onChange={text('contact_phone')} />
        </Field>
        <Field label="Bookings email" htmlFor="p-email">
          <Input id="p-email" value={f.contact_email ?? ''} onChange={text('contact_email')} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Check-in from" htmlFor="p-ci">
            <Input id="p-ci" type="time" value={f.check_in_time} onChange={text('check_in_time')} />
          </Field>
          <Field label="Check-out by" htmlFor="p-co">
            <Input
              id="p-co"
              type="time"
              value={f.check_out_time}
              onChange={text('check_out_time')}
            />
          </Field>
        </div>
        <Field
          label="Weekend price (%)"
          htmlFor="p-wk"
          hint="Fri & Sat nights; 100 = same as weekdays"
        >
          <Input
            id="p-wk"
            inputMode="numeric"
            value={f.weekend_multiplier_pct}
            onChange={text('weekend_multiplier_pct')}
          />
        </Field>
        <Field label="GSTIN" htmlFor="p-gst">
          <Input id="p-gst" className="uppercase" value={f.gstin ?? ''} onChange={text('gstin')} />
        </Field>
        <Field label="Registration / licence no." htmlFor="p-reg">
          <Input
            id="p-reg"
            value={f.registration_number ?? ''}
            onChange={text('registration_number')}
          />
        </Field>
        <div className="flex flex-wrap gap-4 text-sm sm:col-span-2">
          {(['couple_friendly', 'local_id_accepted', 'pet_friendly', 'accessible'] as const).map(
            (k) => (
              <label key={k} className="flex items-center gap-2">
                <Checkbox checked={f[k]} onCheckedChange={(c) => setF({ ...f, [k]: !!c })} />
                {titleCase(k)}
              </label>
            ),
          )}
        </div>
        {(['id_proof', 'couple', 'child', 'pet', 'smoking'] as const).map((k) => (
          <Field key={k} label={`${titleCase(k)} policy`} htmlFor={`pol-${k}`}>
            <Input
              id={`pol-${k}`}
              value={f.policies[k] ?? ''}
              onChange={(e) => setF({ ...f, policies: { ...f.policies, [k]: e.target.value } })}
            />
          </Field>
        ))}
        <div className="sm:col-span-2">
          <Button disabled={save.isPending} onClick={() => save.mutate()}>
            {save.isPending ? <Loader2 className="animate-spin" /> : null} Save profile
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function LocationCard({ hotel }: { hotel: HotelProfile }) {
  const [point, setPoint] = useState(
    hotel.lat && hotel.lng ? { lat: hotel.lat, lng: hotel.lng } : null,
  )
  const save = useApiAction<void>(
    () => ({ path: '/api/v1/hotel/location', method: 'PUT', body: point }),
    { success: 'Location saved', invalidate: [['hotel-profile'], ['onboarding']] },
  )
  return (
    <Card>
      <CardHeader>
        <CardTitle>Map location</CardTitle>
        <CardDescription>
          Click the map to drop the pin on your entrance. Guests see distances from here.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="h-72 overflow-hidden rounded-xl border">
          <HotelMap
            points={
              point
                ? [
                    {
                      id: 'h',
                      lat: point.lat,
                      lng: point.lng,
                      label: hotel.name,
                      highlighted: true,
                    },
                  ]
                : []
            }
            onPick={setPoint}
            fit={!point}
            className="size-full"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              navigator.geolocation?.getCurrentPosition(
                (p) => setPoint({ lat: p.coords.latitude, lng: p.coords.longitude }),
                () => toast.error('Location unavailable'),
              )
            }
          >
            <LocateFixed /> Use my current position
          </Button>
          <span className="text-muted-foreground text-xs">
            {point ? `${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}` : 'No pin yet'}
          </span>
          <Button
            size="sm"
            className="ml-auto"
            disabled={!point || save.isPending}
            onClick={() => save.mutate()}
          >
            Save location
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function AmenitiesCard({ hotel }: { hotel: HotelProfile }) {
  const { data: all = [] } = useApiQuery<Amenity[]>(['amenities-full'], '/api/v1/amenities')
  const [selected, setSelected] = useState<string[]>(hotel.amenities.map((a) => a.id))
  const save = useApiAction<void>(
    () => ({ path: '/api/v1/hotel/amenities', method: 'PUT', body: { amenity_ids: selected } }),
    { success: 'Amenities saved', invalidate: [['hotel-profile']] },
  )
  return (
    <Card>
      <CardHeader>
        <CardTitle>Amenities</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="flex flex-wrap gap-2">
          {all.map((a) => (
            <label
              key={a.id}
              className="flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm"
            >
              <Checkbox
                checked={selected.includes(a.id)}
                onCheckedChange={(c) =>
                  setSelected(c ? [...selected, a.id] : selected.filter((x) => x !== a.id))
                }
              />
              {a.name}
            </label>
          ))}
        </div>
        <div>
          <Button size="sm" disabled={save.isPending} onClick={() => save.mutate()}>
            Save amenities
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

function PhotosCard({ hotel }: { hotel: HotelProfile }) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const remove = useApiAction<string>(
    (id) => ({ path: `/api/v1/hotel/photos/${id}`, method: 'DELETE' }),
    { success: 'Photo deleted', invalidate: [['hotel-profile'], ['onboarding']] },
  )
  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    setBusy(true)
    try {
      for (const file of Array.from(files)) {
        const fd = new FormData()
        fd.append('file', file)
        await apiFetch('/api/v1/hotel/photos', { method: 'POST', body: fd })
      }
      toast.success('Photos uploaded')
      void qc.invalidateQueries({ queryKey: ['hotel-profile'] })
      void qc.invalidateQueries({ queryKey: ['onboarding'] })
    } catch (e) {
      toast.error(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Photos</CardTitle>
        <CardDescription>
          JPG, PNG or WebP up to 8 MB. The first photo is your cover.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {hotel.photos.map((p) => (
            <div
              key={p.id}
              className="group relative aspect-[4/3] overflow-hidden rounded-lg border"
            >
              <img src={p.url} alt={p.caption ?? ''} className="size-full object-cover" />
              <Button
                variant="secondary"
                size="icon"
                className="absolute top-1 right-1 size-7 opacity-90"
                aria-label="Delete photo"
                onClick={() => remove.mutate(p.id)}
              >
                <Trash2 />
              </Button>
            </div>
          ))}
          <label className="hover:bg-muted flex aspect-[4/3] cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border border-dashed text-sm">
            {busy ? <Loader2 className="size-5 animate-spin" /> : <ImagePlus className="size-5" />}
            Add photos
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              className="sr-only"
              onChange={(e) => void upload(e.target.files)}
            />
          </label>
        </div>
      </CardContent>
    </Card>
  )
}

function DocumentsCard() {
  const qc = useQueryClient()
  const docs = useApiQuery<
    { id: string; doc_type: string; file_name: string; verified: boolean }[]
  >(['hotel-docs'], '/api/v1/hotel/documents')
  const [type, setType] = useState('gst')
  const upload = async (file: File | undefined) => {
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    fd.append('doc_type', type)
    try {
      await apiFetch('/api/v1/hotel/documents', { method: 'POST', body: fd })
      toast.success('Document uploaded')
      void qc.invalidateQueries({ queryKey: ['hotel-docs'] })
      void qc.invalidateQueries({ queryKey: ['onboarding'] })
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Business documents</CardTitle>
        <CardDescription>
          Private: only our verification team sees these. PDF or image, up to 10 MB.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        {docs.data?.map((d) => (
          <div
            key={d.id}
            className="flex items-center justify-between rounded-lg border px-3 py-2 text-sm"
          >
            <span>
              {titleCase(d.doc_type)} · {d.file_name}
            </span>
            {d.verified ? (
              <StatusBadge status="approved" />
            ) : (
              <span className="text-muted-foreground text-xs">Awaiting review</span>
            )}
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-2">
          <Select value={type} onValueChange={setType}>
            <SelectTrigger className="h-10 min-w-[190px]" aria-label="Document type">
              <SelectValue />
            </SelectTrigger>
            <SelectContent position="popper" align="start">
              <SelectItem value="gst">GST certificate</SelectItem>
              <SelectItem value="licence">Trade / hotel licence</SelectItem>
              <SelectItem value="id_proof">Owner ID proof</SelectItem>
              <SelectItem value="other">Other</SelectItem>
            </SelectContent>
          </Select>
          <label className="border-input hover:bg-muted inline-flex h-10 cursor-pointer items-center gap-2 rounded-md border px-4 text-sm font-semibold">
            <FileUp className="size-4" /> Upload
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              className="sr-only"
              onChange={(e) => void upload(e.target.files?.[0])}
            />
          </label>
        </div>
      </CardContent>
    </Card>
  )
}

function PaymentsCard({ hotel }: { hotel: HotelProfile }) {
  const [f, setF] = useState({
    pay_at_hotel_enabled: hotel.pay_at_hotel_enabled,
    part_pay_enabled: hotel.part_pay_enabled,
    part_pay_pct: String(hotel.part_pay_pct),
    account_name: hotel.bank_details.account_name ?? '',
    ifsc: hotel.bank_details.ifsc ?? '',
  })
  const save = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/payment-settings',
      method: 'PUT',
      body: {
        pay_at_hotel_enabled: f.pay_at_hotel_enabled,
        part_pay_enabled: f.part_pay_enabled,
        part_pay_pct: Number(f.part_pay_pct),
        bank_details: { account_name: f.account_name, ifsc: f.ifsc.toUpperCase() },
      },
    }),
    { success: 'Payment settings saved', invalidate: [['hotel-profile']] },
  )
  return (
    <Card>
      <CardHeader>
        <CardTitle>Payment options</CardTitle>
        <CardDescription>
          Online payments always work. Optionally let guests pay part or all at the hotel.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm">
        <label className="flex items-center gap-2">
          <Checkbox
            checked={f.pay_at_hotel_enabled}
            onCheckedChange={(c) => setF({ ...f, pay_at_hotel_enabled: !!c })}
          />{' '}
          Allow pay at hotel
        </label>
        <label className="flex items-center gap-2">
          <Checkbox
            checked={f.part_pay_enabled}
            onCheckedChange={(c) => setF({ ...f, part_pay_enabled: !!c })}
          />{' '}
          Allow part payment
        </label>
        {f.part_pay_enabled ? (
          <Field label="Pay now (%)" htmlFor="pp">
            <Input
              id="pp"
              inputMode="numeric"
              value={f.part_pay_pct}
              onChange={(e) => setF({ ...f, part_pay_pct: e.target.value.replace(/\D/g, '') })}
              className="w-28"
            />
          </Field>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Payout account name" htmlFor="acc">
            <Input
              id="acc"
              value={f.account_name}
              onChange={(e) => setF({ ...f, account_name: e.target.value })}
            />
          </Field>
          <Field
            label="IFSC"
            htmlFor="ifsc"
            hint="Full account details are collected securely at payout setup"
          >
            <Input
              id="ifsc"
              className="uppercase"
              value={f.ifsc}
              onChange={(e) => setF({ ...f, ifsc: e.target.value })}
            />
          </Field>
        </div>
        <div>
          <Button size="sm" disabled={save.isPending} onClick={() => save.mutate()}>
            Save
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

export function PropertyPage() {
  const profile = useApiQuery<HotelProfile>(['hotel-profile'], '/api/v1/hotel/profile')
  const onboarding = useApiQuery<Onboarding>(['onboarding'], '/api/v1/hotel/onboarding')
  const setUser = useAuthStore((s) => s.setUser)
  const submit = useApiAction<void>(() => ({ path: '/api/v1/hotel/submit-for-approval' }), {
    success: 'Submitted! We’ll review your listing shortly.',
    invalidate: [['onboarding'], ['hotel-profile']],
  })

  if (profile.error)
    return <ErrorState error={profile.error} onRetry={() => void profile.refetch()} />
  if (profile.isPending || !profile.data) return <Skeleton className="h-96" />
  const ob = onboarding.data
  const done = ob ? Object.values(ob.checklist).filter(Boolean).length : 0

  return (
    <>
      <PageHeader
        title="Property"
        description="Your listing details, photos and documents."
        actions={<StatusBadge status={profile.data.status} />}
      />
      {ob && profile.data.status !== 'approved' ? (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>
              Go-live checklist · {done}/{Object.keys(ob.checklist).length}
            </CardTitle>
            {ob.rejection_reason ? (
              <CardDescription className="text-destructive">
                Changes requested: {ob.rejection_reason}
              </CardDescription>
            ) : null}
          </CardHeader>
          <CardContent className="grid gap-4">
            <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(ob.checklist).map(([k, ok]) => (
                <li key={k} className="flex items-center gap-2 text-sm">
                  {ok ? (
                    <CheckCircle2 className="text-success size-4" />
                  ) : (
                    <Circle className="text-muted-foreground size-4" />
                  )}
                  <span className={ok ? '' : 'text-muted-foreground'}>{STEPS[k] ?? k}</span>
                </li>
              ))}
            </ul>
            <p className="text-muted-foreground text-xs">
              Rooms, floor bands and rate plans are set up under “Rooms & plans”.
            </p>
            <div>
              <Button
                disabled={!ob.can_submit || submit.isPending}
                onClick={() =>
                  submit.mutate(undefined, {
                    onSuccess: async () => {
                      setUser(await apiFetch<Me>('/api/v1/me'))
                    },
                  })
                }
              >
                <Send /> Submit for approval
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}
      <div className="grid gap-6">
        <ProfileForm hotel={profile.data} />
        <LocationCard hotel={profile.data} />
        <PhotosCard hotel={profile.data} />
        <AmenitiesCard hotel={profile.data} />
        <DocumentsCard />
        <PaymentsCard hotel={profile.data} />
      </div>
    </>
  )
}
