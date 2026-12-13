import { create } from 'zustand'
import { authApi } from '@/api/auth'

const VALID_ROLES = ['admin', 'operator', 'viewer']

// Mencegah beberapa pemeriksaan session berjalan bersamaan.
let initializationPromise = null

const clearLegacyStorage = () => {
  if (typeof window === 'undefined') return

  window.sessionStorage.removeItem('si_tuah_user')
  window.localStorage.removeItem('si_tuah_user')
  window.localStorage.removeItem('si_tuah_auth')
}

const isValidUser = (user) => {
  return Boolean(
    user &&
    user.id &&
    user.email &&
    VALID_ROLES.includes(user.role)
  )
}

export const useAuthStore = create((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,
  isLoggingIn: false,
  error: null,
  loginMeta: null,
  isInitialized: false,

  // Memeriksa session Django ketika aplikasi pertama kali dibuka.
  initialize: async () => {
    if (initializationPromise) {
      return initializationPromise
    }

    initializationPromise = (async () => {
      clearLegacyStorage()

      try {
        const user = await authApi.getCurrentUser()

        if (!isValidUser(user)) {
          throw new Error('Data pengguna atau role tidak valid.')
        }

        set({
          user,
          isAuthenticated: true,
          isLoading: false,
          isInitialized: true,
          error: null,
        })

        return { success: true, user }
      } catch (err) {
        set({
          user: null,
          isAuthenticated: false,
          isLoading: false,
          isInitialized: true,
          error: null,
        })

        return {
          success: false,
          error: err.response?.data?.detail || 'Session tidak ditemukan.',
        }
      } finally {
        initializationPromise = null
      }
    })()

    return initializationPromise
  },

  // Login menggunakan session Django.
  login: async (email, password) => {
    set({ isLoggingIn: true, error: null, loginMeta: null })

    try {
      const data = await authApi.login({ email, password })
      const user = data.user

      if (!isValidUser(user)) {
        throw new Error('Role pengguna tidak valid. Hubungi administrator.')
      }

      set({
        user,
        isAuthenticated: true,
        isLoading: false,
        isLoggingIn: false,
        isInitialized: true,
        error: null,
        loginMeta: null,
      })

      return { success: true }
    } catch (err) {
      const respData = err.response?.data || {}
      const detail =
        respData.detail ||
        err.message ||
        'Gagal login. Periksa email dan password.'

      const meta =
        respData.locked || respData.cooldown || respData.code
          ? {
              code: respData.code || null,
              locked: Boolean(respData.locked),
              cooldown: Boolean(respData.cooldown),
              failedAttempts: respData.failed_attempts ?? null,
              maxAttempts: respData.max_attempts ?? 5,
              remainingAttempts: respData.remaining_attempts ?? null,
              retryAfterSeconds: Number(respData.retry_after_seconds || 0),
              cooldownUntil: respData.cooldown_until || null,
              lockedUntil: respData.locked_until || null,
            }
          : null

      set({
        user: null,
        isAuthenticated: false,
        isLoading: false,
        isLoggingIn: false,
        isInitialized: true,
        error: detail,
        loginMeta: meta,
      })

      return { success: false, error: detail, meta }
    }
  },

  // Logout dari Django dan bersihkan state frontend.
  logout: async () => {
    try {
      await authApi.logout()
    } catch {
      // State frontend tetap dibersihkan jika server tidak dapat dihubungi.
    } finally {
      set({
        user: null,
        isAuthenticated: false,
        isLoading: false,
        isInitialized: true,
        error: null,
      })
    }
  },

  // Dipanggil jika backend mengembalikan 401 pada API yang membutuhkan login.
  handleSessionExpired: () => {
    set({
      user: null,
      isAuthenticated: false,
      isLoading: false,
      isInitialized: true,
      error: null,
    })
  },

  clearError: () => set({ error: null, loginMeta: null }),
}))

// Sinkronisasi jika session kedaluwarsa saat pengguna sedang memakai aplikasi.
if (typeof window !== 'undefined') {
  window.addEventListener('si-tuah:session-expired', () => {
    useAuthStore.getState().handleSessionExpired()
  })
}
