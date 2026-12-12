import React, { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  X,
  MapPin,
  CalendarDays,
  Building2,
  Layers,
  FileText,
  Sparkles,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Search,
  School,
} from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'

const RULE_LABELS = {
  'R-P01': 'Pencegahan Putus Sekolah',
  'R-P02': 'Penjangkauan Anak Tidak Sekolah',
  'R-K01': 'Pelayanan Kesehatan Balita',
  'R-K02': 'Pemeriksaan Kehamilan ANC6',
  'R-K03': 'Kepesertaan JKN Aktif',
  'R-K04': 'Imunisasi Dasar Lengkap',
  'R-E01': 'Ketahanan Ekonomi Rumah Tangga',
  'R-S01': 'Penanganan Anak & Lansia Terlantar',
  'R-S02': 'Perluasan Layanan Terlantar',
  'R-S03': 'Dukungan Penyandang Disabilitas',
  PENDIDIKAN_GAP: 'Kesenjangan Sarana Pendidikan',
  OUTLIER_KECAMATAN: 'Outlier Tingkat Kecamatan',
  OUTLIER_KELURAHAN: 'Outlier Tingkat Kelurahan',
}

function getPriorityVariant(priority) {
  switch (priority?.toLowerCase()) {
    case 'tinggi':
      return 'danger'
    case 'sedang':
      return 'warning'
    case 'rendah':
    default:
      return 'success'
  }
}

function getStatusMeta(status) {
  switch (status?.toLowerCase()) {
    case 'diterapkan':
      return { label: 'Diterapkan', variant: 'success' }
    case 'tersimpan':
      return { label: 'Tersimpan', variant: 'info' }
    case 'diabaikan':
      return { label: 'Diabaikan', variant: 'danger' }
    case 'baru':
    default:
      return { label: 'Baru', variant: 'neutral' }
  }
}

function formatSumberAnalisis(raw) {
  if (!raw) return ''
  if (raw === 'SITUAH_RULE_ENGINE_TOPSIS') return 'SITUAH Rule Engine + TOPSIS'
  if (raw === 'RULE_BASED_ENGINE_P6') return 'Rule-Based Engine'
  return raw.replace(/_/g, ' ')
}

/**
 * Memecah teks deskripsi terstruktur dari SITUAH Rule Engine + TOPSIS
 * menjadi bagian yang rapi agar mudah dibaca instansi.
 */
function parseRecommendationDescription(rawText = '') {
  const text = String(rawText || '').trim()
  if (!text) {
    return { isStructured: false }
  }

  const lines = text.split(/\r?\n/)
  let findingId = ''
  let ruleCode = ''
  let hasilAnalisis = []
  let schoolBullets = []
  let indikatorPemicu = ''
  let tindakLanjut = []
  let statusAnalisis = ''
  let activeSection = null

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) continue

    const situahHeader = line.match(
      /^ID Rekomendasi:\s*([A-Za-z0-9_-]+)\s*\|\s*Rule:\s*([A-Za-z0-9_-]+)(?:\s*\(([^)]+)\))?/i
    )
    if (situahHeader) {
      findingId = situahHeader[1]
      ruleCode = situahHeader[2]
      if (situahHeader[3]) statusAnalisis = situahHeader[3]
      activeSection = null
      continue
    }

    const idMatch = line.match(/^ID Temuan:\s*([A-Za-z0-9_-]+)(?:\s*\(([^)]+)\))?/i)
    if (idMatch) {
      findingId = idMatch[1]
      ruleCode = idMatch[2] || ''
      activeSection = null
      continue
    }

    const alasanMatch = line.match(/^(?:Alasan|Hasil analisis):\s*(.*)$/i)
    if (alasanMatch) {
      activeSection = 'analisis'
      if (alasanMatch[1]) hasilAnalisis.push(alasanMatch[1])
      continue
    }

    if (/^Daftar sekolah\b/i.test(line)) {
      activeSection = 'schools'
      continue
    }

    const indikatorMatch = line.match(/^Indikator(?:\s+pemicu|\s*\([^)]+\))?:\s*(.*)$/i)
    if (indikatorMatch) {
      indikatorPemicu = line
      activeSection = 'indikator'
      continue
    }

    const topsisMatch = line.match(/^Peringkat TOPSIS[^:]*:\s*(.*)$/i)
    if (topsisMatch) {
      hasilAnalisis.push(line)
      activeSection = null
      continue
    }

    const tindakMatch = line.match(/^(?:Usulan Tindakan|Rekomendasi tindak lanjut):\s*(.*)$/i)
    if (tindakMatch) {
      activeSection = 'tindak'
      if (tindakMatch[1]) tindakLanjut.push(tindakMatch[1])
      continue
    }

    const statusMatch = line.match(/^Status rekomendasi analisis:\s*(.*)$/i)
    if (statusMatch) {
      statusAnalisis = statusMatch[1].replace(/\.$/, '').trim()
      activeSection = null
      continue
    }

    if (activeSection === 'analisis') {
      hasilAnalisis.push(line)
    } else if (activeSection === 'schools') {
      schoolBullets.push(line.replace(/^-\s*/, ''))
    } else if (activeSection === 'tindak') {
      tindakLanjut.push(line)
    } else if (activeSection === 'indikator') {
      indikatorPemicu = `${indikatorPemicu} ${line}`.trim()
    }
  }

  const isStructured = Boolean(
    findingId || hasilAnalisis.length || tindakLanjut.length || indikatorPemicu
  )

  return {
    isStructured,
    findingId,
    ruleCode,
    hasilAnalisis: hasilAnalisis.join('\n'),
    schoolBullets,
    indikatorPemicu,
    tindakLanjut: tindakLanjut.join('\n'),
    statusAnalisis,
    fallbackText: text,
  }
}

export function RecommendationDetailModal({ recommendation, onClose, onApply }) {
  const item = recommendation
  const [schoolFilter, setSchoolFilter] = useState('')
  const [jenjangFilter, setJenjangFilter] = useState('Semua')

  const sekolahList = useMemo(
    () => (Array.isArray(item?.detailSekolah) ? item.detailSekolah : []),
    [item]
  )

  const parsed = useMemo(
    () => parseRecommendationDescription(item?.deskripsi),
    [item?.deskripsi]
  )

  const filteredSekolah = useMemo(() => {
    const q = schoolFilter.trim().toLowerCase()
    return sekolahList.filter((s) => {
      const matchJenjang =
        jenjangFilter === 'Semua' ||
        String(s.jenjang || '').toUpperCase() === jenjangFilter
      const matchQuery =
        !q ||
        String(s.nama_sekolah || '').toLowerCase().includes(q) ||
        String(s.npsn || '').toLowerCase().includes(q)
      return matchJenjang && matchQuery
    })
  }, [sekolahList, jenjangFilter, schoolFilter])

  const jumlahSd = useMemo(
    () => sekolahList.filter((s) => String(s.jenjang).toUpperCase() === 'SD').length,
    [sekolahList]
  )
  const jumlahSmp = useMemo(
    () => sekolahList.filter((s) => String(s.jenjang).toUpperCase() === 'SMP').length,
    [sekolahList]
  )
  const maxKerusakan = useMemo(
    () =>
      sekolahList.reduce(
        (max, s) => Math.max(max, Number(s.persen_rusak ?? 0)),
        0
      ),
    [sekolahList]
  )

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [onClose])

  if (!item) return null

  const statusMeta = getStatusMeta(item.status)
  const isApplied = item.status === 'diterapkan'
  const isIgnored = item.status === 'diabaikan'

  // Hilangkan awalan "INS-XXX • " pada judul jika badge ID Temuan sudah ditampilkan di header
  const cleanTitle =
    parsed.findingId && item.judul
      ? item.judul.replace(new RegExp(`^${parsed.findingId}\\s*[•-]\\s*`, 'i'), '')
      : item.judul

  const metaColumns = [
    {
      label: 'Wilayah',
      value: item.lokasi || '-',
      icon: MapPin,
    },
    {
      label: 'Sektor',
      value: item.sektor || item.kategori || '-',
      icon: Layers,
    },
    {
      label: 'OPD Penanggung Jawab',
      value: item.opd || '-',
      icon: Building2,
    },
    {
      label: 'Target Waktu',
      value: item.targetWaktu || '-',
      icon: CalendarDays,
    },
  ]

  return createPortal(
    <div
      className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/55 backdrop-blur-[2px] p-4 sm:p-6"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="recommendation-detail-title"
        className="relative flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white text-slate-900 shadow-2xl"
        onMouseDown={(event) => event.stopPropagation()}
      >
        {/* Header */}
        <div className="shrink-0 border-b border-slate-200 bg-white px-6 py-5">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0 space-y-2.5">
              {/* Top Badges */}
              <div className="flex flex-wrap items-center gap-2">
                {parsed.findingId && (
                  <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-700">
                    {parsed.findingId}
                  </span>
                )}
                <span className="inline-flex items-center rounded-full border border-blue-200/80 bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
                  {item.kategori || item.sektor || 'Sektoral'}
                </span>
                <Badge variant={getPriorityVariant(item.prioritas)} size="xs" dot>
                  Prioritas {item.prioritas}
                </Badge>
                <Badge variant={statusMeta.variant} size="xs">
                  {statusMeta.label}
                </Badge>
                {parsed.ruleCode && (
                  <span className="text-[11px] font-medium text-slate-400">
                    • {RULE_LABELS[parsed.ruleCode] || parsed.ruleCode}
                  </span>
                )}
              </div>

              {/* Clean Title */}
              <h2
                id="recommendation-detail-title"
                className="text-lg sm:text-xl font-bold tracking-tight text-slate-900 leading-snug"
              >
                {cleanTitle || 'Rekomendasi Tanpa Judul'}
              </h2>
            </div>

            <button
              type="button"
              onClick={onClose}
              aria-label="Tutup detail rekomendasi"
              className="shrink-0 rounded-xl p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto bg-slate-50/70 px-6 py-5">
          {/* Compact 4-Column Executive Strip */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-slate-100 rounded-xl border border-slate-200/90 bg-white shadow-2xs">
            {metaColumns.map((col) => {
              const Icon = col.icon
              return (
                <div key={col.label} className="px-4 py-3 min-w-0">
                  <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    <Icon className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                    <span className="truncate">{col.label}</span>
                  </div>
                  <p
                    className="mt-1 text-xs font-semibold text-slate-800 leading-snug break-words"
                    title={col.value}
                  >
                    {col.value}
                  </p>
                </div>
              )
            })}
          </div>

          {/* Analytical Findings & Follow-up Recommendation */}
          {parsed.isStructured ? (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Hasil Analisis Card */}
              <section className="flex flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-4 sm:p-5 shadow-2xs space-y-3">
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                      <FileText className="h-4 w-4" />
                    </div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Hasil Analisis & Temuan
                    </h3>
                  </div>

                  <p className="whitespace-pre-line text-sm leading-relaxed text-slate-600">
                    {parsed.hasilAnalisis ||
                      'Tidak ada uraian hasil analisis tambahan.'}
                  </p>
                </div>

                {parsed.indikatorPemicu && (
                  <div className="rounded-lg border border-amber-200/80 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-900 space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold text-amber-800">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>Indikator Pemicu</span>
                    </div>
                    <p className="leading-relaxed text-amber-900/90">
                      {parsed.indikatorPemicu}
                    </p>
                  </div>
                )}

                {sekolahList.length === 0 && parsed.schoolBullets.length > 0 && (
                  <ul className="space-y-1 border-t border-slate-100 pt-2.5 text-xs text-slate-600 list-disc pl-4">
                    {parsed.schoolBullets.map((line, idx) => (
                      <li key={idx}>{line}</li>
                    ))}
                  </ul>
                )}
              </section>

              {/* Rekomendasi Tindak Lanjut & Dampak Card */}
              <section className="flex flex-col justify-between rounded-xl border border-blue-200/80 bg-white p-4 sm:p-5 shadow-2xs space-y-4">
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                        <Sparkles className="h-4 w-4" />
                      </div>
                      <h3 className="text-sm font-semibold text-slate-900">
                        Rekomendasi Tindak Lanjut
                      </h3>
                    </div>

                    {parsed.statusAnalisis && (
                      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
                        {parsed.statusAnalisis}
                      </span>
                    )}
                  </div>

                  <div className="rounded-lg border border-blue-100 bg-blue-50/60 p-3.5">
                    <p className="whitespace-pre-line text-sm font-medium leading-relaxed text-slate-800">
                      {parsed.tindakLanjut ||
                        'Belum tersedia rincian rencana tindak lanjut.'}
                    </p>
                  </div>
                </div>

                {item.dampak && (
                  <div className="border-t border-slate-100 pt-3 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                      <TrendingUp className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                      <span>Dampak yang Diharapkan</span>
                    </div>
                    <p className="text-xs leading-relaxed text-slate-600">
                      {item.dampak}
                    </p>
                  </div>
                )}
              </section>
            </div>
          ) : (
            <div className="space-y-4">
              <section className="rounded-xl border border-slate-200/90 bg-white p-4 sm:p-5 shadow-2xs space-y-2.5">
                <div className="flex items-center gap-2">
                  <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                    <FileText className="h-4 w-4" />
                  </div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Uraian & Hasil Analisis
                  </h3>
                </div>
                <p className="whitespace-pre-line break-words text-sm leading-relaxed text-slate-700">
                  {parsed.fallbackText ||
                    'Belum tersedia uraian detail untuk rekomendasi ini.'}
                </p>
              </section>

              {item.dampak && (
                <section className="rounded-xl border border-blue-200/80 bg-blue-50/50 p-4 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-blue-900">
                    <TrendingUp className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                    <span>Dampak yang Diharapkan</span>
                  </div>
                  <p className="whitespace-pre-line text-sm leading-relaxed text-blue-950/85">
                    {item.dampak}
                  </p>
                </section>
              )}
            </div>
          )}

          {/* School-Level Damage Table */}
          {sekolahList.length > 0 && (
            <section className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-2xs">
              <div className="flex flex-col gap-3 border-b border-slate-100 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <School className="h-4 w-4 text-amber-600 shrink-0" />
                    <h3 className="text-sm font-semibold text-slate-900">
                      Rincian Sekolah dengan Kerusakan Ruang Kelas
                    </h3>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span>
                      Total <strong className="text-slate-700">{sekolahList.length}</strong> sekolah
                    </span>
                    <span className="text-slate-300">•</span>
                    <span>SD: {jumlahSd}</span>
                    <span className="text-slate-300">•</span>
                    <span>SMP: {jumlahSmp}</span>
                    <span className="text-slate-300">•</span>
                    <span>
                      Tertinggi:{' '}
                      <strong className="text-rose-600">{maxKerusakan.toFixed(1)}%</strong>
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
                    {['Semua', 'SD', 'SMP'].map((j) => (
                      <button
                        key={j}
                        type="button"
                        onClick={() => setJenjangFilter(j)}
                        className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                          jenjangFilter === j
                            ? 'bg-white text-slate-900 shadow-2xs'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        {j}
                      </button>
                    ))}
                  </div>

                  {sekolahList.length > 5 && (
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                      <input
                        type="text"
                        value={schoolFilter}
                        onChange={(e) => setSchoolFilter(e.target.value)}
                        placeholder="Cari sekolah / NPSN..."
                        className="h-8 w-48 rounded-lg border border-slate-200 bg-white pl-8 pr-2.5 text-xs text-slate-700 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none"
                      />
                    </div>
                  )}
                </div>
              </div>

              <div className="max-h-72 overflow-auto">
                <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
                  <thead className="sticky top-0 z-10 bg-slate-50/95 text-[11px] uppercase tracking-wide text-slate-500 backdrop-blur-xs">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Sekolah</th>
                      <th className="px-3 py-2.5 font-semibold">Jenjang</th>
                      <th className="px-3 py-2.5 text-right font-semibold">Rusak / Total</th>
                      <th className="px-3 py-2.5 text-right font-semibold">Rincian (R / S / B)</th>
                      <th className="px-4 py-2.5 text-right font-semibold">% Kerusakan</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {filteredSekolah.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                          Tidak ada sekolah yang cocok dengan filter.
                        </td>
                      </tr>
                    ) : (
                      filteredSekolah.map((sekolah, idx) => {
                        const persen = Number(sekolah.persen_rusak ?? 0)
                        const badgeClass =
                          persen >= 50
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : persen >= 25
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : 'bg-yellow-50 text-yellow-800 border-yellow-200'

                        return (
                          <tr
                            key={`${sekolah.npsn || sekolah.nama_sekolah}-${idx}`}
                            className="transition-colors hover:bg-slate-50/80"
                          >
                            <td className="px-4 py-2.5">
                              <div className="font-medium text-slate-900">
                                {sekolah.nama_sekolah || '-'}
                              </div>
                              {sekolah.npsn && (
                                <div className="text-[11px] text-slate-400">
                                  NPSN: {sekolah.npsn}
                                </div>
                              )}
                            </td>
                            <td className="px-3 py-2.5">
                              <span className="inline-flex rounded-md border border-blue-100 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                                {sekolah.jenjang || '-'}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 text-right font-medium text-slate-800 tabular-nums">
                              {sekolah.total_ruang_rusak ?? 0} / {sekolah.total_ruang_kelas ?? 0}
                            </td>
                            <td className="px-3 py-2.5 text-right text-slate-500 tabular-nums">
                              {sekolah.rusak_ringan ?? 0} / {sekolah.rusak_sedang ?? 0} / {sekolah.rusak_berat ?? 0}
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              <span
                                className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tabular-nums ${badgeClass}`}
                              >
                                {persen.toFixed(2)}%
                              </span>
                            </td>
                          </tr>
                        )
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {(schoolFilter.trim() || jenjangFilter !== 'Semua') && (
                <div className="border-t border-slate-100 bg-slate-50/60 px-4 py-2 text-[11px] text-slate-500">
                  Menampilkan {filteredSekolah.length} dari {sekolahList.length} sekolah
                </div>
              )}
            </section>
          )}

          {/* Action Notes (when applied) */}
          {item.catatanAksi && (
            <section className="rounded-xl border border-emerald-200/80 bg-emerald-50/60 p-4 space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-900">
                <ClipboardCheck className="h-4 w-4 text-emerald-600 shrink-0" />
                <span>Catatan Tindak Lanjut OPD</span>
              </div>
              <p className="whitespace-pre-line break-words text-xs leading-relaxed text-emerald-950/90 pl-5">
                {item.catatanAksi}
              </p>
            </section>
          )}
        </div>

        {/* Footer */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-white px-6 py-3.5">
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
            {item.sumberAnalisis && (
              <span>
                Sumber:{' '}
                <strong className="font-medium text-slate-700">
                  {formatSumberAnalisis(item.sumberAnalisis)}
                </strong>
              </span>
            )}
            {item.confidence !== null &&
              item.confidence !== undefined &&
              item.confidence !== '' && (
                <span>
                  • Tingkat keyakinan:{' '}
                  <strong className="font-medium text-slate-700">
                    {item.confidence}
                  </strong>
                </span>
              )}
          </div>

          <div className="flex items-center gap-2 ml-auto">
            {onApply && !isApplied && !isIgnored && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={CheckCircle2}
                onClick={() => {
                  onClose()
                  onApply(item)
                }}
                className="text-xs font-semibold px-3.5 py-2 rounded-lg"
              >
                Terapkan Kebijakan
              </Button>
            )}
            <Button
              variant="secondary"
              size="sm"
              onClick={onClose}
              className="text-xs font-medium px-4 py-2 rounded-lg"
            >
              Tutup
            </Button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  )
}
