import React, { useMemo, useState, useEffect } from 'react'
import { PlusCircle, Save, RotateCcw } from 'lucide-react'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'

export function ManualInputCard({
  schemas = [],
  wilayah = [],
  onSubmitManual,
  isSubmitting,
}) {
  const [selectedDataset, setSelectedDataset] = useState('')
  const [selectedWilayah, setSelectedWilayah] = useState('')
  const [fieldValues, setFieldValues] = useState({})
  const [formError, setFormError] = useState('')

  useEffect(() => {
    if (!selectedDataset && schemas.length > 0) {
      setSelectedDataset(schemas[0].key)
    }
  }, [schemas, selectedDataset])

  const activeSchema = useMemo(
    () => schemas.find((item) => item.key === selectedDataset) || null,
    [schemas, selectedDataset]
  )

  const wilayahOptions = useMemo(() => {
    if (!activeSchema) return wilayah
    const allowed = new Set(activeSchema.wilayah_levels || [])
    if (allowed.size === 0) return wilayah
    return wilayah.filter((w) => allowed.has(w.tingkat_wilayah))
  }, [activeSchema, wilayah])

  useEffect(() => {
    if (!activeSchema) return
    const defaultLevel = activeSchema.default_wilayah_level
    const preferred =
      wilayahOptions.find((w) => w.tingkat_wilayah === defaultLevel) || wilayahOptions[0]
    setSelectedWilayah(preferred?.kode_wilayah || '')
    setFieldValues({})
    setFormError('')
  }, [activeSchema, wilayahOptions])

  const handleFieldChange = (key, value) => {
    setFieldValues((prev) => ({
      ...prev,
      [key]: value,
    }))
  }

  const handleReset = () => {
    setFieldValues({})
    setFormError('')
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!activeSchema) return
    if (!selectedWilayah) {
      setFormError('Pilih wilayah terlebih dahulu.')
      return
    }
    setFormError('')

    try {
      await onSubmitManual({
        dataset: activeSchema.key,
        data: {
          kode_wilayah: selectedWilayah,
          ...fieldValues,
        },
      })
      setFieldValues({})
    } catch (err) {
      setFormError(
        err?.response?.data?.detail ||
          'Gagal menyimpan data baru. Periksa kembali nilai yang dimasukkan.'
      )
    }
  }

  if (schemas.length === 0) {
    return null
  }

  return (
    <Card className="border border-surface-border shadow-card bg-white">
      <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-gray-100">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
            <PlusCircle className="w-4 h-4" />
          </div>
          <div>
            <CardTitle className="text-sm font-bold text-gray-900">
              Input Data Baru (Langsung ke Database & Model)
            </CardTitle>
            <p className="text-[11px] text-gray-500 font-normal">
              Data tersimpan otomatis ke Data Table, dianalisis di Analisis & Insight, dan memicu Rekomendasi
            </p>
          </div>
        </div>

        {activeSchema && (
          <Badge variant="info" size="xs">
            Sektor: {activeSchema.category}
          </Badge>
        )}
      </CardHeader>

      <CardContent className="p-5">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="manual-dataset-select"
                className="block text-xs font-semibold text-gray-700 mb-1"
              >
                Pilih Dataset Tabel Tujuan
              </label>
              <select
                id="manual-dataset-select"
                value={selectedDataset}
                onChange={(e) => setSelectedDataset(e.target.value)}
                disabled={isSubmitting}
                className="w-full h-9 px-3 bg-slate-50 border border-gray-200 rounded-lg text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
              >
                {schemas.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label} ({item.category})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="manual-wilayah-select"
                className="block text-xs font-semibold text-gray-700 mb-1"
              >
                Wilayah ({activeSchema?.wilayah_levels?.join(' / ') || 'Semua'})
              </label>
              <select
                id="manual-wilayah-select"
                value={selectedWilayah}
                onChange={(e) => setSelectedWilayah(e.target.value)}
                disabled={isSubmitting}
                className="w-full h-9 px-3 bg-slate-50 border border-gray-200 rounded-lg text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
              >
                {wilayahOptions.map((w) => (
                  <option key={w.kode_wilayah} value={w.kode_wilayah}>
                    {w.nama_wilayah} ({w.tingkat_wilayah} • {w.kode_wilayah})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {activeSchema && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 pt-1">
              {activeSchema.fields.map((field) => (
                <div key={field.key}>
                  <label
                    htmlFor={`field-${field.key}`}
                    className="block text-[11px] font-semibold text-gray-700 mb-1"
                  >
                    {field.label}
                    {field.required && <span className="text-rose-500 ml-0.5">*</span>}
                  </label>
                  <input
                    id={`field-${field.key}`}
                    type={field.type === 'text' ? 'text' : 'number'}
                    step={field.type === 'decimal' ? 'any' : '1'}
                    min={field.type !== 'text' ? '0' : undefined}
                    required={field.required}
                    value={fieldValues[field.key] ?? ''}
                    onChange={(e) => handleFieldChange(field.key, e.target.value)}
                    disabled={isSubmitting}
                    placeholder={
                      field.key === 'tahun'
                        ? '2026'
                        : field.type === 'text'
                        ? `Masukkan ${field.label.toLowerCase()}`
                        : '0 (atau kosongkan jika otomatis)'
                    }
                    className="w-full h-9 px-3 bg-white border border-gray-200 rounded-lg text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-primary/20"
                  />
                </div>
              ))}
            </div>
          )}

          {formError && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              {formError}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-gray-100">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              leftIcon={RotateCcw}
              onClick={handleReset}
              disabled={isSubmitting}
            >
              Reset Form
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              leftIcon={Save}
              loading={isSubmitting}
            >
              Simpan & Jalankan Pipeline Analitik
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
