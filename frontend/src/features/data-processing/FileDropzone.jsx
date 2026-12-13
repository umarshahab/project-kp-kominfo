import React, { useState, useCallback, useMemo, useEffect } from 'react'
import { useDropzone } from 'react-dropzone'
import { UploadCloud, FileSpreadsheet, AlertCircle, CheckCircle2, X, Download } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { cn } from '@/utils/cn'

const MAX_FILE_SIZE = 15 * 1024 * 1024 // 15MB

export function FileDropzone({ onUpload, isUploading, categories = [], schemas = [] }) {
  const [selectedFile, setSelectedFile] = useState(null)
  const [selectedCategory, setSelectedCategory] = useState(categories[0]?.name || 'Kependudukan')
  const [selectedDataset, setSelectedDataset] = useState('')
  const [selectedYear, setSelectedYear] = useState('2026')
  const [errorMsg, setErrorMsg] = useState('')
  const [uploadPercent, setUploadPercent] = useState(0)

  const availableCategories = useMemo(() => {
    if (!schemas.length) return categories
    const schemaCats = new Set(schemas.map((s) => (s.category || '').toLowerCase()))
    const filtered = categories.filter((c) => schemaCats.has((c.name || '').toLowerCase()))
    return filtered.length > 0 ? filtered : categories
  }, [categories, schemas])

  useEffect(() => {
    if (
      availableCategories.length > 0 &&
      !availableCategories.some((c) => c.name === selectedCategory)
    ) {
      setSelectedCategory(availableCategories[0].name)
      setSelectedDataset('')
    }
  }, [availableCategories, selectedCategory])

  const filteredSchemas = useMemo(() => {
    if (!schemas.length) return []
    if (!selectedCategory) return schemas
    return schemas.filter(
      (s) => (s.category || '').toLowerCase() === selectedCategory.toLowerCase()
    )
  }, [schemas, selectedCategory])

  const handleCategoryChange = (nextCategory) => {
    setSelectedCategory(nextCategory)
    setSelectedDataset((prev) => {
      if (!prev) return ''
      const stillValid = schemas.some(
        (s) => s.key === prev && (s.category || '').toLowerCase() === nextCategory.toLowerCase()
      )
      return stillValid ? prev : ''
    })
  }

  const onDrop = useCallback((acceptedFiles, fileRejections) => {
    setErrorMsg('')
    if (fileRejections && fileRejections.length > 0) {
      const rejection = fileRejections[0]
      if (rejection.file.size > MAX_FILE_SIZE) {
        setErrorMsg('Ukuran berkas melebihi batas maksimum 15MB.')
      } else {
        setErrorMsg('Format berkas tidak didukung. Harap unggah berkas .csv, .xls, atau .xlsx.')
      }
      setSelectedFile(null)
      return
    }

    if (acceptedFiles && acceptedFiles.length > 0) {
      setSelectedFile(acceptedFiles[0])
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive, isDragReject } = useDropzone({
    onDrop,
    accept: {
      'text/csv': ['.csv'],
      'application/vnd.ms-excel': ['.xls'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
    },
    maxSize: MAX_FILE_SIZE,
    multiple: false,
  })

  const handleUploadSubmit = async (e) => {
    e.preventDefault()
    if (!selectedFile) return

    const formData = new FormData()
    formData.append('file', selectedFile)
    formData.append('category', selectedCategory)
    formData.append('tahun', selectedYear)
    if (selectedDataset) {
      formData.append('dataset', selectedDataset)
    }

    try {
      await onUpload(formData, (percent) => setUploadPercent(percent))
      setSelectedFile(null)
      setUploadPercent(0)
    } catch (err) {
      setErrorMsg(
        err?.response?.data?.detail ||
          err?.response?.data?.message ||
          'Gagal mengunggah berkas. Silakan coba kembali.'
      )
    }
  }

  const handleRemoveFile = (e) => {
    e.stopPropagation()
    setSelectedFile(null)
    setErrorMsg('')
  }

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 Bytes'
    const k = 1024
    const sizes = ['Bytes', 'KB', 'MB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i]
  }

  const handleDownloadTemplate = () => {
    const target =
      filteredSchemas.find((s) => s.key === selectedDataset) ||
      filteredSchemas[0] ||
      schemas.find((s) => s.category === selectedCategory) ||
      schemas[0]
    if (!target) return

    const csvContent = `${target.template_columns.join(',')}\n`
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `template_${target.key}.csv`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  }

  return (
    <div className="bg-white rounded-card border border-surface-border p-5 shadow-card space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-gray-900 tracking-tight">Unggah Berkas Sektoral</h3>
          <p className="text-xs text-gray-500">Mendukung format .csv, .xls, .xlsx hingga 15MB</p>
        </div>

        {/* Category & Dataset target selectors */}
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="category-select" className="text-xs font-semibold text-gray-700 whitespace-nowrap">
            Kategori:
          </label>
          <select
            id="category-select"
            value={selectedCategory}
            onChange={(e) => handleCategoryChange(e.target.value)}
            disabled={isUploading}
            className="px-2.5 py-1.5 bg-slate-50 border border-gray-200 rounded-lg text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
          >
            {availableCategories.map((c) => (
              <option key={c.id || c.name} value={c.name}>
                {c.name}
              </option>
            ))}
          </select>

            {filteredSchemas.length > 0 && (
            <select
              aria-label="Target Tabel Dataset"
              value={selectedDataset}
              onChange={(e) => setSelectedDataset(e.target.value)}
              disabled={isUploading}
              className="px-2.5 py-1.5 bg-slate-50 border border-gray-200 rounded-lg text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
            >
              <option value="">Deteksi Otomatis Skema ({selectedCategory})</option>
              {filteredSchemas.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
          )}

          <label htmlFor="upload-year-select" className="text-xs font-semibold text-gray-700 whitespace-nowrap">
            Tahun:
          </label>
          <select
            id="upload-year-select"
            aria-label="Tahun Data"
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value)}
            disabled={isUploading}
            className="px-2.5 py-1.5 bg-slate-50 border border-gray-200 rounded-lg text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
          >
            {['2023', '2024', '2025', '2026', '2027', '2028'].map((yr) => (
              <option key={yr} value={yr}>
                {yr}
              </option>
            ))}
          </select>

          {schemas.length > 0 && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              leftIcon={Download}
              onClick={handleDownloadTemplate}
            >
              Template CSV
            </Button>
          )}
        </div>
      </div>

      {/* Drag & Drop Area */}
      <div
        {...getRootProps()}
        className={cn(
          'relative border-2 border-dashed rounded-xl p-6 sm:p-8 flex flex-col items-center justify-center text-center transition-all cursor-pointer select-none',
          isDragActive
            ? 'border-primary bg-blue-50/60 scale-[0.99]'
            : isDragReject
            ? 'border-rose-400 bg-rose-50/50'
            : 'border-gray-200 hover:border-primary/60 hover:bg-slate-50/70',
          selectedFile && 'border-emerald-400 bg-emerald-50/30'
        )}
      >
        <input {...getInputProps()} />

        {selectedFile ? (
          <div className="flex flex-col items-center space-y-3">
            <div className="w-12 h-12 rounded-xl bg-emerald-100 text-emerald-600 flex items-center justify-center shadow-xs">
              <FileSpreadsheet className="w-6 h-6" />
            </div>
            <div>
              <div className="flex items-center justify-center gap-2">
                <span className="text-xs font-bold text-gray-900">{selectedFile.name}</span>
                <button
                  type="button"
                  onClick={handleRemoveFile}
                  className="p-1 text-gray-400 hover:text-rose-600 rounded-full hover:bg-white transition-colors"
                  title="Ganti Berkas"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <p className="text-[11px] text-gray-500 mt-0.5">
                Ukuran: {formatFileSize(selectedFile.size)} • Siap diproses untuk sektor {selectedCategory} • Tahun {selectedYear}
              </p>
            </div>
            <div className="inline-flex items-center gap-1.5 text-xs text-emerald-700 bg-emerald-100/70 px-2.5 py-1 rounded-full font-medium">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>Berkas tervalidasi</span>
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center space-y-2.5">
            <div className="w-12 h-12 rounded-xl bg-blue-50 text-primary flex items-center justify-center shadow-xs">
              <UploadCloud className="w-6 h-6" />
            </div>
            <div>
              <p className="text-xs sm:text-sm font-semibold text-gray-800">
                Tarik & letakkan berkas data di sini, atau <span className="text-primary underline">klik untuk memilih</span>
              </p>
              <p className="text-[11px] text-gray-400 mt-1">
                CSV, Excel XLS atau XLSX (Maksimum 15MB)
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Validation Error Message */}
      {errorMsg && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Progress Bar (during upload) */}
      {isUploading && (
        <div className="space-y-1.5 p-3 rounded-lg bg-blue-50 border border-blue-100">
          <div className="flex items-center justify-between text-xs font-semibold text-primary">
            <span>Mengunggah berkas ke server...</span>
            <span>{uploadPercent}%</span>
          </div>
          <div className="w-full h-1.5 bg-blue-200/50 rounded-full overflow-hidden">
            <div
              className="h-full bg-primary transition-all duration-200"
              style={{ width: `${uploadPercent}%` }}
            />
          </div>
        </div>
      )}

      {/* Action Footer */}
      {selectedFile && !isUploading && (
        <div className="flex items-center justify-end gap-3 pt-2">
          <Button variant="secondary" size="sm" onClick={() => setSelectedFile(null)}>
            Batalkan
          </Button>
          <Button variant="primary" size="sm" onClick={handleUploadSubmit} loading={isUploading}>
            Unggah & Verifikasi Skema
          </Button>
        </div>
      )}
    </div>
  )
}
