import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { tileAttribution, tileConfiguration } from '../api/tiles'
import { FleetMap } from './FleetMap'

const leaflet = vi.hoisted(() => {
  const events = new Map<string, () => void>()
  const layer = { on: vi.fn((name: string, callback: () => void) => { events.set(name, callback); return layer }),
    off: vi.fn(), addTo: vi.fn(() => layer), redraw: vi.fn() }
  const view = { setView: vi.fn(() => view), remove: vi.fn(), zoomControl: { getContainer: vi.fn() } }
  return { tileLayer: vi.fn(() => layer), view, layer, events }
})
vi.mock('leaflet', () => ({
  map: () => leaflet.view,
  layerGroup: () => ({ addTo: () => ({ clearLayers: vi.fn() }) }),
  tileLayer: leaflet.tileLayer,
  circleMarker: vi.fn(),
  latLngBounds: vi.fn(),
}))

afterEach(() => { cleanup(); vi.unstubAllEnvs(); leaflet.events.clear(); vi.clearAllMocks() })

it('valide les gabarits de tuiles et impose une attribution sûre', () => {
  const origin = 'http://localhost:5173'
  expect(tileConfiguration('', '', '', origin)).toEqual({ state: 'missing' })
  for (const template of ['http://example.invalid/{z}/{x}/{y}', '//example.invalid/{z}/{x}/{y}',
    'https://example.invalid/{z}/{x}', 'https://qa:example@example.invalid/{z}/{x}/{y}']) {
    expect(tileConfiguration(template, 'Attribution', '', origin)).toEqual({ state: 'invalid' })
  }
  expect(tileConfiguration('/tiles/{z}/{x}/{y}', '', '', origin)).toEqual({ state: 'invalid' })
  expect(tileConfiguration('/tiles/{z}/{x}/{y}', 'Attribution', 'javascript:alert(0)', origin)).toEqual({ state: 'invalid' })
  const result = tileConfiguration('/tiles/{z}/{x}/{y}', '<source>', 'https://example.invalid/licence', origin)
  expect(result.state).toBe('configured')
  if (result.state === 'configured') expect(tileAttribution(result.tiles)).toContain('&lt;source&gt;')
})

it('signale une panne de tuiles, propose de recharger et retire le message après récupération', () => {
  vi.stubEnv('VITE_FLEET_TILE_URL', '/tiles/{z}/{x}/{y}.png')
  vi.stubEnv('VITE_FLEET_TILE_ATTRIBUTION', 'Crédit QA')
  render(<FleetMap positions={[]} selected={null} />)
  expect(leaflet.tileLayer).toHaveBeenCalledWith('/tiles/{z}/{x}/{y}.png',
    expect.objectContaining({ attribution: 'Crédit QA', referrerPolicy: 'no-referrer' }))
  expect(screen.getByText('Sans position · aucun marqueur')).toBeTruthy()
  act(() => { leaflet.events.get('tileerror')?.(); leaflet.events.get('load')?.() })
  expect(screen.getByText(/tuiles du fournisseur sont indisponibles/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Recharger le fond' }))
  expect(leaflet.layer.redraw).toHaveBeenCalledOnce()
  act(() => { leaflet.events.get('loading')?.(); leaflet.events.get('load')?.() })
  expect(screen.queryByText(/tuiles du fournisseur sont indisponibles/)).toBeNull()
})
