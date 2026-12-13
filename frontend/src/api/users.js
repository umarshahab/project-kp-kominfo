import apiClient from './client'

export const usersApi = {
  getAll: async () => {
    const res = await apiClient.get('/users/')
    return res.data
  },
  create: async (data) => {
    const res = await apiClient.post('/users/', data)
    return res.data
  },
  update: async (id, data) => {
    const res = await apiClient.patch(`/users/${id}/`, data)
    return res.data
  },
  delete: async (id) => {
    const res = await apiClient.delete(`/users/${id}/`)
    return res.data
  },
  unlock: async (id) => {
    const res = await apiClient.post(`/users/${id}/unlock/`)
    return res.data
  },
}
