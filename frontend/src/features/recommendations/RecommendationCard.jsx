
import React from 'react'
import {
  MapPin,
  Clock,
  Building2,
  TrendingUp,
  Bookmark,
  CheckCircle2,
  Archive,
  RotateCcw,
  Eye,
} from 'lucide-react'
import { Card, CardContent } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { cn } from '@/utils/cn'

export function RecommendationCard({
  item,
  onView,
  onApply,
  onToggleSave,
  onIgnore,
  onRestore,
  isUpdating = false,
}) {
  const getPriorityVariant = (p) => {
    switch (p?.toLowerCase()) {
      case 'tinggi':
        return 'danger'
      case 'sedang':
        return 'warning'
      case 'rendah':
      default:
        return 'success'
    }
  }

  const getStatusBadge = (s) => {
    switch (s?.toLowerCase()) {
      case 'diterapkan':
        return <Badge variant="success">Diterapkan</Badge>
      case 'tersimpan':
        return <Badge variant="info">Tersimpan</Badge>
      case 'diabaikan':
        return <Badge variant="danger">Diabaikan</Badge>
      case 'baru':
      default:
        return <Badge variant="neutral">Baru</Badge>
    }
  }

  const isApplied = item.status === 'diterapkan'
  const isSaved = item.status === 'tersimpan'
  const isIgnored = item.status === 'diabaikan'

  return (
    <Card
      className={cn(
        'border transition-all duration-200 bg-white flex flex-col justify-between',
        isApplied
          ? 'border-emerald-200 shadow-xs ring-1 ring-emerald-500/20'
          : isIgnored
          ? 'border-gray-200 opacity-60 bg-gray-50/50'
          : 'border-gray-200 hover:border-gray-300 hover:shadow-md'
      )}
    >
      <CardContent className="p-5 space-y-4 flex-1 flex flex-col justify-between">
        <div className="space-y-3">
          {/* Header Badges */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-2xs font-semibold text-blue-700 bg-blue-50/80 border border-blue-100 px-2.5 py-0.5 rounded-full">
                {item.kategori || item.sektor || 'Sektoral'}
              </span>
              {item.tahun && (
                <span className="text-2xs font-semibold text-slate-700 bg-slate-100 border border-slate-200 px-2 py-0.5 rounded-full">
                  Tahun {item.tahun}
                </span>
              )}
              <Badge variant={getPriorityVariant(item.prioritas)} size="xs">
                Prioritas {item.prioritas}
              </Badge>
            </div>

            <div className="flex items-center gap-1.5">
              {item.confidence !== null &&
              item.confidence !== undefined &&
              item.confidence !== '' ? (
                <span className="text-2xs text-gray-500 font-medium">
                  Skor: <span className="font-semibold text-gray-700">{item.confidence}</span>
                </span>
              ) : null}
              {getStatusBadge(item.status)}
            </div>
          </div>

          {/* Title & Description */}
          <div>
            <h3 className="text-sm font-bold text-gray-900 leading-snug tracking-tight mb-1.5">
              {item.judul}
            </h3>
            <p className="text-xs text-gray-600 leading-relaxed line-clamp-2">
              {item.deskripsi}
            </p>
          </div>  

          {/* Applied Notice Banner if status is diterapkan */}
          {isApplied && (
            <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200/80 text-xs text-emerald-900 space-y-0.5">
              <div className="flex items-center gap-1.5 font-bold">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                <span>Diterapkan ke Program OPD</span>
              </div>
              {item.catatanAksi && (
                <p className="text-2xs text-emerald-800 leading-relaxed pl-5">
                  {item.catatanAksi}
                </p>
              )}
            </div>
          )}

          {/* School-level damage preview for Infrastructure recommendations */}
          {Array.isArray(item.detailSekolah) && item.detailSekolah.length > 0 && (
            <div className="rounded-lg border border-amber-200/80 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 space-y-1">
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span>{item.detailSekolah.length} sekolah memiliki ruang kelas rusak</span>
                <span className="shrink-0 text-amber-700">
                  Maks {Number(item.detailSekolah[0]?.persen_rusak ?? 0).toFixed(1)}%
                </span>
              </div>
              <p className="text-2xs text-amber-800 truncate">
                {item.detailSekolah
                  .slice(0, 3)
                  .map((s) => `${s.nama_sekolah} (${Number(s.persen_rusak ?? 0).toFixed(1)}%)`)
                  .join(', ')}
                {item.detailSekolah.length > 3
                  ? ` +${item.detailSekolah.length - 3} lainnya`
                  : ''}
              </p>
            </div>
          )}

          {/* Metadata Grid */}
          <div className="pt-2.5 border-t border-gray-100 grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1.5 text-xs text-gray-500">
            {item.dampak && (
              <div className="flex items-center gap-1.5 min-w-0" title={`Dampak: ${item.dampak}`}>
                <TrendingUp className="w-3.5 h-3.5 text-primary shrink-0" />
                <span className="truncate leading-tight">
                  Dampak: <span className="font-semibold text-gray-800">{item.dampak}</span>
                </span>
              </div>
            )}

            {item.lokasi && (
              <div className="flex items-center gap-1.5 min-w-0" title={`Wilayah: ${item.lokasi}`}>
                <MapPin className="w-3.5 h-3.5 text-gray-400 shrink-0" />
                <span className="truncate leading-tight">
                  Wilayah: <span className="font-medium text-gray-800">{item.lokasi}</span>
                </span>
              </div>
            )}

            {item.targetWaktu && (
              <div className="flex items-center gap-1.5 min-w-0" title={`Target: ${item.targetWaktu}`}>
                <Clock className="w-3.5 h-3.5 text-gray-400 shrink-0" />
                <span className="truncate leading-tight">
                  Target: <span className="font-medium text-gray-800">{item.targetWaktu}</span>
                </span>
              </div>
            )}

            {item.opd && (
              <div className="flex items-center gap-1.5 min-w-0" title={`OPD: ${item.opd}`}>
                <Building2 className="w-3.5 h-3.5 text-gray-400 shrink-0" />
                <span className="truncate leading-tight">
                  OPD: <span className="font-medium text-gray-800">{item.opd}</span>
                </span>
              </div>
            )}
          </div>
        </div>

        {/* Action Buttons Footer */}
        <div className="pt-3 border-t border-gray-100 flex flex-wrap items-center justify-between gap-2">
          {isIgnored ? (
            <div className="flex items-center justify-between w-full gap-2">
              <span className="text-2xs text-gray-400 italic">
                Kebijakan ini diabaikan
              </span>

              <div className="flex items-center gap-1.5">
                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={Eye}
                  onClick={() => onView?.(item)}
                  className="text-xs text-gray-600 hover:text-primary rounded-md"
                >
                  Detail
                </Button>

                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={RotateCcw}
                  onClick={() => onRestore(item)}
                  disabled={isUpdating}
                  className="text-xs text-gray-600 hover:text-gray-900 rounded-md"
                >
                  Pulihkan
                </Button>
              </div>
            </div>
          ) : (
            <>
              <div className="flex items-center gap-1.5">
                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={Bookmark}
                  onClick={() => onToggleSave(item)}
                  disabled={isUpdating || isApplied}
                  className={cn(
                    'text-xs text-gray-600 hover:text-gray-900 rounded-md transition-colors',
                    isSaved && 'text-primary font-semibold bg-blue-50 hover:bg-blue-100'
                  )}
                  title={isSaved ? 'Hapus dari daftar tersimpan' : 'Simpan untuk dipantau'}
                >
                  {isSaved ? 'Tersimpan' : 'Simpan'}
                </Button>

                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={Archive}
                  onClick={() => onIgnore(item)}
                  disabled={isUpdating || isApplied}
                  className="text-xs text-gray-500 hover:text-rose-600 hover:bg-rose-50 rounded-md transition-colors"
                  title="Abaikan rekomendasi ini"
                >
                  Abaikan
                </Button>
              </div>

              <div className="flex items-center gap-1.5">
                <Button
                  variant="ghost"
                  size="sm"
                  leftIcon={Eye}
                  onClick={() => onView?.(item)}
                  className="text-xs text-gray-600 hover:text-primary rounded-md"
                >
                  Detail
                </Button>

                <Button
                  variant={isApplied ? 'secondary' : 'primary'}
                  size="sm"
                  leftIcon={CheckCircle2}
                  onClick={() => onApply(item)}
                  disabled={isUpdating || isApplied}
                  className={cn(
                    'text-xs font-semibold px-3 py-1.5 rounded-lg transition-all duration-150 active:scale-95 shadow-2xs hover:shadow-xs',
                    isApplied
                      ? 'text-emerald-700 bg-emerald-50 border border-emerald-300 hover:bg-emerald-100'
                      : 'bg-primary hover:bg-primary-600 active:bg-primary-700 text-white'
                  )}
                >
                  {isApplied ? 'Sudah Diterapkan' : 'Terapkan Kebijakan'}
                </Button>
              </div>
            </>
          )}
        </div>
      </CardContent>  
    </Card>
  )
}
