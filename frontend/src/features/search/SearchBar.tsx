import { Search } from 'lucide-react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { DateRangeField } from '@/features/search/DateRangeField'
import { GuestSelector } from '@/features/search/GuestSelector'
import { LocationInput } from '@/features/search/LocationInput'
import { cn } from '@/lib/utils'
import { encodeRooms, useTripStore } from '@/stores/trip'

export function buildSearchUrl(): string {
  const { destination, checkIn, checkOut, rooms } = useTripStore.getState()
  const p = new URLSearchParams()
  if (destination) {
    p.set('place', destination.label)
    if (destination.lat !== undefined && destination.lng !== undefined) {
      p.set('lat', destination.lat.toFixed(5))
      p.set('lng', destination.lng.toFixed(5))
    }
    if (destination.nearMe) p.set('near', '1')
  }
  p.set('ci', checkIn)
  p.set('co', checkOut)
  p.set('rooms', encodeRooms(rooms))
  return `/search?${p.toString()}`
}

export function SearchBar({
  className,
  compact = false,
}: {
  className?: string
  compact?: boolean
}) {
  const navigate = useNavigate()
  const { destination, checkIn, checkOut, rooms, setDestination, setDates, setRooms } =
    useTripStore()

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault()
    if (!destination) {
      toast.info('Choose a destination or “Hotels near me”.')
      return
    }
    navigate(buildSearchUrl())
  }

  return (
    <form
      onSubmit={submit}
      role="search"
      className={cn(
        'bg-card grid rounded-2xl border shadow-lg sm:grid-cols-2 lg:grid-cols-[1.5fr_1.1fr_1fr_auto]',
        compact ? 'shadow-sm' : 'shadow-primary/5',
        className,
      )}
    >
      <LocationInput
        value={destination}
        onChange={setDestination}
        onPickHotel={(slug) => navigate(`/hotels/${slug}`)}
        className="border-b sm:border-r lg:border-b-0"
      />
      <DateRangeField
        checkIn={checkIn}
        checkOut={checkOut}
        onChange={setDates}
        className="border-b lg:border-r lg:border-b-0"
      />
      <GuestSelector
        rooms={rooms}
        onChange={setRooms}
        className="border-b sm:border-r sm:border-b-0"
      />
      <div className="flex items-center p-2">
        <Button
          type="submit"
          size={compact ? 'default' : 'lg'}
          className="h-full min-h-10 w-full px-6 lg:w-auto"
        >
          <Search /> Search
        </Button>
      </div>
    </form>
  )
}
