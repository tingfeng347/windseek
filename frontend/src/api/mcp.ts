import { get, post, put, del } from './index'

export interface McpServer {
  id: string
  name: string
  transport: 'stdio' | 'streamable_http'
  enabled: boolean
  command: string
  args: string[]
  env: Record<string, string>
  url: string
  headers: Record<string, string>
}

export type McpServerInput = Omit<McpServer, 'id' | 'env' | 'headers'> & {
  env: Record<string, string | null>
  headers: Record<string, string | null>
}

export interface McpTestResult {
  connected: boolean
  tools: string[]
  error?: string
}

export const listMcpServers = () => get<McpServer[]>('/admin/mcp')
export const listAvailableMcpServers = () => get<McpServer[]>('/mcp/available')
export const createMcpServer = (data: McpServerInput) => post<McpServer>('/admin/mcp', data)
export const updateMcpServer = (id: string, data: McpServerInput) => put<McpServer>(`/admin/mcp/${encodeURIComponent(id)}`, data)
export const deleteMcpServer = (id: string) => del<void>(`/admin/mcp/${encodeURIComponent(id)}`)
export const testMcpServer = (id: string) => post<McpTestResult>(`/admin/mcp/${encodeURIComponent(id)}/test`, {})
