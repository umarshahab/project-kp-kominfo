import React, { useEffect, useRef, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Topbar } from './Topbar'
import { Sidebar } from './Sidebar'
import { Footer } from './Footer'
import { ToastContainer } from '@/components/ui/Toast'
import { useUIStore } from '@/store/useUIStore'
import { cn } from '@/utils/cn'

export function AppLayout() {
  const { sidebarOpen } = useUIStore()
  const location = useLocation()
  const mainRef = useRef(null)
  const [routeProgress, setRouteProgress] = useState(false)

  // Reset posisi scroll ke atas saat navigasi rute berubah
  useEffect(() => {
    setRouteProgress(true)
    const timer = setTimeout(() => {
      setRouteProgress(false)
    }, 300)

    if (mainRef.current) {
      mainRef.current.scrollTo({ top: 0, behavior: 'instant' })
    }

    return () => clearTimeout(timer)
  }, [location.pathname])

  return (
    <div className="h-screen flex flex-col bg-surface-bg text-body-dark overflow-hidden relative">
      {/* Route landing progress bar */}
      {routeProgress && (
        <div className="absolute top-0 left-0 right-0 h-[2.5px] z-50 pointer-events-none overflow-hidden">
          <div className="h-full bg-gradient-to-r from-amber-400 via-cyan-400 to-primary shadow-[0_0_12px_rgba(33,96,166,0.8)] route-progress-bar" />
        </div>
      )}

      {/* Topbar fixed at top */}
      <Topbar />

      {/* Main viewport area */}
      <div className="flex-1 flex min-h-0 overflow-hidden relative">
        {/* Sidebar static on the left */}
        <Sidebar />

        {/* Content area with native hardware-accelerated scroll */}
        <main
          ref={mainRef}
          className="flex-1 min-w-0 h-full overflow-y-auto px-4 py-4 md:px-6 md:py-5 transition-all duration-300 relative select-text"
        >
          <div
            className={cn(
              'mx-auto transition-all duration-300 min-h-[calc(100vh-6rem)] flex flex-col justify-between page-landing pb-8',
              sidebarOpen ? 'max-w-7xl' : 'max-w-[1600px] w-full'
            )}
          >
            <div className="flex-1 space-y-6">
              <Outlet />
            </div>
            <Footer />
          </div>
        </main>
      </div>

      <ToastContainer />
    </div>
  )
}
