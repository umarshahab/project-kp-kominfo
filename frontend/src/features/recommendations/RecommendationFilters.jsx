
import React from 'react'
import { Search, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { cn } from '@/utils/cn'

export function RecommendationFilters({
  searchQuery,
  onSearchChange,
  selectedPriority,
  onPriorityChange,
  selectedCategory,
  onCategoryChange,
  selectedStatus,
  onStatusChange,
  selectedYear = 'Semua Tahun',
  onYearChange,
  availableYears = [],
  yearCounts = {},
  totalAllCount = 0,
  onReset,
}) {
  const statusTabs = [
    { label: 'Semua Status', value: 'Semua Status' },
    { label: 'Baru', value: 'baru' },
    { label: 'Tersimpan', value: 'tersimpan' },
    { label: 'Diterapkan', value: 'diterapkan' },
    { label: 'Diabaikan', value: 'diabaikan' },
  ]

  const categories = [
    { label: 'Semua Kategori Sektoral', value: 'Semua Kategori' },
    { label: 'Sosial', value: 'Sosial' },
    { label: 'Kemiskinan', value: 'Kemiskinan' },
    { label: 'Ketenagakerjaan', value: 'Ketenagakerjaan' },
    { label: 'Infrastruktur', value: 'Infrastruktur' },
    { label: 'Pendidikan', value: 'Pendidikan' },
    { label: 'Kesehatan', value: 'Kesehatan' },
    { label: 'Kependudukan', value: 'Kependudukan' },
  ]

  return (
    <div className="bg-white border border-gray-200/80 rounded-xl p-4 space-y-3.5 shadow-2xs">
      {/* Search and Filters */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-center">

        {/* Search */}
        <div className="sm:col-span-4 relative">
          <Search className="w-3.5 h-3.5 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />

          <input
            type="text"
            aria-label="Pencarian Rekomendasi"
            placeholder="Cari judul kebijakan, OPD, atau wilayah..."
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full h-8 pl-9 pr-3 text-xs text-gray-800 bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs placeholder:text-gray-400"
          />
        </div>

        {/* Year Filter */}
        <div className="sm:col-span-2">
          <select
            aria-label="Filter Tahun Rekomendasi"
            value={selectedYear}
            onChange={(e) => onYearChange && onYearChange(e.target.value)}
            className="w-full h-8 px-2.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs cursor-pointer"
          >
            <option value="Semua Tahun">
              Semua Tahun{totalAllCount > 0 ? ` (${totalAllCount})` : ''}
            </option>
            {availableYears.map((yr) => (
              <option key={yr} value={String(yr)}>
                Tahun {yr}{yearCounts?.[String(yr)] ? ` (${yearCounts[String(yr)]})` : ''}
              </option>
            ))}
          </select>
        </div>

        {/* Priority Filter */}
        <div className="sm:col-span-2">
          <select
            aria-label="Filter Prioritas Rekomendasi"
            value={selectedPriority}
            onChange={(e) => onPriorityChange(e.target.value)}
            className="w-full h-8 px-2.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs cursor-pointer"
          >
            <option value="Semua">Semua Tingkat Prioritas</option>
            <option value="Tinggi">Prioritas Tinggi</option>
            <option value="Sedang">Prioritas Sedang</option>
            <option value="Rendah">Prioritas Rendah</option>
          </select>
        </div>

        {/* Category Filter */}
        <div className="sm:col-span-3">
          <select
            aria-label="Filter Kategori Rekomendasi"
            value={selectedCategory}
            onChange={(e) => onCategoryChange(e.target.value)}
            className="w-full h-8 px-2.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs cursor-pointer"
          >
            {categories.map((category) => (
              <option
                key={category.value}
                value={category.value}
              >
                {category.label}
              </option>
            ))}
          </select>
        </div>

        {/* Reset */}
        <div className="sm:col-span-1 flex justify-end">
          <Button
            variant="ghost"
            size="sm"
            onClick={onReset}
            className="w-full h-8 text-xs text-gray-500 hover:text-gray-800 px-2 rounded-lg"
            title="Reset semua filter"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>

      {/* Year Tabs */}
      {availableYears.length > 0 && (
        <div className="pt-2 border-t border-gray-100 flex flex-wrap items-center gap-1.5">
          <span className="text-2xs font-semibold text-gray-500 uppercase tracking-wider mr-2 shrink-0">
            Tahun:
          </span>

          <button
            type="button"
            onClick={() => onYearChange && onYearChange('Semua Tahun')}
            className={cn(
              'px-3 py-1 rounded-full text-xs font-medium transition-all duration-150 shrink-0 cursor-pointer select-none',
              selectedYear === 'Semua Tahun'
                ? 'bg-primary text-white shadow-2xs font-semibold'
                : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900'
            )}
          >
            Semua Tahun ({totalAllCount})
          </button>

          {availableYears.map((yr) => {
            const yrStr = String(yr)
            const isActive = selectedYear === yrStr
            const count = yearCounts?.[yrStr]

            return (
              <button
                key={yrStr}
                type="button"
                onClick={() => onYearChange && onYearChange(yrStr)}
                className={cn(
                  'px-3 py-1 rounded-full text-xs font-medium transition-all duration-150 shrink-0 cursor-pointer select-none',
                  isActive
                    ? 'bg-primary text-white shadow-2xs font-semibold'
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900'
                )}
              >
                Tahun {yrStr}{typeof count === 'number' ? ` (${count})` : ''}
              </button>
            )
          })}
        </div>
      )}

      {/* Status Tabs */}
      <div className="pt-2 border-t border-gray-100 flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0">
        <span className="text-2xs font-semibold text-gray-500 uppercase tracking-wider mr-2 shrink-0">
          Status:
        </span>

        {statusTabs.map((tab) => {
          const isActive =
            selectedStatus.toLowerCase() === tab.value.toLowerCase()

          return (
            <button
              key={tab.value}
              type="button"
              onClick={() => onStatusChange(tab.value)}
              className={cn(
                'px-3 py-1 rounded-full text-xs font-medium transition-all duration-150 shrink-0 cursor-pointer select-none',
                isActive
                  ? 'bg-primary text-white shadow-2xs font-semibold'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900'
              )}
            >
              {tab.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
