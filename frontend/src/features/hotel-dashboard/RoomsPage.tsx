import { Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import type {
  Addon,
  Amenity,
  FloorBand,
  Policy,
  Room,
  RoomType,
} from '@/features/hotel-dashboard/types'
import { formatINR, MEAL_LABEL, titleCase } from '@/lib/format'
import { paiseToRupees, rupeesToPaise, useApiAction, useApiQuery } from '@/lib/hooks'

const CATEGORIES = [
  'standard',
  'superior',
  'deluxe',
  'premium',
  'family',
  'junior_suite',
  'suite',
  'presidential',
  'dormitory',
]
const BEDS = ['king', 'queen', 'twin', 'single', 'bunk']
const VIEWS = ['none', 'city', 'garden', 'pool', 'sea', 'mountain']
const UNITS = ['per_stay', 'per_night', 'per_person', 'per_person_night']

function RoomTypeDialog({
  rt,
  amenities,
  onClose,
}: {
  rt: RoomType | 'new' | null
  amenities: Amenity[]
  onClose: () => void
}) {
  const editing = rt && rt !== 'new' ? rt : null
  const [f, setF] = useState(() => ({
    name: editing?.name ?? '',
    category: editing?.category ?? 'deluxe',
    description: editing?.description ?? '',
    size_sqft: editing?.size_sqft ? String(editing.size_sqft) : '',
    bed_type: editing?.bed_type ?? 'queen',
    max_adults: String(editing?.max_adults ?? 2),
    max_children: String(editing?.max_children ?? 1),
    max_occupancy: String(editing?.max_occupancy ?? 3),
    extra_beds_allowed: String(editing?.extra_beds_allowed ?? 1),
    base_price: editing ? String(paiseToRupees(editing.base_price)) : '',
    extra_adult_price: editing ? String(paiseToRupees(editing.extra_adult_price)) : '0',
    extra_bed_price: editing ? String(paiseToRupees(editing.extra_bed_price)) : '0',
    amenity_ids: editing?.amenities.map((a) => a.id) ?? [],
  }))
  const save = useApiAction<void>(
    () => ({
      path: editing ? `/api/v1/hotel/room-types/${editing.id}` : '/api/v1/hotel/room-types',
      method: editing ? 'PUT' : 'POST',
      body: {
        ...f,
        size_sqft: f.size_sqft ? Number(f.size_sqft) : null,
        max_adults: Number(f.max_adults),
        max_children: Number(f.max_children),
        max_occupancy: Number(f.max_occupancy),
        extra_beds_allowed: Number(f.extra_beds_allowed),
        base_price: rupeesToPaise(f.base_price),
        extra_adult_price: rupeesToPaise(f.extra_adult_price || 0),
        extra_bed_price: rupeesToPaise(f.extra_bed_price || 0),
      },
    }),
    { success: 'Room type saved', invalidate: [['room-types'], ['onboarding']] },
  )
  const num = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setF({ ...f, [k]: e.target.value.replace(/[^\d.]/g, '') })
  return (
    <Dialog open={!!rt} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{editing ? `Edit ${editing.name}` : 'New room type'}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name" htmlFor="rt-name">
            <Input
              id="rt-name"
              value={f.name}
              onChange={(e) => setF({ ...f, name: e.target.value })}
              placeholder="Deluxe Room"
            />
          </Field>
          <Field label="Category" htmlFor="rt-cat">
            <Select
              value={f.category}
              onValueChange={(val) => setF({ ...f, category: val })}
            >
              <SelectTrigger id="rt-cat" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {CATEGORIES.map((c) => (
                  <SelectItem key={c} value={c}>
                    {titleCase(c)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Description" htmlFor="rt-desc" className="sm:col-span-2">
            <Textarea
              id="rt-desc"
              value={f.description}
              onChange={(e) => setF({ ...f, description: e.target.value })}
            />
          </Field>
          <Field label="Bed type" htmlFor="rt-bed">
            <Select
              value={f.bed_type}
              onValueChange={(val) => setF({ ...f, bed_type: val })}
            >
              <SelectTrigger id="rt-bed" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {BEDS.map((b) => (
                  <SelectItem key={b} value={b}>
                    {titleCase(b)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Size (sq ft)" htmlFor="rt-size">
            <Input
              id="rt-size"
              inputMode="numeric"
              value={f.size_sqft}
              onChange={num('size_sqft')}
            />
          </Field>
          <Field label="Max adults" htmlFor="rt-ma">
            <Input
              id="rt-ma"
              inputMode="numeric"
              value={f.max_adults}
              onChange={num('max_adults')}
            />
          </Field>
          <Field label="Max children" htmlFor="rt-mc">
            <Input
              id="rt-mc"
              inputMode="numeric"
              value={f.max_children}
              onChange={num('max_children')}
            />
          </Field>
          <Field label="Max total occupancy" htmlFor="rt-mo">
            <Input
              id="rt-mo"
              inputMode="numeric"
              value={f.max_occupancy}
              onChange={num('max_occupancy')}
            />
          </Field>
          <Field label="Extra beds allowed" htmlFor="rt-eb">
            <Input
              id="rt-eb"
              inputMode="numeric"
              value={f.extra_beds_allowed}
              onChange={num('extra_beds_allowed')}
            />
          </Field>
          <Field label="Base price per night (₹)" htmlFor="rt-bp">
            <Input
              id="rt-bp"
              inputMode="decimal"
              value={f.base_price}
              onChange={num('base_price')}
            />
          </Field>
          <Field label="Extra adult per night (₹)" htmlFor="rt-ea">
            <Input
              id="rt-ea"
              inputMode="decimal"
              value={f.extra_adult_price}
              onChange={num('extra_adult_price')}
            />
          </Field>
          <Field label="Extra bed per night (₹)" htmlFor="rt-ebp">
            <Input
              id="rt-ebp"
              inputMode="decimal"
              value={f.extra_bed_price}
              onChange={num('extra_bed_price')}
            />
          </Field>
          <div className="grid gap-2 sm:col-span-2">
            <span className="text-sm font-medium">Room amenities</span>
            <div className="flex flex-wrap gap-2">
              {amenities
                .filter((a) => ['room', 'business'].includes(a.category))
                .map((a) => (
                  <label
                    key={a.id}
                    className="flex items-center gap-2 rounded-full border px-3 py-1 text-sm"
                  >
                    <Checkbox
                      checked={f.amenity_ids.includes(a.id)}
                      onCheckedChange={(c) =>
                        setF({
                          ...f,
                          amenity_ids: c
                            ? [...f.amenity_ids, a.id]
                            : f.amenity_ids.filter((x) => x !== a.id),
                        })
                      }
                    />
                    {a.name}
                  </label>
                ))}
            </div>
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!f.name || !f.base_price || save.isPending}
            onClick={() => save.mutate(undefined, { onSuccess: onClose })}
          >
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function PlanDialog({
  rt,
  policies,
  onClose,
}: {
  rt: RoomType | null
  policies: Policy[]
  onClose: () => void
}) {
  const [f, setF] = useState({
    name: 'With breakfast',
    meal_plan: 'CP',
    refundable: true,
    cancellation_policy_id: policies[0]?.id ?? '',
    meal_price_per_person: '400',
    discount_pct: '0',
  })
  const save = useApiAction<void>(
    () => ({
      path: `/api/v1/hotel/room-types/${rt?.id}/rate-plans`,
      body: {
        ...f,
        meal_price_per_person: rupeesToPaise(f.meal_price_per_person || 0),
        discount_pct: Number(f.discount_pct || 0),
      },
    }),
    { success: 'Rate plan added', invalidate: [['room-types'], ['onboarding']] },
  )
  return (
    <Dialog open={!!rt} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New rate plan · {rt?.name}</DialogTitle>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name" htmlFor="rp-name" className="sm:col-span-2">
            <Input
              id="rp-name"
              value={f.name}
              onChange={(e) => setF({ ...f, name: e.target.value })}
            />
          </Field>
          <Field label="Meal plan" htmlFor="rp-meal">
            <Select
              value={f.meal_plan}
              onValueChange={(val) => setF({ ...f, meal_plan: val })}
            >
              <SelectTrigger id="rp-meal" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {Object.entries(MEAL_LABEL).map(([k, v]) => (
                  <SelectItem key={k} value={k}>
                    {v}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Meal price per person / night (₹)" htmlFor="rp-mp">
            <Input
              id="rp-mp"
              inputMode="decimal"
              value={f.meal_price_per_person}
              onChange={(e) =>
                setF({ ...f, meal_price_per_person: e.target.value.replace(/[^\d.]/g, '') })
              }
            />
          </Field>
          <Field label="Cancellation policy" htmlFor="rp-pol">
            <Select
              value={f.cancellation_policy_id}
              onValueChange={(val) => {
                const p = policies.find((x) => x.id === val)
                setF({
                  ...f,
                  cancellation_policy_id: val,
                  refundable: p?.is_refundable ?? true,
                })
              }}
            >
              <SelectTrigger id="rp-pol" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {policies.map((p) => (
                  <SelectItem key={p.id} value={p.id}>
                    {p.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Discount %" htmlFor="rp-disc" hint="e.g. 10 for non-refundable rates">
            <Input
              id="rp-disc"
              inputMode="numeric"
              value={f.discount_pct}
              onChange={(e) => setF({ ...f, discount_pct: e.target.value.replace(/\D/g, '') })}
            />
          </Field>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!f.name || !f.cancellation_policy_id || save.isPending}
            onClick={() => save.mutate(undefined, { onSuccess: onClose })}
          >
            Add plan
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function RoomTypesTab() {
  const types = useApiQuery<RoomType[]>(['room-types'], '/api/v1/hotel/room-types')
  const amenities = useApiQuery<Amenity[]>(['amenities-full'], '/api/v1/amenities')
  const policies = useApiQuery<Policy[]>(['policies'], '/api/v1/cancellation-policies')
  const [editing, setEditing] = useState<RoomType | 'new' | null>(null)
  const [planFor, setPlanFor] = useState<RoomType | null>(null)
  const removePlan = useApiAction<string>(
    (id) => ({ path: `/api/v1/hotel/rate-plans/${id}`, method: 'DELETE' }),
    { success: 'Plan removed', invalidate: [['room-types']] },
  )
  const removeType = useApiAction<string>(
    (id) => ({ path: `/api/v1/hotel/room-types/${id}`, method: 'DELETE' }),
    { success: (r) => (r as { message: string }).message, invalidate: [['room-types']] },
  )

  if (types.error) return <ErrorState error={types.error} onRetry={() => void types.refetch()} />
  if (types.isPending) return <Skeleton className="h-64" />
  return (
    <div className="grid gap-4">
      <div>
        <Button onClick={() => setEditing('new')}>
          <Plus /> New room type
        </Button>
      </div>
      {types.data?.map((rt) => (
        <Card key={rt.id}>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2">
                {rt.name}
                {!rt.is_active ? <Badge variant="outline">Inactive</Badge> : null}
              </CardTitle>
              <p className="text-muted-foreground mt-1 text-sm">
                {titleCase(rt.category)} · {titleCase(rt.bed_type)} bed · sleeps {rt.max_adults}+
                {rt.max_children} · {rt.room_count} rooms · base {formatINR(rt.base_price)}
              </p>
            </div>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Edit ${rt.name}`}
                onClick={() => setEditing(rt)}
              >
                <Pencil />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Delete ${rt.name}`}
                onClick={() => confirm(`Delete ${rt.name}?`) && removeType.mutate(rt.id)}
              >
                <Trash2 />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="grid gap-2">
            {rt.rate_plans.map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm"
              >
                <span>
                  <span className="font-semibold">{p.name}</span>{' '}
                  <span className="text-muted-foreground">
                    · {MEAL_LABEL[p.meal_plan]} · {p.cancellation_policy.name}
                    {p.discount_pct ? ` · −${p.discount_pct}%` : ''}
                    {p.meal_price_per_person
                      ? ` · meals ${formatINR(p.meal_price_per_person)}/person`
                      : ''}
                  </span>
                </span>
                <span className="flex items-center gap-2">
                  {!p.is_active ? <Badge variant="outline">Inactive</Badge> : null}
                  <Button variant="ghost" size="sm" onClick={() => removePlan.mutate(p.id)}>
                    Remove
                  </Button>
                </span>
              </div>
            ))}
            <div>
              <Button variant="outline" size="sm" onClick={() => setPlanFor(rt)}>
                <Plus /> Add rate plan
              </Button>
            </div>
          </CardContent>
        </Card>
      ))}
      {editing ? (
        <RoomTypeDialog
          key={editing === 'new' ? 'new' : editing.id}
          rt={editing}
          amenities={amenities.data ?? []}
          onClose={() => setEditing(null)}
        />
      ) : null}
      {planFor && policies.data ? (
        <PlanDialog rt={planFor} policies={policies.data} onClose={() => setPlanFor(null)} />
      ) : null}
    </div>
  )
}

function RoomsTab() {
  const rooms = useApiQuery<Room[]>(['rooms'], '/api/v1/hotel/rooms')
  const types = useApiQuery<RoomType[]>(['room-types'], '/api/v1/hotel/room-types')
  const [bulk, setBulk] = useState({
    room_type_id: '',
    floor_from: '1',
    floor_to: '1',
    number_from: '1',
    number_to: '6',
    view: 'none',
  })
  const addBulk = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/rooms/bulk',
      body: {
        ...bulk,
        floor_from: Number(bulk.floor_from),
        floor_to: Number(bulk.floor_to),
        number_from: Number(bulk.number_from),
        number_to: Number(bulk.number_to),
      },
    }),
    {
      success: (r) => `${(r as Room[]).length} rooms added`,
      invalidate: [['rooms'], ['room-types'], ['onboarding']],
    },
  )
  const patch = useApiAction<{ id: string; body: Partial<Room> }>(
    ({ id, body }) => ({ path: `/api/v1/hotel/rooms/${id}`, method: 'PATCH', body }),
    { invalidate: [['rooms']] },
  )
  const typeName = (id: string) => types.data?.find((t) => t.id === id)?.name ?? ''
  const byFloor = (rooms.data ?? []).reduce<Record<number, Room[]>>(
    (acc, r) => ({ ...acc, [r.floor]: [...(acc[r.floor] ?? []), r] }),
    {},
  )

  return (
    <div className="grid gap-4">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add rooms in bulk</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-7 sm:items-end">
          <Field label="Room type" htmlFor="b-type" className="sm:col-span-2">
            <Select
              value={bulk.room_type_id || 'none'}
              onValueChange={(val) =>
                setBulk({ ...bulk, room_type_id: val === 'none' ? '' : val })
              }
            >
              <SelectTrigger id="b-type" className="h-10 w-full">
                <SelectValue placeholder="Choose…" />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                <SelectItem value="none">Choose…</SelectItem>
                {types.data?.map((t) => (
                  <SelectItem key={t.id} value={t.id}>
                    {t.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label="Floors" htmlFor="b-ff">
            <div className="flex gap-1">
              <Input
                id="b-ff"
                value={bulk.floor_from}
                onChange={(e) => setBulk({ ...bulk, floor_from: e.target.value })}
              />
              <Input
                aria-label="to floor"
                value={bulk.floor_to}
                onChange={(e) => setBulk({ ...bulk, floor_to: e.target.value })}
              />
            </div>
          </Field>
          <Field label="Numbers" htmlFor="b-nf">
            <div className="flex gap-1">
              <Input
                id="b-nf"
                value={bulk.number_from}
                onChange={(e) => setBulk({ ...bulk, number_from: e.target.value })}
              />
              <Input
                aria-label="to number"
                value={bulk.number_to}
                onChange={(e) => setBulk({ ...bulk, number_to: e.target.value })}
              />
            </div>
          </Field>
          <Field label="View" htmlFor="b-view">
            <Select
              value={bulk.view}
              onValueChange={(val) => setBulk({ ...bulk, view: val })}
            >
              <SelectTrigger id="b-view" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="start">
                {VIEWS.map((v) => (
                  <SelectItem key={v} value={v}>
                    {titleCase(v)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Button
            className="sm:col-span-2"
            disabled={!bulk.room_type_id || addBulk.isPending}
            onClick={() => addBulk.mutate()}
          >
            Add rooms
          </Button>
          <p className="text-muted-foreground text-xs sm:col-span-7">
            Floors 2–5 and numbers 1–8 create rooms 201–208, 301–308 … Existing numbers are skipped.
          </p>
        </CardContent>
      </Card>
      {rooms.isPending ? (
        <Skeleton className="h-48" />
      ) : (
        Object.entries(byFloor)
          .sort(([a], [b]) => Number(b) - Number(a))
          .map(([floor, list]) => (
            <Card key={floor}>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Floor {floor}</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {list.map((r) => (
                  <div
                    key={r.id}
                    className="flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm"
                  >
                    <span>
                      <span className="font-semibold">{r.room_number}</span>{' '}
                      <span className="text-muted-foreground text-xs">
                        {typeName(r.room_type_id)}
                        {r.view !== 'none' ? ` · ${r.view} view` : ''}
                      </span>
                    </span>
                    <span className="flex items-center gap-1">
                      <Select
                        value={r.housekeeping_status}
                        onValueChange={(val) =>
                          patch.mutate({ id: r.id, body: { housekeeping_status: val } })
                        }
                      >
                        <SelectTrigger
                          size="sm"
                          className="h-8 gap-1 px-2 text-xs"
                          aria-label={`Housekeeping for ${r.room_number}`}
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent position="popper" align="end">
                          {['clean', 'dirty', 'inspected', 'out_of_order'].map((s) => (
                            <SelectItem key={s} value={s}>
                              {titleCase(s)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <Select
                        value={r.status}
                        onValueChange={(val) => patch.mutate({ id: r.id, body: { status: val } })}
                      >
                        <SelectTrigger
                          size="sm"
                          className="h-8 gap-1 px-2 text-xs"
                          aria-label={`Status for ${r.room_number}`}
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent position="popper" align="end">
                          {['active', 'maintenance', 'blocked'].map((s) => (
                            <SelectItem key={s} value={s}>
                              {titleCase(s)}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>
          ))
      )}
    </div>
  )
}

function PricingTab() {
  const bands = useApiQuery<FloorBand[]>(['floor-bands'], '/api/v1/hotel/floor-bands')
  const addons = useApiQuery<Addon[]>(['addons'], '/api/v1/hotel/addons')
  const [draft, setDraft] = useState<FloorBand[] | null>(null)
  const list = draft ?? bands.data ?? []
  const saveBands = useApiAction<void>(
    () => ({
      path: '/api/v1/hotel/floor-bands',
      method: 'PUT',
      body: { bands: list.map(({ id: _id, ...b }) => b) },
    }),
    { success: 'Floor bands saved', invalidate: [['floor-bands'], ['onboarding']] },
  )
  const [addon, setAddon] = useState({ name: '', pricing_unit: 'per_stay', price: '' })
  const addAddon = useApiAction<void>(
    () => ({ path: '/api/v1/hotel/addons', body: { ...addon, price: rupeesToPaise(addon.price) } }),
    { success: 'Add-on created', invalidate: [['addons']] },
  )
  const removeAddon = useApiAction<string>(
    (id) => ({ path: `/api/v1/hotel/addons/${id}`, method: 'DELETE' }),
    { success: 'Add-on removed', invalidate: [['addons']] },
  )
  const setBand = (i: number, patch: Partial<FloorBand>) =>
    setDraft(list.map((b, j) => (i === j ? { ...b, ...patch } : b)))

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Floor bands & premiums</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3">
          {list.map((b, i) => (
            <div key={i} className="grid grid-cols-2 items-end gap-2 sm:grid-cols-[1fr_70px_70px_80px_auto]">
              <Field label="Label" htmlFor={`fb-l-${i}`} className="col-span-2 sm:col-span-1">
                <Input
                  id={`fb-l-${i}`}
                  value={b.label}
                  onChange={(e) =>
                    setBand(i, {
                      label: e.target.value,
                      code:
                        e.target.value
                          .toLowerCase()
                          .split(' ')[0]
                          ?.replace(/[^a-z0-9_]/g, '') || `band${i}`,
                    })
                  }
                />
              </Field>
              <Field label="From" htmlFor={`fb-f-${i}`}>
                <Input
                  id={`fb-f-${i}`}
                  inputMode="numeric"
                  value={b.min_floor}
                  onChange={(e) => setBand(i, { min_floor: Number(e.target.value) || 0 })}
                />
              </Field>
              <Field label="To" htmlFor={`fb-t-${i}`}>
                <Input
                  id={`fb-t-${i}`}
                  inputMode="numeric"
                  value={b.max_floor}
                  onChange={(e) => setBand(i, { max_floor: Number(e.target.value) || 0 })}
                />
              </Field>
              <Field label="Price %" htmlFor={`fb-m-${i}`}>
                <Input
                  id={`fb-m-${i}`}
                  inputMode="numeric"
                  value={b.multiplier_pct}
                  onChange={(e) => setBand(i, { multiplier_pct: Number(e.target.value) || 100 })}
                />
              </Field>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Remove band"
                onClick={() => setDraft(list.filter((_, j) => j !== i))}
              >
                <Trash2 />
              </Button>
            </div>
          ))}
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                setDraft([
                  ...list,
                  {
                    code: `band${list.length + 1}`,
                    label: 'Upper floors',
                    min_floor: (list.at(-1)?.max_floor ?? 0) + 1,
                    max_floor: (list.at(-1)?.max_floor ?? 0) + 4,
                    multiplier_pct: 110,
                  },
                ])
              }
            >
              <Plus /> Add band
            </Button>
            <Button
              size="sm"
              disabled={!list.length || saveBands.isPending}
              onClick={() => saveBands.mutate(undefined, { onSuccess: () => setDraft(null) })}
            >
              Save bands
            </Button>
          </div>
          <p className="text-muted-foreground text-xs">
            100% = base price. 110% charges 10% more for those floors.
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Add-on services</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-2">
          {addons.data
            ?.filter((a) => a.is_active)
            .map((a) => (
              <div
                key={a.id}
                className="flex items-center justify-between rounded-lg border px-3 py-2 text-sm"
              >
                <span>
                  <span className="font-semibold">{a.name}</span>{' '}
                  <span className="text-muted-foreground">
                    · {formatINR(a.price)} {a.pricing_unit.replace(/_/g, ' ')}
                  </span>
                </span>
                <Button variant="ghost" size="sm" onClick={() => removeAddon.mutate(a.id)}>
                  Remove
                </Button>
              </div>
            ))}
          <div className="mt-2 grid grid-cols-2 items-end gap-2 sm:grid-cols-[1fr_120px_90px_auto]">
            <Field label="Name" htmlFor="ad-n">
              <Input
                id="ad-n"
                value={addon.name}
                onChange={(e) => setAddon({ ...addon, name: e.target.value })}
                placeholder="Airport pickup"
              />
            </Field>
            <Field label="Charged" htmlFor="ad-u">
              <Select
                value={addon.pricing_unit}
                onValueChange={(val) => setAddon({ ...addon, pricing_unit: val })}
              >
                <SelectTrigger id="ad-u" className="h-10 w-full px-2.5 text-xs sm:text-sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  {UNITS.map((u) => (
                    <SelectItem key={u} value={u}>
                      {u.replace(/_/g, ' ')}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field label="₹" htmlFor="ad-p">
              <Input
                id="ad-p"
                inputMode="decimal"
                value={addon.price}
                onChange={(e) =>
                  setAddon({ ...addon, price: e.target.value.replace(/[^\d.]/g, '') })
                }
              />
            </Field>
            <Button
              disabled={!addon.name || !addon.price || addAddon.isPending}
              onClick={() =>
                addAddon.mutate(undefined, {
                  onSuccess: () => setAddon({ name: '', pricing_unit: 'per_stay', price: '' }),
                })
              }
            >
              Add
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

export function RoomsPage() {
  return (
    <>
      <PageHeader
        title="Rooms & plans"
        description="Room types, meal plans, physical rooms, floor premiums and extras."
      />
      <Tabs defaultValue="types">
        <TabsList>
          <TabsTrigger value="types">Room types & plans</TabsTrigger>
          <TabsTrigger value="rooms">Rooms & housekeeping</TabsTrigger>
          <TabsTrigger value="pricing">Floors & add-ons</TabsTrigger>
        </TabsList>
        <TabsContent value="types" className="mt-4">
          <RoomTypesTab />
        </TabsContent>
        <TabsContent value="rooms" className="mt-4">
          <RoomsTab />
        </TabsContent>
        <TabsContent value="pricing" className="mt-4">
          <PricingTab />
        </TabsContent>
      </Tabs>
    </>
  )
}
