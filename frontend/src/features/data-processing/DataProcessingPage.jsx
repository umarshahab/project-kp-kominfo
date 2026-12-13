import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Database, RefreshCw, CheckCircle2, ArrowRight } from 'lucide-react'
import { datasetsApi, categoriesApi } from '@/api'
import { useAuthStore } from '@/store/useAuthStore'
import { useUIStore } from '@/store/useUIStore'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { FileDropzone } from './FileDropzone'
import { ProcessingQueue } from './ProcessingQueue'
import { DatasetPreview } from './DatasetPreview'
import { MatchReport } from './MatchReport'

export function DataProcessingPage() {
  const queryClient = useQueryClient()
  const { user } = useAuthStore()
  const { addToast } = useUIStore()

  const [selectedDataset, setSelectedDataset] = useState(null)
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [itemToDelete, setItemToDelete] = useState(null)
  const [pipelineResult, setPipelineResult] = useState(null)

  const invalidateDownstreamPipeline = () => {
    const keys = [
      'datasets',
      'dataTable',
      'dataTableDatasets',
      'analysisOverview',
      'ml-analysis-overview',
      'insights',
      'recommendations',
      'dashboard-summary',
      'dashboard-trend',
      'dashboard-correlation',
      'dashboard-top-insight',
      'dashboard-recommendations',
      'dashboard-map',
    ]
    keys.forEach((key) => {
      queryClient.invalidateQueries({ queryKey: [key] })
    })
  }

  // 1. Fetch Categories & Dataset Schemas
  const categoriesQuery = useQuery({
    queryKey: ['categories'],
    queryFn: categoriesApi.getAll,
  })

  const schemasQuery = useQuery({
    queryKey: ['dataset-schemas'],
    queryFn: datasetsApi.getSchemas,
    retry: false,
  })

  // 2. Fetch Datasets queue with polling if any dataset is processing
  const datasetsQuery = useQuery({
    queryKey: ['datasets'],
    queryFn: datasetsApi.getAll,
    refetchInterval: (query) => {
      const data = query.state.data
      const hasProcessing = data?.results?.some((item) => item.status === 'processing')
      return hasProcessing ? 2500 : false
    },
  })

  const datasets = datasetsQuery.data?.results || []
  const activeDataset = selectedDataset || datasets[0] || null

  // 3. Fetch Preview for Active Dataset
  const previewQuery = useQuery({
    queryKey: ['dataset-preview', activeDataset?.id],
    queryFn: () => datasetsApi.getPreview(activeDataset?.id),
    enabled: Boolean(activeDataset?.id),
  })

  // 4. Fetch Match Report for Active Dataset
  const matchReportQuery = useQuery({
    queryKey: ['dataset-match-report', activeDataset?.id],
    queryFn: () => datasetsApi.getMatchReport(activeDataset?.id),
    enabled: Boolean(activeDataset?.id),
  })

  // Mutations
  const uploadMutation = useMutation({
    mutationFn: ({ formData, onProgress }) => datasetsApi.upload(formData, onProgress),
    onSuccess: (newDataset) => {
      queryClient.invalidateQueries({ queryKey: ['datasets'] })
      setSelectedDataset(newDataset)
      addToast({
        type: 'success',
        title: 'Berkas Berhasil Diunggah',
        message: 'Berkas telah diverifikasi. Klik "Proses & Simpan Data" untuk menyimpan ke database.',
      })
    },
    onError: (err) => {
      addToast({
        type: 'danger',
        title: 'Gagal Mengunggah',
        message: err?.response?.data?.detail || 'Terjadi kesalahan saat mengunggah berkas.',
      })
    },
  })

  const processMutation = useMutation({
    mutationFn: (id) => datasetsApi.processDataset(id),
    onSuccess: (res) => {
      invalidateDownstreamPipeline()
      if (res?.dataset) {
        setSelectedDataset(res.dataset)
      }
      queryClient.invalidateQueries({ queryKey: ['dataset-preview', activeDataset?.id] })
      setPipelineResult({
        rowsSaved: res?.rows_saved || 0,
        recommendations: res?.recommendations || {},
      })
      addToast({
        type: 'success',
        title: 'Data Berhasil Diproses',
        message: `${res?.rows_saved || 0} baris disimpan dan disinkronkan ke Analisis, Insight & Rekomendasi.`,
      })
    },
    onError: (err) => {
      addToast({
        type: 'danger',
        title: 'Gagal Memproses Data',
        message:
          err?.response?.data?.detail ||
          (err?.code === 'ECONNABORTED'
            ? 'Waktu tunggu server habis. Cek Data Tabel karena proses di server mungkin telah selesai.'
            : err?.message || 'Terjadi kesalahan sistem saat memproses data.'),
      })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id) => datasetsApi.deleteDataset(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['datasets'] })
      if (selectedDataset?.id === itemToDelete?.id) {
        setSelectedDataset(null)
      }
      setDeleteDialogOpen(false)
      setItemToDelete(null)
      addToast({
        type: 'info',
        title: 'Berkas Dihapus',
        message: 'Berkas telah dihapus dari repositori pengolahan data.',
      })
    },
  })

  const syncSidatinMutation = useMutation({
    mutationFn: datasetsApi.syncSidatin,
    onSuccess: (res) => {
      invalidateDownstreamPipeline()
      addToast({
        type: 'success',
        title: 'Sinkronisasi SIDATIN Berhasil',
        message: `${res.syncedRecords || 0} rekomendasi tersinkronisasi dari database.`,
      })
    },
    onError: () => {
      addToast({
        type: 'danger',
        title: 'Sinkronisasi Gagal',
        message: 'Tidak dapat menjalankan sinkronisasi database saat ini.',
      })
    },
  })

  const handleUpload = (formData, onProgress) => {
    return uploadMutation.mutateAsync({ formData, onProgress })
  }

  const handlePromptDelete = (dataset) => {
    setItemToDelete(dataset)
    setDeleteDialogOpen(true)
  }

  const handleConfirmDelete = () => {
    if (itemToDelete) {
      deleteMutation.mutate(itemToDelete.id)
    }
  }

  return (
    <div className="space-y-6">
      {/* 1. Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-gray-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-primary flex items-center justify-center shrink-0 shadow-2xs">
              <Database className="w-4 h-4" />
            </div>
            <h1 className="text-xl sm:text-2xl font-bold text-gray-900 tracking-tight">
              Pengolahan Data Sektoral
            </h1>
            <Badge variant="info" size="xs">Admin & Operator</Badge>
          </div>
          <p className="text-xs text-gray-500 mt-1">
            Unggah berkas data sektoral sesuai tahun data untuk diteruskan ke Data Table, Analisis, Insight, dan Rekomendasi
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {user?.role === 'admin' && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={RefreshCw}
              onClick={() => syncSidatinMutation.mutate()}
              loading={syncSidatinMutation.isPending}
              className="border-primary/20 text-primary hover:bg-blue-50"
            >
              Sinkronisasi SIDATIN
            </Button>
          )}

          <Button
            variant="ghost"
            size="sm"
            leftIcon={Database}
            onClick={() => datasetsQuery.refetch()}
            loading={datasetsQuery.isFetching}
          >
            Segarkan Antrean
          </Button>
        </div>
      </div>

      {/* Pipeline Sync Banner */}
      {pipelineResult && (
        <div className="p-4 rounded-xl bg-emerald-50/80 border border-emerald-200 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <div className="text-xs text-emerald-900">
              <p className="font-semibold">
                {pipelineResult.rowsSaved} baris data baru berhasil disimpan ke database & seluruh modul telah diperbarui.
              </p>
              <p className="text-[11px] text-emerald-700 mt-0.5">
                Rekomendasi: {pipelineResult.recommendations?.jumlah_rekomendasi ?? 0} total (
                {pipelineResult.recommendations?.dibuat ?? 0} baru,{' '}
                {pipelineResult.recommendations?.diperbarui ?? 0} diperbarui).
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/data-table"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-emerald-200 text-xs font-medium text-emerald-800 hover:bg-emerald-100/60"
            >
              <span>Data Table</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
            <Link
              to="/analisis-data"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-emerald-200 text-xs font-medium text-emerald-800 hover:bg-emerald-100/60"
            >
              <span>Analisis</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
            <Link
              to="/insight"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-emerald-200 text-xs font-medium text-emerald-800 hover:bg-emerald-100/60"
            >
              <span>Insight</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
            <Link
              to="/rekomendasi"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 text-xs font-medium text-white hover:bg-emerald-700"
            >
              <span>Rekomendasi</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
        </div>
      )}

      {/* 2. File Upload Dropzone (Upload Langsung + Tahun Data) */}
      <FileDropzone
        categories={categoriesQuery.data?.results || []}
        schemas={schemasQuery.data?.schemas || []}
        onUpload={handleUpload}
        isUploading={uploadMutation.isPending}
      />

      {/* 4. Main Workspace: Queue & Inspection Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5">
          <ProcessingQueue
            datasets={datasets}
            selectedDatasetId={activeDataset?.id}
            onSelectDataset={(d) => setSelectedDataset(d)}
            onDeleteDataset={handlePromptDelete}
            isLoading={datasetsQuery.isLoading}
            isError={datasetsQuery.isError}
            onRetry={() => datasetsQuery.refetch()}
          />
        </div>

        <div className="lg:col-span-7 space-y-6">
          <DatasetPreview
            previewData={previewQuery.data}
            isLoading={previewQuery.isLoading}
            isError={previewQuery.isError}
            onRetry={() => previewQuery.refetch()}
            datasetName={activeDataset?.name}
            datasetStatus={activeDataset?.status}
            isProcessing={processMutation.isPending}
            onProcess={() => processMutation.mutate(activeDataset?.id)}
            onDelete={() => handlePromptDelete(activeDataset)}
          />

          <MatchReport
            reportData={matchReportQuery.data}
            isLoading={matchReportQuery.isLoading}
            isError={matchReportQuery.isError}
            onRetry={() => matchReportQuery.refetch()}
          />
        </div>
      </div>

      {/* Confirmation Dialog for Deleting Dataset */}
      <ConfirmDialog
        isOpen={deleteDialogOpen}
        onClose={() => {
          setDeleteDialogOpen(false)
          setItemToDelete(null)
        }}
        onConfirm={handleConfirmDelete}
        title="Hapus Berkas Dataset"
        message={`Apakah Anda yakin ingin menghapus "${itemToDelete?.name}"? Berkas yang dihapus tidak dapat dipulihkan kembali.`}
        confirmLabel="Hapus Berkas"
        variant="danger"
        loading={deleteMutation.isPending}
      />
    </div>
  )
}
