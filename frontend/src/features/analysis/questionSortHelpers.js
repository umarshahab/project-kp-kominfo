/**
 * Helper filter wilayah (Kecamatan / Kelurahan) dan pengurutan spesifik
 * untuk masing-masing 12 pertanyaan utama SITUAH.
 */

export const SORT_OPTIONS_BY_QUESTION = {
  P1: [
    { value: 'kemiskinan_desc', label: 'Rasio Kemiskinan Tertinggi (2023–2025)', hideOn2026: true },
    { value: 'pendapatan_asc', label: 'Pendapatan Indikator Terendah' },
    { value: 'ats_desc', label: 'Anak Tidak Sekolah Tertinggi' },
    { value: 'putus_desc', label: 'Putus Sekolah Tertinggi' },
    { value: 'kesehatan_asc', label: 'Pelayanan Kesehatan Balita Terendah' },
    { value: 'terlantar_desc', label: 'Penduduk Terlantar Tertinggi' },
    { value: 'multisektor_desc', label: 'Skor Kebutuhan Multisektor Tertinggi' },
  ],
  P2: [
    { value: 'pendapatan_asc', label: 'Pendapatan Terendah (dengan Kemiskinan)' },
    { value: 'terlantar_desc', label: 'Penduduk Terlantar Tertinggi' },
    { value: 'disabilitas_desc', label: 'Disabilitas Tercatat Tertinggi' },
    { value: 'ats_desc', label: 'Anak Tidak Sekolah Tertinggi' },
    { value: 'rasio_pengeluaran_desc', label: 'Rasio Pengeluaran/Pendapatan Tertinggi' },
  ],
  P3: [
    { value: 'aktual_desc', label: 'Rasio Kemiskinan Aktual Tertinggi' },
    { value: 'estimasi_desc', label: 'Estimasi Kemiskinan Tertinggi (2025)' },
    { value: 'error_desc', label: 'Error Absolut Terbesar (2025)' },
    { value: 'error_asc', label: 'Error Absolut Terkecil (2025)' },
    { value: 'perubahan_desc', label: 'Perubahan Kemiskinan Terbesar (2025)' },
  ],
  P4: [
    { value: 'cluster_group', label: 'Kelompok Karakteristik (C01 / C02)' },
    { value: 'centroid_asc', label: 'Jarak Centroid Terkecil (Paling Representatif)' },
    { value: 'centroid_desc', label: 'Jarak Centroid Terbesar' },
    { value: 'flag_tinjau', label: 'Flag Peninjauan Profil Terlebih Dahulu' },
  ],
  P5: [
    { value: 'ekonomi_desc', label: 'Skor Kebutuhan Ekonomi Tertinggi' },
    { value: 'sosial_desc', label: 'Skor Kebutuhan Sosial Tertinggi' },
    { value: 'pendidikan_desc', label: 'Skor Kebutuhan Pendidikan Tertinggi' },
    { value: 'kesehatan_desc', label: 'Skor Kebutuhan Kesehatan Tertinggi' },
    { value: 'multisektor_desc', label: 'Skor Kebutuhan Multisektor Tertinggi' },
  ],
  P6: [
    { value: 'multisektor_desc', label: 'Kebutuhan Multisektor Tertinggi (Bappeda)' },
    { value: 'pendidikan_desc', label: 'Kebutuhan Pendidikan Tertinggi (Disdik)' },
    { value: 'kesehatan_desc', label: 'Kebutuhan Kesehatan Tertinggi (Dinkes)' },
    { value: 'ekonomi_desc', label: 'Kebutuhan Ekonomi Tertinggi (Ekonomi)' },
    { value: 'sosial_desc', label: 'Kebutuhan Sosial Tertinggi (Dinsos)' },
    { value: 'anc6_desc', label: 'Kebutuhan Pemeriksaan ANC6 Tertinggi' },
  ],
  P7: [
    { value: 'delta_desc', label: 'Kenaikan Kebutuhan Terbesar' },
    { value: 'delta_asc', label: 'Penurunan Kebutuhan Terbesar' },
    { value: 'rank_up', label: 'Kenaikan Peringkat Prioritas' },
    { value: 'rank_down', label: 'Penurunan Peringkat Prioritas' },
    { value: 'cluster_change', label: 'Perubahan Cluster Terlebih Dahulu' },
  ],
  P8: [
    { value: 'topsis_desc', label: 'Nilai Preferensi TOPSIS Tertinggi' },
  ],
  P9: [
    { value: 'topsis_skenario', label: 'Preferensi TOPSIS Skenario Aktif' },
    { value: 'rentang_desc', label: 'Perubahan Peringkat Terbesar (RentangΔ)' },
    { value: 'top10_freq', label: 'Frekuensi Masuk Top-10 Terbanyak' },
  ],
  P10: [
    { value: 'rekom_desc', label: 'Jumlah Rekomendasi Terbanyak' },
    { value: 'skor_maks_desc', label: 'Skor Rekomendasi Maksimum Tertinggi' },
    { value: 'sektor_count_desc', label: 'Jumlah Sektor Rekomendasi Terbanyak' },
    { value: 'topsis_rank', label: 'Ranking TOPSIS Teratas' },
  ],
  P11: [
    { value: 'skor_kebutuhan_desc', label: 'Skor Kebutuhan Indikator Pemicu Tertinggi' },
    { value: 'topsis_rank', label: 'Prioritas TOPSIS Wilayah Teratas' },
  ],
  P12: [
    { value: 'multisektor_desc', label: 'Layer: Kebutuhan Multisektor Tertinggi' },
    { value: 'topsis_rank', label: 'Layer: Prioritas Wilayah (TOPSIS)' },
    { value: 'kemiskinan_desc', label: 'Layer: Rasio Kemiskinan Tertinggi' },
    { value: 'cluster_group', label: 'Layer: Kelompok Wilayah (C01 / C02)' },
    { value: 'pendidikan_desc', label: 'Layer: Kebutuhan Pendidikan Tertinggi' },
    { value: 'kesehatan_desc', label: 'Layer: Kebutuhan Kesehatan Tertinggi' },
    { value: 'ekonomi_desc', label: 'Layer: Kebutuhan Ekonomi Tertinggi' },
    { value: 'sosial_desc', label: 'Layer: Kebutuhan Sosial Tertinggi' },
    { value: 'rekom_desc', label: 'Layer: Jumlah Rekomendasi Terbanyak' },
    { value: 'flag_tinjau', label: 'Layer: Peninjauan Profil Terlebih Dahulu' },
  ],
}

export function getDefaultSortForQuestion(qId, year) {
  const opts = SORT_OPTIONS_BY_QUESTION[qId] || []
  const valid = opts.filter((o) => !(String(year) === '2026' && o.hideOn2026))
  return (valid[0] || opts[0])?.value || 'multisektor_desc'
}

const fmtNum = (val, digits = 2) => {
  if (val === null || val === undefined || val === '') return '-'
  const n = Number(val)
  if (!Number.isFinite(n)) return String(val)
  return n.toLocaleString('id-ID', { maximumFractionDigits: digits })
}

export function buildQuestionWilayahView({
  qId,
  sortBy,
  selectedYear,
  selectedKecamatan,
  selectedKelurahan,
  selectedCluster = 'SEMUA',
  selectedRule = 'SEMUA',
  kelurahanDetail = [],
  activeQuestion,
  situahRekomendasi = [],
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

  // P7 (Perubahan Tahunan): uses activeQuestion.tabel (36 kelurahan with delta_skor & rank changes)
  if (qId === 'P7') {
    const base = (activeQuestion?.tabel || []).filter(matchesTerritory)
    const sorted = [...base].sort((a, b) => {
      if (sortBy === 'delta_asc') return Number(a.delta_skor || 0) - Number(b.delta_skor || 0)
      if (sortBy === 'rank_up') {
        const da = parseInt(String(a.rank_awal || '#0').replace('#', ''), 10) - parseInt(String(a.rank_akhir || '#0').replace('#', ''), 10)
        const db = parseInt(String(b.rank_awal || '#0').replace('#', ''), 10) - parseInt(String(b.rank_akhir || '#0').replace('#', ''), 10)
        return db - da
      }
      if (sortBy === 'rank_down') {
        const da = parseInt(String(a.rank_akhir || '#0').replace('#', ''), 10) - parseInt(String(a.rank_awal || '#0').replace('#', ''), 10)
        const db = parseInt(String(b.rank_akhir || '#0').replace('#', ''), 10) - parseInt(String(b.rank_awal || '#0').replace('#', ''), 10)
        return db - da
      }
      if (sortBy === 'cluster_change') {
        const ca = a.klaster_awal !== a.klaster_akhir ? 0 : 1
        const cb = b.klaster_awal !== b.klaster_akhir ? 0 : 1
        return ca - cb || Math.abs(Number(b.delta_skor || 0)) - Math.abs(Number(a.delta_skor || 0))
      }
      return Number(b.delta_skor || 0) - Number(a.delta_skor || 0)
    })

    return {
      columns: activeQuestion?.kolom_tabel || [],
      rows: sorted,
      chart: {
        labels: sorted.slice(0, 10).map((r) => r.nama_wilayah),
        values: sorted.slice(0, 10).map((r) => Number(r.delta_skor || 0)),
        unitLabel: 'Perubahan Skor Kebutuhan Multisektor (Δ Skor)',
        unit: 'Δ',
      },
    }
  }

  // P9 (Simulasi Fokus): uses activeQuestion.tabel (36 kelurahan across 5 scenarios)
  if (qId === 'P9') {
    const kecByName = new Map(kelurahanDetail.map((k) => [k.nama_wilayah, k]))
    const enriched = (activeQuestion?.tabel || [])
      .map((r) => {
        const meta = kecByName.get(r.nama_wilayah) || {}
        return {
          ...r,
          kode_wilayah: meta.kode_wilayah || '',
          kecamatan: meta.kecamatan || '',
          nilai_preferensi: meta.nilai_preferensi ?? 0,
          peringkat_topsis: meta.peringkat_topsis ?? 99,
        }
      })
      .filter(matchesTerritory)

    const sorted = [...enriched].sort((a, b) => {
      if (sortBy === 'rentang_desc') return Number(b.rentang_rank || 0) - Number(a.rentang_rank || 0)
      if (sortBy === 'top10_freq') {
        const fa = parseInt(String(a.konsistensi_top10 || '0'), 10)
        const fb = parseInt(String(b.konsistensi_top10 || '0'), 10)
        return fb - fa || Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
      }
      return Number(a.peringkat_topsis || 99) - Number(b.peringkat_topsis || 99)
    })

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'nilai_preferensi', label: 'Preferensi Aktif', align: 'right' },
        ...(activeQuestion?.kolom_tabel || []).slice(1),
      ],
      rows: sorted,
      chart: {
        labels: sorted.slice(0, 10).map((r) => r.nama_wilayah),
        values: sorted.slice(0, 10).map((r) => Number(r.nilai_preferensi || 0)),
        unitLabel: 'Nilai Preferensi TOPSIS Skenario Aktif',
        unit: 'Preferensi',
      },
    }
  }

  // P11 (Dasar & Koordinasi): rule-level rows filtered by territory + selectedRule, sorted by skor_kebutuhan
  if (qId === 'P11') {
    const kecByKode = new Map(kelurahanDetail.map((k) => [String(k.kode_wilayah), k.kecamatan]))
    const filtered = situahRekomendasi
      .map((r) => ({
        kode_wilayah: String(r.kode_wilayah),
        kecamatan: kecByKode.get(String(r.kode_wilayah)) || '',
        lokasi: String(r.nama_wilayah),
        rule_id: String(r.rule_id),
        program: `${r.rule_id} • ${r.rekomendasi_program}`,
        indikator_nilai: `${r.nama_indikator}: ${fmtNum(r.nilai_indikator, 2)} ${r.satuan}`,
        skor_kebutuhan: Number(r.skor_kebutuhan || 0),
        tingkat_kebutuhan: String(r.tingkat_perhatian),
        dasar_analisis: `${r.alasan_rekomendasi} (Skor ${fmtNum(r.skor_kebutuhan, 2)} ≥ 0,50)`,
        usulan_tindakan: String(r.usulan_tindakan),
        koordinasi: String(r.unit_koordinasi_usulan),
        peringkat_topsis: Number(r.peringkat_topsis || 99),
      }))
      .filter(matchesTerritory)
      .filter((r) => selectedRule === 'SEMUA' || r.rule_id === selectedRule)

    const sorted = [...filtered].sort((a, b) =>
      sortBy === 'topsis_rank'
        ? a.peringkat_topsis - b.peringkat_topsis || b.skor_kebutuhan - a.skor_kebutuhan
        : b.skor_kebutuhan - a.skor_kebutuhan || a.peringkat_topsis - b.peringkat_topsis
    )

    return {
      columns: [
        { key: 'lokasi', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'program', label: 'Program Usulan', align: 'left' },
        { key: 'skor_kebutuhan', label: 'Skor Indikator', align: 'right' },
        { key: 'tingkat_kebutuhan', label: 'Tingkat Kebutuhan', align: 'left', type: 'badge' },
        { key: 'dasar_analisis', label: 'Dasar Analisis', align: 'left' },
        { key: 'usulan_tindakan', label: 'Usulan Tindakan', align: 'left' },
        { key: 'koordinasi', label: 'Pihak Dikoordinasikan', align: 'left' },
      ],
      rows: sorted.slice(0, 36),
      chart: {
        labels: sorted.slice(0, 10).map((r) => `${r.lokasi} (${r.rule_id})`),
        values: sorted.slice(0, 10).map((r) => Number(r.skor_kebutuhan || 0)),
        unitLabel: 'Skor Kebutuhan Indikator Pemicu Tertinggi',
        unit: 'Skor',
      },
    }
  }

  // All other questions (P1, P2, P3, P4, P5, P6, P8, P10, P12): operate directly on 36 kelurahanDetail
  let baseList = kelurahanDetail.filter(matchesTerritory)
  if (qId === 'P5' && selectedCluster !== 'SEMUA') {
    baseList = baseList.filter((r) => r.kode_cluster === selectedCluster)
  }

  const sortComparators = {
    kemiskinan_desc: (a, b) => (b.rasio_kemiskinan_aktual_pct ?? -1) - (a.rasio_kemiskinan_aktual_pct ?? -1),
    pendapatan_asc: (a, b) => a.ekonomi__pendapatan_indikator_rp - b.ekonomi__pendapatan_indikator_rp,
    ats_desc: (a, b) => b.pendidikan__rasio_anak_tidak_sekolah_pct - a.pendidikan__rasio_anak_tidak_sekolah_pct,
    putus_desc: (a, b) => b.pendidikan__rasio_putus_tercatat_pct - a.pendidikan__rasio_putus_tercatat_pct,
    kesehatan_asc: (a, b) => a.kesehatan__cakupan_balita_terlayani_pct - b.kesehatan__cakupan_balita_terlayani_pct,
    terlantar_desc: (a, b) => b.sosial__total_terlantar_per_1000_penduduk - a.sosial__total_terlantar_per_1000_penduduk,
    disabilitas_desc: (a, b) => b.sosial__disabilitas_tercatat_per_1000_penduduk - a.sosial__disabilitas_tercatat_per_1000_penduduk,
    rasio_pengeluaran_desc: (a, b) => b.ekonomi__rasio_pengeluaran_pendapatan_pct - a.ekonomi__rasio_pengeluaran_pendapatan_pct,
    aktual_desc: (a, b) => (b.rasio_kemiskinan_aktual_pct ?? -1) - (a.rasio_kemiskinan_aktual_pct ?? -1),
    estimasi_desc: (a, b) => (b.estimasi_kemiskinan_pct ?? -1) - (a.estimasi_kemiskinan_pct ?? -1),
    error_desc: (a, b) => (b.error_absolut_estimasi_pp ?? -1) - (a.error_absolut_estimasi_pp ?? -1),
    error_asc: (a, b) => (a.error_absolut_estimasi_pp ?? 999) - (b.error_absolut_estimasi_pp ?? 999),
    perubahan_desc: (a, b) => Math.abs(b.perubahan_kemiskinan_pp ?? -1) - Math.abs(a.perubahan_kemiskinan_pp ?? -1),
    cluster_group: (a, b) =>
      String(a.kode_cluster).localeCompare(String(b.kode_cluster)) ||
      (a.jarak_centroid ?? 99) - (b.jarak_centroid ?? 99),
    centroid_asc: (a, b) => (a.jarak_centroid ?? 99) - (b.jarak_centroid ?? 99),
    centroid_desc: (a, b) => (b.jarak_centroid ?? -1) - (a.jarak_centroid ?? -1),
    flag_tinjau: (a, b) => Number(b.perlu_tinjau_profil) - Number(a.perlu_tinjau_profil) || (b.jarak_centroid ?? 0) - (a.jarak_centroid ?? 0),
    pendidikan_desc: (a, b) => b.skor_kebutuhan_pendidikan - a.skor_kebutuhan_pendidikan,
    kesehatan_desc: (a, b) => b.skor_kebutuhan_kesehatan - a.skor_kebutuhan_kesehatan,
    ekonomi_desc: (a, b) => b.skor_kebutuhan_ekonomi - a.skor_kebutuhan_ekonomi,
    sosial_desc: (a, b) => b.skor_kebutuhan_sosial - a.skor_kebutuhan_sosial,
    multisektor_desc: (a, b) => b.skor_kebutuhan_multisektor - a.skor_kebutuhan_multisektor,
    anc6_desc: (a, b) => (b.skor_anc6 ?? 0) - (a.skor_anc6 ?? 0),
    topsis_desc: (a, b) => a.peringkat_topsis - b.peringkat_topsis,
    topsis_rank: (a, b) => a.peringkat_topsis - b.peringkat_topsis,
    rekom_desc: (a, b) => b.jumlah_rekomendasi - a.jumlah_rekomendasi || a.peringkat_topsis - b.peringkat_topsis,
    skor_maks_desc: (a, b) => (b.skor_rekomendasi_maksimum ?? 0) - (a.skor_rekomendasi_maksimum ?? 0),
    sektor_count_desc: (a, b) => (b.jumlah_sektor_rekomendasi ?? 0) - (a.jumlah_sektor_rekomendasi ?? 0) || b.jumlah_rekomendasi - a.jumlah_rekomendasi,
  }

  const sorted = [...baseList].sort(sortComparators[sortBy] || sortComparators.multisektor_desc)

  if (qId === 'P1' || qId === 'P2') {
    const activeVal = (r) => {
      if (sortBy === 'kemiskinan_desc') return r.rasio_kemiskinan_aktual_pct ?? 0
      if (sortBy === 'pendapatan_asc') return r.ekonomi__pendapatan_indikator_rp
      if (sortBy === 'ats_desc') return r.pendidikan__rasio_anak_tidak_sekolah_pct
      if (sortBy === 'putus_desc') return r.pendidikan__rasio_putus_tercatat_pct
      if (sortBy === 'kesehatan_asc') return r.kesehatan__cakupan_balita_terlayani_pct
      if (sortBy === 'terlantar_desc') return r.sosial__total_terlantar_per_1000_penduduk
      if (sortBy === 'disabilitas_desc') return r.sosial__disabilitas_tercatat_per_1000_penduduk
      if (sortBy === 'rasio_pengeluaran_desc') return r.ekonomi__rasio_pengeluaran_pendapatan_pct
      return r.skor_kebutuhan_multisektor
    }

    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'ekonomi__pendapatan_indikator_rp', label: 'Pendapatan (Rp)', align: 'right' },
        { key: 'pendidikan__rasio_anak_tidak_sekolah_pct', label: 'Anak Tdk Sekolah (%)', align: 'right' },
        { key: 'sosial__total_terlantar_per_1000_penduduk', label: 'Terlantar (/1k)', align: 'right' },
        {
          key: 'rasio_kemiskinan_aktual_pct',
          label: String(selectedYear) === '2026' ? 'Kemiskinan (Ditahan)' : `Kemiskinan ${selectedYear} (%)`,
          align: 'right',
        },
        { key: 'tahun', label: 'Tahun', align: 'right' },
      ],
      rows: sorted,
      chart: {
        labels: sorted.slice(0, 10).map((r) => r.nama_wilayah),
        values: sorted.slice(0, 10).map((r) => Number(activeVal(r) || 0)),
        unitLabel:
          (SORT_OPTIONS_BY_QUESTION[qId] || []).find((o) => o.value === sortBy)?.label ||
          'Nilai Indikator Wilayah',
        unit: '',
      },
    }
  }

  if (qId === 'P3') {
    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'rasio_kemiskinan_tahun_sebelumnya_pct', label: 'Rasio 2024 (%)', align: 'right' },
        { key: 'rasio_kemiskinan_aktual_pct', label: `Aktual ${selectedYear} (%)`, align: 'right' },
        { key: 'estimasi_kemiskinan_pct', label: 'Estimasi Baseline (%)', align: 'right' },
        { key: 'error_absolut_estimasi_pp', label: 'Error Absolut (pp)', align: 'right' },
      ],
      rows: sorted,
      chart: activeQuestion?.chart,
    }
  }

  if (qId === 'P4') {
    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'kode_cluster', label: 'Kelompok', align: 'left', type: 'badge' },
        { key: 'jarak_centroid', label: 'Jarak Centroid', align: 'right' },
        { key: 'sektor_dominan', label: 'Kebutuhan Dominan', align: 'left', type: 'badge' },
        { key: 'status_profil', label: 'Status Profil', align: 'left', type: 'badge' },
      ],
      rows: sorted.map((r) => ({
        ...r,
        status_profil: r.perlu_tinjau_profil ? 'Perlu Ditinjau' : 'Normal',
      })),
      chart: {
        labels: sorted.slice(0, 10).map((r) => `${r.nama_wilayah} (${r.kode_cluster})`),
        values: sorted.slice(0, 10).map((r) => Number(r.jarak_centroid || 0)),
        unitLabel: 'Jarak Terhadap Pusat Kelompok (Centroid)',
        unit: 'Jarak',
      },
    }
  }

  if (qId === 'P5' || qId === 'P6') {
    const scoreColMap = {
      pendidikan_desc: 'skor_kebutuhan_pendidikan',
      kesehatan_desc: 'skor_kebutuhan_kesehatan',
      ekonomi_desc: 'skor_kebutuhan_ekonomi',
      sosial_desc: 'skor_kebutuhan_sosial',
      anc6_desc: 'skor_anc6',
      multisektor_desc: 'skor_kebutuhan_multisektor',
    }
    const targetCol = scoreColMap[sortBy] || 'skor_kebutuhan_multisektor'
    return {
      columns: [
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'kode_cluster', label: 'Klaster', align: 'left', type: 'badge' },
        { key: 'sektor_dominan', label: 'Sektor Dominan', align: 'left', type: 'badge' },
        { key: 'skor_kebutuhan_pendidikan', label: 'Pend.', align: 'right' },
        { key: 'skor_kebutuhan_kesehatan', label: 'Kes.', align: 'right' },
        { key: 'skor_kebutuhan_ekonomi', label: 'Ekon.', align: 'right' },
        { key: 'skor_kebutuhan_sosial', label: 'Sos.', align: 'right' },
        { key: 'skor_kebutuhan_multisektor', label: 'Multisektor', align: 'right' },
      ],
      rows: sorted,
      chart: {
        labels: sorted.slice(0, 10).map((r) => r.nama_wilayah),
        values: sorted.slice(0, 10).map((r) => Number(r[targetCol] || 0)),
        unitLabel:
          (SORT_OPTIONS_BY_QUESTION[qId] || []).find((o) => o.value === sortBy)?.label ||
          'Skor Kebutuhan Sektor',
        unit: 'Skor',
      },
    }
  }

  if (qId === 'P8' || qId === 'P12') {
    return {
      columns: [
        { key: 'peringkat_topsis', label: 'Rank (1–36)', align: 'right' },
        { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
        { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
        { key: 'kode_cluster', label: 'Klaster', align: 'left', type: 'badge' },
        { key: 'sektor_dominan', label: 'Sektor Dominan', align: 'left', type: 'badge' },
        { key: 'nilai_preferensi', label: 'Preferensi TOPSIS', align: 'right' },
        { key: 'skor_kebutuhan_multisektor', label: 'Multisektor', align: 'right' },
        { key: 'jumlah_rekomendasi', label: 'Usulan', align: 'right' },
      ],
      rows: sorted,
      chart: {
        labels: sorted.slice(0, 10).map((r) => `#${r.peringkat_topsis} ${r.nama_wilayah}`),
        values: sorted.slice(0, 10).map((r) =>
          qId === 'P8' || sortBy === 'topsis_rank'
            ? Number(r.nilai_preferensi || 0)
            : sortBy === 'rekom_desc'
            ? Number(r.jumlah_rekomendasi || 0)
            : Number(r.skor_kebutuhan_multisektor || 0)
        ),
        unitLabel: qId === 'P8' ? 'Nilai Preferensi TOPSIS' : 'Nilai Sesuai Layer Aktif',
        unit: qId === 'P8' ? 'Preferensi' : '',
      },
    }
  }

  // P10 (Usulan Program per kelurahan)
  return {
    columns: [
      { key: 'nama_wilayah', label: 'Kelurahan', align: 'left' },
      { key: 'kecamatan', label: 'Kecamatan', align: 'left' },
      { key: 'jumlah_rekomendasi', label: 'Jumlah Rekomendasi', align: 'right' },
      { key: 'jumlah_sektor_rekomendasi', label: 'Jml Sektor', align: 'right' },
      { key: 'skor_rekomendasi_maksimum', label: 'Skor Pemicu Maks', align: 'right' },
      { key: 'sektor_dominan', label: 'Sektor Dominan', align: 'left', type: 'badge' },
      { key: 'peringkat_topsis', label: 'Prioritas TOPSIS', align: 'right' },
    ],
    rows: sorted,
    chart: {
      labels: sorted.slice(0, 10).map((r) => r.nama_wilayah),
      values: sorted.slice(0, 10).map((r) => Number(r.jumlah_rekomendasi || 0)),
      unitLabel: 'Jumlah Usulan Rekomendasi Program per Kelurahan',
      unit: 'Usulan',
    },
  }
}
