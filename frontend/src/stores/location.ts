import { create } from 'zustand'

type GeoStatus = 'idle' | 'locating' | 'granted' | 'denied' | 'unavailable'

interface LocationState {
  status: GeoStatus
  coords: { lat: number; lng: number } | null
  error: string | null
  request: () => Promise<{ lat: number; lng: number } | null>
}

/** Browser geolocation, asked only when the user chooses "near me". */
export const useLocationStore = create<LocationState>((set, get) => ({
  status: 'idle',
  coords: null,
  error: null,
  request: () => {
    const existing = get().coords
    if (existing) return Promise.resolve(existing)
    if (!('geolocation' in navigator)) {
      set({ status: 'unavailable', error: 'Location isn’t available in this browser.' })
      return Promise.resolve(null)
    }
    set({ status: 'locating', error: null })
    return new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = { lat: pos.coords.latitude, lng: pos.coords.longitude }
          set({ status: 'granted', coords })
          resolve(coords)
        },
        (err) => {
          set({
            status: err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable',
            error:
              err.code === err.PERMISSION_DENIED
                ? 'Location permission was denied. Type a city or area instead.'
                : 'We couldn’t get your location. Type a city or area instead.',
          })
          resolve(null)
        },
        { enableHighAccuracy: false, timeout: 10_000, maximumAge: 5 * 60_000 },
      )
    })
  },
}))
