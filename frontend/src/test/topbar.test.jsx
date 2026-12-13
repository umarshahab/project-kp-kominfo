import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Topbar } from '@/components/layout/Topbar'
import { useAuthStore } from '@/store/useAuthStore'
import { MOCK_USERS } from '@/mocks/mockData'
import { activityApi } from '@/api'

describe('Topbar Notification Bell (Daily Reset)', () => {
  let queryClient

  beforeEach(() => {
    localStorage.clear()
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    })
    useAuthStore.setState({
      user: MOCK_USERS[0],
      isAuthenticated: true,
    })
  })

  it('shows today-only notifications and clears unread badge when marked as read', async () => {
    vi.spyOn(activityApi, 'getLogs').mockResolvedValue({
      count: 2,
      today: '2026-12-14',
      today_count: 1,
      results: [
        {
          id: 901,
          dateGroup: 'HARI INI',
          time: '08:15',
          user: 'Admin SI TUAH',
          action: 'mengunggah dataset',
          target: 'Pendapatan 2027',
          module: 'Pengolahan Data',
        },
        {
          id: 902,
          dateGroup: 'KEMARIN',
          time: '16:00',
          user: 'Operator Bappeda',
          action: 'masuk ke sistem',
          target: 'operator@dumai.go.id',
          module: 'Autentikasi',
        },
      ],
    })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <Topbar />
        </MemoryRouter>
      </QueryClientProvider>
    )

    // Hanya 1 item HARI INI yang dihitung sebagai belum dibaca
    const badge = await screen.findByTestId('notif-badge')
    expect(badge).toHaveTextContent('1')

    fireEvent.click(screen.getByLabelText('Notifikasi sistem'))

    await waitFor(() => {
      expect(screen.getByText(/Pendapatan 2027/i)).toBeInTheDocument()
    })
    expect(screen.queryByText(/operator@dumai\.go\.id/i)).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Tandai dibaca/i }))

    await waitFor(() => {
      expect(screen.queryByTestId('notif-badge')).not.toBeInTheDocument()
    })

    const saved = localStorage.getItem(`si_tuah_notif_read:${MOCK_USERS[0].id}:2026-12-14`)
    expect(JSON.parse(saved)).toEqual(['901'])
    vi.restoreAllMocks()
  })
})
