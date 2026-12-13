import '@testing-library/jest-dom'
import { beforeAll, afterEach, afterAll } from 'vitest'
import { setupServer } from 'msw/node'
import { handlers, resetMockState } from '../mocks/handlers'

export const server = setupServer(...handlers)

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'bypass' })
})

afterEach(() => {
  server.resetHandlers()
  resetMockState()
})

afterAll(() => {
  server.close()
})

// Pastikan localStorage tersedia di jsdom/Node 25+ saat Vitest berjalan
if (typeof globalThis.localStorage === 'undefined' || typeof globalThis.localStorage?.clear !== 'function') {
  const createMemoryStorage = () => {
    let store = {}
    return {
      getItem: (key) => (Object.prototype.hasOwnProperty.call(store, key) ? store[key] : null),
      setItem: (key, value) => {
        store[String(key)] = String(value)
      },
      removeItem: (key) => {
        delete store[String(key)]
      },
      clear: () => {
        store = {}
      },
      key: (idx) => Object.keys(store)[idx] ?? null,
      get length() {
        return Object.keys(store).length
      },
    }
  }
  const memoryStorage = createMemoryStorage()
  Object.defineProperty(globalThis, 'localStorage', { value: memoryStorage, configurable: true, writable: true })
  if (typeof window !== 'undefined') {
    Object.defineProperty(window, 'localStorage', { value: memoryStorage, configurable: true, writable: true })
  }
}

// Mock window.matchMedia if needed in jsdom
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => {},
  }),
})
