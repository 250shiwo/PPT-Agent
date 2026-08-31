import axios from 'axios'
import { ElMessage } from 'element-plus'

export const api = axios.create({ baseURL: '/api', timeout: 120000 })

api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('admin_token')
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

api.interceptors.response.use(
  (resp) => resp.data,
  (err) => {
    const msg = err.response?.data?.detail || err.message || '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : '请求失败')
    if (err.response?.status === 401 && location.pathname.startsWith('/admin')) {
      localStorage.removeItem('admin_token')
      location.href = '/admin/login'
    }
    return Promise.reject(err)
  },
)

export default api
