import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppRoutes } from './routes'
import { useAuthStore } from './store/useAuthStore'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
      staleTime: 1000 * 60 * 3,
    },
  },
})

function renderRoot() {
  useAuthStore.getState().initialize()
  ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <AppRoutes />
      </QueryClientProvider>
    </React.StrictMode>
  )
}

async function prepareApp() {
  if (import.meta.env.VITE_USE_MOCK === 'true') {
    const { worker } = await import('./mocks/browser')

    const basePath = import.meta.env.BASE_URL || '/'
    const workerUrl = `${
      basePath.endsWith('/') ? basePath : basePath + '/'
    }mockServiceWorker.js`

    await worker.start({
      onUnhandledRequest: 'bypass',
      serviceWorker: {
        url: workerUrl,
      },
    })
  }

  renderRoot()
}

if (import.meta.env.VITE_USE_MOCK === 'true') {
  prepareApp()
} else {
  renderRoot()
}
