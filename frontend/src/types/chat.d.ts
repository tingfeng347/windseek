// 聊天会话
export interface ChatSession {
  id: number
  session_id: string
  knowledge_base_id: string
  title: string
  is_active: boolean
  message_count: number
  created_at: string
  updated_at: string
}

// 聊天消息
export interface ChatMessage {
  id?: number
  role: 'user' | 'assistant' | 'system'
  content: string
  tokens?: number
  created_at?: string
  image_url?: string
  attachment_name?: string
  attachment_type?: 'image' | 'document'
  process_steps?: ProcessStep[]
}

export interface ProcessStep {
  id: string
  kind: 'tool' | 'retrieval' | 'attachment' | string
  phase: 'start' | 'end' | 'error'
  source?: string
  title: string
  tool_name?: string
  input?: any
  output?: any
  duration_ms?: number | null
}

// 检索模式类型
// web：网络检索（不使用本地知识库）
// hybrid：向量(10) + BM25(10) -> RRF(10) -> 重排序
export type SearchMode = 'hybrid'

// 聊天请求
export interface ChatRequest {
  message: string
  session_id?: string
  knowledge_base_id?: string
  mcp_server_id?: string
  search_mode?: SearchMode
  image_data_url?: string
}

// 思考步骤
export interface ThinkingStep {
  step: number
  thought?: string
  action?: string
  action_input?: string
  observation?: string
}

// SSE 数据
export interface SSEData {
  type: 'thinking' | 'content' | 'process' | 'done' | 'session_id'
  data?: any
}
