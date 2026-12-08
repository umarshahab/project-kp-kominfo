
import React from 'react'
import { Search, X, RotateCcw, Filter } from 'lucide-react'

export function DataTableFilter({
  searchQuery = '',
  onSearchChange,
  selectedCategory = 'Semua Kategori',
  onCategoryChange,
  selectedDataset = '',
  onDatasetChange,
  datasetOptions = [],
  selectedYear = '2026',
  onYearChange,
  hasYear = false,
  pageSize = 10,
  onPageSizeChange,
  onReset,
  categoryOptions = [
    'Semua Kategori',
    'Pendidikan',
    'Kesehatan',
    'Sosial',
    'Kemiskinan',
    'Kependudukan',
  ],
}) {
  const hasFilter =
    searchQuery ||
    selectedCategory !== 'Semua Kategori' ||
    selectedDataset !== 'penduduk_jenis_kelamin' ||
    (hasYear && selectedYear !== '2026')

  return (
    <div className="bg-white p-4 rounded-card border border-gray-200 shadow-soft space-y-3">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-gray-100">
        <div className="flex items-center gap-2 text-xs font-semibold text-gray-700">
          <Filter className="w-3.5 h-3.5 text-primary" />
          <span>Filter & Parameter Data</span>
        </div>

        {hasFilter && (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1 text-2xs text-gray-500 hover:text-primary transition-colors font-medium cursor-pointer"
          >
            <RotateCcw className="w-3 h-3" />
            <span>Reset Filter</span>
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3">
        {/* Pencarian */}
        <div className="lg:col-span-4 relative">
          <label
            htmlFor="table-search"
            className="block text-2xs font-semibold text-gray-600 mb-1"
          >
            Pencarian Data
          </label>

          <div className="relative">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />

            <input
              id="table-search"
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Cari wilayah atau kata kunci..."
              className="w-full pl-9 pr-8 py-2 text-xs text-gray-800 bg-white border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all placeholder:text-gray-400"
            />

            {searchQuery && (
              <button
                type="button"
                onClick={() => onSearchChange('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 p-0.5"
                title="Hapus pencarian"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Kategori */}
        <div className="lg:col-span-3">
          <label
            htmlFor="table-category"
            className="block text-2xs font-semibold text-gray-600 mb-1"
          >
            Kategori Sektor
          </label>

          <select
            id="table-category"
            value={selectedCategory}
            onChange={(e) => onCategoryChange(e.target.value)}
            className="w-full px-3 py-2 text-xs text-gray-800 bg-white border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
          >
            {categoryOptions.map((category) => (
              <option key={category} value={category}>
                {category}
              </option>
            ))}
          </select>
        </div>

        {/* Dataset */}
        <div className="lg:col-span-3">
          <label
            htmlFor="table-dataset"
            className="block text-2xs font-semibold text-gray-600 mb-1"
          >
            Dataset
          </label>

          <select
            id="table-dataset"
            value={selectedDataset}
            onChange={(e) => onDatasetChange(e.target.value)}
            disabled={datasetOptions.length === 0}
            className="w-full px-3 py-2 text-xs text-gray-800 bg-white border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all disabled:bg-gray-100 disabled:text-gray-400"
          >
            {datasetOptions.length === 0 ? (
              <option value="">Tidak ada dataset tersedia</option>
            ) : (
              datasetOptions.map((dataset) => (
                <option key={dataset.key} value={dataset.key}>
                  {dataset.label}
                </option>
              ))
            )}
          </select>
        </div>

        {/* Tahun: hanya untuk dataset yang memiliki kolom tahun */}
        {hasYear && (
          <div className="lg:col-span-1">
            <label
              htmlFor="table-year"
              className="block text-2xs font-semibold text-gray-600 mb-1"
            >
              Tahun
            </label>

            <select
              id="table-year"
              value={selectedYear}
              onChange={(e) => onYearChange(e.target.value)}
              className="w-full px-2 py-2 text-xs text-gray-800 bg-white border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
            >
              {['2026', '2025', '2024', '2023'].map((year) => (
                <option key={year} value={year}>
                  {year}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Jumlah baris */}
        <div className={hasYear ? 'lg:col-span-1' : 'lg:col-span-2'}>
          <label
            htmlFor="table-page-size"
            className="block text-2xs font-semibold text-gray-600 mb-1"
          >
            Baris
          </label>

          <select
            id="table-page-size"
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="w-full px-3 py-2 text-xs text-gray-800 bg-white border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
          >
            <option value={5}>5</option>
            <option value={10}>10</option>
            <option value={20}>20</option>
          </select>
        </div>
      </div>
    </div>
  )
}
