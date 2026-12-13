import React, { Suspense, lazy } from 'react'
import {
  BrowserRouter,
  HashRouter,
  Routes,
  Route,
  Navigate,
} from 'react-router-dom'

import { ProtectedRoute } from './ProtectedRoute'
import { LoginPage } from '@/features/auth/LoginPage'

// Lazy-loaded layout & pages (halaman /login tidak memuat shell/sidebar/topbar sebelum login)
const AppLayout = lazy(() =>
  import('@/components/layout/AppLayout').then((m) => ({ default: m.AppLayout }))
)
const AccessDeniedPage = lazy(() =>
  import('./AccessDeniedPage').then((m) => ({ default: m.AccessDeniedPage }))
)

// Lazy-loaded feature pages (route-level code splitting)
const DashboardPage = lazy(() =>
  import('@/features/dashboard/DashboardPage').then((m) => ({ default: m.DashboardPage }))
)
const DataProcessingPage = lazy(() =>
  import('@/features/data-processing/DataProcessingPage').then((m) => ({ default: m.DataProcessingPage }))
)
const CategoriesPage = lazy(() =>
  import('@/features/categories/CategoriesPage').then((m) => ({ default: m.CategoriesPage }))
)
const AnalysisPage = lazy(() =>
  import('@/features/analysis/AnalysisPage').then((m) => ({ default: m.AnalysisPage }))
)
const DataTablePage = lazy(() =>
  import('@/features/data-table/DataTablePage').then((m) => ({ default: m.DataTablePage }))
)
const InsightPage = lazy(() =>
  import('@/features/insight/InsightPage').then((m) => ({ default: m.InsightPage }))
)
const RecommendationsPage = lazy(() =>
  import('@/features/recommendations/RecommendationsPage').then((m) => ({ default: m.RecommendationsPage }))
)
const ReportsPage = lazy(() =>
  import('@/features/reports/ReportsPage').then((m) => ({ default: m.ReportsPage }))
)
const ActivityPage = lazy(() =>
  import('@/features/activity/ActivityPage').then((m) => ({ default: m.ActivityPage }))
)

// Lazy-loaded admin pages
const UsersPage = lazy(() =>
  import('@/features/admin/UsersPage').then((m) => ({ default: m.UsersPage }))
)
const SystemLogsPage = lazy(() =>
  import('@/features/admin/SystemLogsPage').then((m) => ({ default: m.SystemLogsPage }))
)
const SettingsPage = lazy(() =>
  import('@/features/admin/SettingsPage').then((m) => ({ default: m.SettingsPage }))
)

function RouteFallback() {
  return (
    <div className="flex items-center justify-center py-20 text-xs text-gray-500">
      Memuat halaman...
    </div>
  )
}

const routerMode = import.meta.env.VITE_ROUTER_MODE || 'browser'
const RouterComponent = routerMode === 'hash' ? HashRouter : BrowserRouter

export function AppRoutes() {
  return (
    <RouterComponent>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
            {/* Public Routes */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/akses-ditolak" element={<AccessDeniedPage />} />

            {/* Protected Application Routes wrapped in AppLayout */}
            <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
              {/* Semua Role */}
              <Route path="/" element={<DashboardPage />} />
              <Route path="/analisis-data" element={<AnalysisPage />} />
              <Route path="/data-table" element={<DataTablePage />} />
              <Route path="/insight" element={<InsightPage />} />
              <Route path="/rekomendasi" element={<RecommendationsPage />} />
              <Route path="/laporan" element={<ReportsPage />} />
              <Route path="/riwayat" element={<ActivityPage />} />

              {/* Admin & Operator Only */}
              <Route
                path="/pengolahan-data"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'operator']}>
                    <DataProcessingPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/kategori"
                element={
                  <ProtectedRoute allowedRoles={['admin', 'operator']}>
                    <CategoriesPage />
                  </ProtectedRoute>
                }
              />

              {/* Admin Only */}
              <Route
                path="/pengguna"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <UsersPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/log-sistem"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <SystemLogsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/pengaturan"
                element={
                  <ProtectedRoute allowedRoles={['admin']}>
                    <SettingsPage />
                  </ProtectedRoute>
                }
              />
            </Route>

            {/* Catch-all redirect to / */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </RouterComponent>
  )
}
