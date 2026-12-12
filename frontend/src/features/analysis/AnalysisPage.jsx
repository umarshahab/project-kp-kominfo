import React, { useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BarChart2,
  RefreshCw,
  AlertCircle,
  Download,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Calculator,
  RotateCcw,
} from 'lucide-react'

import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { BarHorizontalChart } from '@/components/charts/BarHorizontalChart'
import { useUIStore } from '@/store/useUIStore'
import { analysisApi } from '@/api/analysis'
import {
  SORT_OPTIONS_BY_QUESTION,
  buildQuestionWilayahView,
  getDefaultSortForQuestion,
} from './questionSortHelpers'

const numberFormat = new Intl.NumberFormat('id-ID', {
  maximumFractionDigits: 3,
})

const formatValue = (value) => {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (!trimmed) return '-'
    const parsed = Number(trimmed)
    if (!Number.isFinite(parsed) || /^#|\//.test(trimmed) || /[a-zA-Z%]/.test(trimmed)) {
      return value
    }
  }
  const num = Number(value)
  return Number.isFinite(num) ? numberFormat.format(num) : String(value)
}

const QUESTION_OPTIONS = [
  { id: 'P1', label: '1. Kondisi & Perkembangan Kemiskinan serta Kesejahteraan Masyarakat' },
  { id: 'P2', label: '2. Indikator Multisektor yang Paling Berkaitan dengan Kemiskinan' },
  { id: 'P3', label: '3. Estimasi Tingkat Kemiskinan Historis & Keandalannya' },
  { id: 'P4', label: '4. Wilayah dengan Kesamaan Karakteristik & Permasalahan Sosial Ekonomi' },
  { id: 'P5', label: '5. Karakteristik, Potensi Relatif & Permasalahan Kelompok Wilayah' },
  { id: 'P6', label: '6. Sektor & Indikator yang Paling Membutuhkan Perhatian' },
  { id: 'P7', label: '7. Perubahan Kebutuhan & Karakteristik Wilayah dari Tahun ke Tahun' },
  { id: 'P8', label: '8. Wilayah Prioritas Penanganan & Dasar Penentuannya (TOPSIS)' },
  { id: 'P9', label: '9. Simulasi Perubahan Prioritas jika Fokus Sektor Diubah' },
  { id: 'P10', label: '10. Usulan Program & Intervensi Sesuai Kebutuhan Wilayah' },
  { id: 'P11', label: '11. Dasar Rekomendasi, Tingkat Kebutuhan, Tindakan & Koordinasi' },
  { id: 'P12', label: '12. Persebaran Kondisi, Kebutuhan & Prioritas Secara Geografis' },
]

const SKENARIO_LABELS = {
  BOBOT_SETARA: 'Bobot Setara (25% Tiap Sektor)',
  FOKUS_PENDIDIKAN: 'Fokus Pendidikan (40%)',
  FOKUS_KESEHATAN: 'Fokus Kesehatan (40%)',
  FOKUS_EKONOMI: 'Fokus Ekonomi (40%)',
  FOKUS_SOSIAL: 'Fokus Sosial (40%)',
}

function getBadgeVariant(rawVal) {
  const val = String(rawVal || '').toUpperCase()
  if (
    val.includes('SANGAT_MENONJOL') ||
    val.includes('TOP 10') ||
    val.includes('SIGNIFIKAN (FDR') ||
    val.includes('PERLU DITINJAU') ||
    val.includes('MENINGKAT')
  ) {
    return 'warning'
  }
  if (
    val.includes('C01') ||
    val.includes('C1') ||
    val.includes('DIGUNAKAN') ||
    val.includes('5/5') ||
    val.includes('4/5')
  ) {
    return 'info'
  }
  if (
    val.includes('C02') ||
    val.includes('C2') ||
    val.includes('PEMBANDING') ||
    val.includes('MEMBAIK')
  ) {
    return 'success'
  }
  if (val.includes('MENONJOL')) {
    return 'warning'
  }
  return 'neutral'
}

export function AnalysisPage() {
  const chartRef = useRef(null)
  const queryClient = useQueryClient()
  const { addToast } = useUIStore()

  const [selectedQuestionId, setSelectedQuestionId] = useState('P1')
  const [selectedYear, setSelectedYear] = useState('2026')
  const [selectedSkenario, setSelectedSkenario] = useState('BOBOT_SETARA')
  const [selectedKecamatan, setSelectedKecamatan] = useState('SEMUA')
  const [selectedKelurahan, setSelectedKelurahan] = useState('SEMUA')
  const [selectedClusterFilter, setSelectedClusterFilter] = useState('SEMUA')
  const [selectedRuleFilter, setSelectedRuleFilter] = useState('SEMUA')
  const [sortBy, setSortBy] = useState(() => getDefaultSortForQuestion('P1', '2026'))
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false)
  const [showFullTables, setShowFullTables] = useState(false)

  const {
    data,
    isLoading,
    isFetching,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['analysisOverview', selectedYear, selectedSkenario],
    queryFn: () =>
      analysisApi.getOverview({
        tahun: selectedYear,
        skenario_bobot: selectedSkenario,
      }),
    retry: false,
    refetchOnWindowFocus: false,
  })

  const isAnalyzing = isLoading || isFetching
  const summary = useMemo(() => data?.ringkasan || {}, [data?.ringkasan])
  const clusters = data?.hasil_cluster || []
  const kelurahanDetail = useMemo(
    () => data?.kelurahan_detail || [],
    [data?.kelurahan_detail]
  )
  const statistics = data?.statistik_deskriptif || []
  const outlier = data?.outlier || {}
  const situahRekomendasi = useMemo(
    () => data?.situah_rekomendasi || [],
    [data?.situah_rekomendasi]
  )

  const availableYears = data?.tahun_tersedia?.length
    ? [...data.tahun_tersedia].sort((a, b) => Number(b) - Number(a))
    : [2026, 2025, 2024, 2023]
  const availableSkenario = data?.skenario_tersedia?.length
    ? data.skenario_tersedia
    : Object.keys(SKENARIO_LABELS)

  const kecamatanOptions = useMemo(() => {
    const names = Array.from(
      new Set(kelurahanDetail.map((k) => k.kecamatan).filter(Boolean))
    )
    return names.sort()
  }, [kelurahanDetail])

  const kelurahanOptions = useMemo(() => {
    return kelurahanDetail
      .filter(
        (k) =>
          selectedKecamatan === 'SEMUA' ||
          String(k.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()
      )
      .sort((a, b) => a.nama_wilayah.localeCompare(b.nama_wilayah))
  }, [kelurahanDetail, selectedKecamatan])

  const ruleOptions = useMemo(() => {
    const map = new Map()
    situahRekomendasi.forEach((r) => {
      if (r.rule_id && !map.has(r.rule_id)) {
        map.set(r.rule_id, `${r.rule_id} • ${r.rekomendasi_program}`)
      }
    })
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [situahRekomendasi])

  const sortOptions = useMemo(() => {
    const raw = SORT_OPTIONS_BY_QUESTION[selectedQuestionId] || []
    return raw.filter((o) => !(String(selectedYear) === '2026' && o.hideOn2026))
  }, [selectedQuestionId, selectedYear])

  const activeSortBy = useMemo(() => {
    if (sortOptions.some((o) => o.value === sortBy)) return sortBy
    return getDefaultSortForQuestion(selectedQuestionId, selectedYear)
  }, [sortOptions, sortBy, selectedQuestionId, selectedYear])

  const questions = useMemo(
    () => data?.dua_belas_pertanyaan || [],
    [data?.dua_belas_pertanyaan]
  )

  const activeQuestion = useMemo(
    () => questions.find((q) => q.id === selectedQuestionId) || questions[0] || null,
    [questions, selectedQuestionId]
  )

  const wilayahView = useMemo(
    () =>
      buildQuestionWilayahView({
        qId: selectedQuestionId,
        sortBy: activeSortBy,
        selectedYear,
        selectedKecamatan,
        selectedKelurahan,
        selectedCluster: selectedClusterFilter,
        selectedRule: selectedRuleFilter,
        kelurahanDetail,
        activeQuestion,
        situahRekomendasi,
      }),
    [
      selectedQuestionId,
      activeSortBy,
      selectedYear,
      selectedKecamatan,
      selectedKelurahan,
      selectedClusterFilter,
      selectedRuleFilter,
      kelurahanDetail,
      activeQuestion,
      situahRekomendasi,
    ]
  )

  const visualizerData = useMemo(() => {
    const ch = wilayahView?.chart || activeQuestion?.chart
    if (!ch) {
      return { labels: [], values: [], unitLabel: 'Nilai', unit: '', units: null }
    }
    return {
      labels: ch.labels || [],
      values: (ch.values || []).map((v) => Number(v || 0)),
      unitLabel: ch.unitLabel || 'Nilai',
      unit: ch.unit || '',
      units: ch.units || null,
    }
  }, [wilayahView, activeQuestion])

  const fourMetrics = useMemo(() => {
    if (!data?.success) return []
    const dist = summary?.distribusi_cluster || {}
    const card4Label = activeQuestion?.metrik_kartu?.label || 'Prioritas #1 TOPSIS'
    const card4Value =
      activeQuestion?.metrik_kartu?.value || summary?.prioritas_pertama || '-'

    return [
      { label: 'Cakupan Kelurahan', value: `${wilayahView.rows?.length ?? 36} / 36` },
      { label: 'Klaster C01 / C02 (AI)', value: `${dist.C1 ?? 0} / ${dist.C2 ?? 0}` },
      { label: 'Rekomendasi Rule', value: `${summary.jumlah_rekomendasi_rule ?? 0} Usulan` },
      { label: card4Label, value: card4Value },
    ]
  }, [data?.success, summary, activeQuestion, wilayahView.rows])

  const handleQuestionChange = (nextQId) => {
    setSelectedQuestionId(nextQId)
    setSortBy(getDefaultSortForQuestion(nextQId, selectedYear))
  }

  const handleYearChange = (nextYear) => {
    setSelectedYear(nextYear)
    if (String(nextYear) === '2026' && sortBy === 'kemiskinan_desc') {
      setSortBy(getDefaultSortForQuestion(selectedQuestionId, nextYear))
    }
  }

  const handleResetFilters = () => {
    setSelectedKecamatan('SEMUA')
    setSelectedKelurahan('SEMUA')
    setSelectedClusterFilter('SEMUA')
    setSelectedRuleFilter('SEMUA')
    setSortBy(getDefaultSortForQuestion(selectedQuestionId, selectedYear))
  }

  const handleManualProcess = async () => {
    try {
      const fresh = await analysisApi.getOverview({
        tahun: selectedYear,
        skenario_bobot: selectedSkenario,
        refresh: 1,
      })
      queryClient.setQueryData(
        ['analysisOverview', selectedYear, selectedSkenario],
        fresh
      )
      addToast({
        type: 'success',
        title: 'Analisis Diperbarui',
        message: `Hasil SITUAH tahun ${selectedYear} (${selectedSkenario}) telah dimuat.`,
      })
    } catch {
      refetch()
    }
  }

  const handleExportPNG = () => {
    try {
      const chartInstance = chartRef.current
      if (!chartInstance) throw new Error('Canvas tidak ditemukan')
      const link = document.createElement('a')
      link.href = chartInstance.toBase64Image()
      link.download = `Analisis_${selectedQuestionId}_${selectedYear}_SITUAH.png`
      document.body.appendChild(link)
      link.click()
      link.remove()
      addToast({
        type: 'success',
        title: 'Grafik Diekspor',
        message: 'Visualisasi analitik berhasil diunduh.',
      })
    } catch {
      addToast({
        type: 'error',
        title: 'Gagal Mengekspor',
        message: 'Grafik belum tersedia untuk diunduh.',
      })
    }
  }

  const renderTableCell = (col, rawVal) => {
    if (rawVal === null || rawVal === undefined || rawVal === '') return '-'
    if (col.type === 'badge') {
      return (
        <Badge variant={getBadgeVariant(rawVal)} size="xs">
          {String(rawVal)}
        </Badge>
      )
    }
    if (col.type === 'corr') {
      const num = Number(rawVal)
      if (!Number.isFinite(num)) return String(rawVal)
      return num > 0 ? `+${num.toFixed(3)}` : num.toFixed(3)
    }
    if (col.type === 'pvalue') {
      const num = Number(rawVal)
      if (!Number.isFinite(num)) return String(rawVal)
      return num < 0.0001 ? '< 0,0001' : num.toFixed(4).replace('.', ',')
    }
    return formatValue(rawVal)
  }

  const errorMessage =
    error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    'Terjadi kesalahan ketika mengambil data analisis.'

  const isAiQuestion =
    activeQuestion?.jenis === 'AI' || activeQuestion?.jenis === 'AI + Perhitungan'

  const activeSortLabel =
    sortOptions.find((o) => o.value === activeSortBy)?.label || '-'

  return (
    <div className="space-y-6">
      {/* PAGE HEADER (Mempertahankan UI yang Sama) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-primary flex items-center justify-center shrink-0">
              <BarChart2 className="w-4 h-4" />
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-gray-900 tracking-tight">
              Analisis Data
            </h1>
            <Badge variant="info" size="xs">SITUAH v1.1.0 • 12 Pertanyaan</Badge>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Data &rarr; Informasi &rarr; Insight &rarr; Prioritas &rarr; Rekomendasi Kebijakan berbasis filter wilayah &amp; pengurutan spesifik tiap pertanyaan.
          </p>
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={handleManualProcess}
          disabled={isAnalyzing}
          className="text-xs self-start sm:self-auto"
        >
          <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isAnalyzing ? 'animate-spin' : ''}`} />
          {isAnalyzing ? 'Memproses...' : 'Muat Ulang Data'}
        </Button>
      </div>

      {isLoading && (
        <div className="rounded-xl border border-gray-200 bg-white p-10 text-center">
          <RefreshCw className="w-7 h-7 animate-spin text-primary mx-auto mb-3" />
          <p className="text-sm font-semibold text-gray-700">
            Menjalankan pipeline model SITUAH dan perhitungan 12 pertanyaan...
          </p>
        </div>
      )}

      {isError && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-5">
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-600 shrink-0" />
            <div>
              <h3 className="text-sm font-bold text-red-800">Gagal Memuat Analisis</h3>
              <p className="text-xs text-red-700 mt-1">{errorMessage}</p>
              <Button variant="secondary" size="sm" onClick={() => refetch()} className="mt-3 text-xs">
                Coba Lagi
              </Button>
            </div>
          </div>
        </div>
      )}

      {data?.success && (
        <>
          {/* 2-COLUMN WORKSPACE (Mempertahankan UI yang Sama) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
            {/* LEFT: Parameter Analisis + Filter Universal Wilayah & Pengurutan */}
            <div className="lg:col-span-4 rounded-2xl border border-gray-200 bg-white p-5 space-y-3.5 shadow-2xs">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-gray-900">Filter Analisis SITUAH</h2>
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-gray-500 hover:text-primary"
                >
                  <RotateCcw className="w-3 h-3" />
                  Reset filter
                </button>
              </div>

              <div className="space-y-1">
                <label htmlFor="select-question" className="block text-xs font-semibold text-gray-600">
                  Pertanyaan Analitis (12 Fokus)
                </label>
                <select
                  id="select-question"
                  value={selectedQuestionId}
                  onChange={(e) => handleQuestionChange(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                >
                  {QUESTION_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="select-year" className="block text-xs font-semibold text-gray-600">
                    Tahun
                  </label>
                  <select
                    id="select-year"
                    value={selectedYear}
                    onChange={(e) => handleYearChange(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    {availableYears.map((yr) => (
                      <option key={yr} value={String(yr)}>
                        {yr}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label htmlFor="select-kecamatan" className="block text-xs font-semibold text-gray-600">
                    Kecamatan
                  </label>
                  <select
                    id="select-kecamatan"
                    value={selectedKecamatan}
                    onChange={(e) => {
                      setSelectedKecamatan(e.target.value)
                      setSelectedKelurahan('SEMUA')
                    }}
                    className="w-full px-2.5 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    <option value="SEMUA">Semua kecamatan</option>
                    {kecamatanOptions.map((kec) => (
                      <option key={kec} value={kec}>
                        {kec}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label htmlFor="select-kelurahan" className="block text-xs font-semibold text-gray-600">
                    Kelurahan
                  </label>
                  <select
                    id="select-kelurahan"
                    value={selectedKelurahan}
                    onChange={(e) => setSelectedKelurahan(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    <option value="SEMUA">Semua kelurahan ({kelurahanOptions.length})</option>
                    {kelurahanOptions.map((kel) => (
                      <option key={kel.kode_wilayah} value={kel.kode_wilayah}>
                        {kel.nama_wilayah}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label htmlFor="select-skenario" className="block text-xs font-semibold text-gray-600">
                    Bobot TOPSIS
                  </label>
                  <select
                    id="select-skenario"
                    value={selectedSkenario}
                    onChange={(e) => setSelectedSkenario(e.target.value)}
                    className="w-full px-2.5 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    {availableSkenario.map((sk) => (
                      <option key={sk} value={sk}>
                        {SKENARIO_LABELS[sk] || sk}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1">
                <label htmlFor="select-sort" className="block text-xs font-semibold text-gray-600">
                  Urutkan Wilayah Berdasarkan
                </label>
                <select
                  id="select-sort"
                  value={activeSortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                >
                  {sortOptions.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              {selectedQuestionId === 'P5' && (
                <div className="space-y-1">
                  <label htmlFor="select-cluster-filter" className="block text-xs font-semibold text-gray-600">
                    Kelompok Wilayah
                  </label>
                  <select
                    id="select-cluster-filter"
                    value={selectedClusterFilter}
                    onChange={(e) => setSelectedClusterFilter(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    <option value="SEMUA">Semua Kelompok (C01 &amp; C02)</option>
                    <option value="C01">Hanya Kelompok C01</option>
                    <option value="C02">Hanya Kelompok C02</option>
                  </select>
                </div>
              )}

              {selectedQuestionId === 'P11' && (
                <div className="space-y-1">
                  <label htmlFor="select-rule-filter" className="block text-xs font-semibold text-gray-600">
                    Program Intervensi (Rule Knowledge Base)
                  </label>
                  <select
                    id="select-rule-filter"
                    value={selectedRuleFilter}
                    onChange={(e) => setSelectedRuleFilter(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
                  >
                    <option value="SEMUA">Semua Program ({situahRekomendasi.length} usulan)</option>
                    {ruleOptions.map(([rid, rlabel]) => (
                      <option key={rid} value={rid}>
                        {rlabel}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="px-3 py-2.5 rounded-lg border border-blue-100 bg-blue-50/60 text-[11px] text-gray-700 space-y-0.5">
                <p className="font-semibold text-primary">
                  {activeQuestion?.nomor || 1}. {activeQuestion?.tab_label?.replace(/^\d+\.\s*/, '')} · {selectedYear} ·{' '}
                  {selectedKecamatan === 'SEMUA' ? 'Semua kecamatan' : selectedKecamatan}
                </p>
                <p className="text-gray-600">Dasar pengurutan: {activeSortLabel}</p>
              </div>

              <Button
                variant="primary"
                size="md"
                onClick={handleManualProcess}
                disabled={isAnalyzing}
                className="w-full text-xs font-bold py-2.5"
              >
                {isAnalyzing ? 'Memproses Analisis...' : 'Proses Analisis'}
              </Button>
            </div>

            {/* RIGHT: Hasil Visualisasi Analitik + 4 Summary Stats */}
            <div className="lg:col-span-8 space-y-4">
              <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between gap-3 mb-4">
                  <div>
                    <h2 className="text-sm font-bold text-gray-900">Hasil Visualisasi Analitik</h2>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {activeQuestion?.judul} • {activeSortLabel}
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={Download}
                    onClick={handleExportPNG}
                    disabled={!visualizerData.values.length}
                    className="text-xs"
                  >
                    Export Grafik
                  </Button>
                </div>

                {visualizerData.labels.length > 0 ? (
                  <BarHorizontalChart
                    ref={chartRef}
                    labels={visualizerData.labels}
                    values={visualizerData.values}
                    height={255}
                    label={visualizerData.unitLabel}
                    unit={visualizerData.unit}
                    units={visualizerData.units}
                  />
                ) : (
                  <div className="h-[230px] flex items-center justify-center text-xs text-gray-400">
                    Data visualisasi belum tersedia.
                  </div>
                )}
              </div>

              {/* 4 Summary Metric Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {fourMetrics.map((m) => (
                  <div
                    key={m.label}
                    className="rounded-xl border border-gray-200 bg-white p-4 shadow-2xs"
                  >
                    <p className="text-[11px] font-semibold text-gray-500 truncate" title={m.label}>
                      {m.label}
                    </p>
                    <p
                      className="text-base sm:text-lg font-extrabold text-[#2663a3] mt-1 font-mono truncate"
                      title={String(m.value)}
                    >
                      {m.value}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 12 PERTANYAAN UTAMA SITUAH — INTERACTIVE TABS + 3 TINGKATAN INFORMASI */}
          {activeQuestion && (
            <div className="rounded-2xl border border-gray-200 bg-white p-5 space-y-4 shadow-2xs">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-gray-100">
                <div className="flex flex-wrap gap-1.5">
                  {questions.map((q) => (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => handleQuestionChange(q.id)}
                      className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                        q.id === activeQuestion.id
                          ? 'bg-primary text-white border-primary'
                          : 'bg-slate-50 text-gray-700 border-gray-200 hover:bg-gray-100'
                      }`}
                    >
                      {q.tab_label || q.id}
                    </button>
                  ))}
                </div>
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-700">
                  {isAiQuestion ? (
                    <Sparkles className="w-3.5 h-3.5 text-primary" />
                  ) : (
                    <Calculator className="w-3.5 h-3.5 text-emerald-600" />
                  )}
                  {activeQuestion.pilar || activeQuestion.metode}
                </span>
              </div>

              {/* TINGKAT 1: RINGKASAN (Kesimpulan terlebih dahulu untuk pengguna dinas) */}
              <div className="space-y-2.5">
                <p className="text-xs font-semibold text-gray-900">
                  Pertanyaan {activeQuestion.nomor || activeQuestion.id}:{' '}
                  <span className="font-normal text-gray-700">{activeQuestion.pertanyaan}</span>
                </p>
                <div className="p-3.5 rounded-xl bg-[#f3f6fc] border border-blue-100 text-xs text-gray-800 leading-relaxed space-y-2">
                  <div>
                    <strong className="text-primary">Ringkasan Utama: </strong>
                    {activeQuestion.ringkasan}
                  </div>
                  {(activeQuestion.temuan_kunci || []).length > 0 && (
                    <ul className="list-disc pl-4 space-y-1 text-[11px] text-gray-700">
                      {activeQuestion.temuan_kunci.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {/* TINGKAT 2: DAFTAR / PERINGKAT WILAYAH TERURUT SESUAI TUJUAN PERTANYAAN */}
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-bold text-gray-800">
                    Daftar Wilayah Terurut ({wilayahView.rows?.length || 0} baris) — {activeSortLabel}
                  </p>
                  {selectedKecamatan !== 'SEMUA' && (
                    <span className="text-[11px] text-gray-500">
                      Filter aktif: {selectedKecamatan} (mempertahankan peringkat asli 1–36 Kota Dumai)
                    </span>
                  )}
                </div>

                {selectedQuestionId === 'P3' && String(selectedYear) !== '2025' && (
                  <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                    Estimasi kemiskinan (Mean Change Baseline) hanya tersedia untuk evaluasi tahun 2025. Pilih Tahun <strong>2025</strong> di panel kiri untuk melihat nilai estimasi &amp; error per kelurahan.
                  </p>
                )}

                <div className="overflow-x-auto rounded-lg border border-gray-100 max-h-[440px]">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-gray-50 text-gray-600 sticky top-0 z-10">
                      <tr>
                        <th className="px-3 py-2.5 font-semibold whitespace-nowrap">No.</th>
                        {(wilayahView.columns || []).map((col) => (
                          <th
                            key={col.key}
                            className={`px-3 py-2.5 font-semibold whitespace-nowrap ${
                              col.align === 'right' ? 'text-right' : 'text-left'
                            }`}
                          >
                            {col.label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {(wilayahView.rows || []).map((row, rIdx) => (
                        <tr
                          key={row.kode_wilayah || row.rule_id || row.nama_wilayah || rIdx}
                          className="hover:bg-slate-50/70"
                        >
                          <td className="px-3 py-2 font-mono text-gray-400">{rIdx + 1}</td>
                          {(wilayahView.columns || []).map((col, cIdx) => (
                            <td
                              key={col.key}
                              className={`px-3 py-2 ${
                                col.align === 'right'
                                  ? 'text-right font-mono text-gray-700 whitespace-nowrap'
                                  : cIdx === 0
                                  ? 'font-medium text-gray-800'
                                  : 'text-gray-700'
                              }`}
                            >
                              {renderTableCell(col, row[col.key])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {(activeQuestion.kesimpulan_sections || []).length > 0 && (
                <div className="p-3.5 rounded-xl bg-slate-50 border border-gray-100 space-y-1.5">
                  <p className="text-xs font-bold text-gray-900">Sorotan Tambahan:</p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                    {activeQuestion.kesimpulan_sections.map((sec) => (
                      <div key={sec.bagian} className="rounded-lg bg-white border border-gray-200 p-2.5">
                        <span className="font-semibold text-gray-900">{sec.bagian}: </span>
                        <span className="text-gray-700">{sec.kesimpulan}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* TINGKAT 3: DETAIL ANALISIS, EVALUASI MODEL & PARAMETER */}
              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => setShowTechnicalDetails((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
                >
                  {showTechnicalDetails ? (
                    <ChevronUp className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronDown className="w-3.5 h-3.5" />
                  )}
                  {showTechnicalDetails
                    ? 'Sembunyikan Detail Analisis & Evaluasi Metode'
                    : `Lihat Detail Analisis & Evaluasi (${activeQuestion.metode})`}
                </button>

                {showTechnicalDetails && (
                  <div className="mt-3 space-y-3">
                    {(activeQuestion.detail_teknis || []).length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                        {activeQuestion.detail_teknis.map((dt) => (
                          <div
                            key={dt.label}
                            className="rounded-lg bg-slate-50 border border-gray-200 p-2.5 text-xs"
                          >
                            <p className="text-[11px] font-semibold text-gray-500">{dt.label}</p>
                            <p className="text-gray-800 font-medium mt-0.5">{dt.nilai}</p>
                          </div>
                        ))}
                      </div>
                    )}

                    {(activeQuestion.tabel || []).length > 0 && (
                      <div className="overflow-x-auto rounded-lg border border-gray-200 max-h-[320px]">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-gray-50 text-gray-600 sticky top-0">
                            <tr>
                              {(activeQuestion.kolom_tabel || []).map((col) => (
                                <th
                                  key={col.key}
                                  className={`px-3 py-2 font-semibold whitespace-nowrap ${
                                    col.align === 'right' ? 'text-right' : 'text-left'
                                  }`}
                                >
                                  {col.label}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-gray-100">
                            {(activeQuestion.tabel || []).map((row, idx) => (
                              <tr key={idx} className="hover:bg-slate-50/70">
                                {(activeQuestion.kolom_tabel || []).map((col) => (
                                  <td
                                    key={col.key}
                                    className={`px-3 py-2 ${
                                      col.align === 'right'
                                        ? 'text-right font-mono text-gray-700 whitespace-nowrap'
                                        : 'text-gray-700'
                                    }`}
                                  >
                                    {renderTableCell(col, row[col.key])}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {activeQuestion.catatan && (
                <p className="text-[11px] text-amber-800 bg-amber-50/70 border border-amber-200/80 rounded-lg px-3 py-2">
                  <strong>Batasan Interpretasi:</strong> {activeQuestion.catatan}
                </p>
              )}
            </div>
          )}

          {/* COLLAPSIBLE DETAILED TABLES */}
          <div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setShowFullTables((prev) => !prev)}
              rightIcon={showFullTables ? ChevronUp : ChevronDown}
              className="text-xs"
            >
              {showFullTables
                ? 'Sembunyikan Tabel Lengkap (36 Kelurahan & 12 Indikator)'
                : 'Lihat Tabel Lengkap (36 Kelurahan & Statistik Deskriptif 12 Indikator)'}
            </Button>

            {showFullTables && (
              <div className="space-y-5 mt-4">
                <div className="rounded-xl border border-gray-200 bg-white overflow-hidden">
                  <div className="p-4 border-b border-gray-100 flex items-center justify-between">
                    <h3 className="text-sm font-bold text-gray-900">
                      Hasil Klasterisasi K-Means &amp; Peringkat TOPSIS (36 Kelurahan — Tahun {data.tahun})
                    </h3>
                    <Badge variant="info">{clusters.length} Kelurahan</Badge>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-gray-50 text-gray-600">
                        <tr>
                          <th className="px-4 py-2.5 font-semibold">Rank TOPSIS</th>
                          <th className="px-4 py-2.5 font-semibold">Kelurahan</th>
                          <th className="px-4 py-2.5 font-semibold">Kecamatan</th>
                          <th className="px-4 py-2.5 font-semibold">Kode Wilayah</th>
                          <th className="px-4 py-2.5 font-semibold">Klaster</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Preferensi</th>
                          <th className="px-4 py-2.5 font-semibold">Sektor Dominan</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Rekomendasi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {clusters.map((item, idx) => (
                          <tr key={item.kode_wilayah || idx} className="hover:bg-gray-50">
                            <td className="px-4 py-2 font-mono font-semibold text-gray-700">
                              #{item.peringkat_topsis ?? idx + 1}
                            </td>
                            <td className="px-4 py-2 font-medium text-gray-800">{item.nama_sumber}</td>
                            <td className="px-4 py-2 text-gray-600">{item.kecamatan_induk}</td>
                            <td className="px-4 py-2 font-mono text-gray-600">{item.kode_wilayah}</td>
                            <td className="px-4 py-2">
                              <Badge variant={item.cluster_d_k2 === 'C1' ? 'info' : 'success'} size="xs">
                                {item.kode_cluster || item.cluster_d_k2}
                              </Badge>
                            </td>
                            <td className="px-4 py-2 text-right font-mono text-gray-700">
                              {formatValue(item.nilai_preferensi)}
                            </td>
                            <td className="px-4 py-2 text-gray-700">{item.sektor_dominan || '-'}</td>
                            <td className="px-4 py-2 text-right font-mono text-gray-700">
                              {item.jumlah_rekomendasi ?? 0}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="rounded-xl border border-gray-200 bg-white overflow-hidden">
                  <div className="p-4 border-b border-gray-100">
                    <h3 className="text-sm font-bold text-gray-900">
                      Statistik Deskriptif 12 Indikator Multisektor (36 Kelurahan)
                    </h3>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-gray-50 text-gray-600">
                        <tr>
                          <th className="px-4 py-2.5 font-semibold">Indikator</th>
                          <th className="px-4 py-2.5 font-semibold">Sektor</th>
                          <th className="px-4 py-2.5 font-semibold">Satuan</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Mean</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Median</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Min</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Maks</th>
                          <th className="px-4 py-2.5 font-semibold text-right">Std. Deviasi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {statistics.map((item, idx) => (
                          <tr key={item.kolom || item.indikator || idx} className="hover:bg-gray-50">
                            <td className="px-4 py-2 font-medium text-gray-800">{item.indikator}</td>
                            <td className="px-4 py-2 text-gray-600">{item.sektor || '-'}</td>
                            <td className="px-4 py-2 text-gray-500">{item.satuan || '-'}</td>
                            <td className="px-4 py-2 text-right font-mono">{formatValue(item.mean)}</td>
                            <td className="px-4 py-2 text-right font-mono">{formatValue(item.median)}</td>
                            <td className="px-4 py-2 text-right font-mono">{formatValue(item.min)}</td>
                            <td className="px-4 py-2 text-right font-mono">{formatValue(item.max)}</td>
                            <td className="px-4 py-2 text-right font-mono">{formatValue(item.std)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {outlier?.kelurahan_tinjau?.length > 0 && (
                  <p className="text-xs text-gray-500">
                    Kelurahan dengan Z-Score menonjol (|Z| &ge; 2,0):{' '}
                    {outlier.kelurahan_tinjau.map((k) => k.nama_sumber).join(', ')}.
                  </p>
                )}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
