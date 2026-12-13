import apiClient from './client'

export const datasetsApi = {
  getAll: async () => {
    const res = await apiClient.get('/datasets/')
    return res.data
  },
  getSchemas: async () => {
    const res = await apiClient.get('/datasets/schema/')
    return res.data
  },
  submitManual: async (payload) => {
    const res = await apiClient.post('/datasets/manual/', payload)
    return res.data
  },
  upload: async (formData, onProgress) => {
    const res = await apiClient.post('/datasets/upload', formData, {
      timeout: 120000,
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (progressEvent) => {
        if (onProgress && progressEvent.total) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total)
          onProgress(percent)
        }
      },
    })
    return res.data
  },
  getPreview: async (id) => {
    const res = await apiClient.get(`/datasets/${id}/preview`)
    return res.data
  },
  getMatchReport: async (id) => {
    const res = await apiClient.get(`/datasets/${id}/match-report`)
    return res.data
  },
  processDataset: async (id) => {
    const res = await apiClient.post(`/datasets/${id}/process`, {}, { timeout: 120000 })
    return res.data
  },
  deleteDataset: async (id) => {
    const res = await apiClient.delete(`/datasets/${id}`)
    return res.data
  },
  syncSidatin: async () => {
    const res = await apiClient.post('/datasets/sync-sidatin', {}, { timeout: 120000 })
    return res.data
  },
  getCompleteness: async (tahun) => {
    const params = tahun ? { tahun } : {}
    const res = await apiClient.get('/datasets/completeness', { params })
    return res.data
  },
  runAnalysis: async ({ tahun, skenario_bobot = 'BOBOT_SETARA' }) => {
    const res = await apiClient.post(
      '/datasets/run-analysis',
      { tahun, skenario_bobot },
      { timeout: 120000 }
    )
    return res.data
  },
}
