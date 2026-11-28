import { useState } from 'react'

import { apiFetch } from '@/lib/api'
import { openRazorpay, type RazorpayOptions, type RazorpaySuccess } from '@/lib/razorpay'

/**
 * Runs the payment step for an order: real Razorpay Checkout, or (when the backend has no
 * Razorpay keys) a mock dialog the caller renders while `mockOrder` is set.
 */
export function usePayment() {
  const [mockOrder, setMockOrder] = useState<RazorpayOptions | null>(null)
  const [mockResolve, setMockResolve] = useState<((ok: boolean) => void) | null>(null)

  const pay = async (opts: RazorpayOptions): Promise<'paid' | 'dismissed'> => {
    let result: RazorpaySuccess | null
    if (opts.mock) {
      const ok = await new Promise<boolean>((resolve) => {
        setMockOrder(opts)
        setMockResolve(() => resolve)
      })
      setMockOrder(null)
      if (!ok) return 'dismissed'
      result = await apiFetch<RazorpaySuccess>('/api/v1/payments/mock/complete', {
        method: 'POST',
        body: { order_id: opts.order_id },
      })
    } else {
      result = await openRazorpay(opts)
      if (!result) return 'dismissed'
    }
    await apiFetch('/api/v1/payments/verify', { method: 'POST', body: result })
    return 'paid'
  }

  return {
    pay,
    mockOrder,
    resolveMock: (ok: boolean) => {
      mockResolve?.(ok)
      setMockResolve(null)
    },
  }
}
