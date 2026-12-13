/**
 * Helper filter wilayah (Kecamatan / Kelurahan) dan pengurutan spesifik
 * untuk masing-masing 12 pertanyaan utama SITUAH v1.1.0 (P1–P12).
 */

export const SORT_OPTIONS_BY_QUESTION = {
  P1: [
    { value: 'pendapatan_asc', label: 'Pendapatan Terendah (dengan Kemiskinan)' },
    { value: 'indikator_desc', label: 'Indikator Terpilih Tertinggi' },
    { value: 'indikator_asc', label: 'Indikator Terpilih Terendah' },
    { value: 'kemiskinan_desc', label: 'Rasio Kemiskinan Tertinggi (2023–2025)', hideOn2026: true },
    { value: 'terlantar_desc', label: 'Penduduk Terlantar Tertinggi' },
    { value: 'disabilitas_desc', label: 'Disabilitas Tercatat Tertinggi' },
    { value: 'ats_desc', label: 'Anak Tidak Sekolah Tertinggi' },
    { value: 'rasio_pengeluaran_desc', label: 'Rasio Pengeluaran/Pendapatan Tertinggi' },
    { value: 'ekonomi_desc', label: 'Skor Kebutuhan Ekonomi Tertinggi' },
  ],
  P2: [
    { value: 'error_desc', label: 'Error Absolut Terbesar (2025)' },
    { value: 'error_asc', label: 'Error Absolut Terkecil (2025)' },
    { value: 'estimasi_desc', label: 'Estimasi Kemiskinan Tertinggi (2025)' },
    { value: 'aktual_desc', label: 'Rasio Kemiskinan Aktual Tertinggi (2025)' },
    { value: 'perubahan_desc', label: 'Perubahan Kemiskinan Terbesar (2025)' },
  ],
  P3: [
    { value: 'cluster_group', label: 'Kelompok Karakteristik (C01 / C02)' },
    { value: 'centroid_asc', label: 'Jarak Centroid Terkecil (Paling Representatif)' },
    { value: 'centroid_desc', label: 'Jarak Centroid Terbesar (Wilayah Perbatasan)' },
    { value: 'flag_tinjau', label: 'Flag Peninjauan Profil Terlebih Dahulu' },
  ],
  P4: [
    { value: 'ekonomi_desc', label: 'Skor Kebutuhan Ekonomi Tertinggi' },
    { value: 'sosial_desc', label: 'Skor Kebutuhan Sosial Tertinggi' },
    { value: 'pendidikan_desc', label: 'Skor Kebutuhan Pendidikan Tertinggi' },
    { value: 'kesehatan_desc', label: 'Skor Kebutuhan Kesehatan Tertinggi' },
    { value: 'multisektor_desc', label: 'Skor Kebutuhan Multisektor Tertinggi' },
  ],
  P5: [
    { value: 'multisektor_desc', label: 'Kebutuhan Multisektor Tertinggi (Bappeda)' },
    { value: 'pendidikan_desc', label: 'Kebutuhan Pendidikan Tertinggi (Disdik)' },
    { value: 'kesehatan_desc', label: 'Kebutuhan Kesehatan Tertinggi (Dinkes)' },
    { value: 'ekonomi_desc', label: 'Kebutuhan Ekonomi Tertinggi (Ekonomi)' },
    { value: 'sosial_desc', label: 'Kebutuhan Sosial Tertinggi (Dinsos)' },
  ],
  P6: [
    { value: 'skor_kebutuhan_desc', label: 'Skor Kebutuhan Indikator Tertinggi' },
    { value: 'z_abs_desc', label: 'Besaran |Z-Score| Terbesar' },
    { value: 'nilai_asc', label: 'Nilai Asli Terendah' },
    { value: 'nilai_desc', label: 'Nilai Asli Tertinggi' },
  ],
  P7: [
    { value: 'topsis_rank', label: 'Ranking TOPSIS Teratas (#1–#36)' },
    { value: 'rekom_desc', label: 'Jumlah Rekomendasi Terbanyak' },
    { value: 'skor_maks_desc', label: 'Skor Rekomendasi Maksimum Tertinggi' },
    { value: 'sektor_count_desc', label: 'Jumlah Sektor Rekomendasi Terbanyak' },
  ],
  P8: [
    { value: 'skor_kebutuhan_desc', label: 'Skor Kebutuhan Indikator Pemicu Tertinggi' },
    { value: 'topsis_rank', label: 'Prioritas TOPSIS Wilayah Teratas' },
  ],
  P9: [
    { value: 'topsis_desc', label: 'Nilai Preferensi TOPSIS Tertinggi' },
  ],
  P10: [
    { value: 'topsis_skenario', label: 'Peringkat TOPSIS Skenario Aktif' },
    { value: 'delta_rank_desc', label: 'Kenaikan Peringkat Terbesar vs Setara' },
    { value: 'top10_freq', label: 'Frekuensi Masuk Top-10 Terbanyak' },
  ],
  P11: [
    { value: 'delta_desc', label: 'Kenaikan Kebutuhan Terbesar (ΔS)' },
    { value: 'delta_asc', label: 'Penurunan Kebutuhan Terbesar (ΔS)' },
    { value: 'rank_up', label: 'Kenaikan Peringkat Prioritas' },
    { value: 'rank_down', label: 'Penurunan Peringkat Prioritas' },
    { value: 'cluster_change', label: 'Perubahan Cluster Terlebih Dahulu' },
    { value: 'rekom_delta_desc', label: 'Perubahan Jumlah Rekomendasi Terbesar' },
  ],
  P12: [
    { value: 'multisektor_desc', label: 'Layer: Kebutuhan Multisektor Tertinggi' },
    { value: 'topsis_rank', label: 'Layer: Prioritas Wilayah (TOPSIS)' },
    { value: 'penduduk_desc', label: 'Layer: Jumlah Penduduk Terbesar' },
    { value: 'kemiskinan_desc', label: 'Layer: Rasio Kemiskinan Tertinggi', hideOn2026: true },
    { value: 'estimasi_desc', label: 'Layer: Estimasi Kemiskinan Tertinggi' },
    { value: 'cluster_group', label: 'Layer: Kelompok Wilayah (C01 / C02)' },
    { value: 'pendidikan_desc', label: 'Layer: Kebutuhan Pendidikan Tertinggi' },
    { value: 'kesehatan_desc', label: 'Layer: Kebutuhan Kesehatan Tertinggi' },
    { value: 'ekonomi_desc', label: 'Layer: Kebutuhan Ekonomi Tertinggi' },
    { value: 'sosial_desc', label: 'Layer: Kebutuhan Sosial Tertinggi' },
    { value: 'rekom_desc', label: 'Layer: Jumlah Usulan Program Terbanyak' },
    { value: 'flag_tinjau', label: 'Layer: Peninjauan Profil Terlebih Dahulu' },
  ],
}

export function getDefaultSortForQuestion(qId, year) {
  const opts = SORT_OPTIONS_BY_QUESTION[qId] || []
  const valid = opts.filter((o) => !(String(year) === '2026' && o.hideOn2026))
  return (valid[0] || opts[0])?.value || 'multisektor_desc'
}

export const MAP_LAYER_OPTIONS = [
  { key: 'multisektor', label: 'Kebutuhan Multisektor', sortBy: 'multisektor_desc' },
  { key: 'prioritas', label: 'Prioritas Wilayah (TOPSIS)', sortBy: 'topsis_rank' },
  { key: 'penduduk', label: 'Jumlah Penduduk', sortBy: 'penduduk_desc' },
  { key: 'kemiskinan', label: 'Rasio Kemiskinan (s.d. 2025)', sortBy: 'kemiskinan_desc' },
  { key: 'estimasi_kemiskinan', label: 'Estimasi Kemiskinan (2025)', sortBy: 'estimasi_desc' },
  { key: 'cluster', label: 'Cluster (C01 / C02)', sortBy: 'cluster_group' },
  { key: 'pendidikan', label: 'Kebutuhan Pendidikan', sortBy: 'pendidikan_desc' },
  { key: 'kesehatan', label: 'Kebutuhan Kesehatan', sortBy: 'kesehatan_desc' },
  { key: 'ekonomi', label: 'Kebutuhan Ekonomi', sortBy: 'ekonomi_desc' },
  { key: 'sosial', label: 'Kebutuhan Sosial', sortBy: 'sosial_desc' },
  { key: 'rekomendasi', label: 'Jumlah Usulan Program', sortBy: 'rekom_desc' },
  { key: 'peninjauan', label: 'Peninjauan Profil', sortBy: 'flag_tinjau' },
]

export function buildQuestionWilayahView({
  qId,
  sortBy,
  selectedYear,
  selectedKecamatan,
  selectedKelurahan,
  selectedCluster = 'SEMUA',
  selectedRule = 'SEMUA',
  selectedOpd = 'SEMUA',
  selectedIndicator = 'ekonomi__pendapatan_indikator_rp',
  selectedP6Mode = 'BY_KELURAHAN',
  selectedNeedCategory = 'SEMUA',
  selectedAttentionTier = 'SEMUA',
  temporalStartYear = '2025',
  temporalEndYear = '2026',
  temporalSector = 'multisektor',
  kelurahanDetail = [],
  activeQuestion = null,
}) {
  const matchesTerritory = (row) => {
    const kec = String(row.kecamatan || '').toUpperCase()
    const kode = String(row.kode_wilayah || '')
    if (selectedKecamatan !== 'SEMUA' && kec !== selectedKecamatan.toUpperCase()) {
      return false
    }
    if (selectedKelurahan !== 'SEMUA' && kode !== selectedKelurahan) {
      return false
    }
    return true
  }

  // P1: Kaitan Multisektor (Daftar wilayah untuk indikator terpilih + korelasi indikator)
  if (qId === 'P1') {
    const base = kelurahanDetail.filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'indikator_desc') {
        return Number(b[selectedIndicator] ?? -Infinity) - Number(a[selectedIndicator] ?? -Infinity)
      }
      if (sortBy === 'indikator_asc') {
        return Number(a[selectedIndicator] ?? Infinity) - Number(b[selectedIndicator] ?? Infinity)
      }
      if (sortBy === 'kemiskinan_desc') {
        return Number(b.rasio_kemiskinan_aktual_pct ?? -1) - Number(a.rasio_kemiskinan_aktual_pct ?? -1)
      }
      if (sortBy === 'terlantar_desc') {
        return Number(b.sosial__total_terlantar_per_1000_penduduk || 0) - Number(a.sosial__total_terlantar_per_1000_penduduk || 0)
      }
      if (sortBy === 'disabilitas_desc') {
        return Number(b.sosial__disabilitas_tercatat_per_1000_penduduk || 0) - Number(a.sosial__disabilitas_tercatat_per_1000_penduduk || 0)
      }
      if (sortBy === 'ats_desc') {
        return Number(b.pendidikan__rasio_anak_tidak_sekolah_pct || 0) - Number(a.pendidikan__rasio_anak_tidak_sekolah_pct || 0)
      }
      if (sortBy === 'rasio_pengeluaran_desc') {
        return Number(b.ekonomi__rasio_pengeluaran_pendapatan_pct || 0) - Number(a.ekonomi__rasio_pengeluaran_pendapatan_pct || 0)
      }
      if (sortBy === 'ekonomi_desc') {
        return Number(b.skor_kebutuhan_ekonomi || 0) - Number(a.skor_kebutuhan_ekonomi || 0)
      }
      return Number(a.ekonomi__pendapatan_indikator_rp || 0) - Number(b.ekonomi__pendapatan_indikator_rp || 0)
    })

    const scatterPts = activeQuestion?.secondary_chart?.scatter_by_feat?.[selectedIndicator] || []
    const scatterByKode = new Map(scatterPts.map((p) => [String(p.kode_wilayah), p]))

    const rows = sorted.map((r) => {
      const refScat = scatterByKode.get(String(r.kode_wilayah))
      return {
        kode_wilayah: r.kode_wilayah,
        nama_wilayah: r.nama_wilayah,
        kecamatan: r.kecamatan,
        nilai_indikator_terpilih: r[selectedIndicator] ?? refScat?.nilai_indikator,
        pendapatan_rp: r.ekonomi__pendapatan_indikator_rp,
        rasio_kemiskinan:
          String(selectedYear) === '2026'
            ? refScat?.rasio_kemiskinan_pct != null
              ? `${Number(refScat.rasio_kemiskinan_pct).toFixed(2)}% (Ref 2025)`
              : 'Ditahan (2026)'
            : r.rasio_kemiskinan_aktual_pct,
        skor_kebutuhan_ekonomi: r.skor_kebutuhan_ekonomi,
      }
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'nilai_indikator_terpilih', label: 'Nilai Indikator', align: 'right' },
        { key: 'pendapatan_rp', label: 'Pendapatan (Rp)', align: 'right' },
        {
          key: 'rasio_kemiskinan',
          label: String(selectedYear) === '2026' ? 'Kemiskinan (Ref)' : 'Rasio Kemiskinan (%)',
          align: String(selectedYear) === '2026' ? 'left' : 'right',
        },
        { key: 'skor_kebutuhan_ekonomi', label: 'Skor Ekonomi', align: 'right' },
      ],
      rows,
    }
  }

  // P2: Estimasi Kemiskinan (Evaluasi 2025 untuk seluruh 36 kelurahan + 2026 notice)
  if (qId === 'P2') {
    const base = (activeQuestion?.tabel || []).filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'error_asc') return Number(a.error_absolut_pp ?? 999) - Number(b.error_absolut_pp ?? 999)
      if (sortBy === 'estimasi_desc') return Number(b.estimasi_2025_pct ?? -1) - Number(a.estimasi_2025_pct ?? -1)
      if (sortBy === 'aktual_desc') return Number(b.aktual_2025_pct ?? -1) - Number(a.aktual_2025_pct ?? -1)
      if (sortBy === 'perubahan_desc') return Math.abs(Number(b.perubahan_pp ?? 0)) - Math.abs(Number(a.perubahan_pp ?? 0))
      return Number(b.error_absolut_pp ?? -1) - Number(a.error_absolut_pp ?? -1)
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'riwayat_2024_pct', label: 'Riwayat 2024 (%)', align: 'right' },
        { key: 'aktual_2025_pct', label: 'Aktual 2025 (%)', align: 'right' },
        { key: 'estimasi_2025_pct', label: 'Estimasi 2025 (%)', align: 'right' },
        { key: 'error_absolut_pp', label: 'Error (pp)', align: 'right' },
      ],
      rows: sorted,
    }
  }

  // P3: Pengelompokan Wilayah (K-Means + Ward + Jarak Centroid)
  if (qId === 'P3') {
    const base = (activeQuestion?.tabel || [])
      .filter(matchesTerritory)
      .filter((r) => selectedCluster === 'SEMUA' || r.kode_cluster === selectedCluster)

    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'centroid_asc') return Number(a.jarak_centroid ?? 999) - Number(b.jarak_centroid ?? 999)
      if (sortBy === 'centroid_desc') return Number(b.jarak_centroid ?? -1) - Number(a.jarak_centroid ?? -1)
      if (sortBy === 'flag_tinjau') {
        const fa = a.perlu_tinjau_profil ? 0 : 1
        const fb = b.perlu_tinjau_profil ? 0 : 1
        return fa - fb || Number(a.jarak_centroid ?? 999) - Number(b.jarak_centroid ?? 999)
      }
      return (
        String(a.kode_cluster).localeCompare(String(b.kode_cluster)) ||
        Number(a.jarak_centroid ?? 999) - Number(b.jarak_centroid ?? 999)
      )
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'kode_cluster', label: 'Cluster', type: 'badge' },
        { key: 'ward_cluster', label: 'Ward (Ref)' },
        { key: 'sektor_dominan', label: 'Sektor Dominan' },
        { key: 'jarak_centroid', label: 'Jarak Centroid', align: 'right' },
        { key: 'status_peninjauan', label: 'Peninjauan Profil', type: 'badge' },
      ],
      rows: sorted,
    }
  }

  // P4: Profil Kelompok (Anggota cluster terpilih diurutkan berdasar kebutuhan sektor)
  if (qId === 'P4') {
    const base = kelurahanDetail
      .filter(matchesTerritory)
      .filter((r) => selectedCluster === 'SEMUA' || r.kode_cluster === selectedCluster)

    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'sosial_desc') return Number(b.skor_kebutuhan_sosial || 0) - Number(a.skor_kebutuhan_sosial || 0)
      if (sortBy === 'pendidikan_desc') return Number(b.skor_kebutuhan_pendidikan || 0) - Number(a.skor_kebutuhan_pendidikan || 0)
      if (sortBy === 'kesehatan_desc') return Number(b.skor_kebutuhan_kesehatan || 0) - Number(a.skor_kebutuhan_kesehatan || 0)
      if (sortBy === 'multisektor_desc') return Number(b.skor_kebutuhan_multisektor || 0) - Number(a.skor_kebutuhan_multisektor || 0)
      return Number(b.skor_kebutuhan_ekonomi || 0) - Number(a.skor_kebutuhan_ekonomi || 0)
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'kode_cluster', label: 'Cluster', type: 'badge' },
        { key: 'skor_kebutuhan_ekonomi', label: 'Ekonomi', align: 'right' },
        { key: 'skor_kebutuhan_sosial', label: 'Sosial', align: 'right' },
        { key: 'skor_kebutuhan_pendidikan', label: 'Pendidikan', align: 'right' },
        { key: 'skor_kebutuhan_kesehatan', label: 'Kesehatan', align: 'right' },
        { key: 'skor_kebutuhan_multisektor', label: 'Multisektor', align: 'right' },
      ],
      rows: sorted,
    }
  }

  // P5: Kebutuhan Sektor (Ranking seluruh 36 kelurahan berdasarkan skor kebutuhan sektor)
  if (qId === 'P5') {
    const base = (activeQuestion?.tabel || []).filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'pendidikan_desc') return Number(b.pendidikan || 0) - Number(a.pendidikan || 0)
      if (sortBy === 'kesehatan_desc') return Number(b.kesehatan || 0) - Number(a.kesehatan || 0)
      if (sortBy === 'ekonomi_desc') return Number(b.ekonomi || 0) - Number(a.ekonomi || 0)
      if (sortBy === 'sosial_desc') return Number(b.sosial || 0) - Number(a.sosial || 0)
      return Number(b.multisektor || 0) - Number(a.multisektor || 0)
    })

    const sekActive =
      sortBy === 'pendidikan_desc'
        ? 'Pendidikan'
        : sortBy === 'kesehatan_desc'
        ? 'Kesehatan'
        : sortBy === 'ekonomi_desc'
        ? 'Ekonomi'
        : sortBy === 'sosial_desc'
        ? 'Sosial'
        : 'Multisektor'

    const rows = sorted.map((r) => ({
      ...r,
      indikator_pemicu_aktif: r.top_indikator_per_sektor?.[sekActive] || r.indikator_pemicu,
    }))

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'pendidikan', label: 'Pendidikan', align: 'right' },
        { key: 'kesehatan', label: 'Kesehatan', align: 'right' },
        { key: 'ekonomi', label: 'Ekonomi', align: 'right' },
        { key: 'sosial', label: 'Sosial', align: 'right' },
        { key: 'multisektor', label: 'Multisektor', align: 'right' },
        { key: 'kategori_multisektor', label: 'Kategori', type: 'badge' },
        { key: 'indikator_pemicu_aktif', label: `Pemicu (${sekActive})` },
      ],
      rows,
    }
  }

  // P6: Permasalahan Indikator (Profil seluruh kelurahan + filter kategori kebutuhan)
  if (qId === 'P6') {
    const allIndRows = activeQuestion?.tabel || []
    let filtered = allIndRows
      .filter(matchesTerritory)
      .filter(
        (r) =>
          selectedNeedCategory === 'SEMUA' ||
          String(r.kategori_kebutuhan || '').toLowerCase() === selectedNeedCategory.toLowerCase()
      )

    if (selectedP6Mode === 'BY_INDICATOR') {
      filtered = filtered.filter((r) => r.fitur === selectedIndicator)
      const sorted = [...filtered].sort((a, b) => {
        if (sortBy === 'nilai_asc') return Number(a.nilai_indikator || 0) - Number(b.nilai_indikator || 0)
        if (sortBy === 'nilai_desc') return Number(b.nilai_indikator || 0) - Number(a.nilai_indikator || 0)
        if (sortBy === 'z_abs_desc') return Math.abs(Number(b.z_score || 0)) - Math.abs(Number(a.z_score || 0))
        return Number(b.skor_kebutuhan ?? -1) - Number(a.skor_kebutuhan ?? -1)
      })
      return {
        columns: [
          { key: 'nama_wilayah', label: 'Kelurahan' },
          { key: 'kecamatan', label: 'Kecamatan' },
          { key: 'nilai_indikator', label: 'Nilai Asli', align: 'right' },
          { key: 'rata_referensi', label: 'Rata Ref', align: 'right' },
          { key: 'z_score', label: 'Z-Score', align: 'right' },
          { key: 'skor_kebutuhan', label: 'Skor Kebutuhan', align: 'right' },
          { key: 'kategori_kebutuhan', label: 'Kategori', type: 'badge' },
        ],
        rows: sorted,
      }
    }

    // BY_KELURAHAN: tampilkan seluruh kelurahan yang terfilter (atau kelurahan spesifik jika dipilih) beserta 12 indikatornya
    const kelInds = selectedKelurahan !== 'SEMUA'
      ? filtered.filter((r) => r.kode_wilayah === selectedKelurahan)
      : filtered
    const sorted = [...kelInds].sort((a, b) => {
      if (sortBy === 'nilai_asc') return Number(a.nilai_indikator || 0) - Number(b.nilai_indikator || 0)
      if (sortBy === 'nilai_desc') return Number(b.nilai_indikator || 0) - Number(a.nilai_indikator || 0)
      if (sortBy === 'z_abs_desc') return Math.abs(Number(b.z_score || 0)) - Math.abs(Number(a.z_score || 0))
      return (
        Number(b.skor_kebutuhan ?? -1) - Number(a.skor_kebutuhan ?? -1) ||
        String(a.nama_wilayah || '').localeCompare(String(b.nama_wilayah || ''))
      )
    })
    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'nama_indikator', label: 'Indikator' },
        { key: 'sektor', label: 'Sektor' },
        { key: 'nilai_indikator', label: 'Nilai Asli', align: 'right' },
        { key: 'satuan', label: 'Satuan' },
        { key: 'rata_referensi', label: 'Rata Ref', align: 'right' },
        { key: 'z_score', label: 'Z-Score', align: 'right' },
        { key: 'skor_kebutuhan', label: 'Skor Kebutuhan', align: 'right' },
        { key: 'kategori_kebutuhan', label: 'Kategori', type: 'badge' },
      ],
      rows: sorted,
    }
  }

  // P7: Usulan Program (Semua indikator & program usulan per wilayah, terurut rapi sesuai TOPSIS / tingkat perhatian)
  if (qId === 'P7') {
    const kelMeta = new Map(kelurahanDetail.map((k) => [String(k.kode_wilayah), k]))
    const baseRek = (activeQuestion?.tabel || [])
      .filter(matchesTerritory)
      .filter(
        (r) =>
          selectedAttentionTier === 'SEMUA' ||
          String(r.tingkat_perhatian || '').toLowerCase() === selectedAttentionTier.toLowerCase()
      )
    const enriched = baseRek.map((r) => {
      const km = kelMeta.get(String(r.kode_wilayah)) || {}
      const rankT = Number(r.peringkat_topsis || km.peringkat_topsis || 99)
      return {
        ...r,
        peringkat_topsis: rankT,
        peringkat_topsis_label: `#${rankT}`,
        jumlah_rekomendasi_wilayah: Number(km.jumlah_rekomendasi || 0),
        jumlah_sektor_wilayah: Number(km.jumlah_sektor_rekomendasi || 0),
        sektor_dominan: km.sektor_dominan || r.sektor,
      }
    })

    const sorted = [...enriched].sort((a, b) => {
      if (sortBy === 'topsis_rank') {
        return a.peringkat_topsis - b.peringkat_topsis || Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0)
      }
      if (sortBy === 'skor_maks_desc') {
        return Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0) || a.peringkat_topsis - b.peringkat_topsis
      }
      if (sortBy === 'sektor_count_desc') {
        return (
          b.jumlah_sektor_wilayah - a.jumlah_sektor_wilayah ||
          a.peringkat_topsis - b.peringkat_topsis ||
          Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0)
        )
      }
      return (
        b.jumlah_rekomendasi_wilayah - a.jumlah_rekomendasi_wilayah ||
        a.peringkat_topsis - b.peringkat_topsis ||
        Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0)
      )
    })

    return {
      columns: [
        { key: 'peringkat_topsis_label', label: 'Rank TOPSIS' },
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'nama_indikator', label: 'Indikator Pemicu' },
        { key: 'rekomendasi_program', label: 'Program Usulan' },
        { key: 'sektor', label: 'Sektor' },
        { key: 'skor_kebutuhan', label: 'Skor Kebutuhan', align: 'right' },
        { key: 'tingkat_perhatian', label: 'Tingkat Perhatian', type: 'badge' },
      ],
      rows: sorted,
    }
  }

  // P8: Dasar & Tindak Lanjut (Knowledge Base)
  if (qId === 'P8') {
    const base = (activeQuestion?.tabel || [])
      .filter(matchesTerritory)
      .filter((r) => selectedRule === 'SEMUA' || r.rule_id === selectedRule)
      .filter((r) => selectedOpd === 'SEMUA' || r.unit_koordinasi_usulan === selectedOpd)
      .filter(
        (r) =>
          selectedAttentionTier === 'SEMUA' ||
          String(r.tingkat_perhatian || '').toLowerCase() === selectedAttentionTier.toLowerCase()
      )

    const topsisByKode = new Map(kelurahanDetail.map((k) => [String(k.kode_wilayah), Number(k.peringkat_topsis || 99)]))
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'topsis_rank') {
        return (
          (topsisByKode.get(String(a.kode_wilayah)) ?? 99) -
            (topsisByKode.get(String(b.kode_wilayah)) ?? 99) ||
          Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0)
        )
      }
      return Number(b.skor_kebutuhan || 0) - Number(a.skor_kebutuhan || 0)
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'rule_id', label: 'Aturan', type: 'badge' },
        { key: 'rekomendasi_program', label: 'Program Usulan' },
        { key: 'nama_indikator', label: 'Indikator Pemicu' },
        { key: 'z_score', label: 'Z-Score', align: 'right' },
        { key: 'skor_kebutuhan', label: 'Skor', align: 'right' },
        { key: 'tingkat_perhatian', label: 'Tingkat', type: 'badge' },
        { key: 'unit_koordinasi_usulan', label: 'Koordinasi' },
      ],
      rows: sorted,
    }
  }

  // P9: Prioritas Wilayah (TOPSIS 36 Kelurahan dengan 4 skor sektor)
  if (qId === 'P9') {
    const base = (activeQuestion?.tabel || []).filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99))
    return {
      columns: [
        { key: 'peringkat_topsis', label: 'Rank', align: 'right' },
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'sektor_dominan', label: 'Kebutuhan Dominan', type: 'badge' },
        { key: 'pendidikan', label: 'Pendidikan', align: 'right' },
        { key: 'kesehatan', label: 'Kesehatan', align: 'right' },
        { key: 'ekonomi', label: 'Ekonomi', align: 'right' },
        { key: 'sosial', label: 'Sosial', align: 'right' },
        { key: 'nilai_preferensi', label: 'TOPSIS', align: 'right' },
        { key: 'jumlah_rekomendasi', label: 'Usulan', align: 'right' },
        { key: 'status_peninjauan', label: 'Peninjauan', type: 'badge' },
      ],
      rows: sorted,
    }
  }

  // P10: Simulasi Fokus Kebijakan (TOPSIS Sensitivity)
  if (qId === 'P10') {
    const base = (activeQuestion?.tabel || []).filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'delta_rank_desc') return Number(b.delta_rank || 0) - Number(a.delta_rank || 0)
      if (sortBy === 'top10_freq') {
        return Number(b.frekuensi_top_10 || 0) - Number(a.frekuensi_top_10 || 0) || Number(a.rank_setara || 99) - Number(b.rank_setara || 99)
      }
      return Number(a.rank_skenario || 99) - Number(b.rank_skenario || 99)
    })

    const rows = sorted.map((r) => ({
      ...r,
      delta_rank_label: r.delta_rank > 0 ? `+${r.delta_rank}` : String(r.delta_rank),
      frekuensi_label: `${r.frekuensi_top_10}/5`,
    }))

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'rank_setara', label: 'Setara', align: 'right' },
        { key: 'rank_skenario', label: 'Skenario Aktif', align: 'right' },
        { key: 'delta_rank_label', label: 'ΔRank', align: 'right' },
        { key: 'rank_pendidikan', label: 'Pend.', align: 'right' },
        { key: 'rank_kesehatan', label: 'Kes.', align: 'right' },
        { key: 'rank_ekonomi', label: 'Ekon.', align: 'right' },
        { key: 'rank_sosial', label: 'Sos.', align: 'right' },
        { key: 'rank_terbaik', label: 'Best', align: 'right' },
        { key: 'rank_terburuk', label: 'Worst', align: 'right' },
        { key: 'frekuensi_label', label: 'Top-10', type: 'badge' },
      ],
      rows,
    }
  }

  // P11: Perkembangan Tahunan (Live ΔS = S_akhir - S_awal untuk Tahun Awal/Akhir/Sektor terpilih)
  if (qId === 'P11') {
    const matrix = activeQuestion?.secondary_chart?.temporal_matrix || {}
    const startMap = matrix[String(temporalStartYear)] || {}
    const endMap = matrix[String(temporalEndYear)] || {}

    const combined = []
    if (Object.keys(startMap).length && Object.keys(endMap).length) {
      Object.entries(endMap).forEach(([kw, endR]) => {
        const startR = startMap[kw]
        if (!startR) return
        if (!matchesTerritory(endR)) return
        const sAwal = Number(startR[temporalSector] ?? 0)
        const sAkhir = Number(endR[temporalSector] ?? 0)
        const deltaS = Number((sAkhir - sAwal).toFixed(4))
        const deltaR = Number(startR.peringkat_topsis) - Number(endR.peringkat_topsis)
        const deltaRek = Number(endR.jumlah_rekomendasi) - Number(startR.jumlah_rekomendasi)
        combined.push({
          kode_wilayah: kw,
          nama_wilayah: endR.nama_wilayah,
          kecamatan: endR.kecamatan,
          skor_awal: sAwal,
          skor_akhir: sAkhir,
          delta_skor: deltaS,
          delta_skor_label: deltaS > 0 ? `+${deltaS.toFixed(4)}` : deltaS.toFixed(4),
          cluster_transisi: `${startR.kode_cluster} → ${endR.kode_cluster}`,
          cluster_berubah: startR.kode_cluster !== endR.kode_cluster ? 0 : 1,
          rank_awal: startR.peringkat_topsis,
          rank_akhir: endR.peringkat_topsis,
          delta_rank: deltaR,
          delta_rank_label: deltaR > 0 ? `+${deltaR}` : String(deltaR),
          rekom_transisi: `${startR.jumlah_rekomendasi} → ${endR.jumlah_rekomendasi}`,
          delta_rekom: deltaRek,
        })
      })
    } else {
      ;(activeQuestion?.tabel || []).filter(matchesTerritory).forEach((r) => {
        combined.push({
          ...r,
          delta_skor_label: Number(r.delta_skor) > 0 ? `+${Number(r.delta_skor).toFixed(4)}` : Number(r.delta_skor).toFixed(4),
          delta_rank_label: Number(r.delta_rank) > 0 ? `+${r.delta_rank}` : String(r.delta_rank),
          cluster_berubah: String(r.cluster_transisi || '').split('→')[0]?.trim() !== String(r.cluster_transisi || '').split('→')[1]?.trim() ? 0 : 1,
          rekom_transisi: `${r.rekom_awal ?? '-'} → ${r.rekom_akhir ?? '-'}`,
        })
      })
    }

    const sorted = [...combined].sort((a, b) => {
      if (sortBy === 'delta_asc') return Number(a.delta_skor) - Number(b.delta_skor)
      if (sortBy === 'rank_up') return Number(b.delta_rank) - Number(a.delta_rank)
      if (sortBy === 'rank_down') return Number(a.delta_rank) - Number(b.delta_rank)
      if (sortBy === 'cluster_change') return a.cluster_berubah - b.cluster_berubah || Math.abs(b.delta_skor) - Math.abs(a.delta_skor)
      if (sortBy === 'rekom_delta_desc') return Number(b.delta_rekom || 0) - Number(a.delta_rekom || 0)
      return Number(b.delta_skor) - Number(a.delta_skor)
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan' },
        { key: 'kecamatan', label: 'Kecamatan' },
        { key: 'skor_awal', label: `Skor ${temporalStartYear}`, align: 'right' },
        { key: 'skor_akhir', label: `Skor ${temporalEndYear}`, align: 'right' },
        { key: 'delta_skor_label', label: 'Perubahan (ΔS)', align: 'right' },
        { key: 'cluster_transisi', label: 'Cluster' },
        { key: 'rank_awal', label: `Rank ${temporalStartYear}`, align: 'right' },
        { key: 'rank_akhir', label: `Rank ${temporalEndYear}`, align: 'right' },
        { key: 'delta_rank_label', label: 'ΔRank', align: 'right' },
        { key: 'rekom_transisi', label: 'Usulan' },
      ],
      rows: sorted,
    }
  }

  // P12: Sebaran Geografis (Daftar kelurahan terurut sesuai layer aktif peta)
  const baseP12 = kelurahanDetail.filter(matchesTerritory)
  const sortedP12 = [...baseP12].sort((a, b) => {
    if (sortBy === 'topsis_rank') return Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
    if (sortBy === 'penduduk_desc') return Number(b.penduduk_kandidat || 0) - Number(a.penduduk_kandidat || 0)
    if (sortBy === 'kemiskinan_desc') return Number(b.rasio_kemiskinan_aktual_pct ?? -1) - Number(a.rasio_kemiskinan_aktual_pct ?? -1)
    if (sortBy === 'estimasi_desc') return Number(b.estimasi_kemiskinan_pct ?? -1) - Number(a.estimasi_kemiskinan_pct ?? -1)
    if (sortBy === 'cluster_group') return String(a.kode_cluster).localeCompare(String(b.kode_cluster)) || Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
    if (sortBy === 'pendidikan_desc') return Number(b.skor_kebutuhan_pendidikan || 0) - Number(a.skor_kebutuhan_pendidikan || 0)
    if (sortBy === 'kesehatan_desc') return Number(b.skor_kebutuhan_kesehatan || 0) - Number(a.skor_kebutuhan_kesehatan || 0)
    if (sortBy === 'ekonomi_desc') return Number(b.skor_kebutuhan_ekonomi || 0) - Number(a.skor_kebutuhan_ekonomi || 0)
    if (sortBy === 'sosial_desc') return Number(b.skor_kebutuhan_sosial || 0) - Number(a.skor_kebutuhan_sosial || 0)
    if (sortBy === 'rekom_desc') return Number(b.jumlah_rekomendasi || 0) - Number(a.jumlah_rekomendasi || 0)
    if (sortBy === 'flag_tinjau') {
      return (a.perlu_tinjau_profil ? 0 : 1) - (b.perlu_tinjau_profil ? 0 : 1) || Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
    }
    return Number(b.skor_kebutuhan_multisektor || 0) - Number(a.skor_kebutuhan_multisektor || 0)
  })

  return {
    columns: [
      { key: 'nama_wilayah', label: 'Kelurahan' },
      { key: 'kecamatan', label: 'Kecamatan' },
      { key: 'kode_cluster', label: 'Cluster', type: 'badge' },
      { key: 'skor_kebutuhan_multisektor', label: 'Multisektor', align: 'right' },
      { key: 'peringkat_topsis', label: 'Rank', align: 'right' },
      { key: 'jumlah_rekomendasi', label: 'Usulan', align: 'right' },
      { key: 'penduduk_kandidat', label: 'Penduduk', align: 'right' },
    ],
    rows: sortedP12,
  }
}
