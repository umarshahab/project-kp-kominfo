import React, { useMemo, useState } from 'react'
import { Bar } from 'react-chartjs-2'
import { Card, CardContent } from '@/components/ui/Card'
import '@/components/charts/chartSetup'

const formatNumber = (value, maxDigits = 1) =>
  Number(value || 0).toLocaleString('id-ID', { maximumFractionDigits: maxDigits })

const SHORT_BY_KOLOM = {
  pendidikan__rasio_putus_tercatat_pct: 'Putus Sekolah',
  pendidikan__rasio_anak_tidak_sekolah_pct: 'Anak Tdk Sekolah',
  kesehatan__cakupan_balita_terlayani_pct: 'Layanan Balita',
  kesehatan__cakupan_anc6_pct: 'Kunjungan ANC6',
  kesehatan__cakupan_jkn_aktif_pct: 'JKN Aktif',
  kesehatan__cakupan_imunisasi_dasar_lengkap_pct: 'Imunisasi IDL',
  ekonomi__pendapatan_indikator_rp: 'Pendapatan (Rp)',
  ekonomi__rasio_pengeluaran_pendapatan_pct: 'Rasio Pengeluaran',
  sosial__total_terlantar_per_1000_penduduk: 'Terlantar /1k',
  sosial__cakupan_layanan_terlantar_pct: 'Layanan Terlantar',
  sosial__disabilitas_tercatat_per_1000_penduduk: 'Disabilitas /1k',
  sosial__pekerja_sosial_per_10000_penduduk: 'Pekerja Sos /10k',
}

export function InsightTrendsChart({
  tahun = 2026,
  distribusiCluster = {},
  perbandinganIndikator = [],
  pendidikanSd = {},
  kependudukan = {},
  tenagaKerja = {},
}) {
  const [scaleMode, setScaleMode] = useState('normalized')

  const milestones = [
    {
      label: 'Klaster C01 (C1)',
      value: `${distribusiCluster?.C1?.jumlah ?? 0} Kel`,
      sub: `${formatNumber(distribusiCluster?.C1?.persentase ?? 0)}%`,
    },
    {
      label: 'Klaster C02 (C2)',
      value: `${distribusiCluster?.C2?.jumlah ?? 0} Kel`,
      sub: `${formatNumber(distribusiCluster?.C2?.persentase ?? 0)}%`,
    },
    {
      label: 'Tenaga Kerja Bekerja',
      value: tenagaKerja?.tersedia ? `${formatNumber(tenagaKerja.persen_bekerja)}%` : '-',
      sub: String(tahun),
    },
    {
      label: 'Kerusakan SD–SMP',
      value: pendidikanSd?.tersedia ? `${formatNumber(pendidikanSd.persen_rusak_kota)}%` : '-',
      sub: 'Kota Dumai',
    },
    {
      label: 'Pertumbuhan Penduduk',
      value: kependudukan?.tersedia
        ? `${kependudukan.perubahan_persen > 0 ? '+' : ''}${formatNumber(kependudukan.perubahan_persen, 2)}%`
        : '-',
      sub:
        kependudukan?.periode_awal && kependudukan?.periode_akhir
          ? `${kependudukan.periode_awal}–${kependudukan.periode_akhir}`
          : 'Antar-Periode',
    },
  ]

  const preparedItems = useMemo(() => {
    return perbandinganIndikator.map((item) => {
      const c1Raw = Number(item.rata_rata_c1 || 0)
      const c2Raw = Number(item.rata_rata_c2 || 0)
      const maxVal = Math.max(c1Raw, c2Raw, 0)
      const c1Rel = maxVal > 0 ? Number(((c1Raw / maxVal) * 100).toFixed(1)) : 0
      const c2Rel = maxVal > 0 ? Number(((c2Raw / maxVal) * 100).toFixed(1)) : 0
      const shortName =
        SHORT_BY_KOLOM[item.kolom] ||
        (String(item.nama || '').length > 18
          ? `${String(item.nama).slice(0, 16)}…`
          : item.nama)

      return {
        ...item,
        shortName,
        c1Raw,
        c2Raw,
        c1Rel,
        c2Rel,
      }
    })
  }, [perbandinganIndikator])

  const isNormalized = scaleMode === 'normalized'

  const chartData = useMemo(
    () => ({
      labels: preparedItems.map((item) => item.shortName),
      datasets: [
        {
          label: 'Rata-rata Klaster C01 (C1)',
          data: preparedItems.map((item) => (isNormalized ? item.c1Rel : item.c1Raw)),
          backgroundColor: '#2663a3',
          borderRadius: 6,
          barPercentage: 0.72,
          categoryPercentage: 0.68,
        },
        {
          label: 'Rata-rata Klaster C02 (C2)',
          data: preparedItems.map((item) => (isNormalized ? item.c2Rel : item.c2Raw)),
          backgroundColor: '#10b981',
          borderRadius: 6,
          barPercentage: 0.72,
          categoryPercentage: 0.68,
        },
      ],
    }),
    [preparedItems, isNormalized]
  )

  const chartOptions = useMemo(
    () => ({
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: 'index',
        intersect: false,
      },
      plugins: {
        legend: {
          position: 'top',
          align: 'end',
          labels: {
            boxWidth: 10,
            boxHeight: 10,
            usePointStyle: true,
            font: { family: "'Inter', sans-serif", size: 11 },
            color: '#374151',
          },
        },
        tooltip: {
          backgroundColor: '#1F2937',
          padding: 10,
          cornerRadius: 8,
          titleFont: { family: "'Inter', sans-serif", size: 12 },
          bodyFont: { family: "'Inter', sans-serif", size: 11 },
          callbacks: {
            title: (items) => {
              const idx = items?.[0]?.dataIndex ?? 0
              return preparedItems[idx]?.nama || items?.[0]?.label || ''
            },
            label: (context) => {
              const idx = context.dataIndex
              const row = preparedItems[idx]
              if (!row) return ''
              const isC1 = context.datasetIndex === 0
              const rawVal = isC1 ? row.c1Raw : row.c2Raw
              const relVal = isC1 ? row.c1Rel : row.c2Rel
              const unitStr = row.satuan ? ` ${row.satuan}` : ''
              return ` ${isC1 ? 'Klaster C01' : 'Klaster C02'}: ${formatNumber(rawVal, 2)}${unitStr} (${formatNumber(relVal, 1)}% skala relatif)`
            },
          },
        },
      },
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: isNormalized ? 105 : undefined,
          grid: { color: '#F1F5F9' },
          ticks: {
            font: { family: "'Inter', sans-serif", size: 10 },
            color: '#6B7280',
            callback: (value) =>
              isNormalized ? `${value}%` : Number(value).toLocaleString('id-ID'),
          },
        },
        x: {
          grid: { display: false },
          ticks: {
            font: { family: "'Inter', sans-serif", size: 10 },
            color: '#374151',
          },
        },
      },
    }),
    [preparedItems, isNormalized]
  )

  return (
    <Card className="border border-gray-200/90 rounded-2xl bg-white shadow-2xs">
      <CardContent className="p-5 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm sm:text-base font-bold text-gray-900">
              Ringkasan Tren & Indikator Utama Kota Dumai
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              Perbandingan 12 indikator multisektor antar klaster SITUAH v1.1.0 serta capaian sektoral Kota Dumai
            </p>
          </div>

          {perbandinganIndikator.length > 0 && (
            <div className="inline-flex self-start sm:self-auto rounded-lg border border-gray-200 bg-gray-50 p-0.5 text-[11px] font-medium">
              <button
                type="button"
                onClick={() => setScaleMode('normalized')}
                className={`rounded-md px-2.5 py-1 transition-colors ${
                  isNormalized
                    ? 'bg-white text-primary font-semibold shadow-2xs'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                Skala Seimbang (%)
              </button>
              <button
                type="button"
                onClick={() => setScaleMode('raw')}
                className={`rounded-md px-2.5 py-1 transition-colors ${
                  !isNormalized
                    ? 'bg-white text-primary font-semibold shadow-2xs'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                Nilai Rata-rata Asli
              </button>
            </div>
          )}
        </div>

        {/* Horizontal Milestone Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 py-3 px-2 bg-slate-50/70 rounded-xl border border-gray-100 text-center">
          {milestones.map((m) => (
            <div key={m.label} className="flex flex-col items-center gap-1.5">
              <span className="text-base font-extrabold text-[#2663a3] font-mono">{m.value}</span>
              <span className="w-2 h-2 rounded-full bg-[#2663a3]" />
              <span className="text-[11px] font-semibold text-gray-700 leading-tight">{m.label}</span>
              <span className="text-[10px] text-gray-400">{m.sub}</span>
            </div>
          ))}
        </div>

        {preparedItems.length > 0 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-gray-500">
              <span>
                {isNormalized
                  ? 'Perbandingan C01 vs C02 dinormalisasi (0–100% terhadap nilai tertinggi tiap indikator) agar seluruh 12 indikator proporsional.'
                  : 'Nilai rata-rata satuan asli per kelurahan pada Klaster C01 dan C02.'}
              </span>
            </div>

            <div style={{ height: 250 }}>
              <Bar data={chartData} options={chartOptions} />
            </div>

            {/* Ringkasan Nilai Asli di Bawah Grafik */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 pt-2 border-t border-gray-100">
              {preparedItems.map((item) => (
                <div
                  key={item.kolom || item.nama}
                  className="rounded-lg bg-slate-50/80 border border-slate-100 px-2.5 py-2 text-[11px]"
                >
                  <p className="font-semibold text-gray-800 truncate" title={item.nama}>
                    {item.shortName}
                  </p>
                  <div className="mt-1 flex items-center justify-between text-gray-600">
                    <span>C01:</span>
                    <span className="font-mono font-semibold text-[#2663a3]">
                      {formatNumber(item.c1Raw, 1)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-gray-600">
                    <span>C02:</span>
                    <span className="font-mono font-semibold text-emerald-600">
                      {formatNumber(item.c2Raw, 1)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
