import { formatNumber, formatPercent } from '@/utils/formatters'

export const MAP_INDICATORS = [
  {
    key: 'bansos',
    label: 'Bantuan Sosial',
    shortLabel: 'Rasio Bansos',
    unitLabel: '%',
    getValue: (w) => Number(w?.rasio_penerima_bansos ?? w?.persentase ?? 0),
    formatShort: (w) => formatPercent(w?.rasio_penerima_bansos ?? w?.persentase ?? 0),
    getDetails: (w) => [
      {
        label: 'Rasio Penerima',
        value: `${formatPercent(w?.rasio_penerima_bansos ?? w?.persentase ?? 0)} (${formatNumber(w?.total_bansos || 0)})`,
      },
      {
        label: 'PBI-JK / PKH / Sembako',
        value: `${formatNumber(w?.pbi_jk || 0)} / ${formatNumber(w?.pkh || 0)} / ${formatNumber(w?.sembako || 0)}`,
      },
    ],
  },
  {
    key: 'pendidikan',
    label: 'Pendidikan (SD–SMP–SMA)',
    shortLabel: 'Kerusakan SD–SMP–SMA',
    unitLabel: '%',
    getValue: (w) => Number(w?.persen_rusak_sd_smp ?? 0),
    formatShort: (w) => formatPercent(w?.persen_rusak_sd_smp ?? 0),
    getDetails: (w) => [
      {
        label: 'Ruang Kelas Rusak',
        value: `${formatPercent(w?.persen_rusak_sd_smp ?? 0)} (${formatNumber(w?.ruang_rusak_sd_smp || 0)}/${formatNumber(w?.total_ruang_sd_smp || 0)} ruang)`,
      },
      {
        label: 'Sekolah & Peserta Didik',
        value: `${formatNumber(w?.jumlah_sekolah_sd_smp || w?.jumlah_sekolah || 0)} sekolah • ${formatNumber(w?.peserta_didik || 0)} siswa`,
      },
    ],
  },
  {
    key: 'tenaga_kerja',
    label: 'Tenaga Kerja',
    shortLabel: 'Belum Bekerja',
    unitLabel: '%',
    getValue: (w) => Number(w?.persen_belum_bekerja ?? 0),
    formatShort: (w) => formatPercent(w?.persen_belum_bekerja ?? 0),
    getDetails: (w) => [
      {
        label: 'Belum / Tidak Bekerja',
        value: `${formatPercent(w?.persen_belum_bekerja ?? 0)} (${formatNumber(w?.belum_bekerja || 0)})`,
      },
      {
        label: 'Penduduk Bekerja',
        value: `${formatPercent(w?.persen_bekerja ?? 0)} (${formatNumber(w?.bekerja || 0)})`,
      },
    ],
  },
  {
    key: 'disabilitas',
    label: 'Disabilitas',
    shortLabel: 'Disabilitas (‰)',
    unitLabel: '‰',
    getValue: (w) => Number(w?.disabilitas_per_1000 ?? 0),
    formatShort: (w) => `${Number(w?.disabilitas_per_1000 ?? 0).toFixed(2).replace('.', ',')}‰`,
    getDetails: (w) => [
      {
        label: 'Total Disabilitas',
        value: `${formatNumber(w?.disabilitas || 0)} jiwa`,
      },
      {
        label: 'Rasio per 1.000 Pddk',
        value: `${Number(w?.disabilitas_per_1000 ?? 0).toFixed(2).replace('.', ',')}‰`,
      },
    ],
  },
  {
    key: 'kesehatan',
    label: 'Kesehatan',
    shortLabel: 'Faskes & Imunisasi',
    unitLabel: 'unit',
    getValue: (w) => Number(w?.total_bayi_terimunisasi ?? w?.jumlah_fasilitas_kesehatan ?? 0),
    formatShort: (w) =>
      `${formatNumber(w?.jumlah_fasilitas_kesehatan || 0)} faskes • ${formatNumber(w?.total_bayi_terimunisasi || 0)} bayi`,
    getDetails: (w) => [
      {
        label: 'Fasilitas Kesehatan',
        value: `${formatNumber(w?.jumlah_fasilitas_kesehatan || 0)} unit aktif`,
      },
      {
        label: 'Bayi Terimunisasi',
        value: `${formatNumber(w?.total_bayi_terimunisasi || 0)} bayi`,
      },
    ],
  },
  {
    key: 'kependudukan',
    label: 'Kependudukan',
    shortLabel: 'Penduduk',
    unitLabel: 'jiwa',
    getValue: (w) => Number(w?.penduduk ?? 0),
    formatShort: (w) => `${formatNumber(w?.penduduk || 0)} jiwa`,
    getDetails: (w) => [
      {
        label: 'Jumlah Penduduk',
        value: `${formatNumber(w?.penduduk || 0)} jiwa`,
      },
      {
        label: 'Laki-laki / Perempuan',
        value: `${formatNumber(w?.laki_laki || 0)} / ${formatNumber(w?.perempuan || 0)}`,
      },
    ],
  },
]

export const ALL_MAP_INDICATOR_KEYS = MAP_INDICATORS.map((ind) => ind.key)

export function getActiveIndicators(selectedKeys) {
  if (!Array.isArray(selectedKeys)) return MAP_INDICATORS
  const keySet = new Set(selectedKeys)
  return MAP_INDICATORS.filter((ind) => keySet.has(ind.key))
}

/**
 * Menghitung peringkat & kategori (Tinggi / Sedang / Rendah) per kecamatan
 * berdasarkan indikator yang sedang dicentang pada checkbox.
 */
export function computeWilayahMetrics(wilayahData = [], selectedKeys = ALL_MAP_INDICATOR_KEYS) {
  const activeIndicators = getActiveIndicators(selectedKeys)
  if (!wilayahData.length || !activeIndicators.length) {
    return wilayahData.map((w) => ({
      ...w,
      computedRank: null,
      computedKategori: null,
      computedDisplayValue: '-',
    }))
  }

  // Hitung peringkat untuk setiap indikator aktif (nilai lebih tinggi = peringkat lebih awal/tinggi)
  const rankMaps = activeIndicators.map((ind) => {
    const sorted = [...wilayahData].sort((a, b) => ind.getValue(b) - ind.getValue(a))
    const map = new Map()
    sorted.forEach((item, idx) => {
      const idKey = (item.id || item.nama || '').toLowerCase()
      map.set(idKey, idx + 1)
    })
    return map
  })

  const scored = wilayahData.map((w) => {
    const idKey = (w.id || w.nama || '').toLowerCase()
    const avgRank =
      rankMaps.reduce((sum, rMap) => sum + (rMap.get(idKey) ?? wilayahData.length), 0) /
      rankMaps.length
    const primaryValue = activeIndicators[0].getValue(w)

    return {
      ...w,
      _avgRank: avgRank,
      _primaryValue: primaryValue,
    }
  })

  const ordered = [...scored].sort((a, b) => {
    if (activeIndicators.length === 1) {
      return b._primaryValue - a._primaryValue
    }
    if (a._avgRank !== b._avgRank) {
      return a._avgRank - b._avgRank
    }
    return Number(b.rasio_penerima_bansos || 0) - Number(a.rasio_penerima_bansos || 0)
  })

  const rankLookup = new Map()
  ordered.forEach((item, idx) => {
    const rank = idx + 1
    const kategori = rank <= 2 ? 'Tinggi' : rank <= 5 ? 'Sedang' : 'Rendah'
    const idKey = (item.id || item.nama || '').toLowerCase()
    rankLookup.set(idKey, { rank, kategori })
  })

  return wilayahData.map((w) => {
    const idKey = (w.id || w.nama || '').toLowerCase()
    const meta = rankLookup.get(idKey) || { rank: null, kategori: null }
    const displayValue =
      activeIndicators.length === 1
        ? activeIndicators[0].formatShort(w)
        : `#${meta.rank} • ${activeIndicators[0].formatShort(w)}`

    return {
      ...w,
      computedRank: meta.rank,
      computedKategori: meta.kategori,
      computedDisplayValue: displayValue,
    }
  })
}
