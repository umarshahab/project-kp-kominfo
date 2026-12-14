
import React, { useState, useEffect, useMemo } from 'react'
import {
  useQuery,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query'

import {
  RefreshCw,
  Inbox,
  Sparkles,
} from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { useUIStore } from '@/store/useUIStore'
import { recommendationsApi } from '@/api/recommendations'

import { RecommendationKPIs } from './RecommendationKPIs'
import { RecommendationFilters } from './RecommendationFilters'
import { RecommendationCard } from './RecommendationCard'
import { RecommendationDetailModal } from './RecommendationDetailModal'
import { ApplyPolicyModal } from './ApplyPolicyModal'

export function RecommendationsPage() {
  const queryClient = useQueryClient()
  const { addToast } = useUIStore()

  // Filter states
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedPriority, setSelectedPriority] = useState('Semua')
  const [selectedCategory, setSelectedCategory] = useState('Semua Kategori')
  const [selectedStatus, setSelectedStatus] = useState('Semua Status')
  const [selectedYear, setSelectedYear] = useState('Semua Tahun')
  const [isRefreshing, setIsRefreshing] = useState(false)

  // Modal states
  const [selectedPolicyForApply, setSelectedPolicyForApply] = useState(null)
  const [isApplyModalOpen, setIsApplyModalOpen] = useState(false)
  const [selectedRecommendation, setSelectedRecommendation] = useState(null)

  // Query recommendations
  const {
    data,
    refetch,
    isLoading,
    isFetching,
    isError,
    error,
  } = useQuery({
    queryKey: [
      'recommendations',
      searchQuery,
      selectedPriority,
      selectedCategory,
      selectedStatus,
      selectedYear,
    ],

    queryFn: () => {
      const params = {
        q: searchQuery,
      }

      if (selectedPriority !== 'Semua') {
        params.prioritas = selectedPriority
      }

      if (selectedCategory !== 'Semua Kategori') {
        params.kategori = selectedCategory
      }

      if (selectedStatus !== 'Semua Status') {
        params.status = selectedStatus
      }

      if (selectedYear !== 'Semua Tahun') {
        params.tahun = selectedYear
      }

      return recommendationsApi.getAll(params)
    },
    staleTime: 0,
  })

  // Generate recommendations from analysis
  const generateMutation = useMutation({
    mutationFn: recommendationsApi.generate,

    onSuccess: async (result) => {
  await queryClient.invalidateQueries({
    queryKey: ['recommendations'],
  })

  const jumlahDibuat = result?.dibuat || 0
  const jumlahDiperbarui = result?.diperbarui || 0
  const jumlahGagal = result?.kesalahan?.length || 0

  addToast({
    type: result?.success === false ? 'info' : 'success',
    title:
      result?.success === false
        ? 'Generator Selesai dengan Kendala'
        : 'Generator Rekomendasi Berhasil',
    message:
      `${result?.jumlah_rekomendasi || 0} rekomendasi diproses. ` +
      `${jumlahDibuat} baru, ${jumlahDiperbarui} diperbarui. ` +
      `${jumlahGagal} sektor mengalami kendala.`,
      })
    },
  })

  // Update recommendation status
  const statusMutation = useMutation({
    mutationFn: ({ id, status, payload = {} }) =>
      recommendationsApi.updateStatus(id, status, payload),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ['recommendations'],
      })
    },
  })

  // Data from API
  const results = data?.results || []
  const availableYears = useMemo(() => data?.available_years || [], [data?.available_years])
  const yearCounts = data?.year_counts || {}
  const totalAllCount = data?.total_all ?? data?.summary?.total ?? 0

  useEffect(() => {
    if (
      selectedYear !== 'Semua Tahun' &&
      availableYears.length > 0 &&
      !availableYears.map(String).includes(selectedYear)
    ) {
      setSelectedYear('Semua Tahun')
    }
  }, [selectedYear, availableYears])

  const summary = data?.summary || {
    total: 0,
    tinggi: 0,
    sedang: 0,
    rendah: 0,
    diterapkan: 0,
    tersimpan: 0,
    diabaikan: 0,
    baru: 0,
  }

  // Generate recommendations
  const handleGenerate = () => {
    generateMutation.mutate(
      selectedYear !== 'Semua Tahun' ? { tahun: Number(selectedYear) } : {}
    )
  }

  // Refresh recommendations
  const handleRefresh = async () => {
    if (isRefreshing || isFetching) return

    setIsRefreshing(true)

    try {
      const result = await refetch()

      if (result.isError) {
        throw result.error
      }

      addToast({
        type: 'success',
        title: 'Rekomendasi Disegarkan',
        message: 'Data rekomendasi berhasil diperbarui.',
      })
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Gagal Menyegarkan',
        message:
          err?.response?.data?.detail ||
          err?.message ||
          'Terjadi kendala saat memperbarui daftar rekomendasi.',
      })
    } finally {
      setIsRefreshing(false)
    }
  }

  // Open apply policy modal
  const handleOpenApplyModal = (item) => {
    setSelectedPolicyForApply(item)
    setIsApplyModalOpen(true)
  }

  // Apply policy
  const handleConfirmApply = async (formData) => {
    if (!selectedPolicyForApply) return

    try {
      await statusMutation.mutateAsync({
        id: selectedPolicyForApply.id,
        status: 'diterapkan',
        payload: {
          catatanAksi: [
            formData.instruksi,
            `OPD: ${formData.opd}`,
            `Target: ${formData.targetMulai}`,
            formData.catatan,
          ]
            .filter(Boolean)
            .join(' - '),
        },
      })

      const appliedTitle = selectedPolicyForApply.judul

      setIsApplyModalOpen(false)
      setSelectedPolicyForApply(null)

      addToast({
        type: 'success',
        title: 'Kebijakan Berhasil Diterapkan',
        message: `Rekomendasi "${appliedTitle}" telah diubah menjadi Diterapkan.`,
      })
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Gagal Menerapkan Kebijakan',
        message:
          err?.response?.data?.detail ||
          'Terjadi kesalahan saat memproses penetapan kebijakan.',
      })
    }
  }

  // Toggle save recommendation
  const handleToggleSave = async (item) => {
    const nextStatus =
      item.status === 'tersimpan' ? 'baru' : 'tersimpan'

    try {
      await statusMutation.mutateAsync({
        id: item.id,
        status: nextStatus,
      })

      addToast({
        type: 'success',
        title:
          nextStatus === 'tersimpan'
            ? 'Rekomendasi Disimpan'
            : 'Dihapus dari Tersimpan',
        message:
          nextStatus === 'tersimpan'
            ? 'Rekomendasi dimasukkan ke daftar pantau.'
            : 'Rekomendasi dikembalikan ke status awal.',
      })
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Gagal Memperbarui Status',
        message:
          err?.response?.data?.detail ||
          'Terjadi kendala saat memperbarui status rekomendasi.',
      })
    }
  }

  // Ignore recommendation
  const handleIgnore = async (item) => {
    try {
      await statusMutation.mutateAsync({
        id: item.id,
        status: 'diabaikan',
      })

      addToast({
        type: 'info',
        title: 'Rekomendasi Diabaikan',
        message: 'Rekomendasi berhasil diarsipkan.',
      })
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Gagal Mengabaikan',
        message:
          err?.response?.data?.detail ||
          'Terjadi kendala saat mengubah status rekomendasi.',
      })
    }
  }

  // Restore ignored recommendation
  const handleRestore = async (item) => {
    try {
      await statusMutation.mutateAsync({
        id: item.id,
        status: 'baru',
      })

      addToast({
        type: 'success',
        title: 'Rekomendasi Dipulihkan',
        message: 'Rekomendasi telah dikembalikan ke status aktif.',
      })
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Gagal Memulihkan',
        message:
          err?.response?.data?.detail ||
          'Terjadi kendala saat memulihkan rekomendasi.',
      })
    }
  }

  // Reset filters
  const handleResetFilters = () => {
    setSearchQuery('')
    setSelectedPriority('Semua')
    setSelectedCategory('Semua Kategori')
    setSelectedStatus('Semua Status')
    setSelectedYear('Semua Tahun')
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <PageHeader
        title="Rekomendasi Kebijakan"
        subtitle="Rekomendasi tindak lanjut berdasarkan hasil analisis dan deteksi anomali data sektoral Kota Dumai."
        badgeText="Semua Role"
        badgeVariant="neutral"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRefresh}
              disabled={isRefreshing || isFetching || generateMutation.isPending}
              loading={isRefreshing}
              leftIcon={isFetching}
            >
              {isRefreshing ? 'Menyegarkan...' : 'Segarkan'}
            </Button>

            <Button
              variant="primary"
              size="sm"
              onClick={handleGenerate}
              disabled={generateMutation.isPending}
              loading={generateMutation.isPending}
              leftIcon={Sparkles}
            >
              {generateMutation.isPending
                ? 'Memproses Analisis...'
                : 'Generate dari Analisis'}
            </Button>
          </div>
        }
      />

      {/* Generator Information */}
      <div className="bg-blue-50 border border-blue-100 rounded-xl p-4">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-lg bg-blue-100 text-blue-600 flex items-center justify-center shrink-0">
            <Sparkles className="w-4 h-4" />
          </div>

          <div>
            <h3 className="text-sm font-semibold text-blue-900">
              Rekomendasi Berbasis Analisis Data
            </h3>

            <p className="text-xs text-blue-700 mt-1 leading-relaxed">
              Sistem menghasilkan usulan tindak lanjut berdasarkan
              hasil analisis data sektoral, perhitungan indikator,
              dan deteksi anomali pada data kelurahan. Setiap temuan
              memerlukan verifikasi instansi terkait sebelum
              ditetapkan menjadi kebijakan.
            </p>
          </div>
        </div>
      </div>

      {/* Recommendation KPIs */}
      <RecommendationKPIs summary={summary} />

      {/* Search and Filters */}
      <RecommendationFilters
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        selectedPriority={selectedPriority}
        onPriorityChange={setSelectedPriority}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        selectedStatus={selectedStatus}
        onStatusChange={setSelectedStatus}
        selectedYear={selectedYear}
        onYearChange={setSelectedYear}
        availableYears={availableYears}
        yearCounts={yearCounts}
        totalAllCount={totalAllCount}
        onReset={handleResetFilters}
      />

      {/* Loading State */}
      {isLoading && (
        <div className="bg-white border border-gray-200 rounded-xl p-12 text-center">
          <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-3 text-gray-400" />
          <p className="text-sm text-gray-500">
            Mengambil data rekomendasi...
          </p>
        </div>
      )}

      {/* Error State */}
      {!isLoading && isError && (
        <div className="bg-white border border-red-200 rounded-xl p-12 text-center">
          <h3 className="text-sm font-semibold text-red-600 mb-2">
            Gagal Mengambil Data
          </h3>

          <p className="text-xs text-gray-500 max-w-md mx-auto mb-4">
            {error?.response?.data?.detail ||
              error?.message ||
              'Terjadi kesalahan saat menghubungkan ke server.'}
          </p>

          <Button
            variant="secondary"
            size="sm"
            onClick={() => refetch()}
          >
            Coba Lagi
          </Button>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !isError && results.length === 0 && (
        <div className="bg-white border border-gray-200/90 rounded-xl p-12 text-center flex flex-col items-center">
          <div className="w-10 h-10 rounded-full bg-gray-100 text-gray-400 flex items-center justify-center mb-3">
            <Inbox className="w-5 h-5" />
          </div>

          <h3 className="text-sm font-semibold text-gray-900 mb-1">
            Belum Ada Rekomendasi
          </h3>

          <p className="text-xs text-gray-500 max-w-sm mb-4">
            Belum ada rekomendasi yang tersimpan. Jalankan generator
            untuk membentuk usulan berdasarkan hasil analisis data.
          </p>

          <Button
            variant="primary"
            size="sm"
            onClick={handleGenerate}
            disabled={generateMutation.isPending}
            loading={generateMutation.isPending}
            leftIcon={Sparkles}
          >
            Generate Rekomendasi
          </Button>

          <button
            type="button"
            onClick={handleResetFilters}
            className="text-xs text-gray-500 hover:text-gray-700 mt-3"
          >
            Reset Filter
          </button>
        </div>
      )}

      {/* Recommendation Cards */}
      {!isLoading && !isError && results.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {results.map((rec) => (
            <RecommendationCard
              key={rec.id}
              item={rec}
              onView={setSelectedRecommendation}
              onApply={handleOpenApplyModal}
              onToggleSave={handleToggleSave}
              onIgnore={handleIgnore}
              onRestore={handleRestore}
              isUpdating={statusMutation.isPending}
            />
          ))}
        </div>
      )}

      {/* Recommendation Detail Modal */}
      {selectedRecommendation && (
        <RecommendationDetailModal
          recommendation={selectedRecommendation}
          onClose={() => setSelectedRecommendation(null)}
          onApply={handleOpenApplyModal}
        />
      )}

      {/* Apply Policy Modal */}
      <ApplyPolicyModal
        isOpen={isApplyModalOpen}
        onClose={() => {
          setIsApplyModalOpen(false)
          setSelectedPolicyForApply(null)
        }}
        recommendation={selectedPolicyForApply}
        onConfirmApply={handleConfirmApply}
        isLoading={statusMutation.isPending}
      />
    </div>
  )
}

