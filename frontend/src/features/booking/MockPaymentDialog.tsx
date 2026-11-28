import { CreditCard, FlaskConical } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { formatINR } from '@/lib/format'
import type { RazorpayOptions } from '@/lib/razorpay'

/** Stand-in for Razorpay Checkout while no Razorpay keys are configured (development only). */
export function MockPaymentDialog({
  order,
  onResult,
}: {
  order: RazorpayOptions | null
  onResult: (ok: boolean) => void
}) {
  return (
    <Dialog open={!!order} onOpenChange={(o) => !o && onResult(false)}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FlaskConical className="text-warning size-5" /> Test payment
          </DialogTitle>
          <DialogDescription>
            Razorpay keys aren’t configured, so this simulates the payment window. Add test keys in
            .env to use real Razorpay Checkout.
          </DialogDescription>
        </DialogHeader>
        {order ? (
          <div className="bg-muted/50 grid gap-1 rounded-xl p-4 text-sm">
            <div className="text-muted-foreground">{order.description}</div>
            <div className="text-2xl font-extrabold">{formatINR(order.amount)}</div>
            <div className="text-muted-foreground text-xs">Order {order.order_id}</div>
          </div>
        ) : null}
        <div className="grid gap-2 sm:grid-cols-2">
          <Button variant="outline" onClick={() => onResult(false)}>
            Cancel
          </Button>
          <Button onClick={() => onResult(true)}>
            <CreditCard /> Pay (test)
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
