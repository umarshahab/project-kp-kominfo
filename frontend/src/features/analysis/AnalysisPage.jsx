import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Bar, Line, Scatter } from 'react-chartjs-2'
import { MapContainer, TileLayer, GeoJSON, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import '@/components/charts/chartSetup'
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
  Layers,
} from 'lucide-react'

import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { useUIStore } from '@/store/useUIStore'
import { analysisApi } from '@/api/analysis'
import { geoApi } from '@/api/geo'
import {
  MAP_LAYER_OPTIONS,
  SORT_OPTIONS_BY_QUESTION,
  buildQuestionWilayahView,
  getDefaultSortForQuestion,
} from './questionSortHelpers'

const numberFormat = new Intl.NumberFormat('id-ID', {
  maximumFractionDigits: 4,
})

const formatValue = (value) => {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (!trimmed) return '-'
    const parsed = Number(trimmed)
    if (!Number.isFinite(parsed) || /^#|\//.test(trimmed) || /[a-zA-Z%→+]/.test(trimmed)) {
      return value
    }
  }
  const num = Number(value)
  return Number.isFinite(num) ? numberFormat.format(num) : String(value)
}

const QUESTION_OPTIONS = [
  { id: 'P1', label: '1. Kaitan Multisektor (Pearson & Spearman)' },
  { id: 'P2', label: '2. Estimasi Kemiskinan (Mean Change Baseline & Regresi)' },
  { id: 'P3', label: '3. Pengelompokan Wilayah (K-Means, Ward & PCA)' },
  { id: 'P4', label: '4. Profil Kelompok (Cluster Profiling)' },
  { id: 'P5', label: '5. Kebutuhan Sektor (Z-Score & Need Scoring)' },
  { id: 'P6', label: '6. Permasalahan Indikator (Indicator Profiling)' },
  { id: 'P7', label: '7. Usulan Program (Rule-Based Recommendation)' },
  { id: 'P8', label: '8. Dasar & Tindak Lanjut (Knowledge Base)' },
  { id: 'P9', label: '9. Prioritas Wilayah (TOPSIS)' },
  { id: 'P10', label: '10. Simulasi Fokus Kebijakan (Sensitivity Analysis)' },
  { id: 'P11', label: '11. Perkembangan Tahunan (Analisis Temporal)' },
  { id: 'P12', label: '12. Sebaran Geografis (GIS & Thematic Mapping)' },
]

const SKENARIO_LABELS = {
  BOBOT_SETARA: 'Bobot Setara (25% Tiap Sektor)',
  FOKUS_PENDIDIKAN: 'Fokus Pendidikan (40%)',
  FOKUS_KESEHATAN: 'Fokus Kesehatan (40%)',
  FOKUS_EKONOMI: 'Fokus Ekonomi (40%)',
  FOKUS_SOSIAL: 'Fokus Sosial (40%)',
}

const INDICATOR_OPTIONS = [
  { value: 'ekonomi__pendapatan_indikator_rp', label: 'Pendapatan per Kapita (Rp)' },
  { value: 'sosial__total_terlantar_per_1000_penduduk', label: 'Penduduk Terlantar (/1.000)' },
  { value: 'sosial__disabilitas_tercatat_per_1000_penduduk', label: 'Disabilitas Tercatat (/1.000)' },
  { value: 'pendidikan__rasio_anak_tidak_sekolah_pct', label: 'Rasio Anak Tidak Sekolah (%)' },
  { value: 'ekonomi__rasio_pengeluaran_pendapatan_pct', label: 'Rasio Pengeluaran/Pendapatan (%)' },
  { value: 'kesehatan__cakupan_imunisasi_dasar_lengkap_pct', label: 'Cakupan Imunisasi Dasar (%)' },
  { value: 'sosial__cakupan_layanan_terlantar_pct', label: 'Cakupan Pelayanan Terlantar (%)' },
  { value: 'kesehatan__cakupan_anc6_pct', label: 'Cakupan Pemeriksaan ANC6 (%)' },
  { value: 'kesehatan__cakupan_jkn_aktif_pct', label: 'Cakupan JKN Aktif (%)' },
  { value: 'sosial__pekerja_sosial_per_10000_penduduk', label: 'Pekerja Sosial (/10.000)' },
  { value: 'pendidikan__rasio_putus_tercatat_pct', label: 'Rasio Putus Sekolah Tercatat (%)' },
  { value: 'kesehatan__cakupan_balita_terlayani_pct', label: 'Cakupan Pelayanan Balita (%)' },
]

function getBadgeVariant(rawVal) {
  const val = String(rawVal || '').toUpperCase()
  if (
    val.includes('SANGAT MENONJOL') ||
    val.includes('SANGAT_MENONJOL') ||
    val.includes('PERLU DITINJAU') ||
    val.includes('MENONJOL') ||
    val.includes('R-')
  ) {
    return 'warning'
  }
  if (val.includes('C01') || val.includes('5/5') || val.includes('4/5') || val.includes('DIGUNAKAN')) {
    return 'info'
  }
  if (val.includes('C02') || val.includes('NORMAL') || val.includes('MONITORING')) {
    return 'success'
  }
  if (val.includes('PERLU PERHATIAN')) {
    return 'warning'
  }
  return 'neutral'
}

function FitMapBounds({ geojson, selectedKecamatan }) {
  const map = useMap()
  useEffect(() => {
    if (!map || !geojson?.features?.length) return
    try {
      map.invalidateSize()
      if (selectedKecamatan && selectedKecamatan !== 'SEMUA') {
        const target = geojson.features.find(
          (f) => String(f.properties?.name || '').toUpperCase() === selectedKecamatan.toUpperCase()
        )
        if (target) {
          const b = L.geoJSON(target).getBounds()
          if (b.isValid()) {
            map.fitBounds(b, { padding: [32, 32], maxZoom: 12 })
            return
          }
        }
      }
      const bAll = L.geoJSON(geojson).getBounds()
      if (bAll.isValid()) {
        map.fitBounds(bAll, { padding: [18, 18], maxZoom: 11 })
      }
    } catch {
      // ignore fitBounds error
    }
  }, [map, geojson, selectedKecamatan])
  return null
}

function getLayerColor(val, maxVal, layerKey = 'multisektor', bestRank = null) {
  if (layerKey === 'prioritas') {
    if (bestRank == null || !Number.isFinite(bestRank)) return '#cbd5e1'
    if (bestRank <= 10) return '#b91c1c'
    if (bestRank <= 20) return '#f59e0b'
    return '#fde68a'
  }
  if (layerKey === 'cluster') {
    if (val === null || val === undefined) return '#cbd5e1'
    return val >= 0.5 ? '#2563eb' : '#7c3aed'
  }
  if (val === null || val === undefined || !Number.isFinite(val) || maxVal <= 0) return '#cbd5e1'
  const ratio = Math.max(0, Math.min(1, val / maxVal))
  if (ratio >= 0.75) return '#1d4ed8'
  if (ratio >= 0.5) return '#3b82f6'
  if (ratio >= 0.25) return '#93c5fd'
  return '#dbeafe'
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
  const [selectedOpdFilter, setSelectedOpdFilter] = useState('SEMUA')
  const [selectedIndicator, setSelectedIndicator] = useState('ekonomi__pendapatan_indikator_rp')
  const [p1CorrFilter, setP1CorrFilter] = useState('ALL')
  const [p1MatrixMetric, setP1MatrixMetric] = useState('spearman')
  const [selectedP6Mode, setSelectedP6Mode] = useState('BY_KELURAHAN')
  const [selectedNeedCategory, setSelectedNeedCategory] = useState('SEMUA')
  const [selectedAttentionTier, setSelectedAttentionTier] = useState('SEMUA')
  const [temporalStartYear, setTemporalStartYear] = useState('2025')
  const [temporalEndYear, setTemporalEndYear] = useState('2026')
  const [temporalSector, setTemporalSector] = useState('multisektor')
  const [selectedMapLayer, setSelectedMapLayer] = useState('multisektor')
  const [showMapLayerMenu, setShowMapLayerMenu] = useState(false)
  const [sortBy, setSortBy] = useState(() => getDefaultSortForQuestion('P1', '2026'))
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false)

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
    placeholderData: (previousData) => previousData,
    staleTime: 60000,
    retry: false,
    refetchOnWindowFocus: false,
  })

  const { data: geojsonData } = useQuery({
    queryKey: ['kecamatanGeoJson'],
    queryFn: () => geoApi.getKecamatanGeoJson(),
    staleTime: 300000,
    enabled: selectedQuestionId === 'P12',
  })

  const isAnalyzing = isLoading || isFetching
  const kelurahanDetail = useMemo(
    () => data?.kelurahan_detail || [],
    [data?.kelurahan_detail]
  )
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

  const opdOptions = useMemo(() => {
    const list = activeQuestion?.secondary_chart?.opd_list || []
    if (list.length) return list
    return Array.from(new Set(situahRekomendasi.map((r) => r.unit_koordinasi_usulan).filter(Boolean))).sort()
  }, [activeQuestion, situahRekomendasi])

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
        selectedOpd: selectedOpdFilter,
        selectedIndicator,
        selectedP6Mode,
        selectedNeedCategory,
        selectedAttentionTier,
        temporalStartYear,
        temporalEndYear,
        temporalSector,
        kelurahanDetail,
        activeQuestion,
      }),
    [
      selectedQuestionId,
      activeSortBy,
      selectedYear,
      selectedKecamatan,
      selectedKelurahan,
      selectedClusterFilter,
      selectedRuleFilter,
      selectedOpdFilter,
      selectedIndicator,
      selectedP6Mode,
      selectedNeedCategory,
      selectedAttentionTier,
      temporalStartYear,
      temporalEndYear,
      temporalSector,
      kelurahanDetail,
      activeQuestion,
    ]
  )

  const hasSubFilter =
    selectedKecamatan !== 'SEMUA' ||
    selectedKelurahan !== 'SEMUA' ||
    selectedClusterFilter !== 'SEMUA' ||
    selectedRuleFilter !== 'SEMUA' ||
    selectedOpdFilter !== 'SEMUA' ||
    selectedNeedCategory !== 'SEMUA' ||
    selectedAttentionTier !== 'SEMUA'

  // Dynamic 4 Summary Cards reflecting active question AND active Kecamatan / Kelurahan / sub-filters
  const fourMetrics = useMemo(() => {
    const baseCards = activeQuestion?.summary_cards ? activeQuestion.summary_cards.slice(0, 4) : []
    if (!hasSubFilter || !activeQuestion) return baseCards

    const filteredKel = kelurahanDetail.filter(
      (k) =>
        (selectedKecamatan === 'SEMUA' ||
          String(k.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
        (selectedKelurahan === 'SEMUA' || String(k.kode_wilayah) === selectedKelurahan) &&
        (selectedClusterFilter === 'SEMUA' || k.kode_cluster === selectedClusterFilter)
    )
    const scopeLabel =
      selectedKelurahan !== 'SEMUA'
        ? filteredKel[0]?.nama_wilayah || selectedKelurahan
        : selectedKecamatan !== 'SEMUA'
        ? selectedKecamatan
        : 'Filter Aktif'

    if (!filteredKel.length) return baseCards

    const avgMult =
      filteredKel.reduce((s, r) => s + Number(r.skor_kebutuhan_multisektor || 0), 0) / filteredKel.length
    const topByRank = [...filteredKel].sort(
      (a, b) => Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
    )[0]
    const totalRek = filteredKel.reduce((s, r) => s + Number(r.jumlah_rekomendasi || 0), 0)
    const c01N = filteredKel.filter((r) => r.kode_cluster === 'C01').length
    const c02N = filteredKel.filter((r) => r.kode_cluster === 'C02').length

    if (selectedQuestionId === 'P1') {
      const indLbl = INDICATOR_OPTIONS.find((i) => i.value === selectedIndicator)?.label || selectedIndicator
      const avgInd =
        filteredKel.reduce((s, r) => s + Number(r[selectedIndicator] || 0), 0) / filteredKel.length
      return [
        {
          label: `Cakupan (${scopeLabel})`,
          value: `${filteredKel.length} / 36 kelurahan`,
          note: 'Sub-wilayah aktif',
        },
        {
          label: 'Rata Indikator Terpilih',
          value: formatValue(avgInd),
          note: indLbl,
        },
        {
          label: 'Skor Ekonomi Rata-Rata',
          value: formatValue(
            filteredKel.reduce((s, r) => s + Number(r.skor_kebutuhan_ekonomi || 0), 0) / filteredKel.length
          ),
          note: 'Kebutuhan sektor ekonomi wilayah terpilih',
        },
        baseCards[1] || {
          label: 'Kaitan Terbesar (Kota)',
          value: 'Pendapatan per kapita',
          note: 'Referensi 2023–2025',
        },
      ]
    }

    if (selectedQuestionId === 'P2') {
      const rows25 = (wilayahView.rows || []).filter((r) => r.error_absolut_pp != null)
      const maeSub = rows25.length
        ? rows25.reduce((s, r) => s + Number(r.error_absolut_pp || 0), 0) / rows25.length
        : null
      const maxErrRow = rows25.length
        ? [...rows25].sort((a, b) => Number(b.error_absolut_pp || 0) - Number(a.error_absolut_pp || 0))[0]
        : null
      return [
        { label: `Cakupan (${scopeLabel})`, value: `${rows25.length} kelurahan`, note: 'Evaluasi 2025' },
        {
          label: 'MAE Sub-Wilayah (2025)',
          value: maeSub != null ? `${maeSub.toFixed(4)} pp` : '-',
          note: 'Mean Change Baseline',
        },
        {
          label: 'Error Terbesar',
          value: maxErrRow ? maxErrRow.nama_wilayah : '-',
          note: maxErrRow ? `${Number(maxErrRow.error_absolut_pp).toFixed(4)} pp` : '-',
        },
        baseCards[3] || { label: 'Estimasi 2026', value: 'Belum tersedia', note: 'Target ditahan' },
      ]
    }

    if (selectedQuestionId === 'P8') {
      const fRows = wilayahView.rows || []
      const nMenonjol = fRows.filter((r) => String(r.tingkat_perhatian).toLowerCase().includes('menonjol')).length
      return [
        { label: `Usulan (${scopeLabel})`, value: `${fRows.length} usulan`, note: 'Sesuai filter aktif' },
        { label: 'Menonjol / Sangat Menonjol', value: `${nMenonjol}`, note: 'Skor kebutuhan ≥ 1,0' },
        {
          label: 'Skor Tertinggi',
          value: fRows[0] ? formatValue(fRows[0].skor_kebutuhan) : '-',
          note: fRows[0]?.nama_indikator || '-',
        },
        { label: 'Unit Koordinasi', value: selectedOpdFilter === 'SEMUA' ? `${opdOptions.length} OPD` : selectedOpdFilter, note: 'Filter OPD' },
      ]
    }

    return [
      {
        label: `Wilayah (${scopeLabel})`,
        value: `${filteredKel.length} / 36 kelurahan`,
        note: `Cluster C01: ${c01N} · C02: ${c02N}`,
      },
      {
        label: 'Prioritas Tertinggi (Filter)',
        value: topByRank ? `#${topByRank.peringkat_topsis} ${topByRank.nama_wilayah}` : '-',
        note: topByRank ? `Preferensi ${Number(topByRank.nilai_preferensi).toFixed(4)} · ${topByRank.sektor_dominan}` : '-',
      },
      {
        label: 'Rata Skor Multisektor',
        value: avgMult.toFixed(4),
        note: 'Gabungan 4 sektor wilayah terpilih',
      },
      {
        label: 'Total Usulan Program',
        value: `${totalRek} usulan`,
        note: `Pada ${filteredKel.length} kelurahan terpilih`,
      },
    ]
  }, [
    activeQuestion,
    hasSubFilter,
    kelurahanDetail,
    selectedKecamatan,
    selectedKelurahan,
    selectedClusterFilter,
    selectedQuestionId,
    selectedIndicator,
    wilayahView.rows,
    selectedOpdFilter,
    opdOptions.length,
  ])

  // Aggregate kelurahan stats by Kecamatan for P12 Leaflet polygon coloring
  const kecStatsMap = useMemo(() => {
    const map = {}
    kelurahanDetail.forEach((k) => {
      const kecKey = String(k.kecamatan || '').toUpperCase()
      if (!kecKey) return
      if (!map[kecKey]) {
        map[kecKey] = {
          kecamatan: kecKey,
          count: 0,
          penduduk: 0,
          rekomendasi: 0,
          peninjauan: 0,
          c01: 0,
          multisektor_sum: 0,
          pendidikan_sum: 0,
          kesehatan_sum: 0,
          ekonomi_sum: 0,
          sosial_sum: 0,
          kemiskinan_sum: 0,
          kemiskinan_cnt: 0,
          estimasi_sum: 0,
          estimasi_cnt: 0,
          best_topsis: 99,
          top_kel: '-',
        }
      }
      const m = map[kecKey]
      m.count += 1
      m.penduduk += Number(k.penduduk_kandidat || 0)
      m.rekomendasi += Number(k.jumlah_rekomendasi || 0)
      if (k.perlu_tinjau_profil) m.peninjauan += 1
      if (k.kode_cluster === 'C01') m.c01 += 1
      m.multisektor_sum += Number(k.skor_kebutuhan_multisektor || 0)
      m.pendidikan_sum += Number(k.skor_kebutuhan_pendidikan || 0)
      m.kesehatan_sum += Number(k.skor_kebutuhan_kesehatan || 0)
      m.ekonomi_sum += Number(k.skor_kebutuhan_ekonomi || 0)
      m.sosial_sum += Number(k.skor_kebutuhan_sosial || 0)
      if (k.rasio_kemiskinan_aktual_pct != null) {
        m.kemiskinan_sum += Number(k.rasio_kemiskinan_aktual_pct)
        m.kemiskinan_cnt += 1
      }
      if (k.estimasi_kemiskinan_pct != null) {
        m.estimasi_sum += Number(k.estimasi_kemiskinan_pct)
        m.estimasi_cnt += 1
      }
      if (Number(k.peringkat_topsis || 99) < m.best_topsis) {
        m.best_topsis = Number(k.peringkat_topsis || 99)
        m.top_kel = `#${m.best_topsis} ${k.nama_wilayah}`
      }
    })
    return map
  }, [kelurahanDetail])

  const getLayerMetricForKec = useCallback(
    (kecName, layer) => {
      const s = kecStatsMap[String(kecName || '').toUpperCase()]
      if (!s || !s.count) return null
      if (layer === 'penduduk') return s.penduduk
      if (layer === 'kemiskinan') return s.kemiskinan_cnt ? s.kemiskinan_sum / s.kemiskinan_cnt : null
      if (layer === 'estimasi_kemiskinan') return s.estimasi_cnt ? s.estimasi_sum / s.estimasi_cnt : null
      if (layer === 'cluster') return s.c01 / s.count
      if (layer === 'pendidikan') return s.pendidikan_sum / s.count
      if (layer === 'kesehatan') return s.kesehatan_sum / s.count
      if (layer === 'ekonomi') return s.ekonomi_sum / s.count
      if (layer === 'sosial') return s.sosial_sum / s.count
      if (layer === 'prioritas') return Math.max(0, 37 - s.best_topsis)
      if (layer === 'rekomendasi') return s.rekomendasi
      if (layer === 'peninjauan') return s.peninjauan
      return s.multisektor_sum / s.count
    },
    [kecStatsMap]
  )

  const maxLayerVal = useMemo(() => {
    const vals = Object.keys(kecStatsMap)
      .map((k) => getLayerMetricForKec(k, selectedMapLayer))
      .filter((v) => v != null && Number.isFinite(v))
    return vals.length ? Math.max(...vals) : 1
  }, [kecStatsMap, selectedMapLayer, getLayerMetricForKec])

  const handleQuestionChange = (nextQId) => {
    setSelectedQuestionId(nextQId)
    setSortBy(getDefaultSortForQuestion(nextQId, selectedYear))
    setShowTechnicalDetails(false)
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
    setSelectedOpdFilter('SEMUA')
    setSelectedIndicator('ekonomi__pendapatan_indikator_rp')
    setP1CorrFilter('ALL')
    setP1MatrixMetric('spearman')
    setSelectedP6Mode('BY_KELURAHAN')
    setSelectedNeedCategory('SEMUA')
    setSelectedAttentionTier('SEMUA')
    setSelectedMapLayer('multisektor')
    setSortBy(getDefaultSortForQuestion(selectedQuestionId, selectedYear))
  }

  const handleManualProcess = async () => {
    try {
      const fresh = await analysisApi.getOverview({
        tahun: selectedYear,
        skenario_bobot: selectedSkenario,
        refresh: 1,
      })
      queryClient.setQueryData(['analysisOverview', selectedYear, selectedSkenario], fresh)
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
        message: 'Grafik belum tersedia untuk diunduh (gunakan mode grafik).',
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
    return formatValue(rawVal)
  }

  // Deterministic chart key so Chart.js always cleanly re-renders on ANY filter switch or switch-back
  const chartInstanceKey = `${selectedQuestionId}-${selectedYear}-${selectedSkenario}-${selectedKecamatan}-${selectedKelurahan}-${activeSortBy}-${selectedIndicator}-${selectedClusterFilter}-${selectedRuleFilter}-${selectedOpdFilter}-${selectedP6Mode}-${selectedNeedCategory}-${selectedAttentionTier}-${temporalStartYear}-${temporalEndYear}-${temporalSector}`

  // Render primary top-right chart tailored per question AND responding dynamically to ALL filters
  const renderPrimaryChart = () => {
    if (!activeQuestion) return null

    // P1: Kaitan Multisektor -> Grafik kanan atas selalu per sektor (4 sektor korelasi Spearman/Pearson, atau skor 4 sektor saat wilayah difilter)
    if (selectedQuestionId === 'P1') {
      if (selectedKecamatan !== 'SEMUA' || selectedKelurahan !== 'SEMUA') {
        const filteredKel = kelurahanDetail.filter(
          (k) =>
            (selectedKecamatan === 'SEMUA' ||
              String(k.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
            (selectedKelurahan === 'SEMUA' || String(k.kode_wilayah) === selectedKelurahan)
        )
        const avgSek = (field) =>
          filteredKel.length
            ? Number((filteredKel.reduce((s, r) => s + Number(r[field] || 0), 0) / filteredKel.length).toFixed(4))
            : 0
        return (
          <div className="h-[270px]">
            <Bar
              key={chartInstanceKey}
              ref={chartRef}
              data={{
                labels: ['Pendidikan', 'Kesehatan', 'Ekonomi', 'Sosial'],
                datasets: [
                  {
                    id: 'p1-sek-filtered',
                    label: `Rata-Rata Skor Kebutuhan per Sektor (${selectedKecamatan !== 'SEMUA' ? selectedKecamatan : filteredKel[0]?.nama_wilayah || 'Terpilih'})`,
                    data: [
                      avgSek('skor_kebutuhan_pendidikan'),
                      avgSek('skor_kebutuhan_kesehatan'),
                      avgSek('skor_kebutuhan_ekonomi'),
                      avgSek('skor_kebutuhan_sosial'),
                    ],
                    backgroundColor: ['#2563eb', '#10b981', '#f59e0b', '#ef4444'],
                    borderRadius: 4,
                  },
                ],
              }}
              options={{
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
                scales: { x: { beginAtZero: true }, y: { ticks: { font: { size: 11 } } } },
              }}
            />
          </div>
        )
      }
      const sectorRows = activeQuestion.secondary_chart?.sector_rows || []
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: sectorRows.map((r) => r.sektor),
              datasets: [
                {
                  id: 'spearman-sektor',
                  label: 'Spearman (ρ)',
                  data: sectorRows.map((r) => Number(r.spearman_rho || 0)),
                  backgroundColor: '#2563eb',
                  borderRadius: 4,
                },
                {
                  id: 'pearson-sektor',
                  label: 'Pearson (r)',
                  data: sectorRows.map((r) => Number(r.pearson_r || 0)),
                  backgroundColor: '#64748b',
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: {
                legend: { position: 'top', labels: { boxWidth: 10, font: { size: 11 } } },
              },
              scales: {
                x: { title: { display: true, text: 'Koefisien Korelasi per Sektor (2023–2025)', font: { size: 10 } } },
                y: { ticks: { font: { size: 11 } } },
              },
            }}
          />
        </div>
      )
    }

    // P2: Model comparison when SEMUA; or kelurahan Error/Estimasi comparison when Kecamatan/Kelurahan filtered
    if (selectedQuestionId === 'P2') {
      if (selectedKecamatan !== 'SEMUA' || selectedKelurahan !== 'SEMUA') {
        const rows = (wilayahView.rows || []).slice(0, 12)
        return (
          <div className="h-[270px]">
            <Bar
              key={chartInstanceKey}
              ref={chartRef}
              data={{
                labels: rows.map((r) => r.nama_wilayah),
                datasets: [
                  {
                    id: 'akt-25',
                    label: 'Aktual 2025 (%)',
                    data: rows.map((r) => Number(r.aktual_2025_pct ?? 0)),
                    backgroundColor: '#0f766e',
                    borderRadius: 4,
                  },
                  {
                    id: 'est-25',
                    label: 'Estimasi 2025 (%)',
                    data: rows.map((r) => Number(r.estimasi_2025_pct ?? 0)),
                    backgroundColor: '#2563eb',
                    borderRadius: 4,
                  },
                ],
              }}
              options={{
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
                scales: { y: { ticks: { font: { size: 10 } } } },
              }}
            />
          </div>
        )
      }
    }

    // P3: Interactive PCA Scatter Plot (PC1 vs PC2) filtered by Kecamatan & Cluster & highlighting selectedKelurahan
    if (selectedQuestionId === 'P3') {
      const pts = (activeQuestion.secondary_chart?.pca_points || []).filter(
        (r) =>
          (selectedKecamatan === 'SEMUA' ||
            String(r.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
          (selectedClusterFilter === 'SEMUA' || r.kode_cluster === selectedClusterFilter)
      )
      const c01 = pts
        .filter((p) => p.kode_cluster === 'C01')
        .map((p) => ({ x: p.PC1, y: p.PC2, meta: p }))
      const c02 = pts
        .filter((p) => p.kode_cluster === 'C02')
        .map((p) => ({ x: p.PC1, y: p.PC2, meta: p }))

      return (
        <div className="h-[270px]">
          <Scatter
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              datasets: [
                {
                  id: 'pca-c01',
                  label: `Kelompok C01 (${c01.length})`,
                  data: c01,
                  backgroundColor: '#2563eb',
                  pointRadius: c01.map((p) =>
                    selectedKelurahan !== 'SEMUA' && p.meta.kode_wilayah === selectedKelurahan ? 10 : 6
                  ),
                  pointHoverRadius: 9,
                },
                {
                  id: 'pca-c02',
                  label: `Kelompok C02 (${c02.length})`,
                  data: c02,
                  backgroundColor: '#7c3aed',
                  pointRadius: c02.map((p) =>
                    selectedKelurahan !== 'SEMUA' && p.meta.kode_wilayah === selectedKelurahan ? 10 : 6
                  ),
                  pointHoverRadius: 9,
                },
              ],
            }}
            options={{
              responsive: true,
              maintainAspectRatio: false,
              onClick: (_evt, elements) => {
                if (!elements?.length) return
                const { datasetIndex, index } = elements[0]
                const clicked = datasetIndex === 0 ? c01[index]?.meta : c02[index]?.meta
                if (clicked?.kode_wilayah) {
                  setSelectedKelurahan(clicked.kode_wilayah)
                }
              },
              plugins: {
                legend: { position: 'top', labels: { boxWidth: 10, font: { size: 11 } } },
                tooltip: {
                  callbacks: {
                    label: (ctx) => {
                      const m = ctx.raw?.meta
                      if (!m) return ''
                      return `${m.nama_wilayah} (${m.kode_cluster}) · Dominan: ${m.sektor_dominan} · ${m.status_peninjauan}`
                    },
                  },
                },
              },
              scales: {
                x: { title: { display: true, text: 'Komponen Utama 1 (PC1)', font: { size: 11 } } },
                y: { title: { display: true, text: 'Komponen Utama 2 (PC2)', font: { size: 11 } } },
              },
            }}
          />
        </div>
      )
    }

    // P4: Cluster profiling chart dynamically reactive to Kecamatan/Cluster filters
    if (selectedQuestionId === 'P4' && hasSubFilter) {
      const fRows = wilayahView.rows || []
      const avgOf = (arr, field) =>
        arr.length ? Number((arr.reduce((s, r) => s + Number(r[field] || 0), 0) / arr.length).toFixed(4)) : 0
      const rC1 = fRows.filter((r) => r.kode_cluster === 'C01')
      const rC2 = fRows.filter((r) => r.kode_cluster === 'C02')
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: ['Pendidikan', 'Kesehatan', 'Ekonomi', 'Sosial'],
              datasets: [
                {
                  id: 'p4-c01',
                  label: `C01 Terfilter (${rC1.length} kel)`,
                  data: [
                    avgOf(rC1, 'skor_kebutuhan_pendidikan'),
                    avgOf(rC1, 'skor_kebutuhan_kesehatan'),
                    avgOf(rC1, 'skor_kebutuhan_ekonomi'),
                    avgOf(rC1, 'skor_kebutuhan_sosial'),
                  ],
                  backgroundColor: '#2563eb',
                  borderRadius: 4,
                },
                {
                  id: 'p4-c02',
                  label: `C02 Terfilter (${rC2.length} kel)`,
                  data: [
                    avgOf(rC2, 'skor_kebutuhan_pendidikan'),
                    avgOf(rC2, 'skor_kebutuhan_kesehatan'),
                    avgOf(rC2, 'skor_kebutuhan_ekonomi'),
                    avgOf(rC2, 'skor_kebutuhan_sosial'),
                  ],
                  backgroundColor: '#7c3aed',
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: { y: { beginAtZero: true } },
            }}
          />
        </div>
      )
    }

    // P5: Dynamic top-12 bar chart based on active sector sort & territory filter
    if (selectedQuestionId === 'P5') {
      const key =
        activeSortBy === 'pendidikan_desc'
          ? 'pendidikan'
          : activeSortBy === 'kesehatan_desc'
          ? 'kesehatan'
          : activeSortBy === 'ekonomi_desc'
          ? 'ekonomi'
          : activeSortBy === 'sosial_desc'
          ? 'sosial'
          : 'multisektor'
      const rows = (wilayahView.rows || []).slice(0, 12)
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: rows.map((r) => r.nama_wilayah),
              datasets: [
                {
                  id: 'p5-bar',
                  label: `Skor Kebutuhan (${key.toUpperCase()})`,
                  data: rows.map((r) => Number(r[key] ?? 0)),
                  backgroundColor: rows.map((r) =>
                    Number(r[key] ?? 0) >= 1.0
                      ? '#dc2626'
                      : Number(r[key] ?? 0) >= 0.5
                      ? '#2563eb'
                      : '#94a3b8'
                  ),
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: {
                x: { beginAtZero: true },
                y: { ticks: { font: { size: 10 } } },
              },
            }}
          />
        </div>
      )
    }

    // P6: Dynamic horizontal bar chart reflecting selected kelurahan or selected indicator
    if (selectedQuestionId === 'P6') {
      const rows = (wilayahView.rows || []).slice(0, 12)
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: rows.map((r) =>
                selectedP6Mode === 'BY_INDICATOR'
                  ? r.nama_wilayah
                  : selectedKelurahan !== 'SEMUA'
                  ? r.nama_indikator
                  : `${r.nama_wilayah} · ${r.nama_indikator}`
              ),
              datasets: [
                {
                  id: 'p6-bar',
                  label: 'Skor Kebutuhan Indikator',
                  data: rows.map((r) => Number(r.skor_kebutuhan ?? 0)),
                  backgroundColor: rows.map((r) =>
                    Number(r.skor_kebutuhan ?? 0) >= 1.0
                      ? '#dc2626'
                      : Number(r.skor_kebutuhan ?? 0) >= 0.5
                      ? '#f59e0b'
                      : '#94a3b8'
                  ),
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { display: false } },
              scales: {
                x: { beginAtZero: true, title: { display: true, text: 'Skor Kebutuhan (Ambang 0,5)', font: { size: 11 } } },
                y: { ticks: { font: { size: 10 } } },
              },
            }}
          />
        </div>
      )
    }

    // P7: Rule frequency across city OR filtered kelurahan recommendation count when filtered
    if (selectedQuestionId === 'P7' && hasSubFilter) {
      const countsMap = new Map()
      ;(wilayahView.rows || []).forEach((r) => {
        countsMap.set(r.nama_wilayah, (countsMap.get(r.nama_wilayah) || 0) + 1)
      })
      const labels = Array.from(countsMap.keys()).slice(0, 12)
      const vals = labels.map((l) => countsMap.get(l) || 0)
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels,
              datasets: [
                {
                  id: 'p7-kel-rek',
                  label: 'Jumlah Usulan Program',
                  data: vals,
                  backgroundColor: '#0d9488',
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: { x: { beginAtZero: true }, y: { ticks: { font: { size: 10 } } } },
            }}
          />
        </div>
      )
    }

    // P8: Dynamically compute Perlu Perhatian / Menonjol / Sangat Menonjol from filtered rows
    if (selectedQuestionId === 'P8') {
      const rows = wilayahView.rows || []
      const cPerlu = rows.filter((r) => String(r.tingkat_perhatian).toLowerCase().includes('perlu')).length
      const cMen = rows.filter(
        (r) =>
          String(r.tingkat_perhatian).toLowerCase().includes('menonjol') &&
          !String(r.tingkat_perhatian).toLowerCase().includes('sangat')
      ).length
      const cSgt = rows.filter((r) => String(r.tingkat_perhatian).toLowerCase().includes('sangat')).length
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: ['Perlu perhatian (0,5–<1)', 'Menonjol (1–<2)', 'Sangat menonjol (≥2)'],
              datasets: [
                {
                  id: 'p8-tiers',
                  label: `Jumlah Usulan (${rows.length})`,
                  data: [cPerlu, cMen, cSgt],
                  backgroundColor: ['#f59e0b', '#ef4444', '#991b1b'],
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: { y: { beginAtZero: true } },
            }}
          />
        </div>
      )
    }

    // P9: Dynamically reflect filtered Kecamatan/Kelurahan TOPSIS bars
    if (selectedQuestionId === 'P9') {
      const rows = (wilayahView.rows || []).slice(0, 10)
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: rows.map((r) => `#${r.peringkat_topsis} ${r.nama_wilayah} (${r.sektor_dominan})`),
              datasets: [
                {
                  id: 'p9-topsis',
                  label: `Nilai Preferensi TOPSIS (${selectedSkenario})`,
                  data: rows.map((r) => Number(r.nilai_preferensi ?? 0)),
                  backgroundColor: '#2563eb',
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: { x: { beginAtZero: true }, y: { ticks: { font: { size: 10 } } } },
            }}
          />
        </div>
      )
    }

    // P10: Filtered kelurahan Delta Rank or retention chart
    if (selectedQuestionId === 'P10' && hasSubFilter) {
      const rows = (wilayahView.rows || []).slice(0, 12)
      return (
        <div className="h-[270px]">
          <Bar
            key={chartInstanceKey}
            ref={chartRef}
            data={{
              labels: rows.map((r) => r.nama_wilayah),
              datasets: [
                {
                  id: 'p10-setara',
                  label: 'Rank Bobot Setara',
                  data: rows.map((r) => Number(r.rank_setara ?? 0)),
                  backgroundColor: '#94a3b8',
                  borderRadius: 4,
                },
                {
                  id: 'p10-akt',
                  label: `Rank ${selectedSkenario}`,
                  data: rows.map((r) => Number(r.rank_skenario ?? 0)),
                  backgroundColor: '#7c3aed',
                  borderRadius: 4,
                },
              ],
            }}
            options={{
              indexAxis: 'y',
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { position: 'top', labels: { font: { size: 11 } } } },
              scales: { x: { beginAtZero: true }, y: { ticks: { font: { size: 10 } } } },
            }}
          />
        </div>
      )
    }

    // P11: Line chart 2023-2026 across 4 sectors dynamically computed for filtered Kecamatan/Kelurahan
    if (selectedQuestionId === 'P11') {
      const matrix = activeQuestion.secondary_chart?.temporal_matrix || {}
      const yrKeys = Object.keys(matrix).sort()
      if (hasSubFilter && yrKeys.length) {
        const seriesFor = (field) =>
          yrKeys.map((yk) => {
            const vals = Object.values(matrix[yk] || {})
              .filter(
                (r) =>
                  (selectedKecamatan === 'SEMUA' ||
                    String(r.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
                  (selectedKelurahan === 'SEMUA' || String(r.kode_wilayah) === selectedKelurahan)
              )
              .map((r) => Number(r[field] || 0))
            return vals.length ? Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(4)) : 0
          })
        return (
          <div className="h-[270px]">
            <Line
              key={chartInstanceKey}
              ref={chartRef}
              data={{
                labels: [...yrKeys],
                datasets: [
                  { id: 't-pend', label: 'Pendidikan', data: seriesFor('pendidikan'), borderColor: '#2563eb', backgroundColor: '#2563eb', tension: 0.25, pointRadius: 4 },
                  { id: 't-kes', label: 'Kesehatan', data: seriesFor('kesehatan'), borderColor: '#10b981', backgroundColor: '#10b981', tension: 0.25, pointRadius: 4 },
                  { id: 't-ekon', label: 'Ekonomi', data: seriesFor('ekonomi'), borderColor: '#f59e0b', backgroundColor: '#f59e0b', tension: 0.25, pointRadius: 4 },
                  { id: 't-sos', label: 'Sosial', data: seriesFor('sosial'), borderColor: '#ef4444', backgroundColor: '#ef4444', tension: 0.25, pointRadius: 4 },
                ],
              }}
              options={{
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
                scales: { y: { beginAtZero: true } },
              }}
            />
          </div>
        )
      }

      const ch = activeQuestion.chart
      if (ch?.type === 'line') {
        return (
          <div className="h-[270px]">
            <Line
              key={chartInstanceKey}
              ref={chartRef}
              data={{
                labels: [...(ch.labels || [])],
                datasets: (ch.datasets || []).map((ds, i) => ({
                  id: `p11-ds-${i}`,
                  label: ds.label,
                  data: [...(ds.data || [])],
                  borderColor: ds.color,
                  backgroundColor: ds.color,
                  tension: 0.25,
                  pointRadius: 4,
                })),
              }}
              options={{
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
                scales: {
                  y: { beginAtZero: true, title: { display: true, text: 'Rata-Rata Skor Kebutuhan', font: { size: 11 } } },
                },
              }}
            />
          </div>
        )
      }
    }

    // Default Bar / Horizontal Bar from activeQuestion.chart (with cloned arrays + key)
    const ch = activeQuestion.chart
    if (!ch || !(ch.labels || []).length) return null
    return (
      <div className="h-[270px]">
        <Bar
          key={chartInstanceKey}
          ref={chartRef}
          data={{
            labels: [...ch.labels],
            datasets: (ch.datasets || []).map((ds, i) => ({
              id: `def-ds-${i}`,
              label: ds.label,
              data: [...(ds.data || [])],
              backgroundColor: ds.colors ? [...ds.colors] : ds.color || '#2563eb',
              borderRadius: 4,
            })),
          }}
          options={{
            indexAxis: ch.horizontal ? 'y' : 'x',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: {
                display: (ch.datasets || []).length > 1,
                position: 'top',
                labels: { boxWidth: 10, font: { size: 11 } },
              },
            },
            scales: ch.horizontal
              ? { y: { ticks: { font: { size: 10 } } } }
              : { y: { beginAtZero: true } },
          }}
        />
      </div>
    )
  }

  const errorMessage =
    error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    'Terjadi kesalahan ketika mengambil data analisis.'

  const activeSortLabel = sortOptions.find((o) => o.value === activeSortBy)?.label || '-'

  const p1ScatterPoints = useMemo(() => {
    const pts = activeQuestion?.secondary_chart?.scatter_by_feat?.[selectedIndicator] || []
    return pts
      .filter((p) => p.rasio_kemiskinan_pct != null)
      .filter(
        (p) =>
          (selectedKecamatan === 'SEMUA' ||
            String(p.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
          (selectedKelurahan === 'SEMUA' || String(p.kode_wilayah) === selectedKelurahan)
      )
      .map((p) => ({
        x: p.nilai_indikator,
        y: p.rasio_kemiskinan_pct,
        nama: p.nama_wilayah,
      }))
  }, [activeQuestion, selectedIndicator, selectedKecamatan, selectedKelurahan])

  const p2ScatterPoints = useMemo(() => {
    const pts = activeQuestion?.secondary_chart?.scatter_aktual_estimasi || []
    return pts
      .filter(
        (p) =>
          (selectedKecamatan === 'SEMUA' ||
            String(p.kecamatan).toUpperCase() === selectedKecamatan.toUpperCase()) &&
          (selectedKelurahan === 'SEMUA' || String(p.kode_wilayah) === selectedKelurahan)
      )
      .map((p) => ({
        x: p.x,
        y: p.y,
        nama: p.nama_wilayah,
        err: p.error_pp,
      }))
  }, [activeQuestion, selectedKecamatan, selectedKelurahan])

  return (
    <div className="space-y-6">
      {/* PAGE HEADER */}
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
            {isFetching && data?.success && (
              <Badge variant="warning" size="xs">Memperbarui...</Badge>
            )}
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Data &rarr; Informasi &rarr; Insight &rarr; Prioritas &rarr; Rekomendasi Kebijakan (Simulasi Teknis Multisektor Kota Dumai).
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

      {isLoading && !data && (
        <div className="rounded-xl border border-gray-200 bg-white p-10 text-center">
          <RefreshCw className="w-7 h-7 animate-spin text-primary mx-auto mb-3" />
          <p className="text-sm font-semibold text-gray-700">
            Menjalankan pipeline model SITUAH dan perhitungan 12 pertanyaan...
          </p>
        </div>
      )}

      {isError && !data && (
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
          {/* 2-COLUMN WORKSPACE */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
            {/* LEFT: Filter Universal Wilayah, Tahun & Kontrol Khusus Pertanyaan */}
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
                  Pertanyaan Analitis (1–12)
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

              {/* P5: Keterangan kecil di bawah tabel */}
              {selectedQuestionId === 'P5' && (activeQuestion.secondary_chart?.thresholds || []).length > 0 && (
                <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-gray-100 text-[11px] text-gray-600">
                  <span className="font-semibold text-gray-700">Keterangan Tingkat Kebutuhan:</span>
                  {activeQuestion.secondary_chart.thresholds.map((t) => (
                    <span key={t.kategori} className="inline-flex items-center gap-1">
                      <Badge variant={getBadgeVariant(t.kategori)} size="xs">{t.kategori}</Badge>
                      <span>({t.rentang})</span>
                    </span>
                  ))}
                </div>
              )}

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
                    Skenario Bobot TOPSIS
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

              {/* P5: Keterangan kecil di bawah tabel */}
              {selectedQuestionId === 'P5' && (activeQuestion.secondary_chart?.thresholds || []).length > 0 && (
                <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-gray-100 text-[11px] text-gray-600">
                  <span className="font-semibold text-gray-700">Keterangan Tingkat Kebutuhan:</span>
                  {activeQuestion.secondary_chart.thresholds.map((t) => (
                    <span key={t.kategori} className="inline-flex items-center gap-1">
                      <Badge variant={getBadgeVariant(t.kategori)} size="xs">{t.kategori}</Badge>
                      <span>({t.rentang})</span>
                    </span>
                  ))}
                </div>
              )}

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

              {/* Question-specific extra controls */}
              {(selectedQuestionId === 'P1' || selectedQuestionId === 'P6') && (
                <div className="space-y-2">
                  {selectedQuestionId === 'P6' && (
                    <>
                      <div className="space-y-1">
                        <label htmlFor="select-p6-mode" className="block text-xs font-semibold text-gray-600">
                          Sudut Tampilan Indikator
                        </label>
                        <select
                          id="select-p6-mode"
                          value={selectedP6Mode}
                          onChange={(e) => setSelectedP6Mode(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                        >
                          <option value="BY_KELURAHAN">Seluruh Kelurahan &amp; Indikator</option>
                          <option value="BY_INDICATOR">Perbandingan 36 Kelurahan per 1 Indikator</option>
                        </select>
                      </div>
                      <div className="space-y-1">
                        <label htmlFor="select-need-category" className="block text-xs font-semibold text-gray-600">
                          Filter Kategori Kebutuhan
                        </label>
                        <select
                          id="select-need-category"
                          value={selectedNeedCategory}
                          onChange={(e) => setSelectedNeedCategory(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                        >
                          <option value="SEMUA">Semua Kategori</option>
                          <option value="Sangat menonjol">Sangat menonjol (≥ 2,0)</option>
                          <option value="Menonjol">Menonjol (1,0–&lt;2,0)</option>
                          <option value="Perlu perhatian">Perlu perhatian (0,5–&lt;1,0)</option>
                          <option value="Monitoring">Monitoring (&lt; 0,5)</option>
                          <option value="Tidak dinilai">Tidak dinilai (Kontekstual)</option>
                        </select>
                      </div>
                    </>
                  )}
                  {(selectedQuestionId === 'P1' || selectedP6Mode === 'BY_INDICATOR') && (
                    <div className="space-y-1">
                      <label htmlFor="select-indicator" className="block text-xs font-semibold text-gray-600">
                        Pilih Indikator Multisektor
                      </label>
                      <select
                        id="select-indicator"
                        value={selectedIndicator}
                        onChange={(e) => setSelectedIndicator(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                      >
                        {INDICATOR_OPTIONS.map((ind) => (
                          <option key={ind.value} value={ind.value}>
                            {ind.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>
              )}

              {(selectedQuestionId === 'P3' || selectedQuestionId === 'P4') && (
                <div className="space-y-1">
                  <label htmlFor="select-cluster-filter" className="block text-xs font-semibold text-gray-600">
                    Filter Kelompok Wilayah
                  </label>
                  <select
                    id="select-cluster-filter"
                    value={selectedClusterFilter}
                    onChange={(e) => setSelectedClusterFilter(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                  >
                    <option value="SEMUA">Semua Kelompok (C01 &amp; C02)</option>
                    <option value="C01">Hanya Kelompok C01</option>
                    <option value="C02">Hanya Kelompok C02</option>
                  </select>
                </div>
              )}

              {selectedQuestionId === 'P8' && (
                <div className="space-y-2">
                  <div className="space-y-1">
                    <label htmlFor="select-rule-filter" className="block text-xs font-semibold text-gray-600">
                      Filter Program Intervensi
                    </label>
                    <select
                      id="select-rule-filter"
                      value={selectedRuleFilter}
                      onChange={(e) => setSelectedRuleFilter(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                    >
                      <option value="SEMUA">Semua Program ({situahRekomendasi.length} usulan)</option>
                      {ruleOptions.map(([rid, rlabel]) => (
                        <option key={rid} value={rid}>
                          {rlabel}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="select-opd-filter" className="block text-xs font-semibold text-gray-600">
                      Instansi / Pihak Koordinasi
                    </label>
                    <select
                      id="select-opd-filter"
                      value={selectedOpdFilter}
                      onChange={(e) => setSelectedOpdFilter(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                    >
                      <option value="SEMUA">Semua Unit Koordinasi ({opdOptions.length})</option>
                      {opdOptions.map((opd) => (
                        <option key={opd} value={opd}>
                          {opd}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {selectedQuestionId === 'P11' && (
                <div className="grid grid-cols-3 gap-2">
                  <div className="space-y-1">
                    <label className="block text-[11px] font-semibold text-gray-600">Awal</label>
                    <select
                      value={temporalStartYear}
                      onChange={(e) => setTemporalStartYear(e.target.value)}
                      className="w-full px-2 py-1.5 rounded-lg border border-gray-300 text-xs bg-white"
                    >
                      {[2023, 2024, 2025, 2026].map((y) => (
                        <option key={y} value={String(y)}>{y}</option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="block text-[11px] font-semibold text-gray-600">Akhir</label>
                    <select
                      value={temporalEndYear}
                      onChange={(e) => setTemporalEndYear(e.target.value)}
                      className="w-full px-2 py-1.5 rounded-lg border border-gray-300 text-xs bg-white"
                    >
                      {[2023, 2024, 2025, 2026].map((y) => (
                        <option key={y} value={String(y)}>{y}</option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <label className="block text-[11px] font-semibold text-gray-600">Sektor</label>
                    <select
                      value={temporalSector}
                      onChange={(e) => setTemporalSector(e.target.value)}
                      className="w-full px-2 py-1.5 rounded-lg border border-gray-300 text-xs bg-white"
                    >
                      <option value="multisektor">Multisektor</option>
                      <option value="pendidikan">Pendidikan</option>
                      <option value="kesehatan">Kesehatan</option>
                      <option value="ekonomi">Ekonomi</option>
                      <option value="sosial">Sosial</option>
                    </select>
                  </div>
                </div>
              )}

              {selectedQuestionId === 'P12' && (
                <div className="space-y-1">
                  <label htmlFor="select-map-layer" className="block text-xs font-semibold text-gray-600">
                    Layer Peta Tematik (12 Layer)
                  </label>
                  <select
                    id="select-map-layer"
                    value={selectedMapLayer}
                    onChange={(e) => {
                      const lyr = e.target.value
                      setSelectedMapLayer(lyr)
                      const meta = MAP_LAYER_OPTIONS.find((m) => m.key === lyr)
                      if (meta?.sortBy) setSortBy(meta.sortBy)
                    }}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                  >
                    {MAP_LAYER_OPTIONS.map((m) => (
                      <option key={m.key} value={m.key}>
                        {m.label}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="px-3 py-2.5 rounded-lg border border-blue-100 bg-blue-50/60 text-[11px] text-gray-700 space-y-0.5">
                <p className="font-semibold text-primary">
                  {activeQuestion?.nomor || 1}. {activeQuestion?.judul} · {selectedYear} ·{' '}
                  {selectedKecamatan === 'SEMUA' ? 'Semua kecamatan' : selectedKecamatan}
                </p>
                <p className="text-gray-600">Pengurutan aktif: {activeSortLabel}</p>
              </div>

              <Button
                variant="primary"
                size="md"
                onClick={handleManualProcess}
                disabled={isAnalyzing}
                className="w-full text-xs font-bold py-2.5"
              >
                {isAnalyzing ? 'Memproses Analisis...' : 'Perbarui Analisis'}
              </Button>
            </div>

            {/* RIGHT: Visualisasi Utama + 4 Kartu Ringkasan */}
            <div className="lg:col-span-8 space-y-4">
              <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between gap-3 mb-4">
                  <div>
                    <h2 className="text-sm font-bold text-gray-900">
                      {selectedQuestionId === 'P12'
                        ? `Peta Tematik Kota Dumai — ${MAP_LAYER_OPTIONS.find((m) => m.key === selectedMapLayer)?.label || selectedMapLayer}`
                        : selectedQuestionId === 'P1' && selectedKecamatan === 'SEMUA' && selectedKelurahan === 'SEMUA'
                        ? 'Korelasi Skor Kebutuhan per Sektor vs Kemiskinan (2023–2025)'
                        : selectedQuestionId === 'P1'
                        ? `Skor Kebutuhan per Sektor (${selectedKecamatan !== 'SEMUA' ? selectedKecamatan : 'Kelurahan Terpilih'})`
                        : selectedQuestionId === 'P6'
                        ? 'Skor Kebutuhan Indikator'
                        : activeQuestion?.chart?.title || 'Hasil Visualisasi Analitik'}
                    </h2>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {activeQuestion?.metode} • {selectedYear}
                      {selectedKecamatan !== 'SEMUA' ? ` • Kec. ${selectedKecamatan}` : ''}
                    </p>
                  </div>
                  {selectedQuestionId !== 'P12' && (
                    <Button
                      variant="secondary"
                      size="sm"
                      leftIcon={Download}
                      onClick={handleExportPNG}
                      className="text-xs"
                    >
                      Export Grafik
                    </Button>
                  )}
                </div>

                {selectedQuestionId === 'P12' ? (
                  <div className="h-[340px] rounded-xl overflow-hidden border border-gray-200 relative z-0">
                    {/* Floating Hide/Unhide Filter Layer Peta inside Map */}
                    <div className="absolute top-2.5 right-2.5 z-[1000] flex flex-col items-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => setShowMapLayerMenu((prev) => !prev)}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white/95 backdrop-blur-xs border border-gray-200 shadow-sm text-[11px] font-semibold text-gray-800 hover:bg-white transition"
                      >
                        <Layers className="w-3.5 h-3.5 text-primary" />
                        <span>
                          Layer: {MAP_LAYER_OPTIONS.find((m) => m.key === selectedMapLayer)?.label || selectedMapLayer}
                        </span>
                        {showMapLayerMenu ? (
                          <ChevronUp className="w-3.5 h-3.5 text-gray-500" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5 text-gray-500" />
                        )}
                      </button>

                      {showMapLayerMenu && (
                        <div className="w-64 rounded-xl bg-white/95 backdrop-blur-xs border border-gray-200 shadow-lg p-2.5 space-y-2">
                          <div className="flex items-center justify-between border-b border-gray-100 pb-1.5">
                            <span className="text-[11px] font-bold text-gray-900">
                              Filter per Layer Peta ({selectedYear})
                            </span>
                            <button
                              type="button"
                              onClick={() => setShowMapLayerMenu(false)}
                              className="text-[10px] font-semibold text-gray-500 hover:text-gray-800"
                            >
                              Tutup
                            </button>
                          </div>
                          <div className="grid grid-cols-2 gap-1 max-h-[210px] overflow-y-auto">
                            {MAP_LAYER_OPTIONS.map((m) => (
                              <button
                                key={m.key}
                                type="button"
                                onClick={() => {
                                  setSelectedMapLayer(m.key)
                                  if (m.sortBy) setSortBy(m.sortBy)
                                }}
                                className={`px-2 py-1.5 rounded-md text-left text-[10px] font-semibold border transition-colors ${
                                  selectedMapLayer === m.key
                                    ? 'bg-primary text-white border-primary'
                                    : 'bg-slate-50 text-gray-700 border-gray-200 hover:bg-gray-100'
                                }`}
                              >
                                {m.label}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {geojsonData ? (
                      <MapContainer
                        center={[1.667, 101.445]}
                        zoom={10}
                        style={{ height: '100%', width: '100%' }}
                        scrollWheelZoom={false}
                      >
                        <TileLayer
                          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                        />
                        <FitMapBounds geojson={geojsonData} selectedKecamatan={selectedKecamatan} />
                        <GeoJSON
                          key={`${selectedMapLayer}-${selectedYear}-${selectedKecamatan}`}
                          data={geojsonData}
                          style={(feature) => {
                            const kName = feature?.properties?.name || ''
                            const st = kecStatsMap[kName.toUpperCase()]
                            const val = getLayerMetricForKec(kName, selectedMapLayer)
                            const isSel =
                              selectedKecamatan !== 'SEMUA' &&
                              kName.toUpperCase() === selectedKecamatan.toUpperCase()
                            return {
                              fillColor: getLayerColor(val, maxLayerVal, selectedMapLayer, st?.best_topsis),
                              weight: isSel ? 2.5 : 1.2,
                              color: isSel ? '#1e3a8a' : '#ffffff',
                              fillOpacity: 0.78,
                            }
                          }}
                          onEachFeature={(feature, layer) => {
                            const kName = feature?.properties?.name || '-'
                            const st = kecStatsMap[kName.toUpperCase()]
                            const val = getLayerMetricForKec(kName, selectedMapLayer)
                            layer.bindTooltip(
                              `<div style="font-size:11px"><strong>${kName}</strong><br/>Nilai layer: ${val != null ? formatValue(val) : 'Ditahan'}<br/>Kelurahan: ${st?.count ?? 0} · Top: ${st?.top_kel ?? '-'}</div>`,
                              { sticky: true }
                            )
                            layer.on({
                              click: () => {
                                setSelectedKecamatan(kName.toUpperCase())
                                setSelectedKelurahan('SEMUA')
                              },
                            })
                          }}
                        />
                      </MapContainer>
                    ) : (
                      <div className="h-full flex items-center justify-center text-xs text-gray-400">
                        Memuat peta batas wilayah Kota Dumai...
                      </div>
                    )}
                  </div>
                ) : (
                  renderPrimaryChart() || (
                    <div className="h-[230px] flex items-center justify-center text-xs text-gray-400">
                      Visualisasi belum tersedia.
                    </div>
                  )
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
                    {m.note && (
                      <p className="text-[10px] text-gray-500 mt-1 truncate" title={m.note}>
                        {m.note}
                      </p>
                    )}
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
                      {q.nomor}. {q.judul}
                    </button>
                  ))}
                </div>
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-700">
                  {['P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'P10'].includes(activeQuestion.id) ? (
                    <Sparkles className="w-3.5 h-3.5 text-primary" />
                  ) : (
                    <Calculator className="w-3.5 h-3.5 text-emerald-600" />
                  )}
                  {activeQuestion.pilar}
                </span>
              </div>

              {/* TINGKAT 1: RINGKASAN & TEMUAN UTAMA */}
              <div className="space-y-2.5">
                <p className="text-xs font-semibold text-gray-900">
                  Pertanyaan {activeQuestion.nomor}:{' '}
                  <span className="font-normal text-gray-700">{activeQuestion.pertanyaan}</span>
                </p>
                <div className="p-3.5 rounded-xl bg-[#f3f6fc] border border-blue-100 text-xs text-gray-800 leading-relaxed space-y-2">
                  <div>
                    <strong className="text-primary">Insight untuk Dinas: </strong>
                    {activeQuestion.insight_dinas}
                  </div>
                  {(activeQuestion.temuan_kunci || []).length > 0 && (
                    <ul className="list-disc pl-4 space-y-1 text-[11px] text-gray-700">
                      {activeQuestion.temuan_kunci.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  )}
                  <p className="text-[11px] text-gray-700">
                    <strong className="text-gray-900">Arah Tindak Lanjut: </strong>
                    {activeQuestion.arah_tindak_lanjut}
                  </p>
                </div>
              </div>

              {/* P5: Keterangan kecil di bawah tabel */}
              {selectedQuestionId === 'P5' && (activeQuestion.secondary_chart?.thresholds || []).length > 0 && (
                <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-gray-100 text-[11px] text-gray-600">
                  <span className="font-semibold text-gray-700">Keterangan Tingkat Kebutuhan:</span>
                  {activeQuestion.secondary_chart.thresholds.map((t) => (
                    <span key={t.kategori} className="inline-flex items-center gap-1">
                      <Badge variant={getBadgeVariant(t.kategori)} size="xs">{t.kategori}</Badge>
                      <span>({t.rentang})</span>
                    </span>
                  ))}
                </div>
              )}

              {/* EXTRA VISUALIZATIONS FOR P1: TAMPILKAN KESELURUHAN KORELASI (SEKTOR + 12 INDIKATOR + SCATTER + STABILITAS) */}
              {selectedQuestionId === 'P1' && (
                <div className="space-y-4">
                  {/* Ringkasan Korelasi 4 Sektor */}
                  {(activeQuestion.secondary_chart?.sector_rows || []).length > 0 && (
                    <div className="space-y-2">
                      <p className="text-xs font-bold text-gray-800">
                        Kaitan Kebutuhan Empat Sektor terhadap Kemiskinan (2023–2025 · 108 Observasi)
                      </p>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                        {activeQuestion.secondary_chart.sector_rows.map((sr) => (
                          <div key={sr.sektor} className="rounded-lg border border-gray-200 bg-slate-50/70 p-3 text-xs">
                            <div className="flex items-center justify-between">
                              <span className="font-bold text-gray-900">{sr.sektor}</span>
                              <Badge variant={Math.abs(sr.spearman_rho) >= 0.2 ? 'info' : 'neutral'} size="xs">
                                {sr.spearman_rho >= 0 ? `+${sr.spearman_rho.toFixed(4)}` : sr.spearman_rho.toFixed(4)}
                              </Badge>
                            </div>
                            <p className="text-[11px] text-gray-500 mt-1">
                              Pearson {sr.pearson_r >= 0 ? `+${sr.pearson_r.toFixed(4)}` : sr.pearson_r.toFixed(4)} · {sr.interpretasi}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Tabel Keseluruhan Korelasi 12 Indikator Langsung Tampil (Bukan Hanya Tertinggi) */}
                  {(activeQuestion.tabel || []).length > 0 && (
                    <div className="space-y-2">
                      <p className="text-xs font-bold text-gray-800">
                        Keseluruhan Korelasi 12 Indikator vs Rasio Kemiskinan (Diurutkan |Spearman ρ|)
                      </p>
                      <div className="overflow-x-auto rounded-lg border border-gray-200">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-gray-50 text-gray-600">
                            <tr>
                              <th className="px-3 py-2 font-semibold">No.</th>
                              <th className="px-3 py-2 font-semibold">Indikator</th>
                              <th className="px-3 py-2 font-semibold">Sektor</th>
                              <th className="px-3 py-2 font-semibold text-right">Pearson (r)</th>
                              <th className="px-3 py-2 font-semibold text-right">Spearman (ρ)</th>
                              <th className="px-3 py-2 font-semibold text-right">FDR q-val</th>
                              <th className="px-3 py-2 font-semibold">Interpretasi</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-gray-100">
                            {activeQuestion.tabel.map((row, idx) => (
                              <tr
                                key={row.fitur || row.indikator}
                                onClick={() => setSelectedIndicator(row.fitur)}
                                className={`cursor-pointer transition-colors ${
                                  row.fitur === selectedIndicator
                                    ? 'bg-blue-50/70 font-semibold'
                                    : 'hover:bg-slate-50'
                                }`}
                              >
                                <td className="px-3 py-2 font-mono text-gray-400">{idx + 1}</td>
                                <td className="px-3 py-2 text-gray-900">{row.indikator}</td>
                                <td className="px-3 py-2 text-gray-600">{row.sektor}</td>
                                <td className="px-3 py-2 text-right font-mono">{Number(row.pearson_r).toFixed(4)}</td>
                                <td className="px-3 py-2 text-right font-mono">{Number(row.spearman_rho).toFixed(4)}</td>
                                <td className="px-3 py-2 text-right font-mono">{Number(row.spearman_q_fdr).toFixed(4)}</td>
                                <td className="px-3 py-2 text-gray-700">{row.interpretasi}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {/* Scatter & Stabilitas Korelasi */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <div className="rounded-xl border border-gray-200 p-4">
                      <p className="text-xs font-bold text-gray-800 mb-2">
                        Scatter Plot Indikator Terpilih vs Kemiskinan ({selectedKecamatan === 'SEMUA' ? '36 Kelurahan' : `Kec. ${selectedKecamatan}`} · Ref 2025)
                      </p>
                      <div className="h-[220px]">
                        <Scatter
                          key={`p1-scatter-${chartInstanceKey}`}
                          data={{
                            datasets: [
                              {
                                id: 'p1-scat',
                                label: INDICATOR_OPTIONS.find((i) => i.value === selectedIndicator)?.label || selectedIndicator,
                                data: p1ScatterPoints,
                                backgroundColor: '#2563eb',
                                pointRadius: 5,
                              },
                            ],
                          }}
                          options={{
                            responsive: true,
                            maintainAspectRatio: false,
                            plugins: {
                              tooltip: {
                                callbacks: {
                                  label: (c) => `${c.raw?.nama}: (${formatValue(c.raw?.x)}, ${c.raw?.y?.toFixed(2)}%)`,
                                },
                              },
                            },
                            scales: {
                              x: { title: { display: true, text: 'Nilai Indikator', font: { size: 10 } } },
                              y: { title: { display: true, text: 'Rasio Kemiskinan (%)', font: { size: 10 } } },
                            },
                          }}
                        />
                      </div>
                    </div>
                    <div className="rounded-xl border border-gray-200 p-4">
                      <p className="text-xs font-bold text-gray-800 mb-2">
                        Stabilitas Korelasi Tahunan (Spearman ρ · 2023–2025)
                      </p>
                      <div className="h-[220px]">
                        <Line
                          key={`p1-stab-${selectedIndicator}`}
                          data={{
                            labels: (activeQuestion.secondary_chart?.stability_rows || []).map((r) => String(r.tahun)),
                            datasets: [
                              {
                                id: 'p1-line',
                                label: INDICATOR_OPTIONS.find((i) => i.value === selectedIndicator)?.label || selectedIndicator,
                                data: (activeQuestion.secondary_chart?.stability_rows || []).map(
                                  (r) => Number(r[selectedIndicator] ?? 0)
                                ),
                                borderColor: '#2563eb',
                                backgroundColor: '#2563eb',
                                pointRadius: 5,
                                tension: 0.2,
                              },
                            ],
                          }}
                          options={{
                            responsive: true,
                            maintainAspectRatio: false,
                            scales: {
                              y: { min: -1, max: 1, title: { display: true, text: 'Spearman ρ', font: { size: 10 } } },
                            },
                          }}
                        />
                      </div>
                    </div>
                  </div>

                  {/* Matriks Korelasi Antar Indikator (4 Sektor) */}
                  {activeQuestion.secondary_chart?.indicator_matrix?.indicators?.length > 0 && (() => {
                    const matData = activeQuestion.secondary_chart.indicator_matrix
                    const allInds = matData.indicators || []
                    const rawMatrix = (p1MatrixMetric === 'pearson' ? matData.pearson : matData.spearman) || []
                    const strongThreshold = Number(matData.strong_threshold ?? 0.2)

                    const shortNames = {
                      pendidikan__rasio_putus_tercatat_pct: 'Putus Sekolah',
                      pendidikan__rasio_anak_tidak_sekolah_pct: 'Anak Tdk Sekolah',
                      kesehatan__cakupan_balita_terlayani_pct: 'Layanan Balita',
                      kesehatan__cakupan_anc6_pct: 'Cakupan ANC6',
                      kesehatan__cakupan_jkn_aktif_pct: 'JKN Aktif',
                      kesehatan__cakupan_imunisasi_dasar_lengkap_pct: 'Imunisasi Dasar',
                      ekonomi__pendapatan_indikator_rp: 'Pendapatan/Kapita',
                      ekonomi__rasio_pengeluaran_pendapatan_pct: 'Pengeluaran/Pdp',
                      sosial__total_terlantar_per_1000_penduduk: 'Pddk Terlantar',
                      sosial__cakupan_layanan_terlantar_pct: 'Layanan Terlantar',
                      sosial__disabilitas_tercatat_per_1000_penduduk: 'Disabilitas',
                      sosial__pekerja_sosial_per_10000_penduduk: 'Pekerja Sosial',
                      rasio_kemiskinan_aktual_pct: 'Kemiskinan Simulasi',
                    }
                    const sectorBadgeClass = {
                      Pendidikan: 'bg-blue-50 text-blue-700 border-blue-200',
                      Kesehatan: 'bg-emerald-50 text-emerald-700 border-emerald-200',
                      Ekonomi: 'bg-amber-50 text-amber-700 border-amber-200',
                      Sosial: 'bg-purple-50 text-purple-700 border-purple-200',
                      Target: 'bg-rose-50 text-rose-700 border-rose-200',
                    }

                    const strongIndexSet = new Set()
                    const strongPairs = []
                    for (let i = 0; i < allInds.length; i += 1) {
                      for (let j = i + 1; j < allInds.length; j += 1) {
                        const val = Number(rawMatrix[i]?.[j] ?? 0)
                        if (Math.abs(val) >= strongThreshold) {
                          strongIndexSet.add(i)
                          strongIndexSet.add(j)
                          strongPairs.push({
                            a: allInds[i],
                            b: allInds[j],
                            val,
                          })
                        }
                      }
                    }
                    strongPairs.sort((x, y) => Math.abs(y.val) - Math.abs(x.val))

                    const visibleIndices =
                      p1CorrFilter === 'STRONG'
                        ? allInds.map((_, i) => i).filter((i) => strongIndexSet.has(i))
                        : allInds.map((_, i) => i)

                    const getCellStyle = (val, isDiag) => {
                      if (isDiag) return { backgroundColor: '#7f1d1d', color: '#ffffff' }
                      const absV = Math.abs(val)
                      if (p1CorrFilter === 'STRONG' && absV < strongThreshold) {
                        return { backgroundColor: '#ffffff', color: '#cbd5e1' }
                      }
                      const alpha = Math.min(0.88, Math.max(0.08, absV * 1.45))
                      if (val > 0) {
                        return {
                          backgroundColor: `rgba(185, 28, 28, ${alpha})`,
                          color: alpha >= 0.45 ? '#ffffff' : '#7f1d1d',
                        }
                      }
                      if (val < 0) {
                        return {
                          backgroundColor: `rgba(29, 78, 216, ${alpha})`,
                          color: alpha >= 0.45 ? '#ffffff' : '#1e3a8a',
                        }
                      }
                      return { backgroundColor: '#f8fafc', color: '#64748b' }
                    }

                    return (
                      <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <p className="text-xs font-bold text-gray-900">
                              Matriks Korelasi Antar Indikator (4 Sektor · N={matData.n_observasi} Observasi)
                            </p>
                            <p className="text-[11px] text-gray-500 mt-0.5">
                              Hubungan silang antar indikator Pendidikan, Kesehatan, Ekonomi, dan Sosial ({p1MatrixMetric === 'pearson' ? 'Pearson r' : 'Spearman ρ'}).
                              {p1CorrFilter === 'STRONG' && (
                                <span className="ml-1 font-semibold text-blue-700">
                                  Filter aktif: indikator dengan korelasi terkuat (|r| ≥ {strongThreshold.toFixed(2).replace('.', ',')}).
                                </span>
                              )}
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            {/* Filter Semua vs Korelasi Kuat Saja */}
                            <div className="inline-flex rounded-lg border border-gray-200 bg-slate-50 p-0.5" role="group" aria-label="Filter matriks korelasi">
                              <button
                                type="button"
                                onClick={() => setP1CorrFilter('ALL')}
                                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition ${
                                  p1CorrFilter === 'ALL'
                                    ? 'bg-blue-600 text-white shadow-2xs'
                                    : 'text-gray-600 hover:text-gray-900'
                                }`}
                              >
                                Semua Korelasi ({allInds.length})
                              </button>
                              <button
                                type="button"
                                onClick={() => setP1CorrFilter('STRONG')}
                                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition ${
                                  p1CorrFilter === 'STRONG'
                                    ? 'bg-blue-600 text-white shadow-2xs'
                                    : 'text-gray-600 hover:text-gray-900'
                                }`}
                              >
                                Korelasi Kuat Saja ({strongIndexSet.size})
                              </button>
                            </div>

                            {/* Metric switcher */}
                            <div className="inline-flex rounded-lg border border-gray-200 bg-slate-50 p-0.5" role="group" aria-label="Metode korelasi matriks">
                              <button
                                type="button"
                                onClick={() => setP1MatrixMetric('spearman')}
                                className={`px-2 py-1 rounded-md text-[11px] font-semibold transition ${
                                  p1MatrixMetric === 'spearman'
                                    ? 'bg-gray-900 text-white'
                                    : 'text-gray-600 hover:text-gray-900'
                                }`}
                              >
                                Spearman ρ
                              </button>
                              <button
                                type="button"
                                onClick={() => setP1MatrixMetric('pearson')}
                                className={`px-2 py-1 rounded-md text-[11px] font-semibold transition ${
                                  p1MatrixMetric === 'pearson'
                                    ? 'bg-gray-900 text-white'
                                    : 'text-gray-600 hover:text-gray-900'
                                }`}
                              >
                                Pearson r
                              </button>
                            </div>
                          </div>
                        </div>

                        {visibleIndices.length === 0 ? (
                          <div className="rounded-lg border border-dashed border-gray-200 p-6 text-center text-xs text-gray-500">
                            Tidak ada pasangan indikator yang memenuhi ambang korelasi kuat (|r| ≥ {strongThreshold.toFixed(2).replace('.', ',')}).
                          </div>
                        ) : (
                          <div className="overflow-x-auto rounded-lg border border-gray-200">
                            <table className="w-full text-[11px] border-collapse">
                              <thead className="bg-slate-50 text-gray-700">
                                <tr>
                                  <th className="sticky left-0 z-10 bg-slate-50 px-2.5 py-2 text-left font-semibold border-b border-r border-gray-200 min-w-[175px]">
                                    Indikator (4 Sektor)
                                  </th>
                                  {visibleIndices.map((j) => {
                                    const colInd = allInds[j]
                                    return (
                                      <th
                                        key={colInd.fitur}
                                        title={`${colInd.indikator} (${colInd.sektor})`}
                                        className="px-1.5 py-2 text-center font-semibold border-b border-gray-200 min-w-[74px]"
                                      >
                                        <span className={`inline-block px-1.5 py-0.5 rounded border text-[9px] mb-1 ${sectorBadgeClass[colInd.sektor] || 'bg-gray-50 text-gray-600 border-gray-200'}`}>
                                          {colInd.sektor}
                                        </span>
                                        <div className="text-[10px] leading-tight text-gray-800">
                                          {shortNames[colInd.fitur] || colInd.indikator}
                                        </div>
                                      </th>
                                    )
                                  })}
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-gray-100">
                                {visibleIndices.map((i) => {
                                  const rowInd = allInds[i]
                                  return (
                                    <tr key={rowInd.fitur} className="hover:bg-slate-50/50">
                                      <td
                                        onClick={() => {
                                          if (rowInd.fitur !== 'rasio_kemiskinan_aktual_pct') {
                                            setSelectedIndicator(rowInd.fitur)
                                          }
                                        }}
                                        className={`sticky left-0 z-10 bg-white px-2.5 py-1.5 border-r border-gray-200 ${
                                          rowInd.fitur !== 'rasio_kemiskinan_aktual_pct'
                                            ? 'cursor-pointer hover:bg-blue-50/50'
                                            : ''
                                        }`}
                                        title={
                                          rowInd.fitur !== 'rasio_kemiskinan_aktual_pct'
                                            ? `Klik untuk lihat scatter plot ${rowInd.indikator}`
                                            : rowInd.indikator
                                        }
                                      >
                                        <div className="flex items-center justify-between gap-1.5">
                                          <span className="font-medium text-gray-800 truncate max-w-[120px]">
                                            {shortNames[rowInd.fitur] || rowInd.indikator}
                                          </span>
                                          <span className={`px-1 py-0.2 rounded border text-[9px] font-semibold shrink-0 ${sectorBadgeClass[rowInd.sektor] || 'bg-gray-50 text-gray-600 border-gray-200'}`}>
                                            {rowInd.sektor.slice(0, 4)}
                                          </span>
                                        </div>
                                      </td>
                                      {visibleIndices.map((j) => {
                                        const val = Number(rawMatrix[i]?.[j] ?? 0)
                                        const isDiag = i === j
                                        const hideWeak = p1CorrFilter === 'STRONG' && !isDiag && Math.abs(val) < strongThreshold
                                        const style = getCellStyle(val, isDiag)
                                        return (
                                          <td
                                            key={`${rowInd.fitur}-${allInds[j].fitur}`}
                                            style={style}
                                            title={`${rowInd.indikator} ↔ ${allInds[j].indikator}: ${val.toFixed(4)}`}
                                            className={`px-1.5 py-2 text-center font-mono text-[10px] border-l border-white/60 ${
                                              !isDiag && Math.abs(val) >= strongThreshold ? 'font-bold' : ''
                                            }`}
                                          >
                                            {isDiag ? '1.00' : hideWeak ? '·' : val.toFixed(2)}
                                          </td>
                                        )
                                      })}
                                    </tr>
                                  )
                                })}
                              </tbody>
                            </table>
                          </div>
                        )}

                        {strongPairs.length > 0 && (
                          <div className="rounded-lg bg-slate-50 border border-gray-100 p-2.5 space-y-1.5">
                            <p className="text-[11px] font-semibold text-gray-700">
                              Pasangan Indikator dengan Korelasi Terkuat (|r| ≥ {strongThreshold.toFixed(2).replace('.', ',')}):
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {strongPairs.slice(0, 6).map((pair) => (
                                <span
                                  key={`${pair.a.fitur}-${pair.b.fitur}`}
                                  className="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-white px-2 py-0.5 text-[11px] text-gray-700"
                                >
                                  <span>{shortNames[pair.a.fitur] || pair.a.indikator}</span>
                                  <span className="text-gray-400">↔</span>
                                  <span>{shortNames[pair.b.fitur] || pair.b.indikator}</span>
                                  <strong className={pair.val >= 0 ? 'text-rose-700 font-mono' : 'text-blue-700 font-mono'}>
                                    {pair.val >= 0 ? `+${pair.val.toFixed(4)}` : pair.val.toFixed(4)}
                                  </strong>
                                </span>
                              ))}
                            </div>
                          </div>
                        )}

                        <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-gray-500">
                          <span>Merah = korelasi positif · Biru = korelasi negatif (sesuai palet RdBu_r model) · Klik nama indikator untuk scatter plot.</span>
                          <span>Catatan: Maks |r| pada matriks 13×13 sebesar {Number(matData.max_abs_off_diag || 0).toFixed(4)}.</span>
                        </div>
                      </div>
                    )
                  })()}
                </div>
              )}

              {selectedQuestionId === 'P2' && (
                <div className="space-y-3">
                  {String(selectedYear) === '2026' && (
                    <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3.5 py-2.5 font-medium">
                      Estimasi tahun 2026 belum tersedia (target kemiskinan 2026 ditahan untuk verifikasi validitas data). Tabel di bawah menampilkan hasil evaluasi historis tahun 2025 sebagai referensi model.
                    </p>
                  )}
                  <div className="rounded-xl border border-gray-200 p-4">
                    <p className="text-xs font-bold text-gray-800 mb-2">
                      Scatter Plot Aktual 2025 vs Estimasi 2025 ({selectedKecamatan === 'SEMUA' ? '36 Kelurahan' : `Kec. ${selectedKecamatan}`})
                    </p>
                    <div className="h-[230px]">
                      <Scatter
                        key={`p2-scatter-${chartInstanceKey}`}
                        data={{
                          datasets: [
                            {
                              id: 'p2-pts',
                              label: 'Kelurahan (Aktual vs Estimasi)',
                              data: p2ScatterPoints,
                              backgroundColor: '#2563eb',
                              pointRadius: 5,
                            },
                            {
                              id: 'p2-diag',
                              label: 'Garis Ideal (y = x)',
                              type: 'line',
                              data: [
                                { x: 0, y: 0 },
                                { x: 20, y: 20 },
                              ],
                              borderColor: '#94a3b8',
                              borderDash: [5, 5],
                              pointRadius: 0,
                              fill: false,
                            },
                          ],
                        }}
                        options={{
                          responsive: true,
                          maintainAspectRatio: false,
                          plugins: {
                            tooltip: {
                              callbacks: {
                                label: (c) =>
                                  c.raw?.nama
                                    ? `${c.raw.nama}: Aktual ${c.raw.x?.toFixed(2)}% · Est ${c.raw.y?.toFixed(2)}% (Err ${c.raw.err?.toFixed(2)} pp)`
                                    : '',
                              },
                            },
                          },
                          scales: {
                            x: { title: { display: true, text: 'Aktual 2025 (%)', font: { size: 10 } } },
                            y: { title: { display: true, text: 'Estimasi 2025 (%)', font: { size: 10 } } },
                          },
                        }}
                      />
                    </div>
                  </div>
                </div>
              )}

              {selectedQuestionId === 'P8' && (wilayahView.rows || []).length > 0 && (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-bold text-gray-900">
                      Alur Knowledge Base (Contoh Usulan Teratas: {wilayahView.rows[0].nama_wilayah} · {wilayahView.rows[0].rekomendasi_program})
                    </p>
                    <Badge variant="warning" size="xs">
                      {wilayahView.rows[0].rule_id} · Ambang {wilayahView.rows[0].ambang} · {wilayahView.rows[0].tingkat_perhatian}
                    </Badge>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
                    <div className="bg-white rounded-lg border border-gray-200 p-2.5">
                      <p className="font-semibold text-gray-500 text-[10px]">DASAR &amp; INDIKATOR PEMICU</p>
                      <p className="text-gray-800 mt-0.5">
                        {wilayahView.rows[0].kondisi_indikator} (Z = {formatValue(wilayahView.rows[0].z_score)}, Skor = {formatValue(wilayahView.rows[0].skor_kebutuhan)})
                      </p>
                    </div>
                    <div className="bg-white rounded-lg border border-gray-200 p-2.5">
                      <p className="font-semibold text-gray-500 text-[10px]">USULAN TINDAKAN (KNOWLEDGE BASE)</p>
                      <p className="text-gray-800 mt-0.5">{wilayahView.rows[0].usulan_tindakan}</p>
                    </div>
                    <div className="bg-white rounded-lg border border-gray-200 p-2.5">
                      <p className="font-semibold text-gray-500 text-[10px]">PIHAK KOORDINASI &amp; STATUS</p>
                      <p className="text-gray-800 mt-0.5">
                        {wilayahView.rows[0].unit_koordinasi_usulan} · <em>{wilayahView.rows[0].status_rekomendasi}</em>
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {selectedQuestionId === 'P7' && (activeQuestion.secondary_chart?.program_frekuensi || []).length > 0 && (
                <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-2.5">
                  <p className="text-xs font-bold text-gray-800">
                    Rincian Jumlah &amp; Daftar Kelurahan Sasaran per Usulan Program ({selectedYear})
                  </p>
                  <div className="overflow-x-auto rounded-lg border border-gray-100 max-h-[320px]">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-gray-50 text-gray-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 font-semibold">Aturan</th>
                          <th className="px-3 py-2 font-semibold">Program Usulan</th>
                          <th className="px-3 py-2 font-semibold">Sektor</th>
                          <th className="px-3 py-2 font-semibold text-right">Jml Kel. Sasaran</th>
                          <th className="px-3 py-2 font-semibold">Rincian Kelurahan Sasaran (Urutan TOPSIS)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {activeQuestion.secondary_chart.program_frekuensi.map((pf) => (
                          <tr key={pf.rule_id || pf.rekomendasi_program} className="hover:bg-slate-50/70">
                            <td className="px-3 py-2 font-mono font-semibold text-primary whitespace-nowrap">{pf.rule_id}</td>
                            <td className="px-3 py-2 font-medium text-gray-900 whitespace-nowrap">{pf.rekomendasi_program}</td>
                            <td className="px-3 py-2 text-gray-600 whitespace-nowrap">{pf.sektor}</td>
                            <td className="px-3 py-2 text-right font-mono font-bold text-gray-900">{pf.jumlah_kelurahan} kel.</td>
                            <td className="px-3 py-2">
                              <div className="flex flex-wrap gap-1">
                                {(pf.kelurahan_sasaran || []).map((kName) => (
                                  <Badge key={kName} variant="neutral" size="xs">
                                    {kName}
                                  </Badge>
                                ))}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {selectedQuestionId === 'P7' && (
                <div className="space-y-1">
                  <label htmlFor="select-attention-tier-main" className="block text-xs font-semibold text-gray-600">
                    Filter Tingkat Perhatian
                  </label>
                  <select
                    id="select-attention-tier-main"
                    value={selectedAttentionTier}
                    onChange={(e) => setSelectedAttentionTier(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                  >
                    <option value="SEMUA">Semua Tingkat Perhatian</option>
                    <option value="Sangat menonjol">Sangat menonjol (≥ 2,0)</option>
                    <option value="Menonjol">Menonjol (1,0–&lt;2,0)</option>
                    <option value="Perlu perhatian">Perlu perhatian (0,5–&lt;1,0)</option>
                  </select>
                </div>
              )}

              {selectedQuestionId === 'P9' && (wilayahView.rows || []).length > 0 && (
                <div className="rounded-xl border border-blue-200 bg-blue-50/50 p-3.5 text-xs flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-gray-900">
                      Prioritas #1 ({selectedSkenario}): {wilayahView.rows[0].nama_wilayah}
                    </span>
                    <span className="text-gray-700 ml-2">
                      · Kebutuhan dominan pada sektor{' '}
                      <strong className="text-primary">{wilayahView.rows[0].sektor_dominan}</strong>{' '}
                      (Preferensi TOPSIS {formatValue(wilayahView.rows[0].nilai_preferensi)})
                    </span>
                  </div>
                  <Badge variant="info" size="xs">
                    Dominan: {wilayahView.rows[0].sektor_dominan}
                  </Badge>
                </div>
              )}

              {selectedQuestionId === 'P10' && (activeQuestion.secondary_chart?.sensitivity_summary || []).length > 0 && (() => {
                const sensList = activeQuestion.secondary_chart.sensitivity_summary
                const bobotMap = activeQuestion.secondary_chart.bobot_skenario?.[selectedSkenario] || {
                  pendidikan: 0.25, kesehatan: 0.25, ekonomi: 0.25, sosial: 0.25,
                }
                const activeSens = sensList.find((s) => s.skenario === selectedSkenario) || sensList[0]
                const consistentList = activeQuestion.secondary_chart.consistent_top10 || []
                return (
                  <div className="space-y-4">
                    {/* A. Simulasi Skenario Pembobotan */}
                    <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-xs font-bold text-gray-900">Simulasi Fokus Penanganan ({selectedYear})</p>
                          <p className="text-[11px] text-gray-500">Pilih fokus sektor untuk melihat perubahan prioritas dan retensi Top 10</p>
                        </div>
                        <select
                          aria-label="Fokus Kebijakan Simulasi"
                          value={selectedSkenario}
                          onChange={(e) => setSelectedSkenario(e.target.value)}
                          className="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-medium text-gray-900 bg-white"
                        >
                          {availableSkenario.map((sk) => (
                            <option key={sk} value={sk}>{SKENARIO_LABELS[sk] || sk}</option>
                          ))}
                        </select>
                      </div>

                      <div className="space-y-2 text-xs">
                        {[
                          { label: 'Pendidikan', val: Math.round((bobotMap.pendidikan ?? bobotMap.Pendidikan ?? 0.25) * 100), color: 'bg-blue-600' },
                          { label: 'Kesehatan', val: Math.round((bobotMap.kesehatan ?? bobotMap.Kesehatan ?? 0.25) * 100), color: 'bg-teal-600' },
                          { label: 'Ekonomi', val: Math.round((bobotMap.ekonomi ?? bobotMap.Ekonomi ?? 0.25) * 100), color: 'bg-amber-500' },
                          { label: 'Sosial', val: Math.round((bobotMap.sosial ?? bobotMap.Sosial ?? 0.25) * 100), color: 'bg-purple-600' },
                        ].map((b) => (
                          <div key={b.label} className="space-y-1">
                            <div className="flex justify-between font-medium text-gray-700">
                              <span>{b.label}</span>
                              <span className="font-mono">{b.val}%</span>
                            </div>
                            <div className="h-2 rounded-full bg-gray-100 overflow-hidden">
                              <div className={`h-full rounded-full ${b.color}`} style={{ width: `${b.val}%` }} />
                            </div>
                          </div>
                        ))}
                      </div>

                      {activeSens && (
                        <div className="pt-2 border-t border-gray-100 space-y-2">
                          <p className="text-[11px] text-gray-500">Kelurahan prioritas pertama ({SKENARIO_LABELS[selectedSkenario] || selectedSkenario})</p>
                          <p className="text-base font-bold text-gray-900">{activeSens.prioritas_1}</p>
                          <div className="grid grid-cols-2 gap-2.5">
                            <div className="rounded-lg border border-gray-200 p-2.5">
                              <p className="text-[10px] text-gray-500">Nilai preferensi</p>
                              <p className="text-sm font-bold font-mono text-gray-900">{activeSens.preferensi_1}</p>
                            </div>
                            <div className="rounded-lg border border-gray-200 p-2.5">
                              <p className="text-[10px] text-gray-500">Retensi Top 10</p>
                              <p className="text-sm font-bold font-mono text-gray-900">{activeSens.retensi_pct}%</p>
                            </div>
                          </div>
                          <p className="text-[11px] text-gray-700">
                            <strong>Insight simulasi:</strong> {activeSens.prioritas_1} menjadi prioritas pertama pada skenario ini. Sebanyak {activeSens.top10_bertahan} dari 10 wilayah prioritas awal tetap berada dalam Top 10.
                          </p>
                        </div>
                      )}

                      {/* Semua Wilayah Fokus Utama di Kelima Skenario */}
                      <div className="pt-3 border-t border-gray-100 space-y-2">
                        <p className="text-xs font-bold text-gray-900">
                          Wilayah Prioritas Utama di Setiap Skenario Fokus ({selectedYear})
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                          {sensList.map((s) => {
                            const top3 = [...(activeQuestion.tabel || [])]
                              .sort(
                                (a, b) =>
                                  Number(a.ranks_by_skenario?.[s.skenario] ?? 99) -
                                  Number(b.ranks_by_skenario?.[s.skenario] ?? 99)
                              )
                              .slice(0, 3)
                            return (
                              <div
                                key={s.skenario}
                                onClick={() => setSelectedSkenario(s.skenario)}
                                className={`rounded-lg border p-2.5 text-xs cursor-pointer transition-colors ${
                                  s.skenario === selectedSkenario
                                    ? 'border-blue-500 bg-blue-50/70'
                                    : 'border-gray-200 bg-slate-50/60 hover:bg-gray-100/70'
                                }`}
                              >
                                <p className="text-[10px] font-bold text-primary uppercase">
                                  {s.skenario === 'BOBOT_SETARA' ? 'Bobot Setara' : s.skenario.replace('FOKUS_', 'Fokus ')}
                                </p>
                                <p className="font-bold text-gray-900 mt-0.5 truncate" title={s.prioritas_1}>
                                  #1 {s.prioritas_1}
                                </p>
                                <p className="text-[10px] text-gray-500 font-mono">Pref: {s.preferensi_1}</p>
                                <div className="mt-1.5 space-y-0.5 text-[10px] text-gray-700 border-t border-gray-200/70 pt-1">
                                  {top3.slice(1).map((t, ti) => (
                                    <p key={t.kode_wilayah} className="truncate">
                                      #{ti + 2} {t.nama_wilayah}
                                    </p>
                                  ))}
                                </div>
                              </div>
                            )
                          })}
                        </div>
                      </div>
                    </div>

                    {/* B. Perbandingan Sensitivitas Ranking + C. Rentang Peringkat Konsisten */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-2">
                        <p className="text-xs font-bold text-gray-900">Perbandingan Sensitivitas Ranking</p>
                        <div className="overflow-x-auto rounded-lg border border-gray-100">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600">
                              <tr>
                                <th className="px-3 py-2 font-semibold">Fokus sektor</th>
                                <th className="px-3 py-2 font-semibold text-right">Korelasi vs Setara</th>
                                <th className="px-3 py-2 font-semibold text-right">Top 10 Bertahan</th>
                                <th className="px-3 py-2 font-semibold text-right">Retensi</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {sensList.filter((s) => s.skenario !== 'BOBOT_SETARA').map((s) => (
                                <tr key={s.skenario}>
                                  <td className="px-3 py-2 font-medium text-gray-800">{s.skenario.replace('FOKUS_', '')}</td>
                                  <td className="px-3 py-2 text-right font-mono">{s.korelasi_vs_setara}</td>
                                  <td className="px-3 py-2 text-right font-mono">{s.top10_bertahan}/10</td>
                                  <td className="px-3 py-2 text-right font-mono">{s.retensi_pct}%</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-3">
                        <div>
                          <p className="text-xs font-bold text-gray-900">Wilayah Prioritas yang Konsisten</p>
                          <p className="text-[11px] text-gray-500">Selalu masuk Top 10 pada lima skenario ({selectedYear})</p>
                        </div>
                        <div className="space-y-3">
                          {consistentList.map((c) => {
                            const leftPct = ((c.rank_terbaik - 1) / 9) * 100
                            const widthPct = Math.max(4, ((c.rank_terburuk - c.rank_terbaik) / 9) * 100)
                            return (
                              <div key={c.kode_wilayah} className="grid grid-cols-12 items-center gap-2 text-xs">
                                <span className="col-span-4 font-medium text-gray-800 truncate">{c.nama_wilayah}</span>
                                <div className="col-span-6 relative h-3 bg-gray-100 rounded-full">
                                  <div
                                    className="absolute top-0.5 h-2 bg-blue-600 rounded-full"
                                    style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                                  />
                                </div>
                                <span className="col-span-2 text-right font-mono text-[11px] text-gray-600">
                                  #{c.rank_terbaik}–#{c.rank_terburuk}
                                </span>
                              </div>
                            )
                          })}
                        </div>
                        <div className="flex justify-between text-[10px] text-gray-400 font-mono pl-[33%] pr-[16%]">
                          {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
                            <span key={n}>{n}</span>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                )
              })()}

              {selectedQuestionId === 'P11' && (activeQuestion.secondary_chart?.yearly_summary || []).length > 0 && (() => {
                const ys = activeQuestion.secondary_chart.yearly_summary
                return (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {/* B. Tren jumlah kelurahan perhatian (>=0.5) */}
                      <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-2">
                        <p className="text-xs font-bold text-gray-900">
                          Perkembangan Jumlah Wilayah Perhatian (Skor Sektor ≥ 0,5)
                        </p>
                        <div className="h-[220px]">
                          <Line
                            key={`p11-nperlu-${chartInstanceKey}`}
                            data={{
                              labels: ys.map((y) => String(y.tahun)),
                              datasets: [
                                { id: 'np-pend', label: 'Pendidikan', data: ys.map((y) => y.n_perlu_pendidikan), borderColor: '#2563eb', backgroundColor: '#2563eb', pointRadius: 4, tension: 0.2 },
                                { id: 'np-kes', label: 'Kesehatan', data: ys.map((y) => y.n_perlu_kesehatan), borderColor: '#10b981', backgroundColor: '#10b981', pointRadius: 4, tension: 0.2 },
                                { id: 'np-ekon', label: 'Ekonomi', data: ys.map((y) => y.n_perlu_ekonomi), borderColor: '#f59e0b', backgroundColor: '#f59e0b', pointRadius: 4, tension: 0.2 },
                                { id: 'np-sos', label: 'Sosial', data: ys.map((y) => y.n_perlu_sosial), borderColor: '#eab308', backgroundColor: '#eab308', pointRadius: 4, tension: 0.2 },
                              ],
                            }}
                            options={{
                              responsive: true,
                              maintainAspectRatio: false,
                              plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } },
                              scales: { y: { beginAtZero: true } },
                            }}
                          />
                        </div>
                      </div>

                      {/* C. Perubahan Kelompok Wilayah C01 vs C02 */}
                      <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-3">
                        <p className="text-xs font-bold text-gray-900">Perubahan Kelompok Wilayah (C01 vs C02)</p>
                        <div className="space-y-2.5">
                          {ys.map((y) => {
                            const tot = Math.max(y.c01_count + y.c02_count, 1)
                            const p1 = (y.c01_count / tot) * 100
                            const p2 = (y.c02_count / tot) * 100
                            return (
                              <div key={y.tahun} className="space-y-1">
                                <span className="text-[11px] font-semibold text-gray-700 font-mono">{y.tahun}</span>
                                <div className="h-5 rounded-md overflow-hidden flex text-[11px] font-bold text-white">
                                  <div className="bg-blue-600 flex items-center justify-center" style={{ width: `${p1}%` }}>
                                    {y.c01_count}
                                  </div>
                                  <div className="bg-purple-600 flex items-center justify-center" style={{ width: `${p2}%` }}>
                                    {y.c02_count}
                                  </div>
                                </div>
                              </div>
                            )
                          })}
                        </div>
                        <div className="flex items-center gap-4 text-[11px] text-gray-600">
                          <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-blue-600" /> C01</span>
                          <span className="inline-flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-purple-600" /> C02</span>
                        </div>
                        <p className="text-[11px] text-gray-500">Perubahan keanggotaan cluster tidak otomatis berarti perubahan tingkat kesejahteraan.</p>
                      </div>
                    </div>

                    {/* D. Tren Kemiskinan & Rekomendasi */}
                    <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-2">
                      <p className="text-xs font-bold text-gray-900">Tren Kemiskinan Agregat Kota dan Rekomendasi (2023–2026)</p>
                      <div className="overflow-x-auto rounded-lg border border-gray-100">
                        <table className="w-full text-xs text-left">
                          <thead className="bg-gray-50 text-gray-600">
                            <tr>
                              <th className="px-3 py-2 font-semibold">Tahun</th>
                              <th className="px-3 py-2 font-semibold text-right">Rasio kemiskinan agregat kota</th>
                              <th className="px-3 py-2 font-semibold text-right">Usulan program</th>
                              <th className="px-3 py-2 font-semibold">Prioritas pertama</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-gray-100">
                            {ys.map((y) => (
                              <tr key={y.tahun}>
                                <td className="px-3 py-2 font-mono font-semibold">{y.tahun}</td>
                                <td className="px-3 py-2 text-right font-mono">{y.kemiskinan_label}</td>
                                <td className="px-3 py-2 text-right font-mono">{y.jumlah_rekomendasi}</td>
                                <td className="px-3 py-2 font-medium text-gray-900">{y.prioritas_1}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <p className="text-[11px] text-gray-500">
                        Rasio kemiskinan agregat kota berbeda dengan rata-rata sederhana rasio kemiskinan 36 kelurahan.
                      </p>
                    </div>
                  </div>
                )
              })()}

              {selectedQuestionId === 'P12' && (() => {
                const activeKel =
                  (selectedKelurahan !== 'SEMUA'
                    ? kelurahanDetail.find((k) => String(k.kode_wilayah) === selectedKelurahan)
                    : null) ||
                  (wilayahView.rows || [])[0] ||
                  kelurahanDetail[0]
                return (
                  <div className="grid grid-cols-1 gap-4">
                    {/* Filter per Daerah + Detail Wilayah Terpilih */}
                    <div className="rounded-xl border border-gray-200 bg-white p-4 space-y-3">
                      <div className="space-y-2 pb-2.5 border-b border-gray-100">
                        <p className="text-xs font-bold text-gray-900">Filter per Daerah</p>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          <div>
                            <label className="block text-[10px] font-semibold text-gray-500 mb-1">Kecamatan</label>
                            <select
                              value={selectedKecamatan}
                              onChange={(e) => {
                                setSelectedKecamatan(e.target.value)
                                setSelectedKelurahan('SEMUA')
                              }}
                              className="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 text-xs bg-white"
                            >
                              <option value="SEMUA">Semua kecamatan</option>
                              {kecamatanOptions.map((kec) => (
                                <option key={kec} value={kec}>{kec}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="block text-[10px] font-semibold text-gray-500 mb-1">Kelurahan</label>
                            <select
                              value={selectedKelurahan}
                              onChange={(e) => setSelectedKelurahan(e.target.value)}
                              className="w-full px-2.5 py-1.5 rounded-lg border border-gray-300 text-xs bg-white"
                            >
                              <option value="SEMUA">Semua kelurahan ({kelurahanOptions.length})</option>
                              {kelurahanOptions.map((kel) => (
                                <option key={kel.kode_wilayah} value={kel.kode_wilayah}>{kel.nama_wilayah}</option>
                              ))}
                            </select>
                          </div>
                        </div>
                      </div>

                      {activeKel && (
                        <div className="space-y-2.5">
                          <div>
                            <p className="text-sm font-bold text-gray-900">{activeKel.nama_wilayah}</p>
                            <p className="text-[11px] text-gray-500">Kecamatan {activeKel.kecamatan} · {selectedYear}</p>
                          </div>
                          <div className="grid grid-cols-2 gap-2 text-xs">
                            <div className="rounded-lg border border-gray-100 bg-slate-50/70 p-2">
                              <p className="text-[10px] text-gray-500">Penduduk kandidat</p>
                              <p className="font-bold font-mono text-gray-900">{formatValue(activeKel.penduduk_kandidat)}</p>
                            </div>
                            <div className="rounded-lg border border-gray-100 bg-slate-50/70 p-2">
                              <p className="text-[10px] text-gray-500">Cluster</p>
                              <p className="font-bold text-gray-900">{activeKel.kode_cluster}</p>
                            </div>
                            <div className="rounded-lg border border-gray-100 bg-slate-50/70 p-2">
                              <p className="text-[10px] text-gray-500">Prioritas</p>
                              <p className="font-bold font-mono text-gray-900">{activeKel.peringkat_topsis}/36</p>
                            </div>
                            <div className="rounded-lg border border-gray-100 bg-slate-50/70 p-2">
                              <p className="text-[10px] text-gray-500">Usulan program</p>
                              <p className="font-bold font-mono text-gray-900">{activeKel.jumlah_rekomendasi}</p>
                            </div>
                          </div>
                          <div className="space-y-1 text-xs border-t border-gray-100 pt-2">
                            <div className="flex justify-between"><span className="text-gray-500">Kebutuhan dominan</span><span className="font-semibold text-gray-900">{activeKel.sektor_dominan}</span></div>
                            <div className="flex justify-between"><span className="text-gray-500">Skor multisektor</span><span className="font-mono font-semibold text-gray-900">{formatValue(activeKel.skor_kebutuhan_multisektor)}</span></div>
                            <div className="flex justify-between"><span className="text-gray-500">Preferensi TOPSIS</span><span className="font-mono font-semibold text-gray-900">{formatValue(activeKel.nilai_preferensi)}</span></div>
                            <div className="flex justify-between"><span className="text-gray-500">Kemiskinan</span><span className="text-gray-700">{activeKel.rasio_kemiskinan_aktual_pct != null ? `${formatValue(activeKel.rasio_kemiskinan_aktual_pct)}%` : 'Data ditahan'}</span></div>
                          </div>
                          <div className="space-y-1.5 border-t border-gray-100 pt-2 text-xs">
                            <p className="font-bold text-gray-900">Profil kebutuhan</p>
                            {[
                              { label: 'Pendidikan', v: Number(activeKel.skor_kebutuhan_pendidikan || 0) },
                              { label: 'Kesehatan', v: Number(activeKel.skor_kebutuhan_kesehatan || 0) },
                              { label: 'Ekonomi', v: Number(activeKel.skor_kebutuhan_ekonomi || 0) },
                              { label: 'Sosial', v: Number(activeKel.skor_kebutuhan_sosial || 0) },
                            ].map((s) => (
                              <div key={s.label} className="space-y-0.5">
                                <div className="flex justify-between text-[11px]">
                                  <span className="text-gray-700">{s.label}</span>
                                  <span className="font-mono font-semibold">{s.v.toFixed(4)}</span>
                                </div>
                                <div className="h-1.5 rounded-full bg-gray-100 overflow-hidden">
                                  <div className="h-full rounded-full bg-orange-500" style={{ width: `${Math.min(100, (s.v / 1.5) * 100)}%` }} />
                                </div>
                              </div>
                            ))}
                          </div>
                          {activeKel.perlu_tinjau_profil && (
                            <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
                              Profil memerlukan peninjauan lebih lanjut.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                )
              })()}

              {/* TINGKAT 2: DAFTAR WILAYAH / TABEL UTAMA PERTANYAAN */}
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-bold text-gray-800">
                    Daftar Wilayah Terurut ({wilayahView.rows?.length || 0} baris) — {activeSortLabel}
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedQuestionId === 'P6' && (
                      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter kategori kebutuhan tabel">
                        {[
                          { value: 'SEMUA', label: 'Semua' },
                          { value: 'Sangat menonjol', label: 'Sangat menonjol' },
                          { value: 'Menonjol', label: 'Menonjol' },
                          { value: 'Perlu perhatian', label: 'Perlu perhatian' },
                          { value: 'Monitoring', label: 'Monitoring' },
                          { value: 'Tidak dinilai', label: 'Tidak dinilai' },
                        ].map((opt) => (
                          <button
                            key={opt.value}
                            type="button"
                            onClick={() => setSelectedNeedCategory(opt.value)}
                            className={`px-2 py-1 rounded-md text-[11px] font-semibold border transition ${
                              selectedNeedCategory === opt.value
                                ? 'bg-blue-600 text-white border-blue-600'
                                : 'bg-white text-gray-600 border-gray-200 hover:border-blue-300'
                            }`}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                    )}
                    {(selectedQuestionId === 'P7' || selectedQuestionId === 'P8') && (
                      <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter tingkat perhatian tabel">
                        {[
                          { value: 'SEMUA', label: 'Semua' },
                          { value: 'Sangat menonjol', label: 'Sangat menonjol' },
                          { value: 'Menonjol', label: 'Menonjol' },
                          { value: 'Perlu perhatian', label: 'Perlu perhatian' },
                        ].map((opt) => (
                          <button
                            key={opt.value}
                            type="button"
                            onClick={() => setSelectedAttentionTier(opt.value)}
                            className={`px-2 py-1 rounded-md text-[11px] font-semibold border transition ${
                              selectedAttentionTier === opt.value
                                ? 'bg-blue-600 text-white border-blue-600'
                                : 'bg-white text-gray-600 border-gray-200 hover:border-blue-300'
                            }`}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                    )}
                    {selectedKecamatan !== 'SEMUA' && (
                      <span className="text-[11px] text-gray-500">
                        Filter aktif: {selectedKecamatan} (ranking asli Kota Dumai 1–36 tetap dipertahankan)
                      </span>
                    )}
                  </div>
                </div>

                <div className="overflow-x-auto rounded-lg border border-gray-100 max-h-[420px]">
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
                          key={`${row.kode_wilayah || row.kecamatan || row.nama_wilayah || 'row'}-${row.fitur || ''}-${row.rule_id || ''}-${row.indikator || ''}`}
                          onClick={() => {
                            if (selectedQuestionId === 'P12' && row.kode_wilayah) {
                              setSelectedKelurahan(String(row.kode_wilayah))
                            }
                          }}
                          className={selectedQuestionId === 'P12' ? 'hover:bg-blue-50/60 cursor-pointer' : 'hover:bg-slate-50/70'}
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

              {/* P5: Keterangan kecil di bawah tabel */}
              {selectedQuestionId === 'P5' && (activeQuestion.secondary_chart?.thresholds || []).length > 0 && (
                <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-gray-100 text-[11px] text-gray-600">
                  <span className="font-semibold text-gray-700">Keterangan Tingkat Kebutuhan:</span>
                  {activeQuestion.secondary_chart.thresholds.map((t) => (
                    <span key={t.kategori} className="inline-flex items-center gap-1">
                      <Badge variant={getBadgeVariant(t.kategori)} size="xs">{t.kategori}</Badge>
                      <span>({t.rentang})</span>
                    </span>
                  ))}
                </div>
              )}

              {/* TINGKAT 3: DETAIL ANALISIS, PARAMETER & EVALUASI MODEL */}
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
                    ? 'Sembunyikan Detail Analisis & Evaluasi Model'
                    : `Lihat Detail Analisis & Evaluasi (${activeQuestion.metode})`}
                </button>

                {showTechnicalDetails && (
                  <div className="mt-3 space-y-3 bg-slate-50/70 border border-gray-200 rounded-xl p-4">
                    {selectedQuestionId === 'P2' && activeQuestion.detail_teknis?.semua_model_evaluasi && (
                      <div className="space-y-2">
                        <p className="text-xs font-bold text-gray-800">
                          Evaluasi Seluruh Model Regresi (Skenario A &amp; B — Tahun Uji 2025) · Rumus Utama: {activeQuestion.detail_teknis.formula_utama}
                        </p>
                        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600">
                              <tr>
                                <th className="px-3 py-2">Skenario</th>
                                <th className="px-3 py-2">Metode</th>
                                <th className="px-3 py-2 text-right">RMSE (pp)</th>
                                <th className="px-3 py-2 text-right">MAE (pp)</th>
                                <th className="px-3 py-2 text-right">R² Level</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {activeQuestion.detail_teknis.semua_model_evaluasi.map((m, i) => (
                                <tr key={i} className={m.is_primary ? 'bg-blue-50/70 font-semibold' : ''}>
                                  <td className="px-3 py-1.5">Skenario {m.skenario}</td>
                                  <td className="px-3 py-1.5">
                                    {m.metode}{' '}
                                    {m.is_primary && <Badge variant="info" size="xs">Utama</Badge>}
                                  </td>
                                  <td className="px-3 py-1.5 text-right font-mono">{m.rmse}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{m.mae}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{m.r2}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {selectedQuestionId === 'P3' && activeQuestion.detail_teknis?.perbandingan_konfigurasi && (
                      <div className="space-y-2">
                        <p className="text-xs font-bold text-gray-800">
                          Perbandingan Konfigurasi Clustering (Referensi 2023–2025 · N=108)
                        </p>
                        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600">
                              <tr>
                                <th className="px-3 py-2">Metode</th>
                                <th className="px-3 py-2">Pembobotan</th>
                                <th className="px-3 py-2 text-right">Cluster (K)</th>
                                <th className="px-3 py-2 text-right">Silhouette</th>
                                <th className="px-3 py-2 text-right">Davies-Bouldin</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {activeQuestion.detail_teknis.perbandingan_konfigurasi.map((cfg, i) => (
                                <tr key={i} className={cfg.utama ? 'bg-blue-50/60 font-semibold' : ''}>
                                  <td className="px-3 py-1.5">{cfg.metode}</td>
                                  <td className="px-3 py-1.5">{cfg.bobot}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{cfg.jumlah_cluster}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{cfg.silhouette}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{cfg.davies_bouldin}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {selectedQuestionId === 'P10' && activeQuestion.secondary_chart?.sensitivity_summary && (
                      <div className="space-y-2">
                        <p className="text-xs font-bold text-gray-800">
                          Matriks Sensitivitas 5 Skenario TOPSIS ({selectedYear})
                        </p>
                        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600">
                              <tr>
                                <th className="px-3 py-2">Skenario</th>
                                <th className="px-3 py-2 text-right">Korelasi vs Setara</th>
                                <th className="px-3 py-2 text-right">Top-10 Bertahan</th>
                                <th className="px-3 py-2 text-right">Retensi</th>
                                <th className="px-3 py-2">Prioritas #1</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {activeQuestion.secondary_chart.sensitivity_summary.map((s, i) => (
                                <tr key={i}>
                                  <td className="px-3 py-1.5 font-medium">{s.skenario}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{s.korelasi_vs_setara}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{s.top10_bertahan}/10</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{s.retensi_pct}%</td>
                                  <td className="px-3 py-1.5">{s.prioritas_1} ({s.preferensi_1})</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {selectedQuestionId === 'P11' && activeQuestion.secondary_chart?.yearly_summary && (
                      <div className="space-y-2">
                        <p className="text-xs font-bold text-gray-800">
                          Ringkasan Kemiskinan Agregat Kota, Cluster &amp; Prioritas #1 (2023–2026)
                        </p>
                        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600">
                              <tr>
                                <th className="px-3 py-2">Tahun</th>
                                <th className="px-3 py-2 text-right">Kemiskinan Agregat</th>
                                <th className="px-3 py-2 text-right">C01 / C02</th>
                                <th className="px-3 py-2 text-right">Usulan Program</th>
                                <th className="px-3 py-2">Prioritas #1 TOPSIS</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {activeQuestion.secondary_chart.yearly_summary.map((y) => (
                                <tr key={y.tahun}>
                                  <td className="px-3 py-1.5 font-mono font-semibold">{y.tahun}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{y.kemiskinan_label}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{y.c01_count} / {y.c02_count}</td>
                                  <td className="px-3 py-1.5 text-right font-mono">{y.jumlah_rekomendasi}</td>
                                  <td className="px-3 py-1.5">{y.prioritas_1} ({y.preferensi_1})</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {['P4', 'P12'].includes(selectedQuestionId) && (activeQuestion.tabel || []).length > 0 && (
                      <div className="space-y-1.5">
                        <p className="text-xs font-bold text-gray-800">
                          Tabel Acuan Model ({activeQuestion.metode})
                        </p>
                        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white max-h-[320px]">
                          <table className="w-full text-xs text-left">
                            <thead className="bg-gray-50 text-gray-600 sticky top-0">
                              <tr>
                                {(activeQuestion.kolom_tabel || []).map((col) => (
                                  <th key={col.key} className="px-3 py-2 font-semibold whitespace-nowrap">
                                    {col.label}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                              {(activeQuestion.tabel || []).map((row, idx) => (
                                <tr key={idx} className="hover:bg-slate-50/70">
                                  {(activeQuestion.kolom_tabel || []).map((col) => (
                                    <td key={col.key} className="px-3 py-1.5 text-gray-700 whitespace-nowrap">
                                      {renderTableCell(col, row[col.key])}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    <p className="text-[11px] text-gray-600">
                      <strong>Status Model &amp; Keterbatasan:</strong> Seluruh hasil SITUAH v1.1.0 dihitung dari 5 model utama dan data simulasi teknis tahun {selectedYear}; setiap rekomendasi bersifat usulan teknis dan bukan keputusan kebijakan resmi tanpa verifikasi instansi.
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
