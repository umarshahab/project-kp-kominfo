import apiClient from './client'

export const dataTableApi = {
  getDatasets: async (params = {}) => {
    const res = await apiClient.get('/data/datasets/', { params })
    return res.data
  },

  getTableData: async (params = {}) => {
    const res = await apiClient.get('/data/table/', { params })
    return res.data
  },

  exportExcel: async (params = {}) => {
    const res = await apiClient.get('/data/export/', {
      params,
      responseType: 'blob',
    })

    return res.data
  },

  deleteData: async (payload = {}) => {
    const res = await apiClient.post('/data/delete/', payload, { timeout: 60000 })
    return res.data
  },
}
