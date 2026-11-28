import { Plus, TicketPercent } from 'lucide-react'
import { useState } from 'react'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { EmptyState, ErrorState } from '@/components/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatINR } from '@/lib/format'
import { rupeesToPaise, useApiAction, useApiQuery } from '@/lib/hooks'

interface Coupon {
  id: string
  code: string
  description: string
  discount_type: 'flat' | 'percent'
  value: number
  max_discount: number | null
  min_amount: number
  valid_from: string | null
  valid_to: string | null
  usage_limit: number | null
  per_user_limit: number
  used_count: number
  hotel_id: string | null
  is_active: boolean
}

const blank = {
  code: '',
  description: '',
  discount_type: 'percent',
  value: '10',
  max_discount: '1000',
  min_amount: '0',
  valid_from: '',
  valid_to: '',
  usage_limit: '',
  per_user_limit: '1',
}

export function CouponsPage() {
  const { data, isPending, error, refetch } = useApiQuery<Coupon[]>(
    ['coupons'],
    '/api/v1/admin/coupons',
  )
  const [open, setOpen] = useState(false)
  const [f, setF] = useState(blank)
  const body = (c: typeof blank, active = true) => ({
    code: c.code,
    description: c.description,
    discount_type: c.discount_type,
    value: c.discount_type === 'flat' ? rupeesToPaise(c.value) : Number(c.value),
    max_discount: c.max_discount ? rupeesToPaise(c.max_discount) : null,
    min_amount: rupeesToPaise(c.min_amount || 0),
    valid_from: c.valid_from || null,
    valid_to: c.valid_to || null,
    usage_limit: c.usage_limit ? Number(c.usage_limit) : null,
    per_user_limit: Number(c.per_user_limit || 1),
    is_active: active,
  })
  const create = useApiAction<void>(() => ({ path: '/api/v1/admin/coupons', body: body(f) }), {
    success: 'Coupon created',
    invalidate: [['coupons']],
  })
  const toggle = useApiAction<Coupon>(
    (c) => ({
      path: `/api/v1/admin/coupons/${c.id}`,
      method: 'PUT',
      body: { ...c, is_active: !c.is_active },
    }),
    { success: 'Coupon updated', invalidate: [['coupons']] },
  )
  const set =
    (k: keyof typeof blank) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setF({ ...f, [k]: e.target.value })

  return (
    <>
      <PageHeader
        title="Coupons"
        description="Promo codes guests can apply at checkout."
        actions={
          <Button
            onClick={() => {
              setF(blank)
              setOpen(true)
            }}
          >
            <Plus /> New coupon
          </Button>
        }
      />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : isPending ? (
        <Skeleton className="h-60" />
      ) : data?.length ? (
        <div className="bg-card overflow-hidden rounded-xl border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Discount</TableHead>
                <TableHead>Rules</TableHead>
                <TableHead>Used</TableHead>
                <TableHead className="text-right">Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>
                    <div className="font-mono font-semibold">{c.code}</div>
                    <div className="text-muted-foreground text-xs">{c.description}</div>
                  </TableCell>
                  <TableCell>
                    {c.discount_type === 'percent' ? `${c.value}%` : formatINR(c.value)}
                    {c.max_discount ? (
                      <span className="text-muted-foreground text-xs">
                        {' '}
                        (max {formatINR(c.max_discount)})
                      </span>
                    ) : null}
                  </TableCell>
                  <TableCell className="text-xs">
                    Min {formatINR(c.min_amount)} · {c.per_user_limit}/user
                    {c.valid_to ? ` · until ${c.valid_to}` : ''}
                  </TableCell>
                  <TableCell>
                    {c.used_count}
                    {c.usage_limit ? ` / ${c.usage_limit}` : ''}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button size="sm" variant="outline" onClick={() => toggle.mutate(c)}>
                      {c.is_active ? (
                        <Badge variant="success">Active</Badge>
                      ) : (
                        <Badge variant="outline">Paused</Badge>
                      )}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <EmptyState icon={TicketPercent} title="No coupons yet" />
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>New coupon</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Code" htmlFor="c-code">
              <Input
                id="c-code"
                className="uppercase"
                value={f.code}
                onChange={(e) =>
                  setF({ ...f, code: e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g, '') })
                }
              />
            </Field>
            <Field label="Type" htmlFor="c-type">
              <Select
                value={f.discount_type}
                onValueChange={(val) => setF({ ...f, discount_type: val })}
              >
                <SelectTrigger id="c-type" className="h-10 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" align="start">
                  <SelectItem value="percent">Percent</SelectItem>
                  <SelectItem value="flat">Flat ₹</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field label="Description" htmlFor="c-desc" className="sm:col-span-2">
              <Input id="c-desc" value={f.description} onChange={set('description')} />
            </Field>
            <Field
              label={f.discount_type === 'percent' ? 'Percent off' : 'Amount off (₹)'}
              htmlFor="c-val"
            >
              <Input id="c-val" inputMode="decimal" value={f.value} onChange={set('value')} />
            </Field>
            <Field label="Max discount (₹)" htmlFor="c-max">
              <Input
                id="c-max"
                inputMode="decimal"
                value={f.max_discount}
                onChange={set('max_discount')}
              />
            </Field>
            <Field label="Minimum booking (₹)" htmlFor="c-min">
              <Input
                id="c-min"
                inputMode="decimal"
                value={f.min_amount}
                onChange={set('min_amount')}
              />
            </Field>
            <Field label="Uses per guest" htmlFor="c-pu">
              <Input
                id="c-pu"
                inputMode="numeric"
                value={f.per_user_limit}
                onChange={set('per_user_limit')}
              />
            </Field>
            <Field label="Valid from" htmlFor="c-from">
              <Input id="c-from" type="date" value={f.valid_from} onChange={set('valid_from')} />
            </Field>
            <Field label="Valid to" htmlFor="c-to">
              <Input id="c-to" type="date" value={f.valid_to} onChange={set('valid_to')} />
            </Field>
            <Field label="Total uses (empty = unlimited)" htmlFor="c-lim">
              <Input
                id="c-lim"
                inputMode="numeric"
                value={f.usage_limit}
                onChange={set('usage_limit')}
              />
            </Field>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={f.code.length < 3 || !f.value || create.isPending}
              onClick={() => create.mutate(undefined, { onSuccess: () => setOpen(false) })}
            >
              Create
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
