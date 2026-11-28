/** Loads Razorpay Checkout.js on demand and opens it for an order. */

export interface RazorpayOptions {
  key_id: string
  order_id: string
  amount: number
  currency: string
  name: string
  description: string
  prefill: Record<string, string>
  mock: boolean
}

export interface RazorpaySuccess {
  razorpay_order_id: string
  razorpay_payment_id: string
  razorpay_signature: string
}

interface RazorpayInstance {
  open: () => void
  on: (event: string, cb: (resp: { error?: { description?: string } }) => void) => void
}

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => RazorpayInstance
  }
}

let loading: Promise<void> | null = null

function loadScript(): Promise<void> {
  if (window.Razorpay) return Promise.resolve()
  loading ??= new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = 'https://checkout.razorpay.com/v1/checkout.js'
    s.async = true
    s.onload = () => resolve()
    s.onerror = () => {
      loading = null
      reject(new Error('Could not load the payment window. Check your connection.'))
    }
    document.body.appendChild(s)
  })
  return loading
}

/** Resolves with the payment result, or null if the user closed the window. */
export async function openRazorpay(opts: RazorpayOptions): Promise<RazorpaySuccess | null> {
  await loadScript()
  return new Promise((resolve, reject) => {
    const Rzp = window.Razorpay!
    const rzp = new Rzp({
      key: opts.key_id,
      order_id: opts.order_id,
      amount: opts.amount,
      currency: opts.currency,
      name: opts.name,
      description: opts.description,
      prefill: opts.prefill,
      theme: { color: '#0f766e' },
      handler: (resp: RazorpaySuccess) => resolve(resp),
      modal: { ondismiss: () => resolve(null) },
    })
    rzp.on('payment.failed', (resp) =>
      reject(new Error(resp.error?.description ?? 'Payment failed')),
    )
    rzp.open()
  })
}
