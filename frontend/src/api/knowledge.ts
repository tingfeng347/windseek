import { get, post, put, del } from './index'
import type { ApiResponse } from '@/types/api'

export interface KnowledgeFile {
  name: string
  size: number
  modified_time: number
  md5: string
  is_vectorized: boolean
  type: string
}

export interface KnowledgeFilesResponse {
  files: KnowledgeFile[]
  total_count: number
  vectorized_count: number
}

export interface KnowledgeStats {
  file_count: number
  total_size: number
  vectorized_count: number
  chroma_size: number
}

export interface KnowledgeBase {
  id: string
  name: string
}

export const getKnowledgeBases = () => get<KnowledgeBase[]>('/knowledge/bases')
export const createKnowledgeBase = (name: string) => post<KnowledgeBase>('/knowledge/bases', { name })
export const renameKnowledgeBase = (id: string, name: string) => put<KnowledgeBase>(`/knowledge/bases/${encodeURIComponent(id)}`, { name })
export const deleteKnowledgeBase = (id: string) => del<void>(`/knowledge/bases/${encodeURIComponent(id)}`)

/**
 * 获取知识库文件列表
 */
export function getKnowledgeFiles(baseId = 'default'): Promise<ApiResponse<KnowledgeFilesResponse>> {
  return get<KnowledgeFilesResponse>('/knowledge/files', { base_id: baseId })
}

/**
 * 上传知识库文件
 */
export async function uploadKnowledgeFile(file: File, baseId = 'default'): Promise<ApiResponse<any>> {
  const formData = new FormData()
  formData.append('file', file)
  
  // 从 pinia persist 的存储中获取 token
  const authData = localStorage.getItem('windseek-auth')
  let token = ''
  if (authData) {
    try {
      const parsed = JSON.parse(authData)
      token = parsed.token || ''
    } catch {
      token = ''
    }
  }
  
  const response = await fetch(`/api/v1/knowledge/upload?base_id=${encodeURIComponent(baseId)}`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`
    },
    body: formData
  })
  
  const data = await response.json()
  
  if (!response.ok) {
    throw new Error(data.detail || '上传失败')
  }
  
  // 后端返回的已经是 ResponseModel 格式
  return data
}

/**
 * 删除知识库文件
 */
export function deleteKnowledgeFile(filename: string, baseId = 'default'): Promise<ApiResponse<void>> {
  return del(`/knowledge/files/${encodeURIComponent(filename)}`, { base_id: baseId })
}

/**
 * 执行向量化
 */
export function vectorizeKnowledge(baseId = 'default'): Promise<ApiResponse<{ message: string; vectorized_count: number }>> {
  return post(`/knowledge/vectorize?base_id=${encodeURIComponent(baseId)}`, {})
}

/**
 * 获取知识库统计
 */
export function getKnowledgeStats(baseId = 'default'): Promise<ApiResponse<KnowledgeStats>> {
  return get<KnowledgeStats>('/knowledge/stats', { base_id: baseId })
}

/**
 * 优化向量数据库
 */
export function optimizeVectorDb(baseId = 'default'): Promise<ApiResponse<{ new_size: number }>> {
  return post(`/knowledge/optimize?base_id=${encodeURIComponent(baseId)}`, {})
}
