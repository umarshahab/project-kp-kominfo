import React, { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Sparkles,
  Quote,
  Users,
  BookOpen,
  Briefcase,
  Heart,
  TrendingDown,
  TrendingUp,
  AlertTriangle,
  ArrowRight,
  Layers,
  HeartPulse,
  Lightbulb,
  CheckCircle2,
  Share2,
} from 'lucide-react'

import { useAuthStore } from '@/store/useAuthStore'
import { dashboardApi, geoApi } from '@/api'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/Card'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/ErrorState'
import { MapLegend } from '@/components/map/MapLegend'
import {
  ALL_MAP_INDICATOR_KEYS,
  MAP_INDICATORS,
  computeWilayahMetrics,
} from '@/components/map/mapIndicators'
import { cn } from '@/utils/cn'

const AreaTrendChart = lazy(() =>
  import('@/components/charts/AreaTrendChart').then((m) => ({ default: m.AreaTrendChart }))
)
const MapChoropleth = lazy(() =>
  import('@/components/map/MapChoropleth').then((m) => ({ default: m.MapChoropleth }))
)
const MLSummaryCard = lazy(() =>
  import('./MLSummaryCard').then((m) => ({ default: m.MLSummaryCard }))
)

function useNearViewport(rootMargin = '250px') {
  const ref = useRef(null)
  const [isNear, setIsNear] = useState(
    () => typeof IntersectionObserver === 'undefined'
  )

  useEffect(() => {
    if (isNear || !ref.current || typeof IntersectionObserver === 'undefined') {
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setIsNear(true)
          observer.disconnect()
        }
      },
      { rootMargin }
    )
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [isNear, rootMargin])

  return [ref, isNear]
}

const kpiIcons = {
  users: Users,
  'book-open': BookOpen,
  briefcase: Briefcase,
  heart: Heart,
}

const recIcons = [Users, BookOpen, HeartPulse]

export function DashboardPage() {
  const { user } = useAuthStore()
  const [selectedYear, setSelectedYear] = useState('2026')
  const [selectedKecamatanId, setSelectedKecamatanId] = useState(null)
  const [selectedMapIndicators, setSelectedMapIndicators] = useState(
    ALL_MAP_INDICATOR_KEYS
  )
  const [mapSectionRef, shouldLoadMap] = useNearViewport('250px')
  const [mlSectionRef, shouldLoadMl] = useNearViewport('250px')

  const isAllMapIndicators =
    selectedMapIndicators.length === ALL_MAP_INDICATOR_KEYS.length

  const handleToggleAllMapIndicators = () => {
    setSelectedMapIndicators((prev) =>
      prev.length === ALL_MAP_INDICATOR_KEYS.length ? [] : ALL_MAP_INDICATOR_KEYS
    )
  }

  const handleToggleMapIndicator = (key) => {
    setSelectedMapIndicators((prev) => {
      if (prev.includes(key)) {
        return prev.filter((k) => k !== key)
      }
      return ALL_MAP_INDICATOR_KEYS.filter((k) => k === key || prev.includes(k))
    })
  }

  // Queries
  const summaryQuery = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: dashboardApi.getSummary,
  })

  const trendQuery = useQuery({
    queryKey: ['dashboard-trend'],
    queryFn: dashboardApi.getTrend,
  })

  const correlationQuery = useQuery({
    queryKey: ['dashboard-correlation'],
    queryFn: dashboardApi.getCorrelation,
  })

  const topInsightQuery = useQuery({
    queryKey: ['dashboard-top-insight'],
    queryFn: dashboardApi.getTopInsight,
  })

  const recommendationsQuery = useQuery({
    queryKey: ['dashboard-recommendations'],
    queryFn: dashboardApi.getRecommendations,
  })

  const mapDataQuery = useQuery({
    queryKey: ['dashboard-map', selectedYear],
    queryFn: () => dashboardApi.getMapData({ tahun: selectedYear }),
    enabled: shouldLoadMap,
  })

  const geoQuery = useQuery({
    queryKey: ['geo-kecamatan'],
    queryFn: geoApi.getKecamatanGeoJson,
    staleTime: Infinity,
    enabled: shouldLoadMap,
  })

  return (
    <div className="space-y-6">
      {/* 1. Welcome Banner */}
      <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-[#2160A6] via-[#1B4F8B] to-[#163F70] text-white p-6 sm:p-8 shadow-lg animate-hero-entrance">
        <div className="absolute right-0 top-0 -mt-8 -mr-8 w-64 h-64 bg-white/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute left-1/3 bottom-0 -mb-10 w-48 h-48 bg-blue-300/10 rounded-full blur-xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/15 text-white text-xs font-medium mb-3 backdrop-blur-xs">
              <Sparkles className="w-3.5 h-3.5 text-amber-300" />
              <span>
                Executive Analytics Portal
                {summaryQuery.data?.tahun ? ` • Periode ${summaryQuery.data.tahun}` : ''}
              </span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white mb-2">
              Selamat Datang, {user?.name || 'Admin'}!
            </h1>
            <p className="text-sm text-blue-100/90 leading-relaxed">
              Dashboard terpadu SI TUAH menyajikan ringkasan indikator BANSOS, Pendidikan SD–SMP–SMA,
              Tenaga Kerja, dan Kesehatan di seluruh wilayah Kota Dumai untuk periode tahun berjalan.
            </p>
          </div>

          <div className="shrink-0 flex items-center gap-3 bg-white/10 backdrop-blur-md px-5 py-4 rounded-xl border border-white/15 text-right self-start md:self-center">
            <Quote className="w-6 h-6 text-amber-300 shrink-0 opacity-80" />
            <div className="text-left">
              <p className="text-xs font-semibold text-white tracking-wide">&ldquo;Data akurat, kebijakan tepat&rdquo;</p>
              <p className="text-[10px] text-blue-200">Diskominfo & Bappeda Kota Dumai</p>
            </div>
          </div>
        </div>
      </div>

      {/* 2. 4 Kartu KPI with staggered cascade */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {summaryQuery.isLoading
          ? Array.from({ length: 4 }).map((_, i) => (
              <Card key={i} className="p-4">
                <Skeleton className="h-4 w-24 mb-2" />
                <Skeleton className="h-8 w-32 mb-2" />
                <Skeleton className="h-3 w-40" />
              </Card>
            ))
          : summaryQuery.isError
          ? (
              <div className="col-span-full">
                <ErrorState onRetry={() => summaryQuery.refetch()} />
              </div>
            )
          : summaryQuery.data?.kpi?.map((kpi, idx) => {
              const Icon = kpiIcons[kpi.icon] || Users
              const colorClasses = {
                rose: 'border-l-rose-500 bg-rose-50 text-rose-600',
                blue: 'border-l-blue-500 bg-blue-50 text-blue-600',
                emerald: 'border-l-emerald-500 bg-emerald-50 text-emerald-600',
                amber: 'border-l-amber-500 bg-amber-50 text-amber-600',
              }[kpi.color] || 'border-l-primary bg-blue-50 text-primary'

              const staggerClass = ['stagger-1', 'stagger-2', 'stagger-3', 'stagger-4'][idx % 4]

              return (
                <Card
                  key={kpi.id}
                  className={`border-l-4 transition-all duration-200 hover:shadow-card-hover ${colorClasses.split(' ')[0]} animate-card-float ${staggerClass}`}
                >
                  <CardContent className="p-4 flex items-center justify-between">
                    <div>
                      <p className="text-xs font-medium text-gray-500">{kpi.title}</p>
                      <p className="text-2xl font-bold text-gray-900 mt-1">{kpi.value}</p>
                      <div className="flex items-center gap-1.5 mt-1 text-[11px] text-gray-500">
                        <span
                          className={`font-semibold ${
                            kpi.changeType === 'positive'
                              ? 'text-emerald-600'
                              : kpi.changeType === 'negative'
                              ? 'text-rose-600'
                              : 'text-gray-600'
                          }`}
                        >
                          {kpi.change}
                        </span>
                        <span>{kpi.changeLabel}</span>
                      </div>
                    </div>
                    <div
                      className={`w-12 h-12 rounded-xl flex items-center justify-center shrink-0 ${colorClasses.split(' ').slice(1).join(' ')}`}
                    >
                      <Icon className="w-6 h-6" />
                    </div>
                  </CardContent>
                </Card>
              )
            })}
      </div>

      {/* 3. Baris Grafik Tren & Korelasi */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Tren Indikator (7 Kolom) */}
        <div className="lg:col-span-7">
          <Card className="h-full flex flex-col">
            <CardHeader className="flex flex-row items-center justify-between pb-2 border-b border-gray-100">
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-primary" />
                <CardTitle>Tren Indikator</CardTitle>
              </div>
              <span className="text-[11px] font-medium text-gray-500 bg-gray-100 px-2 py-0.5 rounded">
                2023–2026 • Kota Dumai
              </span>
            </CardHeader>
            <CardContent className="p-5 flex-1 flex flex-col md:flex-row gap-5">
              {trendQuery.isLoading ? (
                <div className="flex-1 flex flex-col justify-center space-y-3 py-6">
                  <Skeleton className="h-44 w-full" />
                </div>
              ) : trendQuery.isError ? (
                <div className="flex-1">
                  <ErrorState onRetry={() => trendQuery.refetch()} />
                </div>
              ) : (
                <>
                  <div className="flex-1 min-w-0">
                    <Suspense fallback={<Skeleton className="h-[250px] w-full rounded-xl" />}>
                      <AreaTrendChart data={trendQuery.data} height={250} />
                    </Suspense>
                  </div>

                  {/* Panel Ringkasan Tren (Kanan Grafik) */}
                  <div className="w-full md:w-60 shrink-0 rounded-xl bg-[#f3f6fc] p-3.5 flex flex-col justify-center space-y-2.5 border border-blue-100/70">
                    <h4 className="text-xs font-bold text-gray-800 flex items-center gap-1.5">
                      <TrendingUp className="w-3.5 h-3.5 text-primary" /> Ringkasan Tren
                    </h4>
                    <div className="space-y-2">
                      {trendQuery.data?.summary?.map((item, idx) => {
                        const matchedSeries =
                          trendQuery.data?.series?.find((s) => s.name === item.name) ||
                          trendQuery.data?.series?.[idx]
                        const seriesColor =
                          item.color ||
                          matchedSeries?.color ||
                          ['#2160A6', '#F59E0B', '#10B981'][idx % 3]
                        const colorDesc =
                          item.colorLabel ||
                          {
                            '#2160A6': 'Garis Biru',
                            '#F59E0B': 'Garis Kuning',
                            '#10B981': 'Garis Hijau',
                          }[seriesColor.toUpperCase()] ||
                          'Garis Grafik'
                        return (
                          <div
                            key={idx}
                            className="flex items-center gap-2.5 p-2 rounded-lg bg-white/90 border border-white"
                          >
                            <span
                              className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
                              style={{
                                backgroundColor: `${seriesColor}1A`,
                                color: seriesColor,
                              }}
                            >
                              {item.direction === 'down' ? (
                                <TrendingDown className="w-3.5 h-3.5" />
                              ) : (
                                <TrendingUp className="w-3.5 h-3.5" />
                              )}
                            </span>
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5">
                                <span
                                  className="w-2 h-2 rounded-full shrink-0"
                                  style={{ backgroundColor: seriesColor }}
                                />
                                <p className="text-xs font-semibold text-gray-800 truncate">
                                  {item.name}
                                </p>
                              </div>
                              <p className="text-[11px] text-gray-500 truncate mt-0.5">
                                {colorDesc} • {item.label}
                              </p>
                            </div>
                          </div>
                        )
                      })}
                    </div>
                    {typeof trendQuery.data?.pop_pct === 'number' && (
                      <p className="text-[11px] text-gray-500 pt-2 border-t border-blue-100/80 leading-snug">
                        Penduduk {trendQuery.data.pop_pct >= 0 ? '+' : ''}
                        {trendQuery.data.pop_pct.toFixed(2).replace('.', ',')}% •{' '}
                        {Number(trendQuery.data.total_imunisasi || 0).toLocaleString('id-ID')} bayi terimunisasi
                      </p>
                    )}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Correlation / Matriks Korelasi (5 Kolom — Side-by-side Table + Highlight Box) */}
        <div className="lg:col-span-5">
          <Card className="h-full flex flex-col">
            <CardHeader className="flex flex-row items-center justify-between pb-2 border-b border-gray-100">
              <div className="flex items-center gap-2">
                <Share2 className="w-4 h-4 text-primary" />
                <CardTitle>Correlation</CardTitle>
              </div>
              <span className="text-[11px] text-gray-400">Terhadap Kemiskinan (SITUAH)</span>
            </CardHeader>
            <CardContent className="p-5 flex-1">
              {correlationQuery.isLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : correlationQuery.isError ? (
                <ErrorState onRetry={() => correlationQuery.refetch()} />
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 h-full items-stretch">
                  <div className="sm:col-span-7 overflow-hidden rounded-lg border border-gray-100">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[#f3f6fc] text-gray-700 font-semibold border-b border-gray-100">
                        <tr>
                          <th className="px-3 py-2">Variabel</th>
                          <th className="px-3 py-2 text-right">Korelasi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-50 font-medium">
                        {correlationQuery.data?.matrix?.map((row, idx) => (
                          <tr key={idx} className="hover:bg-slate-50/50">
                            <td className="px-3 py-2.5 text-gray-700">{row.variable}</td>
                            <td
                              className={`px-3 py-2.5 text-right font-mono font-semibold ${
                                String(row.score).startsWith('+')
                                  ? 'text-rose-600'
                                  : 'text-blue-600'
                              }`}
                            >
                              {row.score}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {/* Kartu Korelasi Tertinggi (Sisi Kanan di Dalam Card) */}
                  {correlationQuery.data?.highest && (
                    <div className="sm:col-span-5 p-3.5 rounded-xl bg-[#f3f6fc] border border-blue-100/70 flex flex-col justify-center text-center">
                      <span className="text-[11px] font-medium text-gray-600">
                        Korelasi tertinggi
                      </span>
                      <span className="font-bold text-gray-900 text-sm mt-2 leading-tight">
                        {correlationQuery.data.highest.variable}
                      </span>
                      <span className="text-base font-extrabold text-[#cd3537] font-mono mt-1">
                        {correlationQuery.data.highest.score}
                      </span>
                      <p className="text-[11px] text-gray-600 leading-relaxed mt-2">
                        {correlationQuery.data.highest.description}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* 4. Top Insight Card */}
      {topInsightQuery.isLoading ? (
        <Skeleton className="h-24 w-full rounded-card" />
      ) : topInsightQuery.data ? (
        <Card>
          <CardHeader className="flex flex-row items-center gap-2 pb-2 border-b border-gray-100">
            <Lightbulb className="w-4 h-4 text-primary" />
            <CardTitle>{topInsightQuery.data.title || 'Top Insight'}</CardTitle>
          </CardHeader>
          <CardContent className="p-5">
            <div className="p-4 rounded-xl bg-[#f3f6fc] flex items-start sm:items-center gap-4">
              <div className="w-11 h-11 rounded-xl bg-primary text-white flex items-center justify-center shrink-0 shadow-sm">
                <AlertTriangle className="w-5 h-5 text-amber-300" />
              </div>
              <p className="text-xs sm:text-sm font-medium text-gray-900 leading-relaxed">
                {topInsightQuery.data.text}
              </p>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* 5. Rekomendasi (3 Kartu Bernomor dalam Card) */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between pb-3 border-b border-gray-100">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <CardTitle>Rekomendasi</CardTitle>
          </div>
          <Link
            to="/rekomendasi"
            className="text-xs font-semibold text-primary hover:underline flex items-center gap-1"
          >
            <span>Lihat Semua Rekomendasi</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </CardHeader>
        <CardContent className="p-5">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {recommendationsQuery.isLoading
              ? Array.from({ length: 3 }).map((_, i) => (
                  <div key={i} className="p-4 rounded-xl bg-[#f3f6fc]">
                    <Skeleton className="h-6 w-8 mb-3" />
                    <Skeleton className="h-5 w-3/4 mb-2" />
                    <Skeleton className="h-12 w-full" />
                  </div>
                ))
              : recommendationsQuery.data?.map((rec, idx) => {
                  const Icon = recIcons[idx % recIcons.length] || Users
                  return (
                    <Link
                      key={rec.number || idx}
                      to="/rekomendasi"
                      className="group focus:outline-none"
                    >
                      <div className="p-5 h-full rounded-xl bg-[#f3f6fc] hover:bg-blue-50/90 border border-blue-100/60 flex flex-col justify-between transition-all duration-200">
                        <div>
                          <div className="flex items-center gap-3 mb-3">
                            <span className="w-7 h-7 rounded-full bg-white text-gray-900 text-xs font-bold flex items-center justify-center shadow-2xs">
                              {rec.number || idx + 1}
                            </span>
                            <div className="w-8 h-8 rounded-lg bg-white text-primary flex items-center justify-center group-hover:bg-primary group-hover:text-white transition-colors">
                              <Icon className="w-4 h-4" />
                            </div>
                          </div>
                          <h4 className="text-sm font-semibold text-gray-900 group-hover:text-primary transition-colors leading-snug">
                            {rec.title}
                          </h4>
                          <p className="text-xs text-gray-600 mt-2 leading-relaxed">
                            {rec.description}
                          </p>
                        </div>
                      </div>
                    </Link>
                  )
                })}
          </div>
        </CardContent>
      </Card>

      {/* 6. Peta Wilayah Sebaran Kerentanan Sosial & Rasio Bansos */}
      <div ref={mapSectionRef}>
        <Card className="overflow-hidden">
        <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-gray-100 gap-3">
          <div>
            <CardTitle className="text-base sm:text-lg">
              Peta Wilayah Prioritas & Kerentanan Sosial
            </CardTitle>
            <p className="text-xs text-gray-500 mt-0.5">
              Peta interaktif OpenStreetMap 7 kecamatan Kota Dumai berdasarkan rasio penerima BANSOS dan indikator kerentanan sosial
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span className="text-xs font-medium text-gray-600">Periode:</span>
            <select
              value={selectedYear}
              onChange={(e) => setSelectedYear(e.target.value)}
              className="px-3 py-1.5 bg-white border border-gray-300 rounded-lg text-xs font-semibold text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20 cursor-pointer shadow-xs"
            >
              <option value="2026">2026 (Terbaru)</option>
              <option value="2025">2025</option>
              <option value="2024">2024</option>
              <option value="2023">2023</option>
            </select>
          </div>
        </CardHeader>

        <CardContent className="p-4 sm:p-6 space-y-5">
          {!shouldLoadMap || mapDataQuery.isLoading || geoQuery.isLoading ? (
            <div className="h-[460px] w-full flex flex-col items-center justify-center bg-slate-50 rounded-xl space-y-3">
              <div className="w-10 h-10 border-4 border-primary border-t-transparent rounded-full animate-spin" />
              <p className="text-xs text-gray-500 font-medium">Memuat peta wilayah Kota Dumai...</p>
            </div>
          ) : mapDataQuery.isError || geoQuery.isError ? (
            <div className="h-[460px] flex items-center justify-center">
              <ErrorState
                message="Gagal memuat batas wilayah atau data spasial Kota Dumai."
                onRetry={() => {
                  geoQuery.refetch()
                  mapDataQuery.refetch()
                }}
              />
            </div>
          ) : (
            (() => {
              const rawWilayah = mapDataQuery.data?.wilayah || []
              const enrichedWilayah = computeWilayahMetrics(
                rawWilayah,
                selectedMapIndicators
              )
              const sortedWilayah = [...enrichedWilayah].sort(
                (a, b) => (a.computedRank ?? 99) - (b.computedRank ?? 99)
              )
              const detailWilayah =
                (selectedKecamatanId &&
                  enrichedWilayah.find(
                    (w) =>
                      (w.id || w.nama || '').toLowerCase().replace(/\s+/g, '-') ===
                      selectedKecamatanId
                  )) ||
                sortedWilayah[0] ||
                null

              return (
                <>
                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
                    <div className="lg:col-span-8">
                      <Suspense fallback={<Skeleton className="h-[460px] w-full rounded-xl" />}>
                        <MapChoropleth
                          geojson={geoQuery.data}
                          wilayahData={rawWilayah}
                          selectedYear={selectedYear}
                          selectedId={selectedKecamatanId}
                          selectedIndicators={selectedMapIndicators}
                          onToggleIndicator={handleToggleMapIndicator}
                          onToggleAllIndicators={handleToggleAllMapIndicators}
                          onSelectKecamatan={(wil) =>
                            setSelectedKecamatanId(wil ? wil.id : null)
                          }
                          height="460px"
                        />
                      </Suspense>
                    </div>
                    <div className="lg:col-span-4">
                      <MapLegend
                        wilayahList={rawWilayah}
                        selectedId={selectedKecamatanId}
                        selectedIndicators={selectedMapIndicators}
                        onSelectKecamatan={(wil) =>
                          setSelectedKecamatanId(wil ? wil.id : null)
                        }
                      />
                    </div>
                  </div>

                  {/* Detail Peta Lengkap Semua Indikator untuk Wilayah Terpilih */}
                  {detailWilayah && (
                    <div className="rounded-xl border border-slate-200/90 bg-slate-50/70 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2">
                            <h4 className="text-sm font-bold text-gray-900">
                              Detail Indikator: Kecamatan {detailWilayah.nama}
                            </h4>
                            <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                              #{detailWilayah.computedRank ?? detailWilayah.prioritas}{' '}
                              {detailWilayah.computedKategori ?? detailWilayah.kategori}
                            </span>
                          </div>
                          <p className="text-[11px] text-gray-500 mt-0.5">
                            {selectedKecamatanId
                              ? 'Menampilkan rincian seluruh indikator sektoral untuk kecamatan terpilih.'
                              : 'Menampilkan rincian seluruh indikator untuk peringkat #1. Klik kecamatan lain di peta atau legenda untuk mengganti.'}
                          </p>
                        </div>

                        {selectedKecamatanId && (
                          <button
                            type="button"
                            onClick={() => setSelectedKecamatanId(null)}
                            className="text-xs font-medium text-primary hover:underline"
                          >
                            Reset Pilihan Wilayah
                          </button>
                        )}
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                        {MAP_INDICATORS.map((ind) => {
                          const isHighlighted =
                            !isAllMapIndicators && selectedMapIndicators.includes(ind.key)
                          const rows = ind.getDetails(detailWilayah)
                          return (
                            <div
                              key={ind.key}
                              className={cn(
                                'rounded-lg border p-3 bg-white transition-colors',
                                isHighlighted
                                  ? 'border-blue-300 ring-1 ring-blue-100'
                                  : 'border-slate-200/80'
                              )}
                            >
                              <div className="flex items-center justify-between gap-2 mb-1.5">
                                <span
                                  className={cn(
                                    'text-xs font-bold',
                                    isHighlighted ? 'text-primary' : 'text-gray-900'
                                  )}
                                >
                                  {ind.label}
                                </span>
                                {isHighlighted && (
                                  <span className="text-[10px] font-semibold text-primary bg-blue-50 px-1.5 py-0.5 rounded">
                                    Aktif
                                  </span>
                                )}
                              </div>
                              <div className="space-y-1">
                                {rows.map((row) => (
                                  <div
                                    key={row.label}
                                    className="flex items-baseline justify-between gap-2 text-[11px]"
                                  >
                                    <span className="text-gray-500 shrink-0">
                                      {row.label}:
                                    </span>
                                    <span className="font-semibold text-gray-800 text-right">
                                      {row.value}
                                    </span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  )}
                </>
              )
            })()
          )}
        </CardContent>
      </Card>
      </div>

      {/* 7. Ringkasan Model AI SITUAH v1.1.0 */}
      <div ref={mlSectionRef}>
        {shouldLoadMl ? (
          <Suspense fallback={<Skeleton className="h-44 w-full rounded-card" />}>
            <MLSummaryCard tahun={selectedYear} />
          </Suspense>
        ) : (
          <Skeleton className="h-44 w-full rounded-card" />
        )}
      </div>
    </div>
  )
}
