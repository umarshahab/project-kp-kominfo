import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AnalysisPage } from '@/features/analysis/AnalysisPage'
import { analysisApi } from '@/api/analysis'
import { useAuthStore } from '@/store/useAuthStore'
import { MOCK_USERS } from '@/mocks/mockData'

vi.mock('react-chartjs-2', async () => {
  const ReactMod = await import('react')
  const makeMock = (kind) =>
    ReactMod.forwardRef(function MockChart(props, ref) {
      return (
        <div
          ref={ref}
          data-testid={`mock-chart-${kind}`}
          data-labels={JSON.stringify(props?.data?.labels || [])}
        >
          Mock {kind}
        </div>
      )
    })
  return {
    Bar: makeMock('bar'),
    Line: makeMock('line'),
    Scatter: makeMock('scatter'),
  }
})

const buildMockOverview = (tahun = 2026, skenario = 'BOBOT_SETARA') => ({
  success: true,
  tahun,
  tahun_tersedia: [2026, 2025, 2024, 2023],
  skenario_bobot: skenario,
  skenario_tersedia: [
    'BOBOT_SETARA',
    'FOKUS_PENDIDIKAN',
    'FOKUS_KESEHATAN',
    'FOKUS_EKONOMI',
    'FOKUS_SOSIAL',
  ],
  kelurahan_detail: [
    {
      kode_wilayah: '1472071005',
      nama_wilayah: 'BUMI AYU',
      kecamatan: 'DUMAI SELATAN',
      tahun,
      kode_cluster: 'C01',
      peringkat_topsis: skenario === 'FOKUS_EKONOMI' ? 2 : 1,
      nilai_preferensi: 0.6708,
      sektor_dominan: 'Kesehatan',
      skor_kebutuhan_pendidikan: 0.6914,
      skor_kebutuhan_kesehatan: 1.1996,
      skor_kebutuhan_ekonomi: 0.7364,
      skor_kebutuhan_sosial: 1.0465,
      skor_kebutuhan_multisektor: 0.9185,
      jumlah_rekomendasi: 8,
      ekonomi__pendapatan_indikator_rp: 1650000,
      sosial__total_terlantar_per_1000_penduduk: 6.4,
      rasio_kemiskinan_aktual_pct: tahun === 2025 ? 12.1 : null,
      penduduk_kandidat: 18500,
    },
    {
      kode_wilayah: '1472031007',
      nama_wilayah: 'BUKIT KAPUR',
      kecamatan: 'BUKIT KAPUR',
      tahun,
      kode_cluster: 'C02',
      peringkat_topsis: skenario === 'FOKUS_EKONOMI' ? 1 : 4,
      nilai_preferensi: 0.5861,
      sektor_dominan: 'Ekonomi',
      skor_kebutuhan_pendidikan: 0.4,
      skor_kebutuhan_kesehatan: 0.2,
      skor_kebutuhan_ekonomi: 1.1,
      skor_kebutuhan_sosial: 0.3,
      skor_kebutuhan_multisektor: 0.5,
      jumlah_rekomendasi: 3,
      ekonomi__pendapatan_indikator_rp: 1450000,
      sosial__total_terlantar_per_1000_penduduk: 3.1,
      rasio_kemiskinan_aktual_pct: tahun === 2025 ? 8.4 : null,
      penduduk_kandidat: 12000,
    },
    {
      kode_wilayah: '1472011003',
      nama_wilayah: 'PANGKALAN SESAI',
      kecamatan: 'DUMAI BARAT',
      tahun,
      kode_cluster: 'C01',
      peringkat_topsis: 10,
      nilai_preferensi: 0.3333,
      sektor_dominan: 'Sosial',
      skor_kebutuhan_pendidikan: 0.5,
      skor_kebutuhan_kesehatan: 0.5,
      skor_kebutuhan_ekonomi: 0.6,
      skor_kebutuhan_sosial: 0.9,
      skor_kebutuhan_multisektor: 0.625,
      jumlah_rekomendasi: 4,
      ekonomi__pendapatan_indikator_rp: 1950000,
      sosial__total_terlantar_per_1000_penduduk: 4.5,
      rasio_kemiskinan_aktual_pct: tahun === 2025 ? 9.3243 : null,
      penduduk_kandidat: 16441,
    },
  ],
  hasil_cluster: [],
  statistik_deskriptif: [],
  situah_rekomendasi: [],
  dua_belas_pertanyaan: [
    {
      id: 'P1',
      nomor: 1,
      judul: 'Kaitan Multisektor',
      pertanyaan: 'Indikator apa yang paling berkaitan dengan kemiskinan?',
      metode: 'Pearson dan Spearman',
      pilar: 'Diagnostic Analytics',
      summary_cards: [
        { label: 'Sektor Korelasi Tertinggi', value: 'Ekonomi', note: 'Spearman +0.2251' },
        { label: 'Indikator Kaitan Terbesar', value: 'Pendapatan per kapita', note: 'Spearman -0.3127' },
        { label: 'Observasi Referensi', value: '108', note: '2023–2025' },
        { label: 'Catatan Kausalitas', value: '+0.0726', note: 'Fixed-effects' },
      ],
      temuan_kunci: ['Ekonomi tertinggi namun lemah.'],
      insight_dinas: 'Pendapatan paling menonjol.',
      arah_tindak_lanjut: 'Lanjut ke P5.',
      chart: { type: 'bar', horizontal: true, title: 'Korelasi', labels: ['Ekonomi'], datasets: [{ label: 'Spearman', data: [0.2251] }] },
      secondary_chart: {
        sector_rows: [
          { sektor: 'Ekonomi', pearson_r: 0.2848, spearman_rho: 0.2251, interpretasi: 'Hubungan positif · Lemah' },
          { sektor: 'Sosial', pearson_r: 0.1152, spearman_rho: 0.1235, interpretasi: 'Hubungan positif · Sangat lemah' },
          { sektor: 'Kesehatan', pearson_r: -0.0192, spearman_rho: -0.0355, interpretasi: 'Hubungan negatif · Sangat lemah' },
          { sektor: 'Pendidikan', pearson_r: -0.0312, spearman_rho: -0.0221, interpretasi: 'Hubungan negatif · Sangat lemah' },
        ],
        stability_rows: [
          { tahun: 2023, ekonomi__pendapatan_indikator_rp: -0.30, sosial__total_terlantar_per_1000_penduduk: 0.11 },
          { tahun: 2024, ekonomi__pendapatan_indikator_rp: -0.32, sosial__total_terlantar_per_1000_penduduk: 0.13 },
          { tahun: 2025, ekonomi__pendapatan_indikator_rp: -0.31, sosial__total_terlantar_per_1000_penduduk: 0.12 },
        ],
        scatter_by_feat: {
          ekonomi__pendapatan_indikator_rp: [
            { kode_wilayah: '1472071005', nama_wilayah: 'BUMI AYU', kecamatan: 'DUMAI SELATAN', nilai_indikator: 1650000, rasio_kemiskinan_pct: 12.1 },
            { kode_wilayah: '1472031007', nama_wilayah: 'BUKIT KAPUR', kecamatan: 'BUKIT KAPUR', nilai_indikator: 1450000, rasio_kemiskinan_pct: 8.4 },
            { kode_wilayah: '1472011003', nama_wilayah: 'PANGKALAN SESAI', kecamatan: 'DUMAI BARAT', nilai_indikator: 1950000, rasio_kemiskinan_pct: 9.32 },
          ],
          sosial__total_terlantar_per_1000_penduduk: [
            { kode_wilayah: '1472071005', nama_wilayah: 'BUMI AYU', kecamatan: 'DUMAI SELATAN', nilai_indikator: 6.4, rasio_kemiskinan_pct: 12.1 },
            { kode_wilayah: '1472031007', nama_wilayah: 'BUKIT KAPUR', kecamatan: 'BUKIT KAPUR', nilai_indikator: 3.1, rasio_kemiskinan_pct: 8.4 },
            { kode_wilayah: '1472011003', nama_wilayah: 'PANGKALAN SESAI', kecamatan: 'DUMAI BARAT', nilai_indikator: 4.5, rasio_kemiskinan_pct: 9.32 },
          ],
        },
      },
      kolom_tabel: [],
      tabel: [
        { fitur: 'ekonomi__pendapatan_indikator_rp', indikator: 'Pendapatan per Kapita', sektor: 'Ekonomi', pearson_r: -0.3362, spearman_rho: -0.3127, spearman_q_fdr: 0.012, interpretasi: 'Hubungan negatif · Lemah' },
        { fitur: 'sosial__total_terlantar_per_1000_penduduk', indikator: 'Penduduk Terlantar (/1.000)', sektor: 'Sosial', pearson_r: 0.1429, spearman_rho: 0.1227, spearman_q_fdr: 0.21, interpretasi: 'Hubungan positif · Sangat lemah' },
        { fitur: 'kesehatan__cakupan_balita_terlayani_pct', indikator: 'Cakupan Pelayanan Balita', sektor: 'Kesehatan', pearson_r: -0.0191, spearman_rho: -0.0112, spearman_q_fdr: 0.91, interpretasi: 'Hubungan negatif · Sangat lemah' },
      ],
    },
    {
      id: 'P9',
      nomor: 9,
      judul: 'Prioritas Wilayah',
      pertanyaan: 'Mana kelurahan prioritas?',
      metode: 'TOPSIS',
      pilar: 'Prescriptive Analytics',
      summary_cards: [{ label: 'Prioritas #1', value: 'BUMI AYU', note: '0.6708' }],
      temuan_kunci: [],
      insight_dinas: 'BUMI AYU tertinggi.',
      arah_tindak_lanjut: 'Lihat detail.',
      chart: { type: 'bar', horizontal: true, title: 'TOPSIS', labels: ['BUMI AYU'], datasets: [{ label: 'TOPSIS', data: [0.6708] }] },
      kolom_tabel: [],
      tabel: [
        { peringkat_topsis: skenario === 'FOKUS_EKONOMI' ? 2 : 1, kode_wilayah: '1472071005', nama_wilayah: 'BUMI AYU', kecamatan: 'DUMAI SELATAN', pendidikan: 0.6914, kesehatan: 1.1996, ekonomi: 0.7364, sosial: 1.0465, nilai_preferensi: 0.6708, jumlah_rekomendasi: 8, status_peninjauan: 'Normal' },
        { peringkat_topsis: skenario === 'FOKUS_EKONOMI' ? 1 : 4, kode_wilayah: '1472031007', nama_wilayah: 'BUKIT KAPUR', kecamatan: 'BUKIT KAPUR', pendidikan: 0.4, kesehatan: 0.2, ekonomi: 1.1, sosial: 0.3, nilai_preferensi: 0.5861, jumlah_rekomendasi: 3, status_peninjauan: 'Normal' },
        { peringkat_topsis: 10, kode_wilayah: '1472011003', nama_wilayah: 'PANGKALAN SESAI', kecamatan: 'DUMAI BARAT', pendidikan: 0.5, kesehatan: 0.5, ekonomi: 0.6, sosial: 0.9, nilai_preferensi: 0.3333, jumlah_rekomendasi: 4, status_peninjauan: 'Normal' },
      ],
    },
  ],
})

describe('AnalysisPage P1 Full Correlations & Filter Responsiveness', () => {
  let queryClient

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    useAuthStore.setState({ user: MOCK_USERS[0], isAuthenticated: true })
    vi.spyOn(analysisApi, 'getOverview').mockImplementation(async ({ tahun = '2026', skenario_bobot = 'BOBOT_SETARA' } = {}) =>
      buildMockOverview(Number(tahun), skenario_bobot)
    )
  })

  it('shows all indicator correlations on P1 and cleanly updates & reverts Kecamatan, Year, Scenario, and Sort filters', async () => {
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <AnalysisPage />
        </MemoryRouter>
      </QueryClientProvider>
    )

    // P1 displays all sector correlations AND all indicator correlations directly (not hidden)
    await waitFor(() => {
      expect(screen.getByText(/Keseluruhan Korelasi 12 Indikator vs Rasio Kemiskinan/i)).toBeInTheDocument()
      expect(screen.getByText('Cakupan Pelayanan Balita')).toBeInTheDocument()
      expect(screen.getAllByText('Penduduk Terlantar (/1.000)').length).toBeGreaterThanOrEqual(2)
    })

    const kecSelect = screen.getByLabelText('Kecamatan')
    const kelSelect = screen.getByLabelText('Kelurahan')
    const yearSelect = screen.getByLabelText('Tahun')
    const sortSelect = screen.getByLabelText(/Urutkan Wilayah Berdasarkan/i)
    const skenSelect = screen.getByLabelText(/Skenario Bobot TOPSIS/i)

    // Change Kecamatan -> DUMAI SELATAN -> chart, summary card, kelurahan list, and table update
    fireEvent.change(kecSelect, { target: { value: 'DUMAI SELATAN' } })
    await waitFor(() => {
      expect(screen.getByText('Daftar Wilayah Terurut (1 baris) — Pendapatan Terendah (dengan Kemiskinan)')).toBeInTheDocument()
      expect(screen.getByText(/Cakupan \(DUMAI SELATAN\)/i)).toBeInTheDocument()
      expect(kelSelect.options[0].textContent).toContain('(1)')
    })

    // Switch Kecamatan -> BUKIT KAPUR -> updates again cleanly
    fireEvent.change(kecSelect, { target: { value: 'BUKIT KAPUR' } })
    await waitFor(() => {
      expect(screen.getByText(/Cakupan \(BUKIT KAPUR\)/i)).toBeInTheDocument()
    })

    // Switch back Kecamatan -> SEMUA -> restores all 3 kelurahan cleanly (never stuck!)
    fireEvent.change(kecSelect, { target: { value: 'SEMUA' } })
    await waitFor(() => {
      expect(screen.getByText('Daftar Wilayah Terurut (3 baris) — Pendapatan Terendah (dengan Kemiskinan)')).toBeInTheDocument()
      expect(kelSelect.options[0].textContent).toContain('(3)')
    })

    // Change Year -> 2025 -> then back to 2026 -> stays mounted and updates cleanly
    fireEvent.change(yearSelect, { target: { value: '2025' } })
    await waitFor(() => {
      expect(screen.getAllByText(/2025/).length).toBeGreaterThan(0)
    })
    fireEvent.change(yearSelect, { target: { value: '2026' } })
    await waitFor(() => {
      expect(screen.getByText(/1\. Kaitan Multisektor · 2026/i)).toBeInTheDocument()
    })

    // Change Sort & Scenario -> updates & switches back cleanly
    fireEvent.change(sortSelect, { target: { value: 'terlantar_desc' } })
    expect(sortSelect.value).toBe('terlantar_desc')
    fireEvent.change(sortSelect, { target: { value: 'pendapatan_asc' } })
    expect(sortSelect.value).toBe('pendapatan_asc')

    fireEvent.change(skenSelect, { target: { value: 'FOKUS_EKONOMI' } })
    await waitFor(() => expect(skenSelect.value).toBe('FOKUS_EKONOMI'))
    fireEvent.change(skenSelect, { target: { value: 'BOBOT_SETARA' } })
    await waitFor(() => expect(skenSelect.value).toBe('BOBOT_SETARA'))
  })
})
