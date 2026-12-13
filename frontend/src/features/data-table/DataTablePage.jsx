
import React, { useState, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Download,
  Table as TableIcon,
  MapPin,
  Eye,
  RefreshCw,
  Trash2,
  AlertTriangle,
} from 'lucide-react'

import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'
import { useAuthStore } from '@/store/useAuthStore'
import { useUIStore } from '@/store/useUIStore'
import { dataTableApi } from '@/api/dataTable'
import { cn } from '@/utils/cn'

import { DataTableKPIs } from './DataTableKPIs'
import { DataTableFilter } from './DataTableFilter'
import { DistrictDetailModal } from './DistrictDetailModal'

export function DataTablePage() {
  const queryClient = useQueryClient()
  const { user } = useAuthStore()
  const { addToast } = useUIStore()
  const canDelete = user?.role === 'admin' || user?.role === 'operator'

  // =====================================================
  // FILTER STATES
  // =====================================================

  const [searchQuery, setSearchQuery] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('Semua Kategori')
  const [selectedDataset, setSelectedDataset] = useState('')
  const [selectedYear, setSelectedYear] = useState('2026')

  const [pageSize, setPageSize] = useState(10)
  const [currentPage, setCurrentPage] = useState(1)

  // =====================================================
  // MODAL & ACTION STATES
  // =====================================================

  const [selectedDistrict, setSelectedDistrict] = useState(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [isExporting, setIsExporting] = useState(false)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleteStep, setDeleteStep] = useState(1)
  const [deleteConfirmChecked, setDeleteConfirmChecked] = useState(false)

  // =====================================================
  // FETCH DATASET OPTIONS
  // =====================================================

  const datasetsQuery = useQuery({
    queryKey: ['dataTableDatasets'],
    queryFn: () => dataTableApi.getDatasets(),
    staleTime: 0,
  })

  const allDatasets = datasetsQuery.data?.datasets || []

  const categoryOptions = [
    'Semua Kategori',
    ...(datasetsQuery.data?.categories || [
      'Pendidikan',
      'Kesehatan',
      'Sosial',
      'Kemiskinan',
      'Kependudukan',
    ]),
  ]

  const datasetOptions = useMemo(() => {
    if (selectedCategory === 'Semua Kategori') {
      return allDatasets
    }

    return allDatasets.filter(
      (dataset) => dataset.category === selectedCategory
    )
  }, [allDatasets, selectedCategory])

  const selectedDatasetConfig = allDatasets.find(
    (dataset) => dataset.key === selectedDataset
  )

  const selectedDatasetLabel =
    selectedDatasetConfig?.label || '-'

  const hasYear = Boolean(selectedDatasetConfig?.has_year)

  // =====================================================
  // FETCH TABLE DATA
  // =====================================================

  const {
    data,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: [
      'dataTable',
      selectedCategory,
      selectedDataset,
      selectedYear,
      searchQuery,
    ],

    queryFn: () =>
      dataTableApi.getTableData({
        dataset: selectedDataset,
        category:
          selectedCategory !== 'Semua Kategori'
            ? selectedCategory
            : undefined,
        tahun: hasYear ? selectedYear : undefined,
        q: searchQuery,
      }),

    enabled: Boolean(selectedDataset && selectedDatasetConfig),
  })

  const rawResults = useMemo(
    () => data?.results || [],
    [data?.results]
  )

  const serverColumns = data?.columns || []

  // =====================================================
  // HANDLE CATEGORY CHANGE
  // =====================================================

  const handleCategoryChange = (category) => {
    setSelectedCategory(category)
    setSelectedDataset('')
    setCurrentPage(1)
    setSelectedDistrict(null)
    setIsModalOpen(false)
  }

  // =====================================================
  // HANDLE RESET FILTER
  // =====================================================

  const handleResetFilters = () => {
    setSearchQuery('')
    setSelectedCategory('Semua Kategori')
    setSelectedDataset('')
    setSelectedYear('2026')
    setPageSize(10)
    setCurrentPage(1)
  }

  // =====================================================
  // HANDLE REFRESH
  // =====================================================

  const handleRefresh = async () => {
    if (isRefreshing || !selectedDataset) return

    setIsRefreshing(true)

    try {
      const result = await refetch()

      if (result.isError) {
        throw result.error
      }

      addToast({
        type: 'success',
        title: 'Data Berhasil Disegarkan',
        message: `Data ${selectedDatasetLabel} berhasil diperbarui.`,
      })
    } catch {
      addToast({
        type: 'error',
        title: 'Gagal Menyegarkan',
        message: 'Terjadi kendala saat memperbarui data.',
      })
    } finally {
      setIsRefreshing(false)
    }
  }

  // =====================================================
  // HANDLE EXPORT EXCEL
  // =====================================================

  const handleExportExcel = async () => {
    if (!selectedDataset) return

    try {
      setIsExporting(true)

      const blob = await dataTableApi.exportExcel({
        dataset: selectedDataset,
        category:
          selectedCategory !== 'Semua Kategori'
            ? selectedCategory
            : undefined,
        tahun: hasYear ? selectedYear : undefined,
        q: searchQuery,
      })

      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')

      link.href = url
      link.download = `Data_${selectedDataset}${
        hasYear ? `_${selectedYear}` : ''
      }.xlsx`

      document.body.appendChild(link)
      link.click()
      link.remove()

      window.URL.revokeObjectURL(url)

      addToast({
        type: 'success',
        title: 'Ekspor Berhasil',
        message: `Data ${selectedDatasetLabel} berhasil diunduh.`,
      })
    } catch {
      addToast({
        type: 'error',
        title: 'Gagal Mengunduh',
        message: 'Terjadi kesalahan saat memproses ekspor Excel.',
      })
    } finally {
      setIsExporting(false)
    }
  }

  // =====================================================
  // HANDLE DETAIL
  // =====================================================

  const handleViewDetail = (row) => {
    setSelectedDistrict(row)
    setIsModalOpen(true)
  }

  const deleteMutation = useMutation({
    mutationFn: (payload) => dataTableApi.deleteData(payload),
    onSuccess: (res) => {
      ;[
        'dataTable',
        'dataTableDatasets',
        'analysisOverview',
        'insights',
        'recommendations',
        'dashboard-summary',
        'dashboard-trend',
        'dashboard-correlation',
        'dashboard-top-insight',
        'dashboard-recommendations',
        'dashboard-map',
      ].forEach((k) => queryClient.invalidateQueries({ queryKey: [k] }))
      setDeleteTarget(null)
      setDeleteStep(1)
      setDeleteConfirmChecked(false)
      addToast({
        type: 'success',
        title: 'Data Berhasil Dihapus',
        message: res?.message || 'Data telah dihapus dari database.',
      })
    },
    onError: (err) => {
      addToast({
        type: 'danger',
        title: 'Gagal Menghapus Data',
        message: err?.response?.data?.detail || 'Terjadi kesalahan saat menghapus data.',
      })
    },
  })

  const openDeleteDialog = (target) => {
    setDeleteTarget(target)
    setDeleteStep(1)
    setDeleteConfirmChecked(false)
  }

  const closeDeleteDialog = () => {
    if (deleteMutation.isPending) return
    setDeleteTarget(null)
    setDeleteStep(1)
    setDeleteConfirmChecked(false)
  }

  const executeFinalDelete = () => {
    if (!deleteTarget || !deleteConfirmChecked) return
    if (deleteTarget.mode === 'row') {
      deleteMutation.mutate({
        dataset: selectedDataset,
        row_id: deleteTarget.row.id,
      })
    } else if (deleteTarget.mode === 'dataset') {
      if (hasYear && selectedYear) {
        deleteMutation.mutate({
          dataset: selectedDataset,
          tahun: Number(selectedYear),
        })
      } else {
        deleteMutation.mutate({
          dataset: selectedDataset,
          scope: 'dataset',
          confirm_all_years: true,
        })
      }
    }
  }

  // =====================================================
  // KPI FROM API
  // =====================================================

  const aggregates = {
    totalRecords: data?.summary?.total_records || 0,
    totalRegions: data?.summary?.wilayah_terdata || 0,
    columnCount: serverColumns.length,
    datasetLabel: selectedDatasetConfig?.label || '-',
  }

  // =====================================================
  // PAGINATION
  // =====================================================

  const totalItems = rawResults.length

  const totalPages = Math.max(
    1,
    Math.ceil(totalItems / pageSize)
  )

  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize

    return rawResults
      .slice(start, start + pageSize)
      .map((row, index) => ({
        ...row,
        no: start + index + 1,
      }))
  }, [rawResults, currentPage, pageSize])

  // =====================================================
  // DYNAMIC TABLE COLUMNS
  // =====================================================

  const columns = [
    {
      key: 'no',
      label: 'No',
      className: 'w-14 text-center',
    },

    ...serverColumns.map((column) => ({
      key: column.key,
      label: column.label,
      sortable: true,

      className:
        column.key === 'nama_wilayah'
          ? 'min-w-44'
          : 'min-w-32',

      render: (value) => {
        if (value === null || value === undefined || value === '') {
          return '-'
        }

        if (column.key === 'nama_wilayah') {
          return (
            <div className="flex items-center gap-2">
              <div className="w-6 h-6 rounded-md bg-blue-50 text-primary flex items-center justify-center shrink-0">
                <MapPin className="w-3.5 h-3.5" />
              </div>

              <span className="font-semibold text-gray-900">
                {value}
              </span>
            </div>
          )
        }

        if (typeof value === 'number') {
          return value.toLocaleString('id-ID', {
            maximumFractionDigits: 2,
          })
        }

        return value
      },
    })),

    {
      key: 'aksi',
      label: 'Aksi',
      className: canDelete ? 'text-center w-40' : 'text-center w-24',

      render: (_, row) => (
        <div className="inline-flex items-center justify-center gap-1.5">
          <Button
            variant="secondary"
            size="xs"
            leftIcon={Eye}
            onClick={(e) => {
              e.stopPropagation()
              handleViewDetail(row)
            }}
            className="text-2xs px-2 py-1"
          >
            Detail
          </Button>
          {canDelete && row?.id && (
            <Button
              variant="danger"
              size="xs"
              leftIcon={Trash2}
              onClick={(e) => {
                e.stopPropagation()
                openDeleteDialog({ mode: 'row', row })
              }}
              className="text-2xs px-2 py-1"
              title="Hapus baris ini"
            >
              Hapus
            </Button>
          )}
        </div>
      ),
    },
  ]

  // =====================================================
  // RENDER
  // =====================================================

  return (
    <div className="space-y-6">
      {/* PAGE HEADER */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-gray-200">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-primary flex items-center justify-center shrink-0 shadow-2xs">
              <TableIcon className="w-4 h-4" />
            </div>

            <h1 className="text-xl sm:text-2xl font-bold text-gray-900 tracking-tight">
              Tabel Informasi Sektoral
            </h1>

            <Badge variant="neutral" size="xs">
              Semua Role
            </Badge>
          </div>

          <p className="text-xs text-gray-500 mt-1">
            Eksplorasi database terintegrasi Kota Dumai berdasarkan
            kategori dan dataset sektoral
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={handleRefresh}
            disabled={isRefreshing || !selectedDataset}
            className="group text-xs transition-all duration-200 active:scale-95 hover:border-gray-400 hover:bg-gray-50 cursor-pointer"
            title="Segarkan data tabel"
          >
            <RefreshCw
              className={cn(
                'w-3.5 h-3.5 text-gray-500 transition-transform duration-500',
                isRefreshing
                  ? 'animate-spin text-primary'
                  : 'group-hover:rotate-180 text-gray-600'
              )}
            />

            <span>
              {isRefreshing ? 'Menyegarkan...' : 'Segarkan'}
            </span>
          </Button>

          <Button
            variant="primary"
            size="sm"
            leftIcon={Download}
            onClick={handleExportExcel}
            loading={isExporting}
            disabled={!selectedDataset}
            className="text-xs transition-all duration-200 active:scale-95"
          >
            {isExporting ? 'Mengunduh...' : 'Export Excel'}
          </Button>
        </div>
      </div>

      {/* KPI */}
      <DataTableKPIs
        totalRecords={aggregates.totalRecords}
        totalRegions={aggregates.totalRegions}
        columnCount={aggregates.columnCount}
        datasetLabel={aggregates.datasetLabel}
      />

      {/* FILTER */}
      <DataTableFilter
        searchQuery={searchQuery}
        onSearchChange={(value) => {
          setSearchQuery(value)
          setCurrentPage(1)
        }}
        selectedCategory={selectedCategory}
        onCategoryChange={handleCategoryChange}
        categoryOptions={categoryOptions}
        selectedDataset={selectedDataset}
        onDatasetChange={(value) => {
          setSelectedDataset(value)
          setCurrentPage(1)
          setSelectedDistrict(null)
          setIsModalOpen(false)
        }}
        datasetOptions={datasetOptions}
        selectedYear={selectedYear}
        onYearChange={(year) => {
          setSelectedYear(year)
          setCurrentPage(1)
        }}
        yearOptions={
          datasetsQuery.data?.available_years?.length
            ? datasetsQuery.data.available_years.map((y) => String(y))
            : ['2028', '2027', '2026', '2025', '2024', '2023']
        }
        hasYear={hasYear}
        pageSize={pageSize}
        onPageSizeChange={(size) => {
          setPageSize(size)
          setCurrentPage(1)
        }}
        onReset={handleResetFilters}
        canDelete={canDelete}
        hasRecords={rawResults.length > 0}
        onDeleteDataset={() =>
          openDeleteDialog({
            mode: 'dataset',
            count: aggregates.totalRecords,
          })
        }
      />

      {/* TABLE */}
      <div className="space-y-3">
        {isError && (
          <div className="p-3 rounded-lg border border-red-200 bg-red-50 text-xs text-red-700">
            Gagal mengambil data dari server.{' '}
            {error?.response?.data?.detail ||
              error?.message ||
              'Periksa koneksi dan autentikasi.'}
          </div>
        )}

        <DataTable
          columns={columns}
          data={paginatedRows}
          loading={isLoading || datasetsQuery.isLoading}
          onRowClick={handleViewDetail}
          emptyTitle={
            !selectedDataset
              ? 'Pilih Dataset Terlebih Dahulu'
              : 'Data Tidak Ditemukan'
          }
          emptyDescription={
            !selectedDataset
              ? 'Silakan pilih Kategori Sektor dan Dataset pada filter di atas untuk menampilkan data tabel.'
              : `Tidak ada data ${selectedDatasetLabel} yang sesuai dengan pencarian.`
          }
        />

        {/* PAGINATION */}
        {!isLoading && totalItems > 0 && (
          <Pagination
            currentPage={currentPage}
            totalPages={totalPages}
            totalItems={totalItems}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
          />
        )}
      </div>

      {/* DETAIL MODAL */}
      <DistrictDetailModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        district={selectedDistrict}
        columns={serverColumns}
        datasetLabel={selectedDatasetLabel}
      />

      {/* MODAL KONFIRMASI HAPUS DATA 2 LANGKAH */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={closeDeleteDialog}
        title={
          deleteStep === 1
            ? 'Konfirmasi Hapus Data (Langkah 1/2)'
            : 'Verifikasi Akhir Hapus Permanen (Langkah 2/2)'
        }
        maxWidth="max-w-md"
      >
        {deleteTarget && (
          <div className="space-y-4">
            <div
              className={cn(
                'p-3.5 rounded-xl border flex items-start gap-3',
                deleteStep === 1
                  ? 'bg-amber-50 border-amber-200 text-amber-900'
                  : 'bg-rose-50 border-rose-200 text-rose-900'
              )}
            >
              <AlertTriangle
                className={cn(
                  'w-5 h-5 shrink-0 mt-0.5',
                  deleteStep === 1 ? 'text-amber-600' : 'text-rose-600'
                )}
              />
              <div className="text-xs space-y-1">
                {deleteStep === 1 ? (
                  <>
                    <p className="font-bold">
                      Langkah 1: Periksa Data yang Akan Dihapus
                    </p>
                    <p className="leading-relaxed">
                      {deleteTarget.mode === 'row'
                        ? `Anda memilih untuk menghapus 1 baris data (${
                            deleteTarget.row.nama_wilayah ||
                            deleteTarget.row.nama_satuan_pendidikan ||
                            `ID #${deleteTarget.row.id}`
                          }) pada tabel ${selectedDatasetLabel}${
                            deleteTarget.row.tahun ? ` tahun ${deleteTarget.row.tahun}` : ''
                          }.`
                        : hasYear && selectedYear
                        ? `Anda memilih untuk menghapus data pada dataset ${selectedDatasetLabel} khusus Tahun ${selectedYear} (Kategori ${selectedCategory}). Data tahun lainnya tetap aman dan tidak akan terhapus.`
                        : `Anda memilih untuk menghapus SELURUH data pada dataset ${selectedDatasetLabel} (Kategori ${selectedCategory}).`}
                    </p>
                  </>
                ) : (
                  <>
                    <p className="font-bold">
                      Langkah 2: Peringatan Penghapusan Permanen
                    </p>
                    <p className="leading-relaxed">
                      Tindakan ini akan menghapus data langsung dari database dan memengaruhi hasil Analisis, Insight, serta Rekomendasi. Data yang sudah dihapus tidak dapat dikembalikan.
                    </p>
                  </>
                )}
              </div>
            </div>

            {deleteStep === 2 && (
              <label className="flex items-start gap-2.5 p-3 rounded-lg border border-gray-200 bg-gray-50 cursor-pointer text-xs text-gray-800 select-none">
                <input
                  type="checkbox"
                  checked={deleteConfirmChecked}
                  onChange={(e) => setDeleteConfirmChecked(e.target.checked)}
                  className="mt-0.5 rounded border-gray-300 text-rose-600 focus:ring-rose-500"
                />
                <span>
                  Saya yakin dan memahami bahwa penghapusan data{' '}
                  <strong>
                    {deleteTarget.mode === 'row'
                      ? `${selectedDatasetLabel} (ID #${deleteTarget.row.id})`
                      : hasYear && selectedYear
                      ? `${selectedDatasetLabel} Tahun ${selectedYear} (${selectedCategory})`
                      : `${selectedDatasetLabel} (${selectedCategory})`}
                  </strong>{' '}
                  bersifat permanen.
                </span>
              </label>
            )}

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-gray-100">
              <Button
                variant="secondary"
                size="sm"
                onClick={closeDeleteDialog}
                disabled={deleteMutation.isPending}
              >
                Batal
              </Button>
              {deleteStep === 1 ? (
                <Button
                  variant="danger"
                  size="sm"
                  onClick={() => setDeleteStep(2)}
                >
                  Lanjutkan ke Verifikasi (1/2)
                </Button>
              ) : (
                <Button
                  variant="danger"
                  size="sm"
                  onClick={executeFinalDelete}
                  disabled={!deleteConfirmChecked || deleteMutation.isPending}
                  loading={deleteMutation.isPending}
                >
                  Hapus Permanen (2/2)
                </Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
