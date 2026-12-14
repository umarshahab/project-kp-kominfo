import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { RecommendationsPage } from '@/features/recommendations/RecommendationsPage'
import { recommendationsApi } from '@/api/recommendations'

describe('RecommendationsPage Year Filter', () => {
  let queryClient

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    })
  })

  it('displays year dropdown and year tabs with counts and filters by selected year', async () => {
    const rec2027 = {
      id: 2001,
      judul: 'R-K02 • Peningkatan ANC6 - Bumi Ayu',
      deskripsi: 'Intervensi kesehatan ibu hamil 2027.',
      prioritas: 'Tinggi',
      kategori: 'Kesehatan',
      sektor: 'Kesehatan',
      lokasi: 'Bumi Ayu, Dumai Selatan',
      targetWaktu: 'Tahun 2027 (Perlu verifikasi)',
      opd: 'Dinas Kesehatan',
      confidence: 'TOPSIS #1',
      status: 'baru',
      tahun: 2027,
    }
    const rec2026 = {
      id: 1001,
      judul: 'R-P01 • Penanganan Putus Sekolah - Dumai Kota',
      deskripsi: 'Intervensi pendidikan 2026.',
      prioritas: 'Sedang',
      kategori: 'Pendidikan',
      sektor: 'Pendidikan',
      lokasi: 'Dumai Kota, Dumai Kota',
      targetWaktu: 'Tahun 2026 (Perlu verifikasi)',
      opd: 'Dinas Pendidikan',
      confidence: 'TOPSIS #3',
      status: 'baru',
      tahun: 2026,
    }

    const getAllSpy = vi.spyOn(recommendationsApi, 'getAll').mockImplementation(async (params = {}) => {
      const all = [rec2027, rec2026]
      const filtered = params.tahun ? all.filter((r) => String(r.tahun) === String(params.tahun)) : all
      return {
        results: filtered,
        available_years: [2027, 2026],
        year_counts: { '2027': 1, '2026': 1 },
        total_all: 2,
        summary: {
          total: filtered.length,
          tinggi: filtered.filter((r) => r.prioritas === 'Tinggi').length,
          sedang: filtered.filter((r) => r.prioritas === 'Sedang').length,
          rendah: 0,
          diterapkan: 0,
          tersimpan: 0,
          diabaikan: 0,
          baru: filtered.length,
        },
      }
    })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <RecommendationsPage />
        </MemoryRouter>
      </QueryClientProvider>
    )

    await waitFor(() => {
      expect(screen.getByText(/R-K02 • Peningkatan ANC6 - Bumi Ayu/i)).toBeInTheDocument()
      expect(screen.getByText(/R-P01 • Penanganan Putus Sekolah - Dumai Kota/i)).toBeInTheDocument()
    })

    expect(screen.getByLabelText('Filter Tahun Rekomendasi')).toBeInTheDocument()
    const year2027Tab = screen.getByRole('button', { name: /Tahun 2027 \(1\)/i })
    fireEvent.click(year2027Tab)

    await waitFor(() => {
      expect(getAllSpy).toHaveBeenCalledWith(expect.objectContaining({ tahun: '2027' }))
      expect(screen.getByText(/R-K02 • Peningkatan ANC6 - Bumi Ayu/i)).toBeInTheDocument()
      expect(screen.queryByText(/R-P01 • Penanganan Putus Sekolah - Dumai Kota/i)).not.toBeInTheDocument()
    })
    vi.restoreAllMocks()
  })
})
