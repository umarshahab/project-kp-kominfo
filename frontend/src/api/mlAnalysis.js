import apiClient from './client'

export const mlAnalysisApi = {
  getOverview: async (params = {}) => {
    const response = await apiClient.get('/analysis/overview/', { params })
    return response.data
  },

  getReadiness: async (params = {}) => {
    const response = await apiClient.get('/analysis/readiness/', { params })
    return response.data
  },

  getMetadataV1: async () => {
    const response = await apiClient.get('/v1/metadata')
    return response.data
  },

  getAnnualAnalysisV1: async (tahun, params = {}) => {
    const response = await apiClient.get(`/v1/analysis/${tahun}`, { params })
    return response.data
  },
}
