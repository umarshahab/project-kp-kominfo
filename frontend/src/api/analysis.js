import apiClient from './client'

const getApiPrefix = () => {
  const baseURL = String(apiClient.defaults.baseURL || '/api').replace(/\/+$/, '')
  return /\/api$/i.test(baseURL) ? '' : '/api'
}

export const analysisApi = {
  getOverview: async (params = {}) => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(`${prefix}/analysis/overview/`, { params })
    return response.data
  },

  getReadiness: async (params = {}) => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(`${prefix}/analysis/readiness/`, { params })
    return response.data
  },

  getMetadataV1: async () => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(`${prefix}/v1/metadata`)
    return response.data
  },

  getWilayahV1: async () => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(`${prefix}/v1/wilayah`)
    return response.data
  },

  getAnnualAnalysisV1: async (tahun, params = {}) => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(`${prefix}/v1/analysis/${tahun}`, { params })
    return response.data
  },

  getWilayahAnalysisV1: async (tahun, kode, params = {}) => {
    const prefix = getApiPrefix()
    const response = await apiClient.get(
      `${prefix}/v1/analysis/${tahun}/wilayah/${kode}`,
      { params }
    )
    return response.data
  },

  predictV1: async (payload) => {
    const prefix = getApiPrefix()
    const response = await apiClient.post(`${prefix}/v1/predict`, payload)
    return response.data
  },
}
