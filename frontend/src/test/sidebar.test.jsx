import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { Sidebar } from '@/components/layout/Sidebar'
import { useAuthStore } from '@/store/useAuthStore'
import { useUIStore } from '@/store/useUIStore'
import { MOCK_USERS } from '@/mocks/mockData'

describe('Sidebar Role-based Menu Filtering and Collapsibility', () => {
  beforeEach(() => {
    useUIStore.setState({ sidebarOpen: true })
  })

  it('is collapsed by default when sidebarOpen is false', () => {
    useUIStore.setState({ sidebarOpen: false })
    const { container } = render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    )

    const desktopAside = container.querySelector('aside')
    expect(desktopAside).toHaveClass('w-0')
  })

  it('renders all menu groups for admin role when open', () => {
    useAuthStore.setState({
      user: MOCK_USERS.find((u) => u.role === 'admin'),
      isAuthenticated: true,
    })

    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    )

    // Admin should see MANAJEMEN PENGGUNA and MONITORING & SISTEM
    expect(screen.getAllByText('MANAJEMEN PENGGUNA')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Pengguna')[0]).toBeInTheDocument()
    expect(screen.getAllByText('MONITORING & SISTEM')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Log Sistem')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Pengaturan')[0]).toBeInTheDocument()
  })

  it('hides admin-only groups for operator role', () => {
    useAuthStore.setState({
      user: MOCK_USERS.find((u) => u.role === 'operator'),
      isAuthenticated: true,
    })

    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    )

    // Operator can see Pengolahan Data and Analisis Data, but NOT admin groups
    expect(screen.queryByText('MANAJEMEN PENGGUNA')).not.toBeInTheDocument()
    expect(screen.queryByText('MONITORING & SISTEM')).not.toBeInTheDocument()
    expect(screen.getAllByText('Pengolahan Data')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Analisis Data')[0]).toBeInTheDocument()
  })

  it('hides data processing and categories from viewer role while allowing analysis', () => {
    useAuthStore.setState({
      user: MOCK_USERS.find((u) => u.role === 'viewer'),
      isAuthenticated: true,
    })

    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    )

    // Viewer (Pimpinan Daerah) should see executive pages including Analisis Data, but not Pengolahan Data / Kategori
    expect(screen.queryByText('Pengolahan Data')).not.toBeInTheDocument()
    expect(screen.queryByText('Kategori')).not.toBeInTheDocument()
    expect(screen.getAllByText('Analisis Data')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Data Table')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Insight')[0]).toBeInTheDocument()
    expect(screen.getAllByText('Rekomendasi')[0]).toBeInTheDocument()
  })
})
