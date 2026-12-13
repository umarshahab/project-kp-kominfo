import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Search, Bell, LogOut, ChevronDown, Menu, CheckCheck, Clock, ArrowRight } from 'lucide-react'
import { activityApi } from '@/api'
import { useAuthStore } from '@/store/useAuthStore'
import { useUIStore } from '@/store/useUIStore'
import { DumaiLogo } from './DumaiBrand'
import { Badge } from '@/components/ui/Badge'
import { cn } from '@/utils/cn'

function getJakartaDateKey() {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Jakarta',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(new Date())
    const y = parts.find((p) => p.type === 'year')?.value
    const m = parts.find((p) => p.type === 'month')?.value
    const d = parts.find((p) => p.type === 'day')?.value
    if (y && m && d) return `${y}-${m}-${d}`
  } catch {
    // Fallback ke tanggal lokal browser
  }
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}

function getStoragePrefix(userId) {
  return `si_tuah_notif_read:${userId || 'anon'}:`
}

function loadReadNotificationIds(userId, dayKey) {
  if (typeof window === 'undefined' || !window.localStorage) return []
  const prefix = getStoragePrefix(userId)
  const targetKey = `${prefix}${dayKey}`
  try {
    // Bersihkan penanda baca dari hari-hari sebelumnya agar reset harian berjalan bersih
    const staleKeys = []
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const key = window.localStorage.key(i)
      if (key && key.startsWith(prefix) && key !== targetKey) {
        staleKeys.push(key)
      }
    }
    staleKeys.forEach((key) => window.localStorage.removeItem(key))

    const raw = window.localStorage.getItem(targetKey)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}

export function Topbar() {
  const { user, logout } = useAuthStore()
  const { sidebarOpen, toggleSidebar, globalSearchQuery, setGlobalSearchQuery } = useUIStore()
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [todayKey, setTodayKey] = useState(() => getJakartaDateKey())
  const [readIds, setReadIds] = useState(() => loadReadNotificationIds(user?.id, getJakartaDateKey()))
  const dropdownRef = useRef(null)
  const notifRef = useRef(null)
  const navigate = useNavigate()

  const notificationsQuery = useQuery({
    queryKey: ['activity-logs', 'HARI INI', todayKey],
    queryFn: () => activityApi.getLogs({ dateGroup: 'HARI INI' }),
    enabled: Boolean(user),
    staleTime: 30_000,
    refetchInterval: 60_000,
  })

  const activeDayKey = notificationsQuery.data?.today || todayKey

  // Deteksi pergantian hari otomatis tanpa perlu refresh halaman
  useEffect(() => {
    const timer = window.setInterval(() => {
      const currentDay = getJakartaDateKey()
      if (currentDay !== todayKey) {
        setTodayKey(currentDay)
      }
    }, 30_000)
    return () => window.clearInterval(timer)
  }, [todayKey])

  // Sinkronkan status dibaca saat user atau tanggal aktif berubah
  useEffect(() => {
    setReadIds(loadReadNotificationIds(user?.id, activeDayKey))
  }, [user?.id, activeDayKey])

  const todayNotifications = useMemo(() => {
    const items = notificationsQuery.data?.results || []
    return items.filter((item) => item.dateGroup === 'HARI INI')
  }, [notificationsQuery.data?.results])

  const readIdSet = useMemo(() => new Set(readIds), [readIds])

  const unreadCount = useMemo(
    () => todayNotifications.filter((item) => !readIdSet.has(String(item.id))).length,
    [todayNotifications, readIdSet]
  )

  const persistReadIds = useCallback(
    (nextSet) => {
      const list = Array.from(nextSet)
      setReadIds(list)
      if (typeof window !== 'undefined' && window.localStorage) {
        try {
          window.localStorage.setItem(`${getStoragePrefix(user?.id)}${activeDayKey}`, JSON.stringify(list))
        } catch {
          // Abaikan kegagalan kuota penyimpanan browser
        }
      }
    },
    [user?.id, activeDayKey]
  )

  const handleMarkAllRead = () => {
    if (todayNotifications.length === 0) return
    const next = new Set(readIdSet)
    todayNotifications.forEach((item) => next.add(String(item.id)))
    persistReadIds(next)
  }

  const handleNotificationClick = (item) => {
    const next = new Set(readIdSet)
    next.add(String(item.id))
    persistReadIds(next)
    setNotifOpen(false)
    navigate('/riwayat')
  }

  const handleToggleNotif = () => {
    const latestDay = getJakartaDateKey()
    if (latestDay !== todayKey) {
      setTodayKey(latestDay)
    }
    const nextOpen = !notifOpen
    setNotifOpen(nextOpen)
    if (nextOpen && user) {
      notificationsQuery.refetch()
    }
  }

  useEffect(() => {
    function handleClickOutside(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setDropdownOpen(false)
      }
      if (notifRef.current && !notifRef.current.contains(e.target)) {
        setNotifOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const handleLogout = async () => {
    setDropdownOpen(false)
    await logout()
    navigate('/login')
  }

  const roleLabels = {
    admin: 'Administrator',
    operator: 'Operator Bappeda',
    viewer: 'Pimpinan Daerah',
  }

  return (
    <header className="sticky top-0 z-30 h-16 bg-primary text-white shadow-md flex items-center justify-between px-4 lg:px-6">
      {/* Left: Single elegant icon button & Brand Logo */}
      <div className="flex items-center gap-3 lg:gap-4">
        <button
          onClick={toggleSidebar}
          aria-label={sidebarOpen ? 'Tutup menu sidebar' : 'Buka menu sidebar'}
          title={sidebarOpen ? 'Tutup Sidebar' : 'Buka Sidebar'}
          className={cn(
            'p-2 rounded-xl transition-all duration-200 select-none flex items-center justify-center focus:outline-none focus-visible:ring-2 focus-visible:ring-white/40',
            sidebarOpen
              ? 'bg-white/20 text-white shadow-inner ring-1 ring-white/25'
              : 'bg-white/10 text-white hover:bg-white/20 hover:scale-105 active:scale-95'
          )}
        >
          <Menu className="w-5 h-5 transition-transform duration-200" />
        </button>

        {/* SI TUAH Brand */}
        <Link to="/" className="flex items-center gap-2.5 group">
          <DumaiLogo variant="white" className="w-8 h-8" />
          <div className="flex flex-col">
            <span className="font-bold tracking-tight text-base sm:text-lg leading-none text-white flex items-center gap-1.5">
              SI TUAH
              <span className="hidden sm:inline-block px-1.5 py-0.5 text-[10px] font-semibold bg-white/20 text-white rounded">
                KOTA DUMAI
              </span>
            </span>
            <span className="text-[11px] text-white/80 font-normal leading-tight hidden md:inline-block mt-0.5">
              Sistem Informasi Terpadu untuk Analitik dan Hasil
            </span>
          </div>
        </Link>
      </div>

      {/* Center: Global Search Bar */}
      <div className="flex-1 max-w-md mx-4 hidden md:block">
        <div className="relative">
          <Search className="w-4 h-4 text-white/60 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={globalSearchQuery}
            onChange={(e) => setGlobalSearchQuery(e.target.value)}
            placeholder="Cari data, laporan, atau kecamatan…"
            className="w-full pl-9 pr-4 py-2 bg-white/15 hover:bg-white/20 focus:bg-white text-white focus:text-gray-900 placeholder:text-white/60 focus:placeholder:text-gray-400 rounded-full text-xs transition-all duration-200 outline-none border border-white/20 focus:border-white shadow-inner"
          />
        </div>
      </div>

      {/* Right: Notifications & User Profile Menu */}
      <div className="flex items-center gap-2 lg:gap-3">
        {/* Notification Bell */}
        <div className="relative" ref={notifRef}>
          <button
            type="button"
            onClick={handleToggleNotif}
            aria-label="Notifikasi sistem"
            aria-expanded={notifOpen}
            className="relative p-2 rounded-full text-white/90 hover:text-white hover:bg-white/10 transition-colors"
          >
            <Bell className="w-5 h-5" />
            {unreadCount > 0 && (
              <span
                data-testid="notif-badge"
                className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 bg-rose-500 text-white text-[10px] font-bold border-2 border-primary rounded-full flex items-center justify-center leading-none"
              >
                {unreadCount > 99 ? '99+' : unreadCount}
              </span>
            )}
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white rounded-xl shadow-xl border border-gray-100 overflow-hidden z-50 text-gray-800 animate-in fade-in slide-in-from-top-1">
              <div className="px-4 py-2.5 border-b border-gray-100 flex items-center justify-between gap-2 bg-slate-50/70">
                <div>
                  <span className="text-xs font-semibold text-gray-900 block">Notifikasi Terkini</span>
                  <span className="text-[10px] text-gray-500 flex items-center gap-1">
                    <Clock className="w-3 h-3 text-gray-400" />
                    Hari ini ({activeDayKey}) · Reset tiap hari
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  disabled={unreadCount === 0}
                  className={`inline-flex items-center gap-1 text-[10px] font-medium transition-colors ${
                    unreadCount > 0
                      ? 'text-primary hover:underline cursor-pointer'
                      : 'text-gray-400 cursor-default'
                  }`}
                >
                  <CheckCheck className="w-3 h-3" />
                  Tandai dibaca
                </button>
              </div>

              <div className="max-h-72 overflow-y-auto divide-y divide-gray-100">
                {notificationsQuery.isLoading ? (
                  <div className="p-4 text-center text-xs text-gray-500">
                    Memuat aktivitas hari ini...
                  </div>
                ) : notificationsQuery.isError ? (
                  <div className="p-4 text-center text-xs text-rose-600">
                    Gagal memuat notifikasi hari ini.
                  </div>
                ) : todayNotifications.length === 0 ? (
                  <div className="p-5 text-center text-xs text-gray-500">
                    <p className="font-medium text-gray-700">Belum ada aktivitas hari ini</p>
                    <p className="text-[11px] text-gray-400 mt-1">
                      Riwayat notifikasi direset otomatis setiap pergantian hari.
                    </p>
                  </div>
                ) : (
                  todayNotifications.map((item) => {
                    const isUnread = !readIdSet.has(String(item.id))
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleNotificationClick(item)}
                        className={`w-full text-left p-3 hover:bg-slate-50 transition-colors text-xs flex items-start gap-2.5 ${
                          isUnread ? 'bg-blue-50/40' : 'bg-white'
                        }`}
                      >
                        <span
                          className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${
                            isUnread ? 'bg-primary' : 'bg-gray-200'
                          }`}
                        />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center justify-between gap-2 mb-0.5">
                            <span className="text-[10px] font-semibold uppercase tracking-wide text-primary bg-primary/10 px-1.5 py-0.5 rounded">
                              {item.module || 'Sistem'}
                            </span>
                            <span className="text-[10px] text-gray-400 shrink-0">
                              {item.time || 'Hari ini'}
                            </span>
                          </div>
                          <p className="font-medium text-gray-800 leading-snug">
                            <span className="font-semibold">{item.user}</span> {item.action}
                          </p>
                          {item.target && (
                            <p className="text-[11px] text-gray-500 mt-0.5 truncate">
                              {item.target}
                            </p>
                          )}
                        </div>
                      </button>
                    )
                  })
                )}
              </div>

              <div className="px-4 py-2 border-t border-gray-100 bg-slate-50/70 flex items-center justify-between">
                <span className="text-[10px] text-gray-500">
                  {todayNotifications.length} aktivitas hari ini
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false)
                    navigate('/riwayat')
                  }}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-primary hover:underline"
                >
                  Lihat Semua Riwayat <ArrowRight className="w-3 h-3" />
                </button>
              </div>
            </div>
          )}
        </div>

        {/* User Profile Pill & Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className="flex items-center gap-2.5 pl-2 pr-3 py-1.5 rounded-full hover:bg-white/10 transition-colors text-left"
          >
            <img
              src={user?.avatar || 'https://api.dicebear.com/7.x/avataaars/svg?seed=Dumai'}
              alt={user?.name || 'User Avatar'}
              className="w-8 h-8 rounded-full border border-white/30 object-cover bg-white"
            />
            <div className="hidden md:flex flex-col">
              <span className="text-xs font-semibold text-white leading-tight">
                {user?.name || 'Admin SI TUAH'}
              </span>
              <span className="text-[10px] text-white/70 capitalize leading-none">
                {roleLabels[user?.role] || user?.role || 'Pengguna'}
              </span>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-white/70 ml-0.5 hidden sm:block" />
          </button>

          {dropdownOpen && (
            <div className="absolute right-0 mt-2 w-64 bg-white rounded-xl shadow-xl border border-gray-100 py-2 z-50 text-gray-800 animate-in fade-in slide-in-from-top-1">
              <div className="px-4 py-3 border-b border-gray-100">
                <p className="text-xs font-semibold text-gray-900">{user?.name}</p>
                <p className="text-[11px] text-gray-500 truncate">{user?.email}</p>
                <div className="mt-2 flex items-center gap-1.5">
                  <Badge variant="info" size="sm">
                    {user?.role?.toUpperCase()}
                  </Badge>
                  <span className="text-[10px] text-gray-400">{user?.instansi || 'Kota Dumai'}</span>
                </div>
              </div>

              <div className="p-1">
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                >
                  <LogOut className="w-4 h-4" />
                  Keluar dari Sistem (Logout)
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
