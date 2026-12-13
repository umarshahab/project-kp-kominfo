import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { DataProcessingPage } from '@/features/data-processing/DataProcessingPage'
import { DataTablePage } from '@/features/data-table/DataTablePage'
import { datasetsApi, categoriesApi } from '@/api'
import { dataTableApi } from '@/api/dataTable'
import { useAuthStore } from '@/store/useAuthStore'
import { MOCK_USERS } from '@/mocks/mockData'

describe('DataProcessingPage (Upload + Tahun only) & DataTablePage (2-Step Delete)', () => {
  let queryClient

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    useAuthStore.setState({ user: MOCK_USERS[0], isAuthenticated: true })
  })

  it('DataProcessingPage removes manual 1-by-1 input and shows Tahun selector for upload', async () => {
    vi.spyOn(categoriesApi, 'getAll').mockResolvedValue({ results: [{ id: 1, name: 'Kependudukan' }] })
    vi.spyOn(datasetsApi, 'getSchemas').mockResolvedValue({ schemas: [], wilayah: [] })
    vi.spyOn(datasetsApi, 'getAll').mockResolvedValue({ results: [] })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DataProcessingPage />
        </MemoryRouter>
      </QueryClientProvider>
    )

    await waitFor(() => {
      expect(screen.getByText('Unggah Berkas Sektoral')).toBeInTheDocument()
      expect(screen.getByLabelText('Tahun Data')).toBeInTheDocument()
    })
    expect(screen.queryByText(/Input Data Baru/i)).not.toBeInTheDocument()
  })

  it('DataTablePage requires 2-step confirmation before deleting data', async () => {
    vi.spyOn(dataTableApi, 'getDatasets').mockResolvedValue({
      categories: ['Pendidikan'],
      datasets: [{ key: 'sekolah', label: 'Data Sekolah', category: 'Pendidikan', has_year: true }],
    })
    vi.spyOn(dataTableApi, 'getTableData').mockResolvedValue({
      columns: [
        { key: 'nama_wilayah', label: 'Wilayah' },
        { key: 'tahun', label: 'Tahun' },
      ],
      results: [{ id: 99, kode_wilayah: '1472071005', nama_wilayah: 'BUMI AYU', tahun: 2026 }],
      summary: { total_records: 1, wilayah_terdata: 1 },
    })
    const deleteSpy = vi.spyOn(dataTableApi, 'deleteData').mockResolvedValue({
      success: true,
      message: '1 baris dihapus',
    })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DataTablePage />
        </MemoryRouter>
      </QueryClientProvider>
    )

    await waitFor(() => expect(screen.getByText('BUMI AYU')).toBeInTheDocument())

    // Year 2027 option is available in Data Table year filter
    const yearFilter = screen.getByLabelText('Tahun')
    expect(Array.from(yearFilter.options).map((o) => o.value)).toContain('2027')

    // Button "Hapus Data" beside Reset Filter MUST be hidden when category is "Semua Kategori"
    expect(screen.queryByRole('button', { name: /Hapus Data/i })).not.toBeInTheDocument()

    // Select a specific category -> "Hapus Data" button appears beside Reset Filter
    fireEvent.change(screen.getByLabelText('Kategori Sektor'), { target: { value: 'Pendidikan' } })
    await waitFor(() => expect(screen.getByRole('button', { name: /Hapus Data/i })).toBeInTheDocument())

    // Click Hapus button on row -> opens Step 1
    fireEvent.click(screen.getByTitle('Hapus baris ini'))
    await waitFor(() => expect(screen.getByText('Konfirmasi Hapus Data (Langkah 1/2)')).toBeInTheDocument())
    expect(deleteSpy).not.toHaveBeenCalled()

    // Proceed to Step 2
    fireEvent.click(screen.getByRole('button', { name: /Lanjutkan ke Verifikasi \(1\/2\)/i }))
    await waitFor(() => expect(screen.getByText('Verifikasi Akhir Hapus Permanen (Langkah 2/2)')).toBeInTheDocument())

    const finalBtn = screen.getByRole('button', { name: /Hapus Permanen \(2\/2\)/i })
    expect(finalBtn).toBeDisabled()

    // Tick mandatory checkbox then submit
    fireEvent.click(screen.getByRole('checkbox'))
    expect(finalBtn).not.toBeDisabled()
    fireEvent.click(finalBtn)

    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith({ dataset: 'sekolah', row_id: 99 })
    })
  })
})
