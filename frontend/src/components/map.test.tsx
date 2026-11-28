import { cleanup, render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { HotelMap } from '@/components/map'

const tilePropsSpy = vi.fn()
const invalidateSize = vi.fn()
const container = document.createElement('div')
let resizeCallback: (() => void) | undefined

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children, className }: { children?: ReactNode; className?: string }) => (
    <div data-testid="map-container" className={className}>
      {children}
    </div>
  ),
  TileLayer: (props: Record<string, unknown>) => {
    tilePropsSpy(props)
    return <div data-testid="tile-layer" data-url={String(props.url)} />
  },
  Marker: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  Tooltip: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  useMap: () => ({
    setView: vi.fn(),
    fitBounds: vi.fn(),
    invalidateSize,
    getContainer: () => container,
  }),
  useMapEvents: () => null,
}))

describe('HotelMap OpenStreetMap tiles', () => {
  beforeEach(() => {
    tilePropsSpy.mockClear()
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockReturnValue({
        matches: true,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }),
    )
    vi.stubGlobal(
      'ResizeObserver',
      class {
        constructor(cb: () => void) {
          resizeCallback = cb
        }
        observe = vi.fn()
        disconnect = vi.fn()
      },
    )
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('uses free keyless OpenStreetMap tiles instead of CARTO', () => {
    render(
      <HotelMap
        points={[{ id: 'h1', lat: 26.9124, lng: 75.7873, label: '₹3,727', title: 'Test Hotel' }]}
      />,
    )

    expect(tilePropsSpy).toHaveBeenCalledTimes(1)
    const call = tilePropsSpy.mock.calls[0]?.[0] as { url: string; attribution: string }
    expect(call.url).toBe('https://tile.openstreetmap.org/{z}/{x}/{y}.png')
    expect(call.url).not.toContain('cartocdn')
    expect(call.attribution).toContain('OpenStreetMap')
  })

  it('re-measures the map when its container is resized (e.g. unhidden)', () => {
    invalidateSize.mockClear()
    render(<HotelMap points={[]} />)
    expect(resizeCallback).toBeDefined()
    resizeCallback?.()
    expect(invalidateSize).toHaveBeenCalled()
  })
})
