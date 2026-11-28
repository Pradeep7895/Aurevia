import { useEffect, useId, useState } from 'react'

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

/** Camera QR scanner for booking vouchers (html5-qrcode, loaded on demand). */
export function QrScanner({
  open,
  onClose,
  onResult,
}: {
  open: boolean
  onClose: () => void
  onResult: (text: string) => void
}) {
  const id = useId().replace(/:/g, '')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    let stopped = false
    let scanner: { stop: () => Promise<void>; clear: () => void } | null = null
    void import('html5-qrcode').then(async ({ Html5Qrcode }) => {
      if (stopped) return
      setError(null)
      const s = new Html5Qrcode(`qr-${id}`)
      scanner = s
      try {
        await s.start(
          { facingMode: 'environment' },
          { fps: 10, qrbox: 220 },
          (text) => {
            if (stopped) return
            stopped = true
            void s.stop().finally(() => onResult(text))
          },
          () => undefined,
        )
      } catch {
        setError('Camera unavailable. Allow camera access or type the booking code instead.')
      }
    })
    return () => {
      stopped = true
      scanner?.stop().catch(() => undefined)
    }
  }, [open, id, onResult])

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Scan voucher</DialogTitle>
          <DialogDescription>
            Point the camera at the QR code on the guest’s voucher.
          </DialogDescription>
        </DialogHeader>
        <div id={`qr-${id}`} className="bg-muted aspect-square w-full overflow-hidden rounded-xl" />
        {error ? (
          <p className="text-destructive text-sm" role="alert">
            {error}
          </p>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
