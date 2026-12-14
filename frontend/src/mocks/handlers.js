import { http, HttpResponse, delay } from 'msw'
import {
  KECAMATAN_DATA,
  HISTORICAL_KECAMATAN_DATA,
  MOCK_USERS,
  MOCK_CATEGORIES,
  MOCK_DATASETS,
  MOCK_DATASET_PREVIEW,
  MOCK_MATCH_REPORT,
  MOCK_RECOMMENDATIONS,
  MOCK_INSIGHTS,
  MOCK_REPORTS,
  MOCK_ACTIVITY_LOGS,
} from './mockData'

// In-memory state for dynamic CRUD operations during mock session
let currentUsers = [...MOCK_USERS]
let currentCategories = [...MOCK_CATEGORIES]
let currentDatasets = [...MOCK_DATASETS]
let currentRecommendations = [...MOCK_RECOMMENDATIONS]
let currentReports = [...MOCK_REPORTS]
let currentLogs = [...MOCK_ACTIVITY_LOGS]
let activeUser = MOCK_USERS[0] // Default to Admin

const isTestEnv = typeof process !== 'undefined' && process.env?.NODE_ENV === 'test'
const simDelay = (ms) => (isTestEnv ? Promise.resolve() : delay(ms))

export function resetMockState() {
  currentUsers = [...MOCK_USERS]
  currentCategories = [...MOCK_CATEGORIES]
  currentDatasets = [...MOCK_DATASETS]
  currentRecommendations = [...MOCK_RECOMMENDATIONS]
  currentReports = [...MOCK_REPORTS]
  currentLogs = [...MOCK_ACTIVITY_LOGS]
}

const handleGetInsights = async ({ request }) => {
  await simDelay(250)
  const url = new URL(request.url, 'http://localhost')
  const category = url.searchParams.get('kategori')
  
  let insights = { ...MOCK_INSIGHTS }
  if (category && category !== 'Semua Kategori') {
    insights = {
      ...insights,
      temuanSektor: MOCK_INSIGHTS.temuanSektor.filter((t) =>
        t.kategori.toLowerCase().includes(category.toLowerCase())
      ),
    }
  }
  return HttpResponse.json(insights)
}

const handleGetRecommendations = async ({ request }) => {
  await simDelay(250)
  const url = new URL(request.url, 'http://localhost')
  const q = (url.searchParams.get('q') || '').toLowerCase()
  const prioritas = url.searchParams.get('prioritas') || 'Semua'
  const status = url.searchParams.get('status') || 'Semua Status'
  const kategori = url.searchParams.get('kategori') || 'Semua Kategori'
  const tahunParam = url.searchParams.get('tahun') || 'Semua Tahun'

  const extractYear = (rec) => {
    if (rec.tahun) return Number(rec.tahun)
    const m = String(rec.targetWaktu || '').match(/\b(20\d{2})\b/)
    return m ? Number(m[1]) : 2026
  }

  let list = currentRecommendations.map((r) => ({ ...r, tahun: extractYear(r) }))
  const year_counts = {}
  list.forEach((r) => {
    const k = String(r.tahun)
    year_counts[k] = (year_counts[k] || 0) + 1
  })
  const available_years = Object.keys(year_counts)
    .map(Number)
    .sort((a, b) => b - a)

  if (tahunParam !== 'Semua Tahun' && tahunParam !== 'Semua') {
    const yrInt = Number(tahunParam)
    if (!Number.isNaN(yrInt)) {
      list = list.filter((r) => r.tahun === yrInt)
    }
  }

  const summary = {
    total: list.length,
    tinggi: list.filter((r) => r.prioritas === 'Tinggi').length,
    sedang: list.filter((r) => r.prioritas === 'Sedang').length,
    rendah: list.filter((r) => r.prioritas === 'Rendah').length,
    diterapkan: list.filter((r) => r.status === 'diterapkan').length,
  }

  if (q) {
    list = list.filter(
      (r) =>
        r.judul.toLowerCase().includes(q) ||
        r.deskripsi.toLowerCase().includes(q) ||
        (r.opd && r.opd.toLowerCase().includes(q)) ||
        (r.lokasi && r.lokasi.toLowerCase().includes(q))
    )
  }

  if (prioritas !== 'Semua' && prioritas !== 'Semua Prioritas') {
    list = list.filter((r) => r.prioritas.toLowerCase() === prioritas.toLowerCase())
  }

  if (status !== 'Semua Status' && status !== 'Semua') {
    list = list.filter((r) => r.status.toLowerCase() === status.toLowerCase())
  }

  if (kategori !== 'Semua Kategori' && kategori !== 'Semua') {
    list = list.filter(
      (r) =>
        (r.kategori && r.kategori.toLowerCase().includes(kategori.toLowerCase())) ||
        (r.sektor && r.sektor.toLowerCase().includes(kategori.toLowerCase()))
    )
  }

  return HttpResponse.json({
    summary,
    counts: summary,
    count: list.length,
    available_years,
    year_counts,
    total_all: currentRecommendations.length,
    results: list,
  })
}

const handlePostRecommendation = async ({ request }) => {
  await simDelay(300)
  const body = await request.json()
  const newRec = {
    id: `rec-${Date.now().toString().slice(-4)}`,
    prioritas: body.prioritas || 'Tinggi',
    kategori: body.kategori || body.sektor || 'Kemiskinan',
    sektor: body.sektor || 'Kependudukan & Sosial',
    lokasi: body.lokasi || 'Kota Dumai',
    judul: body.judul || 'Rekomendasi Kebijakan AI Baru',
    deskripsi: body.deskripsi || 'Formulasi intervensi kebijakan sektoral berbasis analitik data.',
    dampak: body.dampak || 'Optimasi alokasi intervensi terarah',
    targetWaktu: body.targetWaktu || 'Semester Berjalan 2026',
    opd: body.opd || 'Bappeda Kota Dumai',
    confidence: body.confidence || '94,5%',
    status: 'baru',
    created_at: new Date().toISOString(),
  }
  currentRecommendations.unshift(newRec)
  return HttpResponse.json(newRec, { status: 201 })
}

const handlePatchRecommendation = async ({ params, request }) => {
  await simDelay(250)
  const body = await request.json()
  const idx = currentRecommendations.findIndex((r) => String(r.id) === String(params.id))
  if (idx === -1) {
    return HttpResponse.json({ detail: 'Rekomendasi tidak ditemukan' }, { status: 404 })
  }
  currentRecommendations[idx] = {
    ...currentRecommendations[idx],
    ...body,
    updated_at: new Date().toISOString(),
  }
  const rec = currentRecommendations[idx]
  // Record into activity logs
  currentLogs.unshift({
    id: Date.now(),
    dateGroup: 'HARI INI',
    time: new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }),
    user: activeUser?.name || 'Admin SI TUAH',
    action:
      rec.status === 'diterapkan'
        ? 'menerapkan kebijakan'
        : rec.status === 'diabaikan'
          ? 'mengabaikan rekomendasi'
          : 'menyimpan rekomendasi',
    target: rec.judul,
    module: 'Rekomendasi',
    avatar: activeUser?.avatar || '',
  })
  return HttpResponse.json(rec)
}

export const handlers = [
  // --- AUTH ENDPOINTS ---
  http.post('/api/auth/login', async ({ request }) => {
    await delay(350)
    const { email, password } = await request.json()
    const user = MOCK_USERS.find((u) => u.email === email && u.password === password)
    
    if (!user) {
      return HttpResponse.json(
        { detail: 'Email atau kata sandi tidak valid. Silakan periksa kembali.' },
        { status: 401 }
      )
    }

    activeUser = user
    return HttpResponse.json({
      user: {
        id: user.id,
        email: user.email,
        name: user.name,
        role: user.role,
        instansi: user.instansi,
        avatar: user.avatar,
      },
      detail: 'Login berhasil',
    })
  }),

  http.post('/api/auth/logout', async () => {
    await delay(200)
    return HttpResponse.json({ detail: 'Logout berhasil' })
  }),

  http.get('/api/auth/me', async () => {
    await delay(150)
    if (!activeUser) {
      return HttpResponse.json({ detail: 'Unauthenticated' }, { status: 401 })
    }
    return HttpResponse.json(activeUser)
  }),

  http.post('/api/auth/forgot-password', async () => {
    await delay(300)
    return HttpResponse.json({ detail: 'Tautan pemulihan kata sandi telah dikirim ke email Anda.' })
  }),

  // --- DASHBOARD ENDPOINTS ---
  http.get('/api/dashboard/summary', async () => {
    await delay(200)
    return HttpResponse.json({
      kpi: [
        {
          id: 'kemiskinan',
          title: 'Kemiskinan',
          value: '328.479',
          unit: 'Jiwa',
          change: '-0,5%',
          changeType: 'positive',
          changeLabel: 'dari tahun lalu',
          icon: 'users',
          color: 'rose',
        },
        {
          id: 'pendidikan',
          title: 'Pendidikan',
          value: '22.840',
          unit: 'Siswa Terbina',
          change: '+2,1%',
          changeType: 'positive',
          changeLabel: 'dari tahun lalu',
          icon: 'book-open',
          color: 'blue',
        },
        {
          id: 'tenaga-kerja',
          title: 'Tenaga Kerja',
          value: '7.2%',
          unit: 'Tingkat Pengangguran',
          change: '-0,3%',
          changeType: 'positive',
          changeLabel: 'efisiensi pasar kerja',
          icon: 'briefcase',
          color: 'emerald',
        },
        {
          id: 'kesehatan',
          title: 'Kesehatan',
          value: '7',
          unit: 'Kecamatan Terlayani',
          change: '100%',
          changeType: 'neutral',
          changeLabel: 'cakupan faskes aktif',
          icon: 'heart',
          color: 'amber',
        },
      ],
    })
  }),

  http.get('/api/dashboard/trend', async () => {
    await delay(250)
    return HttpResponse.json({
      years: ['2022', '2023', '2024', '2025'],
      series: [
        { name: 'Rasio Bansos (%)', data: [28.4, 24.1, 21.8, 19.5], color: '#2160A6' },
        { name: 'Kerusakan SD–SMP–SMA (%)', data: [35.2, 32.0, 29.4, 26.8], color: '#F59E0B' },
        { name: 'Belum/Tidak Bekerja (%)', data: [42.1, 41.3, 40.2, 38.9], color: '#10B981' },
      ],
      summary: [
        {
          name: 'Rasio Bansos (%)',
          color: '#2160A6',
          colorLabel: 'Garis Biru',
          direction: 'down',
          label: 'Rata-rata 23,5% dari penduduk',
        },
        {
          name: 'Kerusakan SD–SMP–SMA (%)',
          color: '#F59E0B',
          colorLabel: 'Garis Kuning',
          direction: 'down',
          label: 'Rata-rata rusak 30,9%',
        },
        {
          name: 'Belum/Tidak Bekerja (%)',
          color: '#10B981',
          colorLabel: 'Garis Hijau',
          direction: 'down',
          label: 'Rata-rata 40,6% tenaga kerja',
        },
      ],
    })
  }),

  http.get('/api/dashboard/correlation', async () => {
    await delay(200)
    return HttpResponse.json({
      matrix: [
        { variable: 'Pendidikan', score: '-0.68', label: 'Negatif Kuat' },
        { variable: 'Kesehatan', score: '-0.52', label: 'Negatif Sedang' },
        { variable: 'Pengangguran', score: '+0.84', label: 'Positif Kuat' },
        { variable: 'Infrastruktur', score: '-0.45', label: 'Negatif Sedang' },
      ],
      highest: {
        variable: 'Pengangguran',
        score: '+0.84',
        isSignificant: true,
        description: 'Terjadi hubungan positif dan signifikan terhadap tingkat kemiskinan per kecamatan.',
      },
    })
  }),

  http.get('/api/dashboard/top-insight', async () => {
    await delay(150)
    return HttpResponse.json({
      title: 'Top Insight',
      text: 'Kemiskinan meningkat pada wilayah dengan pengangguran yang relatif tinggi dan capaian pendidikan yang relatif rendah.',
      severity: 'warning',
    })
  }),

  http.get('/api/dashboard/recommendations', async () => {
    await delay(200)
    return HttpResponse.json([
      {
        number: 1,
        icon: 'users',
        title: 'Perluas peluang ketenagakerjaan',
        description: 'Pelatihan kerja, program padat karya, dan kemitraan industri untuk meningkatkan kesempatan kerja.',
      },
      {
        number: 2,
        icon: 'book-open',
        title: 'Perkuat akses pendidikan',
        description: 'Dukungan bagi siswa rentan dan peningkatan kualitas pembelajaran untuk memperluas akses pendidikan.',
      },
      {
        number: 3,
        icon: 'heart-pulse',
        title: 'Tingkatkan layanan kesehatan',
        description: 'Perluasan layanan kesehatan dasar dan pencegahan untuk mengurangi beban pengeluaran masyarakat.',
      },
    ])
  }),

  http.get('/api/dashboard/map', async ({ request }) => {
    await delay(250)
    const url = new URL(request.url)
    const tahun = url.searchParams.get('tahun') || '2025'
    const dataWilayah = HISTORICAL_KECAMATAN_DATA[tahun] || KECAMATAN_DATA

    return HttpResponse.json({
      tahun: Number(tahun),
      indikator: 'kemiskinan',
      wilayah: dataWilayah.map((item, idx) => ({
        ...item,
        prioritas: idx + 1,
        kategori: item.persentase > 12 ? 'Kritis' : item.persentase > 10 ? 'Tinggi' : item.persentase > 8 ? 'Sedang' : 'Rendah',
      })),
    })
  }),

  // --- CATEGORIES ENDPOINTS ---
  http.get('/api/categories/', async () => {
    await delay(200)
    return HttpResponse.json({
      count: currentCategories.length,
      results: currentCategories,
    })
  }),

  http.post('/api/categories/', async ({ request }) => {
    await delay(300)
    const body = await request.json()
    const newCategory = {
      id: Date.now(),
      name: body.name,
      description: body.description || '',
      icon: body.icon || 'folder',
      status: body.status || 'Aktif',
      total_files: 0,
      updated_at: new Date().toISOString(),
    }
    currentCategories.push(newCategory)
    currentLogs.unshift({
      id: Date.now(),
      dateGroup: 'HARI INI',
      time: new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }),
      user: activeUser?.name || 'Admin',
      action: 'menambahkan kategori data baru',
      target: newCategory.name,
      module: 'Kategori',
      avatar: activeUser?.avatar || '',
    })
    return HttpResponse.json(newCategory, { status: 201 })
  }),

  http.patch('/api/categories/:id/', async ({ params, request }) => {
    await delay(250)
    const body = await request.json()
    const index = currentCategories.findIndex((c) => String(c.id) === String(params.id))
    if (index === -1) {
      return HttpResponse.json({ detail: 'Kategori tidak ditemukan' }, { status: 404 })
    }
    currentCategories[index] = { ...currentCategories[index], ...body, updated_at: new Date().toISOString() }
    return HttpResponse.json(currentCategories[index])
  }),

  http.delete('/api/categories/:id/', async ({ params }) => {
    await delay(200)
    currentCategories = currentCategories.filter((c) => String(c.id) !== String(params.id))
    return HttpResponse.json({ detail: 'Kategori berhasil dihapus' })
  }),

  // --- DATASETS ENDPOINTS ---
  http.get('/api/datasets/', async () => {
    await delay(200)
    return HttpResponse.json({
      count: currentDatasets.length,
      results: currentDatasets,
    })
  }),

  http.post('/api/datasets/upload', async () => {
    await delay(800)
    const newDataset = {
      id: `ds-${Date.now()}`,
      name: 'Data_Sektoral_Baru_Dumai.csv',
      size: '240 KB',
      uploader: activeUser?.name || 'Admin SI TUAH',
      timeAgo: 'Baru saja',
      status: 'processing',
      progress: 30,
      rows: 750,
      category: 'Kependudukan',
      type: 'csv',
    }
    currentDatasets.unshift(newDataset)
    return HttpResponse.json(newDataset, { status: 201 })
  }),

  http.get('/api/datasets/:id/preview', async () => {
    await delay(200)
    return HttpResponse.json(MOCK_DATASET_PREVIEW)
  }),

  http.get('/api/datasets/:id/match-report', async () => {
    await delay(200)
    return HttpResponse.json(MOCK_MATCH_REPORT)
  }),

  http.post('/api/datasets/:id/process', async ({ params }) => {
    await delay(600)
    const dataset = currentDatasets.find((d) => d.id === params.id)
    if (dataset) {
      dataset.status = 'success'
      dataset.progress = 100
    }
    return HttpResponse.json({ detail: 'Data berhasil diproses dan disimpan ke repositori analitik.' })
  }),

  http.delete('/api/datasets/:id', async ({ params }) => {
    await delay(200)
    currentDatasets = currentDatasets.filter((d) => d.id !== params.id)
    return HttpResponse.json({ detail: 'Berkas berhasil dihapus' })
  }),

  http.post('/api/datasets/sync-sidatin', async () => {
    await delay(1200)
    return HttpResponse.json({
      detail: 'Sinkronisasi dengan sidatin.dumaikota.go.id berhasil.',
      syncedRecords: 142,
      timestamp: new Date().toISOString(),
    })
  }),

  // --- DATA TABLE ENDPOINTS ---
  http.get('/api/data/table', async ({ request }) => {
    await delay(250)
    const url = new URL(request.url)
    const q = (url.searchParams.get('q') || '').toLowerCase()
    const tahun = url.searchParams.get('tahun') || '2025'
    
    let list = HISTORICAL_KECAMATAN_DATA[tahun] || KECAMATAN_DATA
    if (q) {
      list = list.filter((k) => k.nama.toLowerCase().includes(q))
    }

    return HttpResponse.json({
      count: list.length,
      tahun: Number(tahun),
      results: list.map((item, idx) => ({
        id: item.id || `kec-${idx + 1}`,
        no: idx + 1,
        kecamatan: item.nama,
        penduduk: item.penduduk,
        miskin: item.miskin,
        persentase_num: item.persentase,
        jml_penduduk: item.penduduk.toLocaleString('id-ID'),
        jml_miskin: item.miskin.toLocaleString('id-ID'),
        persentase: `${item.persentase.toString().replace('.', ',')}%`,
        prioritas: item.persentase > 12 ? 'Kritis' : item.persentase > 10 ? 'Tinggi' : item.persentase > 8 ? 'Sedang' : 'Rendah',
        tahun: item.tahun,
      })),
    })
  }),

  http.get('/api/data/export', async () => {
    await delay(400)
    // Return empty dummy blob for mock excel download
    return new HttpResponse(new Blob(['Dummy Excel Content'], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }), {
      headers: {
        'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'Content-Disposition': 'attachment; filename="data_sektoral_dumai.xlsx"',
      },
    })
  }),

  // --- ANALYSIS ENDPOINTS ---
  http.get('/api/analysis/options', async () => {
    await delay(150)
    return HttpResponse.json({
      categories: ['Kemiskinan', 'Pendidikan', 'Ketenagakerjaan', 'Kesehatan', 'Infrastruktur'],
      datasets: {
        Kemiskinan: ['Data Kemiskinan Dumai 2025', 'Indikator Garis Kemiskinan 2024'],
        Pendidikan: ['Angka Partisipasi Sekolah 2025', 'Fasilitas Ruang Kelas 2024'],
        Ketenagakerjaan: ['Tingkat Pengangguran Terbuka 2025', 'Angkatan Kerja Formal 2024'],
        Kesehatan: ['Cakupan Faskes Aktif 2025', 'Data Stunting & Balita 2024'],
        Infrastruktur: ['Akses Air Bersih Sektoral 2025', 'Jalan Rusak & Sanitasi 2024'],
      },
      variables: {
        x: ['Jumlah Penduduk', 'Tingkat Partisipasi Angkatan Kerja', 'Rata-rata Lama Sekolah', 'Pengeluaran per Kapita'],
        y: ['Jumlah Penduduk Miskin', 'Persentase Kemiskinan', 'Indeks Kedalaman Kemiskinan', 'Tingkat Pengangguran Terbuka'],
      },
      methods: [
        'Korelasi Pearson',
        'Regresi Linear',
        'Statistik Deskriptif',
        'Tren Historis',
        'Perbandingan Wilayah',
        'Korelasi Spearman',
        'Klasifikasi Prioritas',
        'Clustering Wilayah',
        'Time Series Proyeksi',
        'Priority Scoring Indikator',
      ],
    })
  }),

  http.post('/api/analysis/run', async ({ request }) => {
    await delay(500)
    let body = {}
    try {
      body = await request.json()
    } catch {
      // fallback
    }
    const {
      category = 'Kemiskinan',
      variableX = 'Tingkat Partisipasi Angkatan Kerja',
      variableY = 'Persentase Kemiskinan',
      method = 'Korelasi Pearson',
    } = body || {}

    return HttpResponse.json({
      chartData: {
        labels: ['Dumai Barat', 'Dumai Timur', 'Dumai Kota', 'Dumai Selatan', 'Bukit Kapur', 'Sungai Sembilan', 'Medang Kampai'],
        values: [7120, 5480, 4110, 3250, 3920, 3670, 2880],
      },
      statistics: {
        mean: '4.347',
        median: '3.920',
        stdDev: '1.492',
        correlation: '0,87',
        rSquared: '0,76',
        rmse: '124,3',
      },
      insights: {
        title: `Hasil Temuan Analisis: ${category}`,
        summary: `Analisis metode ${method} menemukan korelasi linier positif yang sangat kuat antara ${variableX} dan ${variableY} dengan koefisien r = 0,87 (R² = 0,76).`,
        narrative: `Terdapat disparitas spasial signifikan di mana Dumai Barat (13,6%) dan Dumai Timur (11,4%) menempati kuadran prioritas tertinggi. Intervensi kebijakan terfokus pada perluasan kesempatan kerja formal dan padat karya direkomendasikan untuk menekan disparitas antar-kecamatan.`,
        keyDistricts: ['Dumai Barat', 'Dumai Timur'],
        confidence: '95%',
        sampleSize: '7 Kecamatan (Sensus Lengkap)',
      },
    })
  }),

  // --- INSIGHTS ENDPOINTS ---
  http.get('/api/insights/', async () => {
    await delay(200)
    return HttpResponse.json({
      wilayahKonsentrasi: {
        status: 'Kritis',
        title: 'Wilayah Konsentrasi',
        description: 'Dumai Barat mempertahankan posisi jumlah penduduk miskin tertinggi saat ini yaitu sebanyak 7.120 jiwa dari total populasi kecamatan.',
      },
      rasioKemajuan: {
        status: 'Positif',
        title: 'Rasio Kemajuan',
        description: 'Penurunan persentase kemiskinan tercatat stabil selama 5 tahun terakhir, menghasilkan rata-rata kontraksi sebesar 0,4% per tahun fiskal.',
      },
      kesimpulanUtama: [
        {
          label: 'Pemberdayaan Sektoral',
          text: 'Menyelaraskan potensi industri pelabuhan Dumai untuk menyerap angkatan kerja terdaftar di klaster kelurahan rentan.',
        },
        {
          label: 'Efektivitas Anggaran',
          text: 'Mengarahkan bantuan tunai secara ketat berbasis titik mikro data kemiskinan Dumai Barat.',
        },
      ],
      trenKemiskinan: [
        { tahun: '2021', persentase: '9.1%' },
        { tahun: '2022', persentase: '8.5%' },
        { tahun: '2023', persentase: '8.0%' },
        { tahun: '2024', persentase: '7.7%' },
        { tahun: '2025', persentase: '7.2%' },
      ],
    })
  }),

  // --- RECOMMENDATIONS ENDPOINTS (Tahap 7) ---
  http.get('/api/recommendations', handleGetRecommendations),
  http.get('/api/recommendations/', handleGetRecommendations),
  http.post('/api/recommendations', handlePostRecommendation),
  http.post('/api/recommendations/', handlePostRecommendation),
  http.patch('/api/recommendations/:id', handlePatchRecommendation),
  http.patch('/api/recommendations/:id/', handlePatchRecommendation),

  // --- REPORTS ENDPOINTS ---
  http.get('/api/reports/', async () => {
    await delay(200)
    return HttpResponse.json({
      count: currentReports.length,
      results: currentReports,
    })
  }),

  http.post('/api/reports/', async ({ request }) => {
    await delay(400)
    const body = await request.json()
    const newReport = {
      id: Date.now(),
      title: body.title || `Laporan ${body.category || 'Sektoral'} Dumai 2025`,
      category: body.category || 'Umum',
      period: body.period || '2025',
      format: body.format || 'PDF',
      created_at: 'Baru saja',
      status: 'Diproses',
    }
    currentReports.unshift(newReport)
    // Simulate auto completion after 4 seconds
    setTimeout(() => {
      newReport.status = 'Selesai'
    }, 4000)
    return HttpResponse.json(newReport, { status: 201 })
  }),

  http.get('/api/reports/summary', async () => {
    await delay(150)
    return HttpResponse.json({
      title: 'Laporan Kemiskinan Kota Dumai 2025',
      created_at: '24 Jan 2025, 09:30',
      status: 'Selesai',
      metrics: {
        temuan: 12,
        insight: 8,
        rekomendasi: 5,
        halaman: 7,
      },
    })
  }),

  http.get('/api/reports/chart', async () => {
    await delay(200)
    return HttpResponse.json({
      labels: ['Kemiskinan', 'Pendidikan', 'Kesehatan', 'Tenaga Kerja'],
      values: [8, 4, 3, 2],
    })
  }),

  http.get('/api/reports/:id/download', async () => {
    await delay(300)
    return new HttpResponse(new Blob(['Dummy Report File'], { type: 'application/pdf' }), {
      headers: {
        'Content-Type': 'application/pdf',
        'Content-Disposition': 'attachment; filename="laporan_dumai.pdf"',
      },
    })
  }),

  // --- ACTIVITY LOGS ---
  http.get('/api/activity-logs', ({ request }) => {
    const url = new URL(request.url)
    const dateGroup = url.searchParams.get('dateGroup')
    const filtered =
      dateGroup && dateGroup !== 'Semua Waktu'
        ? currentLogs.filter((item) => item.dateGroup === dateGroup)
        : currentLogs
    return HttpResponse.json({
      count: filtered.length,
      today: new Date().toISOString().slice(0, 10),
      today_count: currentLogs.filter((item) => item.dateGroup === 'HARI INI').length,
      results: filtered,
    })
  }),
  http.get('/api/activity-logs/', ({ request }) => {
    const url = new URL(request.url)
    const dateGroup = url.searchParams.get('dateGroup')
    const filtered =
      dateGroup && dateGroup !== 'Semua Waktu'
        ? currentLogs.filter((item) => item.dateGroup === dateGroup)
        : currentLogs
    return HttpResponse.json({
      count: filtered.length,
      today: new Date().toISOString().slice(0, 10),
      today_count: currentLogs.filter((item) => item.dateGroup === 'HARI INI').length,
      results: filtered,
    })
  }),

  // --- GEO ENDPOINT ---
  http.get('/api/geo/kecamatan', async () => {
    try {
      const res = await fetch('/geo/dumai-kecamatan.geojson')
      if (res.ok) {
        const data = await res.json()
        return HttpResponse.json(data)
      }
    } catch {
      // ignore
    }
    return HttpResponse.json({ type: 'FeatureCollection', features: [] })
  }),

  // --- USERS ENDPOINTS ---
  http.get('/api/users/', async () => {
    await delay(200)
    return HttpResponse.json({
      count: currentUsers.length,
      results: currentUsers,
    })
  }),

  http.post('/api/users/', async ({ request }) => {
    await delay(300)
    const body = await request.json()
    const newUser = {
      id: Date.now(),
      email: body.email,
      name: body.name,
      role: body.role || 'operator',
      instansi: body.instansi || 'Pemerintah Kota Dumai',
      jabatan: body.jabatan || 'Staff Analis',
      avatar:
        body.avatar ||
        `https://images.unsplash.com/photo-${1534528741775 + (currentUsers.length * 100)}?w=120&auto=format&fit=crop&q=80`,
    }
    currentUsers.unshift(newUser)
    return HttpResponse.json(newUser, { status: 201 })
  }),

  http.patch('/api/users/:id/', async ({ params, request }) => {
    await delay(250)
    const body = await request.json()
    const idx = currentUsers.findIndex((u) => String(u.id) === String(params.id))
    if (idx === -1) {
      return HttpResponse.json({ detail: 'Pengguna tidak ditemukan' }, { status: 404 })
    }
    currentUsers[idx] = { ...currentUsers[idx], ...body }
    return HttpResponse.json(currentUsers[idx])
  }),

  http.delete('/api/users/:id/', async ({ params }) => {
    await delay(200)
    currentUsers = currentUsers.filter((u) => String(u.id) !== String(params.id))
    return HttpResponse.json({ detail: 'Pengguna berhasil dihapus' })
  }),

  http.post('/api/users/:id/unlock/', async ({ params }) => {
    await delay(150)
    const idx = currentUsers.findIndex((u) => String(u.id) === String(params.id))
    if (idx === -1) {
      return HttpResponse.json({ detail: 'Pengguna tidak ditemukan' }, { status: 404 })
    }
    currentUsers[idx] = {
      ...currentUsers[idx],
      is_locked: false,
      in_cooldown: false,
      failed_login_attempts: 0,
      locked_until: null,
      cooldown_until: null,
    }
    return HttpResponse.json({
      detail: `Akun ${currentUsers[idx].email} berhasil dipulihkan dan dapat login kembali.`,
      ...currentUsers[idx],
    })
  }),

  // --- INSIGHTS ENDPOINTS (Tahap 7) ---
  http.get('/api/insights', handleGetInsights),
  http.get('/api/insights/', handleGetInsights),

  // --- DATASET SCHEMA & MANUAL INPUT ---
  http.get('/api/datasets/schema/', () => {
    return HttpResponse.json({
      schemas: [
        {
          key: 'bantuan_sosial',
          label: 'Bantuan Sosial',
          category: 'Sosial',
          has_year: false,
          wilayah_levels: ['KELURAHAN', 'KECAMATAN'],
          default_wilayah_level: 'KELURAHAN',
          key_fields: ['kode_wilayah'],
          template_columns: ['kode_wilayah', 'jumlah_pbi_jk', 'jumlah_bansos_pkh', 'jumlah_bansos_sembako'],
          fields: [
            { key: 'jumlah_pbi_jk', label: 'Jumlah PBI-JK', type: 'integer', required: false },
            { key: 'jumlah_bansos_pkh', label: 'Jumlah Bansos PKH', type: 'integer', required: false },
            { key: 'jumlah_bansos_sembako', label: 'Jumlah Bansos Sembako', type: 'integer', required: false },
          ],
        },
      ],
      wilayah: [
        { kode_wilayah: '1472011006', nama_wilayah: 'PURNAMA', tingkat_wilayah: 'KELURAHAN' },
      ],
    })
  }),

  http.post('/api/datasets/manual/', async ({ request }) => {
    const body = await request.json()
    return HttpResponse.json(
      {
        success: true,
        message: 'Data baru berhasil disimpan.',
        rows_saved: 1,
        dataset: {
          id: Date.now(),
          name: `Input Manual - ${body.dataset}`,
          type: 'manual',
          size: '1 baris',
          category: 'Sosial',
          uploader: 'Admin',
          timeAgo: 'Baru saja',
          status: 'success',
          progress: 100,
          rows: 1,
        },
        recommendations: {
          success: true,
          jumlah_rekomendasi: 24,
          dibuat: 0,
          diperbarui: 24,
        },
      },
      { status: 201 }
    )
  }),
]

