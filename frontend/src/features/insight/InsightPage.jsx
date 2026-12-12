import React, { useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw, Download, ChevronDown, ChevronUp, MapPin, AlertTriangle } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent } from '@/components/ui/Card'
import { ErrorState } from '@/components/ui/ErrorState'
import { useUIStore } from '@/store/useUIStore'
import { cn } from '@/utils/cn'
import { insightsApi } from '@/api/insights'
import { InsightKPIs } from './InsightKPIs'
import { InsightSintesisCard } from './InsightSintesisCard'
import { InsightTrendsChart } from './InsightTrendsChart'
import { InsightSectorBreakdown } from './InsightSectorBreakdown'

const formatDec = (value, digits = 3) =>
  Number(value ?? 0).toLocaleString('id-ID', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })

export function InsightPage() {
  const queryClient = useQueryClient()
  const { addToast } = useUIStore()
  const [selectedCategory, setSelectedCategory] = useState('Semua Kategori')
  const [selectedYear, setSelectedYear] = useState('2026')
  const [clusterFilter, setClusterFilter] = useState('SEMUA')
  const [showDetails, setShowDetails] = useState(false)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [isExporting, setIsExporting] = useState(false)

  const {
    data: insightsData,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['insights', selectedCategory, selectedYear],
    queryFn: () =>
      insightsApi.getInsights({
        kategori: selectedCategory,
        tahun: selectedYear,
      }),
    retry: false,
    refetchOnWindowFocus: false,
  })

  const availableYears = insightsData?.tahun_tersedia?.length
    ? [...insightsData.tahun_tersedia].sort((a, b) => Number(b) - Number(a))
    : [2026, 2025, 2024, 2023]

  const filteredKelurahan = useMemo(() => {
    const list = insightsData?.daftar_kelurahan || []
    if (clusterFilter === 'OUTLIER') return list.filter((item) => item.is_outlier)
    if (clusterFilter === 'TOP10') return list.filter((item) => item.masuk_top_10)
    if (clusterFilter === 'C1' || clusterFilter === 'C2') {
      return list.filter((item) => item.cluster === clusterFilter)
    }
    return list
  }, [insightsData, clusterFilter])

  const handleRefresh = async () => {
    if (isRefreshing) return
    setIsRefreshing(true)
    const startTime = Date.now()
    try {
      const fresh = await insightsApi.getInsights({
        kategori: selectedCategory,
        tahun: selectedYear,
        refresh: 1,
      })
      queryClient.setQueryData(['insights', selectedCategory, selectedYear], fresh)

      const elapsed = Date.now() - startTime
      if (elapsed < 650) {
        await new Promise((resolve) => setTimeout(resolve, 650 - elapsed))
      }
      addToast({
        type: 'success',
        title: 'Insight Berhasil Disegarkan',
        message: `Data insight SITUAH tahun ${selectedYear} telah diperbarui.`,
      })
    } catch {
      addToast({
        type: 'error',
        title: 'Gagal Menyegarkan',
        message: 'Terjadi kendala saat memperbarui data insight.',
      })
    } finally {
      setIsRefreshing(false)
    }
  }

  const handleExportSummary = () => {
    if (!insightsData) return
    setIsExporting(true)
    setTimeout(() => {
      const c1 = insightsData?.distribusi_cluster?.C1 || {}
      const c2 = insightsData?.distribusi_cluster?.C2 || {}
      const outlier = insightsData?.ringkasan_outlier || {}
      const sd = insightsData?.ringkasan_sektoral?.pendidikan_sd || {}
      const tk = insightsData?.ringkasan_sektoral?.tenaga_kerja || {}
      const findings = insightsData?.temuanSektor || []

      const summaryText = [
        `RINGKASAN EKSEKUTIF INSIGHT ANALITIK KOTA DUMAI (${insightsData.tahun || selectedYear})`,
        '--------------------------------------------------',
        `Kategori Filter: ${selectedCategory}`,
        `Model: ${insightsData.model || '-'}`,
        '',
        '1. DISTRIBUSI KLASTER K-MEANS & TOPSIS (36 KELURAHAN):',
        `   - C01 / C1 (${c1.jumlah ?? 0} kelurahan; ${c1.persentase ?? 0}%)`,
        `   - C02 / C2 (${c2.jumlah ?? 0} kelurahan; ${c2.persentase ?? 0}%)`,
        `   - Prioritas #1 TOPSIS: ${insightsData?.kpis?.topsisPrioritas?.nilai || '-'}`,
        '',
        '2. TENAGA KERJA & PENDIDIKAN SD-SMP:',
        tk.tersedia
          ? `   - Tenaga Kerja: ${tk.persen_bekerja}% bekerja, ${tk.persen_belum_bekerja}% belum/tidak bekerja`
          : '   - Tenaga Kerja: belum tersedia',
        sd.tersedia
          ? `   - Kerusakan SD-SMP Kota: ${sd.persen_rusak_kota}% (${sd.total_ruang_rusak}/${sd.total_ruang_kelas} ruang)`
          : '   - Kerusakan SD-SMP: belum tersedia',
        `   - Anomali Z-Score: ${outlier.jumlah_kelurahan ?? 0} kelurahan (${outlier.jumlah_flag ?? 0} flag)`,
        '',
        '3. TEMUAN SEKTOR:',
        ...findings.map((f, idx) => `   ${idx + 1}. [${f.kategori}] ${f.judul} — ${f.deskripsi}`),
      ].join('\n')

      const blob = new Blob([summaryText], { type: 'text/plain;charset=utf-8' })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `Ringkasan_Insight_Dumai_${insightsData.tahun || selectedYear}.txt`
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)

      setIsExporting(false)
      addToast({
        type: 'success',
        title: 'Ekspor Berhasil',
        message: 'Ringkasan insight berhasil diunduh.',
      })
    }, 250)
  }

  return (
    <div className="space-y-5">
      {/* 1. Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-gray-200">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-gray-900 tracking-tight">
              Analisis Laporan & Insight
            </h1>
            <Badge variant="neutral" size="xs">Semua Role</Badge>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Temuan ringkas dari model multisektor SITUAH v1.1.0 (K-Means, Profiling, Rule-Based, TOPSIS) Kota Dumai.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter Tahun Insight"
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value)}
            className="h-8 text-xs font-medium border border-gray-300 rounded-lg px-2.5 bg-white text-gray-700"
          >
            {availableYears.map((yr) => (
              <option key={yr} value={String(yr)}>
                Tahun {yr}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter Kategori Sektor"
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="h-8 text-xs font-medium border border-gray-300 rounded-lg px-2.5 bg-white text-gray-700"
          >
            <option value="Semua Kategori">Semua Kategori</option>
            <option value="Pendidikan">Pendidikan</option>
            <option value="Kesehatan">Kesehatan</option>
            <option value="Kemiskinan">Ekonomi & Kemiskinan</option>
            <option value="Sosial">Sosial & Klaster</option>
            <option value="Tenaga Kerja">Tenaga Kerja</option>
          </select>

          <Button
            variant="secondary"
            size="sm"
            onClick={handleRefresh}
            disabled={isRefreshing}
            className="text-xs"
          >
            <RefreshCw className={cn('w-3.5 h-3.5 mr-1', isRefreshing && 'animate-spin')} />
            <span>{isRefreshing ? 'Menyegarkan...' : 'Segarkan'}</span>
          </Button>

          <Button
            variant="primary"
            size="sm"
            leftIcon={Download}
            onClick={handleExportSummary}
            loading={isExporting}
            disabled={!insightsData}
            className="text-xs"
          >
            Ekspor Insight
          </Button>
        </div>
      </div>

      {isError ? (
        <Card className="p-6">
          <ErrorState
            message={
              error?.response?.data?.message ||
              'Gagal mengambil insight dari server backend dan database.'
            }
            onRetry={() => refetch()}
          />
        </Card>
      ) : isLoading && !insightsData ? (
        <div className="rounded-xl border border-gray-200 bg-white p-10 text-center">
          <RefreshCw className="w-7 h-7 animate-spin text-primary mx-auto mb-3" />
          <p className="text-sm font-semibold text-gray-700">Memuat ringkasan insight...</p>
        </div>
      ) : (
        <>
          {/* 2. 2 Highlight Cards Row */}
          <InsightKPIs
            sorotanUtama={insightsData?.sorotanUtama}
            kpis={insightsData?.kpis}
          />

          {/* 3. Kesimpulan & Rekomendasi Utama */}
          <InsightSintesisCard sintesis={insightsData?.sintesisKebijakan} />

          {/* 4. Tren & Perbandingan 12 Indikator */}
          <InsightTrendsChart
            tahun={insightsData?.tahun || selectedYear}
            distribusiCluster={insightsData?.distribusi_cluster}
            perbandinganIndikator={insightsData?.perbandingan_indikator}
            pendidikanSd={insightsData?.ringkasan_sektoral?.pendidikan_sd}
            kependudukan={insightsData?.ringkasan_sektoral?.kependudukan}
            tenagaKerja={insightsData?.ringkasan_sektoral?.tenaga_kerja}
          />

          {/* 5. Collapsible Sector & 36 Kelurahan Details */}
          <div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setShowDetails((prev) => !prev)}
              rightIcon={showDetails ? ChevronUp : ChevronDown}
              className="text-xs"
            >
              {showDetails
                ? 'Sembunyikan Rincian Sektor & 36 Kelurahan'
                : 'Lihat Rincian Sektor & 36 Kelurahan'}
            </Button>

            {showDetails && (
              <div className="space-y-5 mt-4">
                <InsightSectorBreakdown temuanSektor={insightsData?.temuanSektor} />

                <Card className="border border-gray-200/90 rounded-xl bg-white">
                  <CardContent className="p-5 space-y-4">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-gray-100">
                      <div className="flex items-center gap-2">
                        <MapPin className="w-4 h-4 text-primary" />
                        <div>
                          <h3 className="text-sm font-semibold text-gray-900">
                            Rincian 36 Kelurahan (Klaster AI, TOPSIS & Skor Kebutuhan Sektor)
                          </h3>
                          <p className="text-xs text-gray-500">
                            Menampilkan {filteredKelurahan.length} dari {insightsData?.jumlah_kelurahan || 0} kelurahan
                          </p>
                        </div>
                      </div>
                      <select
                        aria-label="Filter Klaster Kelurahan"
                        value={clusterFilter}
                        onChange={(e) => setClusterFilter(e.target.value)}
                        className="h-8 text-xs font-medium border border-gray-300 rounded-lg px-2.5 bg-white text-gray-700"
                      >
                        <option value="SEMUA">Semua Kelurahan (36)</option>
                        <option value="TOP10">Top 10 Prioritas TOPSIS</option>
                        <option value="C1">Cluster C01 (C1)</option>
                        <option value="C2">Cluster C02 (C2)</option>
                        <option value="OUTLIER">Hanya Anomali Z-Score</option>
                      </select>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-gray-200 text-2xs font-semibold text-gray-500 uppercase">
                            <th className="py-2 pr-3">Rank</th>
                            <th className="py-2 pr-3">Kelurahan</th>
                            <th className="py-2 pr-3">Kecamatan</th>
                            <th className="py-2 pr-3">Klaster</th>
                            <th className="py-2 pr-3 text-right">TOPSIS</th>
                            <th className="py-2 pr-3">Sektor Dominan</th>
                            <th className="py-2 pr-3 text-right">Pend.</th>
                            <th className="py-2 pr-3 text-right">Kes.</th>
                            <th className="py-2 pr-3 text-right">Ekon.</th>
                            <th className="py-2 pr-3 text-right">Sos.</th>
                            <th className="py-2">Indikator Menonjol</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-100">
                          {filteredKelurahan.map((row) => (
                            <tr key={row.kode_wilayah} className="hover:bg-slate-50/70">
                              <td className="py-2 pr-3 font-mono font-semibold text-gray-700">
                                #{row.peringkat_topsis ?? '-'}
                              </td>
                              <td className="py-2 pr-3 font-medium text-gray-900">{row.nama_kelurahan}</td>
                              <td className="py-2 pr-3 text-gray-600">{row.kecamatan}</td>
                              <td className="py-2 pr-3">
                                <Badge variant={row.cluster === 'C1' ? 'info' : 'success'} size="xs">
                                  {row.kode_cluster || row.cluster}
                                </Badge>
                              </td>
                              <td className="py-2 pr-3 text-right font-mono font-semibold text-primary">
                                {formatDec(row.nilai_preferensi, 3)}
                              </td>
                              <td className="py-2 pr-3 text-gray-700">{row.sektor_dominan || '-'}</td>
                              <td className="py-2 pr-3 text-right font-mono">
                                {formatDec(row.indikator?.skor_kebutuhan_pendidikan, 2)}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono">
                                {formatDec(row.indikator?.skor_kebutuhan_kesehatan, 2)}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono">
                                {formatDec(row.indikator?.skor_kebutuhan_ekonomi, 2)}
                              </td>
                              <td className="py-2 pr-3 text-right font-mono">
                                {formatDec(row.indikator?.skor_kebutuhan_sosial, 2)}
                              </td>
                              <td className="py-2">
                                {row.is_outlier ? (
                                  <span className="inline-flex items-center gap-1 text-2xs font-medium text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
                                    <AlertTriangle className="w-3 h-3 shrink-0" />
                                    <span className="truncate max-w-[180px]" title={row.indikator_outlier}>
                                      {row.indikator_outlier}
                                    </span>
                                  </span>
                                ) : (
                                  <span className="text-2xs text-gray-400">Terkendali</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </CardContent>
                </Card>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
