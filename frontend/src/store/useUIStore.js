import { create } from 'zustand'

export const useUIStore = create((set, get) => ({
  sidebarOpen: false,
  globalSearchQuery: '',
  toasts: [],
  isAppLoaded: true,
  isNavigating: false,

  setAppLoaded: (isLoaded) => set({ isAppLoaded: isLoaded }),
  setIsNavigating: (isNavigating) => set({ isNavigating }),
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
  setSidebarOpen: (isOpen) => set({ sidebarOpen: isOpen }),
  setGlobalSearchQuery: (query) => set({ globalSearchQuery: query }),

  addToast: ({ type = 'info', title, message, duration = 4000 }) => {
    const id = Date.now() + Math.random().toString(36).substring(2, 6)
    const newToast = { id, type, title, message }

    set((state) => ({ toasts: [...state.toasts, newToast] }))

    if (duration > 0) {
      setTimeout(() => {
        get().removeToast(id)
      }, duration)
    }

    return id
  },

  removeToast: (id) => {
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    }))
  },
}))
