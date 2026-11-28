import axios, { type AxiosInstance, type AxiosResponse } from 'axios'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useChatStore } from '@/stores/chat'
import { useUserStore } from '@/stores/user'
import router from '@/router'
import type { ApiResponse } from '@/types/api'

// 创建 axios 实例
const request: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 300000,
  headers: {
    'Content-Type': 'application/json'
  }
})

let refreshPromise: Promise<boolean> | null = null

async function ensureTokenRefreshed() {
  if (!refreshPromise) {
    const authStore = useAuthStore()
    refreshPromise = authStore.refresh().finally(() => {
      refreshPromise = null
    })
  }

  return refreshPromise
}

// 请求拦截器
request.interceptors.request.use(
  (config) => {
    const authStore = useAuthStore()
    const token = authStore.getToken()
    
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器
request.interceptors.response.use(
  (response: AxiosResponse) => {
    // 对 blob/arraybuffer 等非 JSON 响应（如图片/视频）跳过业务 code 校验
    const rt = response.config?.responseType
    if (rt === 'blob' || rt === 'arraybuffer') {
      return response
    }

    const res = response.data as ApiResponse | unknown
    
    // 仅对“统一响应格式”进行业务错误处理
    if (res && typeof res === 'object' && 'code' in res) {
      const apiRes = res as ApiResponse
      if (apiRes.code !== 200) {
        ElMessage.error(apiRes.message || '请求失败')
        return Promise.reject(new Error(apiRes.message || '请求失败'))
      }
    }
    
    return response
  },
  async (error) => {
    const { response, config } = error
    const retryCount = (config as any)?._retryCount ?? 0
    
    // 后端未完全启动时首次请求会报 ECONNREFUSED（response 为 undefined）
    // 对这类"连接被拒"错误自动重试一次，给后端启动留出时间
    if (!response && retryCount < 1) {
      ;(config as any)._retryCount = retryCount + 1
      try {
        const res = await request(config)
        return res
      } catch {
        // 重试仍然失败，走下面统一错误处理
      }
    }
    
    if (response) {
      const isLoginRequest = config?.url?.includes('/auth/login')
      const isRefreshRequest = config?.url?.includes('/auth/refresh')
      
      switch (response.status) {
        case 400:
          // 400 错误，显示后端返回的详细错误信息
          ElMessage.error(response.data?.detail || '请求参数错误')
          break
        case 401:
          // 如果是登录接口的 401 错误，直接显示后端返回的错误信息
          if (isLoginRequest) {
            ElMessage.error(response.data?.detail || '用户名或密码错误')
          } else if (!isRefreshRequest && !(config as any)?._retryAfterRefresh) {
            const refreshed = await ensureTokenRefreshed()

            if (refreshed) {
              ;(config as any)._retryAfterRefresh = true
              config.headers = config.headers ?? {}

              const token = useAuthStore().getToken()
              if (token) {
                config.headers.Authorization = `Bearer ${token}`
              }

              return request(config)
            }

            ElMessage.error('登录已过期，请重新登录')
            useAuthStore().logout()
            useUserStore().clearUserInfo()
            useChatStore().resetStore()
            router.push('/login')
          } else {
            ElMessage.error('登录已过期，请重新登录')
            useAuthStore().logout()
            useUserStore().clearUserInfo()
            useChatStore().resetStore()
            router.push('/login')
          }
          break
        case 403:
          ElMessage.error('没有权限访问')
          break
        case 404:
          ElMessage.error('请求的资源不存在')
          break
        case 500:
          ElMessage.error('服务器内部错误')
          break
        default:
          ElMessage.error(response.data?.detail || response.data?.message || '请求失败')
      }
    } else {
      ElMessage.error('网络错误，请检查网络连接')
    }
    
    return Promise.reject(error)
  }
)

// 封装请求方法
export async function get<T>(url: string, params?: object): Promise<ApiResponse<T>> {
  const response = await request.get<ApiResponse<T>>(url, { params })
  return response.data
}

export async function post<T>(url: string, data?: object): Promise<ApiResponse<T>> {
  const response = await request.post<ApiResponse<T>>(url, data)
  return response.data
}

export async function put<T>(url: string, data?: object): Promise<ApiResponse<T>> {
  const response = await request.put<ApiResponse<T>>(url, data)
  return response.data
}

export async function del<T>(url: string, params?: object): Promise<ApiResponse<T>> {
  const response = await request.delete<ApiResponse<T>>(url, { params })
  return response.data
}

export default request
