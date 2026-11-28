import { ChevronLeft, ChevronRight, Images } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'

export function Gallery({
  photos,
  name,
}: {
  photos: { url: string; caption: string | null }[]
  name: string
}) {
  const [open, setOpen] = useState(false)
  const [index, setIndex] = useState(0)
  const show = (i: number) => {
    setIndex(i)
    setOpen(true)
  }
  if (!photos.length) return <div className="bg-muted aspect-[21/9] rounded-2xl" />

  return (
    <>
      <div className="relative grid h-72 grid-cols-4 grid-rows-2 gap-2 overflow-hidden rounded-2xl sm:h-[26rem] xl:h-[30rem]">
        {photos.slice(0, 5).map((p, i) => (
          <button
            key={p.url}
            type="button"
            onClick={() => show(i)}
            className={i === 0 ? 'col-span-4 row-span-2 sm:col-span-2' : 'hidden sm:block'}
            aria-label={`Open photo ${i + 1}${p.caption ? `: ${p.caption}` : ''}`}
          >
            <img
              src={p.url}
              alt={p.caption ?? name}
              className="size-full object-cover transition hover:brightness-90"
            />
          </button>
        ))}
        <Button
          variant="secondary"
          size="sm"
          className="absolute right-3 bottom-3 shadow"
          onClick={() => show(0)}
        >
          <Images /> All {photos.length} photos
        </Button>
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-5xl p-2 sm:max-w-5xl">
          <DialogTitle className="sr-only">{name} photos</DialogTitle>
          <div className="relative">
            <img
              src={photos[index]?.url}
              alt={photos[index]?.caption ?? name}
              className="max-h-[75vh] w-full rounded-lg object-contain"
            />
            <Button
              variant="secondary"
              size="icon"
              className="absolute top-1/2 left-2 -translate-y-1/2"
              aria-label="Previous photo"
              onClick={() => setIndex((index - 1 + photos.length) % photos.length)}
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="secondary"
              size="icon"
              className="absolute top-1/2 right-2 -translate-y-1/2"
              aria-label="Next photo"
              onClick={() => setIndex((index + 1) % photos.length)}
            >
              <ChevronRight />
            </Button>
          </div>
          <p className="text-muted-foreground px-2 pb-1 text-center text-sm">
            {photos[index]?.caption} · {index + 1} / {photos.length}
          </p>
        </DialogContent>
      </Dialog>
    </>
  )
}
