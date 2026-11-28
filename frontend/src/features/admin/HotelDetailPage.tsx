import { ArrowLeft, Check, CheckCircle2, Circle, ExternalLink, ShieldOff, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { PageHeader } from '@/app/DashboardLayout'
import { Field } from '@/components/form'
import { ErrorState, StatusBadge } from '@/components/states'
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
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import type { HotelProfile } from '@/features/hotel-dashboard/types'
import { titleCase } from '@/lib/format'
import { useApiAction, useApiQuery } from '@/lib/hooks'

interface Detail {
  hotel: HotelProfile & { featured?: boolean }
  owner: { name: string; email: string; phone: string | null }
  documents: { id: string; doc_type: string; file_name: string; verified: boolean; url: string }[]
  checklist: Record<string, boolean>
  room_types: number
  rooms: number
}

export function AdminHotelDetailPage() {
  const { id = '' } = useParams()
  const { data, isPending, error, refetch } = useApiQuery<Detail>(
    ['admin-hotel', id],
    `/api/v1/admin/hotels/${id}`,
  )
  const [dialog, setDialog] = useState<'reject' | 'suspend' | null>(null)
  const [reason, setReason] = useState('')
  const [commission, setCommission] = useState<string | null>(null)
  const inv = [['admin-hotel', id], ['admin-hotels'], ['admin-stats']]
  const act = useApiAction<{ path: string; body?: unknown }>(
    ({ path, body }) => ({ path: `/api/v1/admin/hotels/${id}/${path}`, body }),
    { success: 'Done', invalidate: inv },
  )
  const update = useApiAction<Record<string, unknown>>(
    (body) => ({ path: `/api/v1/admin/hotels/${id}`, method: 'PATCH', body }),
    { success: 'Saved', invalidate: inv },
  )

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  if (isPending || !data) return <Skeleton className="h-96" />
  const h = data.hotel

  return (
    <>
      <Link
        to="/admin/hotels"
        className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft className="size-4" /> Hotels
      </Link>
      <PageHeader
        title={h.name}
        description={`${h.address_line}, ${h.city} · ${h.star_category}★ ${titleCase(h.property_type)}`}
        actions={
          <>
            <StatusBadge status={h.status} />
            {h.status === 'approved' ? (
              <Button variant="outline" asChild>
                <Link to={`/hotels/${h.slug}`} target="_blank">
                  <ExternalLink /> View listing
                </Link>
              </Button>
            ) : null}
            {['pending', 'rejected', 'suspended'].includes(h.status) ? (
              <Button onClick={() => act.mutate({ path: 'approve' })}>
                <Check /> Approve
              </Button>
            ) : null}
            {h.status === 'pending' ? (
              <Button
                variant="outline"
                className="text-destructive"
                onClick={() => setDialog('reject')}
              >
                <X /> Reject
              </Button>
            ) : null}
            {h.status === 'approved' ? (
              <Button
                variant="outline"
                className="text-destructive"
                onClick={() => setDialog('suspend')}
              >
                <ShieldOff /> Suspend
              </Button>
            ) : null}
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Listing</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm">
              <p>
                {h.description || (
                  <span className="text-muted-foreground">No description yet.</span>
                )}
              </p>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {h.photos.slice(0, 8).map((p) => (
                  <img
                    key={p.id}
                    src={p.url}
                    alt=""
                    className="aspect-[4/3] rounded-lg object-cover"
                  />
                ))}
              </div>
              <p className="text-muted-foreground">
                {data.room_types} room types · {data.rooms} rooms · GSTIN {h.gstin ?? '—'} · Reg.{' '}
                {h.registration_number ?? '—'}
              </p>
              <p className="text-muted-foreground">
                Amenities: {h.amenities.map((a) => a.name).join(', ') || '—'}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Documents</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-2 text-sm">
              {data.documents.length ? (
                data.documents.map((d) => (
                  <a
                    key={d.id}
                    href={d.url}
                    target="_blank"
                    rel="noreferrer"
                    className="hover:bg-muted flex items-center justify-between rounded-lg border px-3 py-2"
                  >
                    <span>
                      {titleCase(d.doc_type)} · {d.file_name}
                    </span>
                    <span className="flex items-center gap-2 text-xs">
                      {d.verified ? 'Verified' : 'Not verified'}{' '}
                      <ExternalLink className="size-3.5" />
                    </span>
                  </a>
                ))
              ) : (
                <p className="text-muted-foreground">No documents uploaded.</p>
              )}
              <p className="text-muted-foreground text-xs">
                Links expire after 10 minutes. Documents are marked verified on approval.
              </p>
            </CardContent>
          </Card>
        </div>
        <div className="grid content-start gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Owner</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-1 text-sm">
              <span className="font-semibold">{data.owner.name}</span>
              <span>{data.owner.email}</span>
              <span>{data.owner.phone}</span>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Checklist</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-1.5 text-sm">
              {Object.entries(data.checklist).map(([k, ok]) => (
                <span key={k} className="flex items-center gap-2">
                  {ok ? (
                    <CheckCircle2 className="text-success size-4" />
                  ) : (
                    <Circle className="text-muted-foreground size-4" />
                  )}
                  {titleCase(k)}
                </span>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Commercial terms</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm">
              <Field label="Commission override (%)" htmlFor="comm" hint="Empty = platform default">
                <div className="flex gap-2">
                  <Input
                    id="comm"
                    inputMode="decimal"
                    value={commission ?? (h.commission_pct ?? '').toString()}
                    onChange={(e) => setCommission(e.target.value.replace(/[^\d.]/g, ''))}
                  />
                  <Button
                    variant="outline"
                    onClick={() =>
                      update.mutate({ commission_pct: commission ? Number(commission) : null })
                    }
                  >
                    Save
                  </Button>
                </div>
              </Field>
              <label className="flex items-center gap-2">
                <Checkbox
                  checked={!!data.hotel.featured}
                  onCheckedChange={(c) => update.mutate({ featured: !!c })}
                />{' '}
                Feature on the home page
              </label>
            </CardContent>
          </Card>
        </div>
      </div>
      <Dialog open={!!dialog} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{dialog === 'reject' ? 'Reject listing' : 'Suspend hotel'}</DialogTitle>
          </DialogHeader>
          <Textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Explain what needs to change. The owner sees this."
            aria-label="Reason"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>
              Back
            </Button>
            <Button
              variant="destructive"
              disabled={reason.trim().length < 5}
              onClick={() =>
                act.mutate(
                  { path: dialog!, body: { reason } },
                  {
                    onSuccess: () => {
                      setDialog(null)
                      setReason('')
                    },
                  },
                )
              }
            >
              Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
