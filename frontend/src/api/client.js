import axios from 'axios'

// Mengambil CSRF token dari cookie Django.
export function getCookie(name) {
  if (typeof document === 'undefined') return null

  const value = `; ${document.cookie}`
  const parts = value.split(`; ${name}=`)

  if (parts.length === 2) {
    return parts.pop().split(';').shift()
  }

  return null
}

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  withCredentials: true,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
})

// Tambahkan CSRF token untuk request yang membutuhkan perlindungan CSRF.
apiClient.interceptors.request.use(
  (config) => {
    const csrfToken = getCookie('csrftoken')

    if (csrfToken) {
      config.headers['X-CSRFToken'] = csrfToken
    }

    return config
  },
  (error) => Promise.reject(error)
)

// Tangani session yang sudah kedaluwarsa.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    const requestUrl = error.config?.url || ''

    const isAuthEndpoint = /\/auth\/(login|logout|me|csrf)(\/|$|\?)/.test(requestUrl)

    if (status === 401 && !isAuthEndpoint && typeof window !== 'undefined') {
      window.dispatchEvent(new Event('si-tuah:session-expired'))
    }

    return Promise.reject(error)
  }
)

export default apiClient
