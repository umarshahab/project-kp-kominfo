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

  it('DataProcessingPage removes manual 1-by-1 input and shows Tahun selector for upload and completeness panel', async () => {
    vi.spyOn(categoriesApi, 'getAll').mockResolvedValue({ results: [{ id: 1, name: 'Kependudukan' }] })
    vi.spyOn(datasetsApi, 'getSchemas').mockResolvedValue({ schemas: [], wilayah: [] })
    vi.spyOn(datasetsApi, 'getAll').mockResolvedValue({ results: [] })
    vi.spyOn(datasetsApi, 'getCompleteness').mockResolvedValue({
      success: true,
      tahun: 2027,
      available_data_years: [2023, 2024, 2025, 2026, 2027],
      available_analysis_years: [2023, 2024, 2025, 2026],
      jumlah_indikator_tersedia: 7,
      jumlah_indikator_total: 13,
      jumlah_fitur_utama_tersedia: 7,
      jumlah_fitur_utama_kurang: 5,
      persentase_kelengkapan: 53.8,
      jumlah_dataset_tersedia: 4,
      jumlah_dataset_total: 16,
      jumlah_dataset_utama_tersedia: 4,
      jumlah_dataset_utama_kurang: 4,
      persentase_kelengkapan_dataset: 25.0,
      readiness: { feature_ready: false, target_ready: false, status: 'INCOMPLETE' },
      dataset_progress: [
        {
          sektor: 'Pendidikan',
          tersedia: 1,
          total: 1,
          lengkap: true,
          datasets: [{ key: 'putus_sekolah', label: 'Anak Putus & Tidak Sekolah', tersedia: true, kelurahan_terisi: 36, target_kelurahan: 36 }],
        },
        {
          sektor: 'Kesehatan',
          tersedia: 1,
          total: 2,
          lengkap: false,
          datasets: [
            { key: 'pelayanan_kesehatan', label: 'Pelayanan Kesehatan', tersedia: true, kelurahan_terisi: 36, target_kelurahan: 36 },
            { key: 'imunisasi', label: 'Data Imunisasi', tersedia: false, kelurahan_terisi: 0, target_kelurahan: 36 },
          ],
        },
        {
          sektor: 'Sosial',
          tersedia: 1,
          total: 3,
          lengkap: false,
          datasets: [{ key: 'disabilitas', label: 'Data Disabilitas', tersedia: true, kelurahan_terisi: 36, target_kelurahan: 36 }],
        },
      ],
      sektor_progress: [
        { sektor: 'Pendidikan', tersedia: 2, total: 2, lengkap: true, indikator: [] },
        { sektor: 'Kesehatan', tersedia: 2, total: 4, lengkap: false, indikator: [] },
        { sektor: 'Ekonomi', tersedia: 2, total: 2, lengkap: true, indikator: [] },
        { sektor: 'Sosial', tersedia: 1, total: 4, lengkap: false, indikator: [] },
        { sektor: 'Kemiskinan', tersedia: 0, total: 1, lengkap: false, indikator: [] },
      ],
      kesiapan_analisis: [
        { key: 'statistik_deskriptif', nama: 'Statistik Deskriptif', siap: true, status: 'Kandidat siap' },
        { key: 'kmeans_clustering', nama: 'K-Means Clustering', siap: false, status: 'Menunggu data' },
      ],
    })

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
      expect(screen.getByText('Manajemen Dataset')).toBeInTheDocument()
      expect(screen.getByText('25.0%')).toBeInTheDocument()
      expect(screen.getByText('4 dari 16 file dataset')).toBeInTheDocument()
      expect(screen.getByText('Data Disabilitas')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Jalankan Analisis Multisektor/i })).toBeDisabled()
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

    await waitFor(() => expect(screen.getByText('Pilih Dataset Terlebih Dahulu')).toBeInTheDocument())
    expect(screen.getByLabelText('Dataset').value).toBe('')

    // Select a specific category and dataset explicitly
    fireEvent.change(screen.getByLabelText('Kategori Sektor'), { target: { value: 'Pendidikan' } })
    expect(screen.getByLabelText('Dataset').value).toBe('')
    fireEvent.change(screen.getByLabelText('Dataset'), { target: { value: 'sekolah' } })

    await waitFor(() => expect(screen.getByText('BUMI AYU')).toBeInTheDocument())

    // Year 2027 option is available in Data Table year filter
    const yearFilter = screen.getByLabelText('Tahun')
    expect(Array.from(yearFilter.options).map((o) => o.value)).toContain('2027')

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

    // Test header "Hapus Data (2026)" sends { dataset: 'sekolah', tahun: 2026 } (NOT scope: 'dataset')
    deleteSpy.mockClear()
    fireEvent.click(screen.getByRole('button', { name: /Hapus Data \(2026\)/i }))
    await waitFor(() => expect(screen.getByText(/khusus Tahun 2026/i)).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: /Lanjutkan ke Verifikasi \(1\/2\)/i }))
    await waitFor(() => expect(screen.getByText('Verifikasi Akhir Hapus Permanen (Langkah 2/2)')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: /Hapus Permanen \(2\/2\)/i }))

    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith({ dataset: 'sekolah', tahun: 2026 })
    })
  })

  it('FileDropzone filters Target Tabel Dataset options by selected category', async () => {
    vi.spyOn(categoriesApi, 'getAll').mockResolvedValue({
      results: [
        { id: 1, name: 'Kependudukan' },
        { id: 2, name: 'Kesehatan' },
        { id: 3, name: 'Infrastruktur' },
      ],
    })
    vi.spyOn(datasetsApi, 'getSchemas').mockResolvedValue({
      schemas: [
        { key: 'penduduk_jenis_kelamin', label: 'Penduduk Jenis Kelamin', category: 'Kependudukan', template_columns: ['kode_wilayah'] },
        { key: 'imunisasi', label: 'Data Imunisasi', category: 'Kesehatan', template_columns: ['kode_wilayah'] },
        { key: 'fasilitas_kesehatan', label: 'Fasilitas Kesehatan', category: 'Kesehatan', template_columns: ['kode_wilayah'] },
      ],
      wilayah: [],
    })
    vi.spyOn(datasetsApi, 'getAll').mockResolvedValue({ results: [] })
    vi.spyOn(datasetsApi, 'getCompleteness').mockResolvedValue({ success: false })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DataProcessingPage />
        </MemoryRouter>
      </QueryClientProvider>
    )

    await waitFor(() => {
      expect(screen.getByLabelText('Target Tabel Dataset')).toBeInTheDocument()
    })

    const targetSelect = screen.getByLabelText('Target Tabel Dataset')
    const catSelect = screen.getByLabelText(/Kategori:/i)

    // Kependudukan selected initially -> only Kependudukan schema shown
    expect(Array.from(targetSelect.options).map((o) => o.value)).toEqual(['', 'penduduk_jenis_kelamin'])

    // Switch to Kesehatan -> only Kesehatan schemas shown and selectedDataset resets when switched back
    fireEvent.change(catSelect, { target: { value: 'Kesehatan' } })
    expect(Array.from(targetSelect.options).map((o) => o.value)).toEqual(['', 'imunisasi', 'fasilitas_kesehatan'])
    fireEvent.change(targetSelect, { target: { value: 'imunisasi' } })
    expect(targetSelect.value).toBe('imunisasi')

    fireEvent.change(catSelect, { target: { value: 'Kependudukan' } })
    expect(targetSelect.value).toBe('')
    expect(Array.from(targetSelect.options).map((o) => o.value)).toEqual(['', 'penduduk_jenis_kelamin'])
  })
})
