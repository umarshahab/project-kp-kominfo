
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { MapContainer, TileLayer, GeoJSON, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { ChevronDown, ChevronUp, SlidersHorizontal } from 'lucide-react'
import {
  ALL_MAP_INDICATOR_KEYS,
  MAP_INDICATORS,
  computeWilayahMetrics,
  getActiveIndicators,
} from './mapIndicators'

const OSM_BASEMAP = {
  url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}

// Helper component to adjust bounds automatically and handle CSS entrance resize + selected focus
function MapController({ geojson, selectedId, resetSignal }) {
  const map = useMap()

  useEffect(() => {
    if (!map) return

    const syncView = () => {
      try {
        map.invalidateSize()
        if (geojson) {
          if (selectedId) {
            const targetFeature = (geojson.features || []).find((f) => {
              const fid = (f.properties?.id || f.properties?.name || '')
                .toLowerCase()
                .replace(/\s+/g, '-')
              return fid === selectedId
            })
            if (targetFeature) {
              const targetBounds = L.geoJSON(targetFeature).getBounds()
              if (targetBounds.isValid()) {
                map.fitBounds(targetBounds, { padding: [36, 36], maxZoom: 13 })
                return
              }
            }
          }

          const geoLayer = L.geoJSON(geojson)
          const bounds = geoLayer.getBounds()
          if (bounds.isValid()) {
            map.fitBounds(bounds, {
              padding: [20, 20],
              maxZoom: 12,
            })
          }
        }
      } catch {
        // Ignore bounds calculation error
      }
    }

    syncView()
    const timer = setTimeout(syncView, 350)
    return () => clearTimeout(timer)
  }, [geojson, map, selectedId, resetSignal])

  return null
}

// Color classification based on social assistance ratio ranking
function getColor(kategori, prioritas) {
  if (kategori === 'Tinggi' || kategori === 'Rasio tinggi' || prioritas === 1 || prioritas === 2) {
    return '#15803d'
  }
  if (kategori === 'Sedang' || (prioritas >= 3 && prioritas <= 5)) {
    return '#22c55e'
  }
  if (kategori === 'Rendah' || kategori === 'Rasio rendah' || prioritas >= 6) {
    return '#86efac'
  }

  return '#CBD5E1'
}

export function MapChoropleth({
  geojson,
  wilayahData = [],
  selectedYear = '2026',
  height = '480px',
  selectedId = null,
  selectedIndicators = ALL_MAP_INDICATOR_KEYS,
  onToggleIndicator,
  onToggleAllIndicators,
  onSelectKecamatan,
}) {
  const geoJsonRef = useRef(null)
  const [resetSignal, setResetSignal] = useState(0)
  const [isFilterOpen, setIsFilterOpen] = useState(true)

  const activeIndicators = useMemo(
    () => getActiveIndicators(selectedIndicators),
    [selectedIndicators]
  )
  const activeKeySet = useMemo(
    () => new Set(activeIndicators.map((i) => i.key)),
    [activeIndicators]
  )
  const enrichedWilayah = useMemo(
    () => computeWilayahMetrics(wilayahData, selectedIndicators),
    [wilayahData, selectedIndicators]
  )

  // Map subdistrict statistics by ID / name
  const dataMap = {}

  enrichedWilayah.forEach((w) => {
    const key = (w.id || w.nama || '')
      .toLowerCase()
      .replace(/\s+/g, '-')

    if (key) {
      dataMap[key] = w
    }

    if (w.nama) {
      dataMap[w.nama.toLowerCase()] = w
      dataMap[w.nama.toLowerCase().replace(/\s+/g, '-')] = w
    }
  })

  // Get statistics for each GeoJSON feature
  const getFeatureStats = (feature) => {
    const properties = feature.properties || {}

    const key1 = (properties.id || '').toLowerCase()
    const key2 = (properties.name || '').toLowerCase()
    const key3 = (properties.name || '')
      .toLowerCase()
      .replace(/\s+/g, '-')

    return (
      dataMap[key1] ||
      dataMap[key2] ||
      dataMap[key3] ||
      {}
    )
  }

  // Styling each kecamatan area (translucent fill so OpenStreetMap roads & labels remain readable)
  const styleFeature = (feature) => {
    const stats = getFeatureStats(feature)
    const featureId = (feature.properties?.id || feature.properties?.name || '')
      .toLowerCase()
      .replace(/\s+/g, '-')
    const isSelected = Boolean(selectedId && featureId === selectedId)

    if (activeIndicators.length === 0) {
      return {
        fillColor: isSelected ? '#2563EB' : '#3B82F6',
        weight: isSelected ? 3 : 2,
        opacity: isSelected ? 1 : 0.85,
        color: isSelected ? '#1D4ED8' : '#1E293B',
        fillOpacity: isSelected ? 0.24 : 0.08,
      }
    }

    const rank = stats.computedRank ?? stats.prioritas
    const kategori = stats.computedKategori ?? stats.kategori
    const hasData = Boolean(kategori || rank)

    return {
      fillColor: getColor(kategori, rank),
      weight: isSelected ? 3 : 1.75,
      opacity: isSelected ? 1 : 0.75,
      color: isSelected ? '#1D4ED8' : '#1E293B',
      fillOpacity: hasData ? (isSelected ? 0.62 : 0.44) : 0.25,
    }
  }

  // Tooltip and popup for each kecamatan
  const onEachFeature = (feature, layer) => {
    const properties = feature.properties || {}
    const stats = getFeatureStats(feature)

    const nama =
      stats.nama ||
      properties.name ||
      'Kecamatan Dumai'

    const rank = stats.computedRank ?? stats.prioritas ?? '-'
    const kategori = stats.computedKategori ?? stats.kategori ?? 'Belum tersedia'

    const tooltipRows = activeIndicators.length
      ? activeIndicators
          .map(
            (ind) =>
              `<div class="flex justify-between gap-3 leading-snug">
                <span class="text-gray-500">${ind.shortLabel}:</span>
                <strong class="text-gray-900 font-semibold">${ind.formatShort(stats)}</strong>
              </div>`
          )
          .join('')
      : `<div class="text-[11px] text-gray-500">Mode Layer Kecamatan (tanpa indikator)</div>`

    // Tooltip on hover (mengikuti checkbox indikator yang dicentang)
    layer.bindTooltip(
      `<div class="p-1 min-w-[205px]">
        <div class="flex items-center justify-between gap-2 border-b border-gray-100 pb-1 mb-1">
          <strong class="text-xs text-gray-900">${
            activeIndicators.length ? `#${rank} ${nama}` : `Kecamatan ${nama}`
          }</strong>
          ${
            activeIndicators.length
              ? `<span class="text-[10px] font-semibold text-primary">${kategori}</span>`
              : ''
          }
        </div>
        <div class="space-y-0.5 text-[11px]">
          ${tooltipRows}
        </div>
      </div>`,
      {
        sticky: true,
        className: 'leaflet-tooltip-custom',
      }
    )

    // Popup on click (selalu tampilkan semua 6 indikator sektoral secara lengkap)
    const popupSections = MAP_INDICATORS.map((ind) => {
      const isChecked = activeKeySet.has(ind.key)
      const detailRows = ind
        .getDetails(stats)
        .map(
          (row) =>
            `<div class="flex justify-between gap-3 text-[11px]">
              <span class="text-gray-500">${row.label}:</span>
              <strong class="text-gray-800 text-right">${row.value}</strong>
            </div>`
        )
        .join('')

      return `<div class="rounded-lg px-2 py-1.5 ${
        isChecked && activeIndicators.length < MAP_INDICATORS.length
          ? 'bg-blue-50/80 border border-blue-200/80'
          : 'bg-slate-50/80 border border-slate-100'
      }">
        <div class="text-[11px] font-semibold ${
          isChecked && activeIndicators.length < MAP_INDICATORS.length
            ? 'text-primary'
            : 'text-gray-800'
        } mb-0.5">${ind.label}</div>
        ${detailRows}
      </div>`
    }).join('')

    layer.bindPopup(
      `<div class="p-1 font-sans min-w-[260px]">
        <div class="flex items-center justify-between gap-2 border-b border-gray-200 pb-1.5 mb-2">
          <div>
            <h4 class="text-sm font-bold text-gray-900 leading-tight">
              Kecamatan ${nama}
            </h4>
            <p class="text-[10px] text-gray-500">
              Periode ${selectedYear}${properties.ibukota ? ` • Ibu Kota: ${properties.ibukota}` : ''}
            </p>
          </div>
          <span class="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0">
            #${rank} ${kategori}
          </span>
        </div>

        <div class="space-y-1.5 max-h-64 overflow-y-auto pr-0.5">
          ${popupSections}
        </div>
      </div>`,
      {
        maxWidth: 340,
        className: 'leaflet-popup-custom',
      }
    )

    // Map interactions
    layer.on({
      mouseover: (e) => {
        const currentLayer = e.target

        currentLayer.setStyle({
          weight: 3,
          color: '#1D4ED8',
          opacity: 1,
          fillOpacity: 0.65,
        })

        currentLayer.bringToFront()
      },

      mouseout: (e) => {
        if (geoJsonRef.current) {
          geoJsonRef.current.resetStyle(e.target)
        }
      },

      click: () => {
        if (onSelectKecamatan) {
          const featureId = (properties.id || properties.name || '')
            .toLowerCase()
            .replace(/\s+/g, '-')
          onSelectKecamatan({ ...stats, id: stats.id || featureId })
        }
      },
    })
  }

  // Dumai city center coordinates
  const dumaiCenter = [1.67, 101.44]

  return (
    <div
      style={{
        height,
        width: '100%',
      }}
      className="rounded-xl overflow-hidden relative border border-slate-200 shadow-inner bg-slate-100"
      data-lenis-prevent
    >
      {/* Floating Reset View */}
      <div className="absolute top-3 right-3 z-[400] flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => {
            onSelectKecamatan?.(null)
            setResetSignal((n) => n + 1)
          }}
          className="rounded-lg border border-slate-200/90 bg-white/95 px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 shadow-md backdrop-blur-xs transition-colors hover:bg-slate-50 hover:text-primary"
          title="Kembalikan tampilan peta ke seluruh Kota Dumai"
        >
          Reset Peta
        </button>
      </div>

      {/* Floating Glassmorphic Indicator Filter Inside Map */}
      {onToggleIndicator && (
        <div
          className="absolute bottom-3 left-3 right-3 sm:right-auto sm:w-[430px] z-[400] rounded-xl border border-slate-200/90 bg-white/92 backdrop-blur-md shadow-lg transition-all"
          onMouseDown={(e) => e.stopPropagation()}
          onPointerDown={(e) => e.stopPropagation()}
          onDoubleClick={(e) => e.stopPropagation()}
          onWheel={(e) => e.stopPropagation()}
        >
          <div className="flex items-center justify-between gap-2 px-3 py-2">
            <div className="flex items-center gap-2 text-[11px] font-bold text-slate-800">
              <span className="inline-flex h-5 w-5 items-center justify-center rounded-md bg-blue-50 text-primary">
                <SlidersHorizontal className="h-3 w-3 shrink-0" />
              </span>
              <span>Indikator Peta</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  activeIndicators.length === 0
                    ? 'bg-slate-100 text-slate-600'
                    : 'bg-blue-50 text-primary'
                }`}
              >
                {activeIndicators.length === 0
                  ? 'Hanya Kecamatan'
                  : `${activeIndicators.length}/${MAP_INDICATORS.length} Aktif`}
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              {onToggleAllIndicators && (
                <button
                  type="button"
                  onClick={onToggleAllIndicators}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-semibold text-slate-700 hover:bg-slate-100 transition-colors"
                >
                  {activeIndicators.length === MAP_INDICATORS.length ? 'Kosongkan' : 'Semua'}
                </button>
              )}
              <button
                type="button"
                onClick={() => setIsFilterOpen((v) => !v)}
                className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
                aria-label={isFilterOpen ? 'Ciutkan filter indikator' : 'Buka filter indikator'}
              >
                <span>{isFilterOpen ? 'Tutup' : 'Pilih'}</span>
                {isFilterOpen ? (
                  <ChevronDown className="h-3 w-3" />
                ) : (
                  <ChevronUp className="h-3 w-3" />
                )}
              </button>
            </div>
          </div>

          {isFilterOpen && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5 border-t border-slate-200/70 px-3 py-2.5">
              {MAP_INDICATORS.map((ind) => {
                const checked = activeKeySet.has(ind.key)
                return (
                  <label
                    key={ind.key}
                    className={`flex items-center gap-1.5 rounded-lg border px-2 py-1.5 text-[11px] cursor-pointer transition-all select-none ${
                      checked
                        ? 'bg-blue-50 text-primary border-blue-300 font-semibold shadow-2xs'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => onToggleIndicator(ind.key)}
                      className="h-3.5 w-3.5 rounded border-slate-300 accent-primary cursor-pointer shrink-0"
                    />
                    <span className="truncate">{ind.label}</span>
                  </label>
                )
              })}
            </div>
          )}
        </div>
      )}

      <MapContainer
        center={dumaiCenter}
        zoom={11}
        preferCanvas={true}
        scrollWheelZoom={false}
        style={{ height: '100%', width: '100%' }}
        className="w-full h-full z-10"
      >
        <TileLayer
          attribution={OSM_BASEMAP.attribution}
          url={OSM_BASEMAP.url}
        />

        {geojson && (
          <>
            <GeoJSON
              key={`${selectedYear}-${wilayahData.length}-${selectedId || 'all'}-${selectedIndicators.join(',')}`}
              ref={geoJsonRef}
              data={geojson}
              style={styleFeature}
              onEachFeature={onEachFeature}
            />

            <MapController
              geojson={geojson}
              selectedId={selectedId}
              resetSignal={resetSignal}
            />
          </>
        )}
      </MapContainer>
    </div>
  )
}
