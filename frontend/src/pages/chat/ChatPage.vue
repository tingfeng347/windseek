<template>
  <div class="chat-page">
    <div class="chat-sidebar">
      <div class="sidebar-header">
        <div class="new-chat-card" @click="handleNewChat">
          <div class="icon-wrapper">
            <el-icon><Plus /></el-icon>
          </div>
          <span class="text">新建</span>
        </div>
        <div class="clear-all-card" v-if="chatStore.sessions.length > 0" @click="handleClearAllSessions" title="清空所有对话">
          <div class="icon-wrapper" style="background: linear-gradient(135deg, #f56c6c, #e74c3c)">
            <el-icon><Delete /></el-icon>
          </div>
          <span class="text">清空</span>
        </div>
      </div>

      <div class="session-list">
        <div
          v-for="session in chatStore.sessions"
          :key="session.session_id"
          class="session-item"
          :class="{ 
            active: session.session_id === chatStore.currentSessionId,
            responding: respondingSessionIds.has(session.session_id)
          }"
          @click="handleSelectSession(session.session_id)"
        >
          <el-icon v-if="respondingSessionIds.has(session.session_id)" class="session-icon responding-icon"><Loading /></el-icon>
          <el-icon v-else class="session-icon"><ChatLineRound /></el-icon>
          <span class="session-title">{{ session.title }}</span>
          <el-icon class="session-delete" @click.stop="handleDeleteSession(session.session_id)">
            <Delete />
          </el-icon>
        </div>

        <el-empty v-if="chatStore.sessions.length === 0" description="暂无对话" :image-size="60" />
      </div>
    </div>

    <div
      class="chat-main"
      :class="{ 'is-dragging-file': isDraggingFile }"
      @dragenter.prevent="handleDragEnter"
      @dragover.prevent
      @dragleave.prevent="handleDragLeave"
      @drop.prevent="handleDrop"
    >
      <div v-if="isDraggingFile" class="drag-upload-overlay">
        <el-icon :size="42"><UploadFilled /></el-icon>
        <strong>拖到这里上传并分析</strong>
        <span>支持图片、TXT、MD、PDF、CSV、DOCX</span>
      </div>
      <div class="messages-container" ref="messagesRef">
        <div class="messages-wrapper">
          <div v-if="messages.length === 0 && !isTyping" class="welcome-message">
            <div class="welcome-header">
              <div class="logo-box">
                <el-icon :size="40" color="#fff"><Service /></el-icon>
              </div>
              <h2>问答助手</h2>
              <p>你好！我是您的问答助手，请问有什么可以帮您？</p>
            </div>
            
            <div class="quick-questions-grid">
              <div
                v-for="(q, index) in quickQuestions"
                :key="index"
                class="quick-card"
                @click="sendQuickQuestion(q)"
              >
                <div class="card-icon" :class="`icon-style-${index % 4}`">
                  <el-icon><Document /></el-icon>
                </div>
                <div class="card-content">
                  <span class="card-text">{{ q }}</span>
                  <span class="card-sub">点击咨询</span>
                </div>
              </div>
            </div>
          </div>

          <div
            v-for="(msg, index) in messages"
            :key="index"
            class="message-item"
            :class="msg.role"
          >
            <div class="message-avatar">
              <el-avatar v-if="msg.role === 'user'" :size="40" class="user-avatar">
                {{ userStore.userInfo?.nickname?.charAt(0) || 'U' }}
              </el-avatar>
              <el-avatar v-else :size="40" class="bot-avatar">
                <el-icon><Service /></el-icon>
              </el-avatar>
            </div>

            <div class="message-content">
              <div class="message-header">
                <span class="message-role">{{ msg.role === 'user' ? '我' : '问答助手' }}</span>
                <span class="message-time">{{ formatTime(msg.created_at) }}</span>
              </div>
              <div
                v-if="msg.role === 'assistant' && msg.process_steps?.length"
                class="process-list"
              >
                <details
                  v-for="step in msg.process_steps"
                  :key="step.id"
                  class="process-step"
                >
                  <summary>
                    <span class="process-status" :class="step.phase">
                      <el-icon v-if="step.phase === 'start'" class="process-loading"><Loading /></el-icon>
                      <span v-else-if="step.phase === 'error'">×</span>
                      <span v-else>✓</span>
                    </span>
                    <span class="process-title">{{ step.title }}</span>
                    <span v-if="step.duration_ms" class="process-duration">
                      {{ formatDuration(step.duration_ms) }}
                    </span>
                  </summary>
                  <div class="process-detail">
                    <div v-if="step.input !== undefined" class="process-detail-block">
                      <span class="process-detail-label">输入</span>
                      <pre>{{ formatProcessData(step.input) }}</pre>
                    </div>
                    <div v-if="step.output !== undefined" class="process-detail-block">
                      <span class="process-detail-label">结果</span>
                      <pre>{{ formatProcessData(step.output) }}</pre>
                    </div>
                  </div>
                </details>
              </div>
              <div class="message-bubble-wrapper">
                <img
                  v-if="msg.image_url"
                  :src="msg.image_url"
                  alt="用户上传图片"
                  class="message-image"
                />
                <div
                  v-if="msg.attachment_type === 'document' && msg.attachment_name"
                  class="message-document"
                >
                  <el-icon><Document /></el-icon>
                  <span>{{ msg.attachment_name }}</span>
                </div>
                <div
                  class="message-bubble"
                  v-html="msg.role === 'assistant' ? renderAssistantMarkdown(msg.content) : renderMarkdown(msg.content)"
                ></div>
                <el-button 
                  v-if="msg.role === 'user'" 
                  size="small" 
                  type="primary" 
                  link 
                  class="repeat-button"
                  @click.stop="handleRepeatMessage(msg)"
                >
                  <el-icon><Refresh /></el-icon>
                </el-button>
              </div>
            </div>
          </div>

          <div v-if="isTyping" class="message-item assistant">
            <div class="message-avatar">
              <el-avatar :size="40" class="bot-avatar"><el-icon><Service /></el-icon></el-avatar>
            </div>
            <div class="message-content">
              <div class="message-header"><span class="message-role">问答助手</span></div>
              <div v-if="currentProcessSteps.length" class="process-list streaming-process-list">
                <details
                  v-for="step in currentProcessSteps"
                  :key="step.id"
                  class="process-step"
                  :open="step.phase === 'start'"
                >
                  <summary>
                    <span class="process-status" :class="step.phase">
                      <el-icon v-if="step.phase === 'start'" class="process-loading"><Loading /></el-icon>
                      <span v-else-if="step.phase === 'error'">×</span>
                      <span v-else>✓</span>
                    </span>
                    <span class="process-title">{{ step.title }}</span>
                    <span v-if="step.duration_ms" class="process-duration">
                      {{ formatDuration(step.duration_ms) }}
                    </span>
                  </summary>
                  <div class="process-detail">
                    <div v-if="step.input !== undefined" class="process-detail-block">
                      <span class="process-detail-label">输入</span>
                      <pre>{{ formatProcessData(step.input) }}</pre>
                    </div>
                    <div v-if="step.output !== undefined" class="process-detail-block">
                      <span class="process-detail-label">结果</span>
                      <pre>{{ formatProcessData(step.output) }}</pre>
                    </div>
                  </div>
                </details>
              </div>
              <div class="message-bubble">
                <div
                  v-if="streamContent"
                  class="stream-markdown"
                  v-html="renderedStreamContent"
                ></div>
                <span v-else-if="!currentProcessSteps.length" class="thinking-text">正在思考中</span>
                <span v-if="streamContent" class="typing-cursor">|</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="input-container">
        <div v-if="selectedMcpName || activeBaseName" class="active-tool-strip">
          <span v-if="activeBaseName" class="active-tool-chip"><el-icon><Collection /></el-icon>{{ activeBaseName }}</span>
          <span v-if="selectedMcpName" class="active-tool-chip mcp-chip"><el-icon><Connection /></el-icon>{{ selectedMcpName }}</span>
          <el-button link :icon="Close" @click="clearToolSelection">清除选择</el-button>
        </div>
        <div v-if="selectedAttachment" class="selected-attachment-preview">
          <img
            v-if="selectedImageDataUrl"
            :src="selectedImageDataUrl"
            :alt="selectedAttachmentName || '待分析图片'"
          />
          <div v-else class="document-preview-icon">
            <el-icon><Document /></el-icon>
          </div>
          <div class="selected-attachment-info">
            <span class="selected-attachment-name">{{ selectedAttachmentName }}</span>
            <span class="selected-attachment-hint">
              {{ selectedImageDataUrl ? '图片将由 DeepSeek 多模态模型分析' : '文档将解析正文后交给 DeepSeek 分析' }}
            </span>
          </div>
          <el-button
            :icon="Close"
            circle
            text
            class="remove-attachment-btn"
            @click="clearSelectedAttachment"
          />
        </div>
        <input
          ref="attachmentInputRef"
          type="file"
          accept="image/png,image/jpeg,image/webp,.txt,.md,.pdf,.csv,.docx"
          class="hidden-attachment-input"
          @change="handleAttachmentChange"
        />
        <div v-if="commandPaletteOpen" class="command-palette">
          <div class="palette-header">
            <span>{{ paletteView === 'root' ? '选择工具' : paletteView === 'knowledge' ? '选择知识库' : '选择 MCP 服务' }}</span>
            <el-button v-if="paletteView !== 'root'" link @click="paletteView = 'root'">返回</el-button>
          </div>
          <template v-if="paletteView === 'root'">
            <button v-if="paletteActionVisible('new')" class="palette-item" type="button" @click="runPaletteAction('new')"><el-icon><Plus /></el-icon><span><b>新对话</b><small>开始一个新的会话</small></span></button>
            <button v-if="paletteActionVisible('attachment')" class="palette-item" type="button" @click="runPaletteAction('attachment')"><el-icon><UploadFilled /></el-icon><span><b>上传附件</b><small>分析图片或文档</small></span></button>
            <button v-if="paletteActionVisible('knowledge')" class="palette-item" type="button" @click="paletteView = 'knowledge'"><el-icon><Collection /></el-icon><span><b>知识库</b><small>{{ activeBaseName || '选择本次对话使用的知识库' }}</small></span><el-icon class="palette-arrow"><ArrowRight /></el-icon></button>
            <button v-if="paletteActionVisible('mcp')" class="palette-item" type="button" @click="paletteView = 'mcp'"><el-icon><Connection /></el-icon><span><b>MCP</b><small>{{ selectedMcpName || (mcpServers.length ? '选择已配置的 MCP 服务' : '暂无已启用的 MCP') }}</small></span><el-icon class="palette-arrow"><ArrowRight /></el-icon></button>
            <div v-if="!hasVisiblePaletteAction" class="palette-empty">没有匹配的命令</div>
          </template>
          <template v-else-if="paletteView === 'knowledge'">
            <button v-for="base in filteredBases" :key="base.id" class="palette-item palette-choice" :class="{ selected: activeBaseId === base.id }" type="button" @click="selectBaseFromPalette(base.id)"><el-icon><Collection /></el-icon><span>{{ base.name }}</span><el-icon v-if="activeBaseId === base.id" class="choice-check"><Check /></el-icon></button>
            <div v-if="!filteredBases.length" class="palette-empty">暂无匹配的知识库</div>
          </template>
          <template v-else>
            <button v-for="server in filteredMcpServers" :key="server.id" class="palette-item palette-choice" :class="{ selected: selectedMcpId === server.id }" type="button" @click="selectMcpFromPalette(server)"><el-icon><Connection /></el-icon><span>{{ server.name }}<small>{{ server.transport === 'stdio' ? '本地命令' : '云端 HTTP' }}</small></span><el-icon v-if="selectedMcpId === server.id" class="choice-check"><Check /></el-icon></button>
            <div v-if="!filteredMcpServers.length" class="palette-empty">暂无匹配的 MCP 服务</div>
          </template>
        </div>
        <div class="input-box-shadow">
          <el-button
            :icon="Plus"
            circle
            class="attachment-btn"
            :disabled="isTyping"
            title="打开工具面板"
            @click="toggleCommandPalette"
          />
          <el-input
            v-model="inputMessage"
            type="textarea"
            :rows="1"
            :autosize="{ minRows: 1, maxRows: 4 }"
            placeholder="输入您的问题，按 Enter 发送..."
            resize="none"
            class="custom-input"
            @input="handleInput"
            @keydown.esc="closeCommandPalette"
            @keydown.enter.exact.prevent="handleSend"
          />
          <el-button
            type="primary"
            :icon="Promotion"
            circle
            class="send-btn"
            :disabled="(!inputMessage.trim() && !selectedAttachment) || isTyping || isSwitchingBase"
            @click="handleSend"
          />
          <el-button
            type="danger"
            :icon="Delete"
            circle
            class="clear-btn"
            @click="handleClearSession"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, ChatLineRound, Delete, Service, Promotion, Document, Loading, Refresh, Close, UploadFilled, Collection, Connection, ArrowRight, Check } from '@element-plus/icons-vue'
import { marked } from 'marked'
import { useChatStore } from '@/stores/chat'
import { useUserStore } from '@/stores/user'
import { sendMessageStream, sendAttachmentMessageStream } from '@/api/chat'
import { getKnowledgeBases, type KnowledgeBase } from '@/api/knowledge'
import { listAvailableMcpServers, type McpServer } from '@/api/mcp'
import type { ChatMessage, ProcessStep } from '@/types/chat'

const chatStore = useChatStore()
const userStore = useUserStore()
const bases = ref<KnowledgeBase[]>([])
const selectedBaseId = ref('default')
const isSwitchingBase = ref(false)
const activeBaseId = computed(() => chatStore.currentSession?.knowledge_base_id || selectedBaseId.value)
const activeBaseName = computed(() => bases.value.find(base => base.id === activeBaseId.value)?.name || '')
const mcpServers = ref<McpServer[]>([])
const selectedMcpId = ref('')
const selectedMcpName = computed(() => mcpServers.value.find(server => server.id === selectedMcpId.value)?.name || '')
const commandPaletteOpen = ref(false)
const paletteView = ref<'root' | 'knowledge' | 'mcp'>('root')
const paletteQuery = computed(() => inputMessage.value.trimStart().replace(/^\/\s*/, '').trim().toLowerCase())
const filteredBases = computed(() => {
  const query = paletteQuery.value
  return query ? bases.value.filter(base => base.name.toLowerCase().includes(query)) : bases.value
})
const filteredMcpServers = computed(() => {
  const query = paletteQuery.value
  return query ? mcpServers.value.filter(server => server.name.toLowerCase().includes(query)) : mcpServers.value
})
const paletteKeywords: Record<string, string> = {
  new: '新对话 新建 对话 new',
  attachment: '上传附件 附件 文件 图片 upload attach',
  knowledge: '知识库 knowledge base',
  mcp: 'mcp 服务 工具'
}
const hasVisiblePaletteAction = computed(() => ['new', 'attachment', 'knowledge', 'mcp'].some(paletteActionVisible))

function paletteActionVisible(action: string): boolean {
  const query = paletteQuery.value
  return !query || paletteKeywords[action]?.includes(query) || action.includes(query)
}

watch(() => chatStore.currentSession?.knowledge_base_id, baseId => {
  if (baseId) selectedBaseId.value = baseId
})

async function handleChangeBase(baseId: string) {
  if (chatStore.currentSession?.knowledge_base_id === baseId) return
  isSwitchingBase.value = true
  try {
    const sessionId = await chatStore.newSession(undefined, baseId)
    if (!sessionId) {
      selectedBaseId.value = chatStore.currentSession?.knowledge_base_id || 'default'
      ElMessage.error('切换知识库失败')
      return
    }
    clearSelectedAttachment()
    sessionMessagesCache.value.set(sessionId, [])
  } finally {
    isSwitchingBase.value = false
  }
}

function toggleCommandPalette() {
  commandPaletteOpen.value = !commandPaletteOpen.value
  paletteView.value = 'root'
}

function closeCommandPalette() {
  commandPaletteOpen.value = false
  paletteView.value = 'root'
}

function handleInput() {
  const value = inputMessage.value.trimStart()
  if (value === '/' || value.startsWith('/')) {
    commandPaletteOpen.value = true
    paletteView.value = 'root'
  } else if (!value) {
    commandPaletteOpen.value = false
  }
}

function runPaletteAction(action: 'new' | 'attachment') {
  commandPaletteOpen.value = false
  inputMessage.value = inputMessage.value.replace(/^\s*\/\s*/, '')
  if (action === 'new') void handleNewChat()
  else triggerAttachmentSelect()
}

async function selectBaseFromPalette(baseId: string) {
  commandPaletteOpen.value = false
  inputMessage.value = inputMessage.value.replace(/^\s*\/\s*/, '')
  if (activeBaseId.value !== baseId) await handleChangeBase(baseId)
}

function selectMcpFromPalette(server: McpServer) {
  selectedMcpId.value = selectedMcpId.value === server.id ? '' : server.id
  commandPaletteOpen.value = false
  inputMessage.value = inputMessage.value.replace(/^\s*\/\s*/, '')
}

function clearToolSelection() {
  selectedMcpId.value = ''
}

const messagesRef = ref<HTMLElement>()
const inputMessage = ref('')
const attachmentInputRef = ref<HTMLInputElement>()
const selectedAttachment = ref<File | null>(null)
const selectedImageDataUrl = ref('')
const selectedAttachmentName = ref('')
const isDraggingFile = ref(false)
const dragDepth = ref(0)

const sessionMessagesCache = ref<Map<string, ChatMessage[]>>(new Map())

// 每个会话的流式内容 Map<sessionId, streamContent>
const sessionStreamContent = ref<Map<string, string>>(new Map())

// 每个会话当前一次回复的工具/检索过程
const sessionProcessSteps = ref<Map<string, ProcessStep[]>>(new Map())

// 正在响应的会话ID集合
const respondingSessionIds = ref<Set<string>>(new Set())

// 当前会话的消息列表（计算属性）
const messages = computed(() => {
  const sessionId = chatStore.currentSessionId
  if (!sessionId) return []
  return sessionMessagesCache.value.get(sessionId) || []
})

// 当前会话的流式内容（计算属性）
const streamContent = computed(() => {
  const sessionId = chatStore.currentSessionId
  if (!sessionId) return ''
  return sessionStreamContent.value.get(sessionId) || ''
})

const currentProcessSteps = computed(() => {
  const sessionId = chatStore.currentSessionId
  if (!sessionId) return []
  return sessionProcessSteps.value.get(sessionId) || []
})

// 流式 Markdown 最多每个浏览器绘制帧解析一次，避免逐 token 重复解析整段文本。
const renderedStreamContent = ref('')
let streamMarkdownFrame = 0

watch(
  streamContent,
  (content) => {
    if (streamMarkdownFrame) {
      cancelAnimationFrame(streamMarkdownFrame)
    }

    streamMarkdownFrame = requestAnimationFrame(() => {
      renderedStreamContent.value = renderAssistantMarkdown(content)
      streamMarkdownFrame = 0
    })
  },
  { immediate: true }
)

// 当前会话是否正在输入（计算属性）
const isTyping = computed(() => {
  const sessionId = chatStore.currentSessionId
  if (!sessionId) return false
  return respondingSessionIds.value.has(sessionId)
})

// 快捷问题
const quickQuestions = [
  '系统里现在有多少个知识库文档？'
]

// 渲染 Markdown
function renderMarkdown(content: string): string {
  if (!content) return ''
  return marked.parse(content) as string
}

/**
 * 助手 Markdown 的阅读排版增强：
 * 1. 正文首行缩进由 CSS 统一处理；
 * 2. 对 `- **标签：**说明` 这类列表，将冒号后的说明包成独立块，
 *    使换行后的正文整体向右缩进，避免和标签挤在同一层级。
 */
function renderAssistantMarkdown(content: string): string {
  if (!content) return ''

  const template = document.createElement('template')
  template.innerHTML = marked.parse(content) as string

  template.content.querySelectorAll('li').forEach((li) => {
    let container: HTMLElement = li
    let label: HTMLElement | null = null

    if (li.firstElementChild?.tagName === 'STRONG') {
      label = li.firstElementChild as HTMLElement
    } else if (li.firstElementChild?.tagName === 'P') {
      const paragraph = li.firstElementChild as HTMLElement
      if (paragraph.firstElementChild?.tagName === 'STRONG') {
        container = paragraph
        label = paragraph.firstElementChild as HTMLElement
      }
    }

    if (!label || !/[：:]$/.test((label.textContent || '').trim())) return

    const detail = document.createElement('span')
    detail.className = 'assistant-list-detail'

    let node = label.nextSibling
    while (node) {
      const next = node.nextSibling
      detail.appendChild(node)
      node = next
    }

    if (!(detail.textContent || '').trim()) return

    container.appendChild(detail)
    li.classList.add('assistant-labeled-item')
  })

  return template.innerHTML
}

function formatProcessData(value: any): string {
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value ?? '')
  }
}

function formatDuration(durationMs?: number | null): string {
  if (!durationMs) return ''
  if (durationMs < 1000) return `${durationMs}ms`
  return `${(durationMs / 1000).toFixed(durationMs >= 10_000 ? 0 : 1)}s`
}

function upsertProcessStep(sessionId: string, incoming: ProcessStep) {
  const steps = [...(sessionProcessSteps.value.get(sessionId) || [])]
  const index = steps.findIndex(step => step.id === incoming.id)
  if (index >= 0) {
    steps[index] = { ...steps[index], ...incoming }
  } else {
    steps.push({ ...incoming })
  }
  sessionProcessSteps.value.set(sessionId, steps)
}

function migrateProcessSteps(oldSessionId: string, newSessionId: string) {
  if (oldSessionId === newSessionId) return
  const steps = sessionProcessSteps.value.get(oldSessionId)
  if (steps?.length) {
    sessionProcessSteps.value.set(newSessionId, steps)
    sessionProcessSteps.value.delete(oldSessionId)
  }
}

// 格式化时间
function formatTime(time?: string): string {
  if (!time) return ''
  const date = new Date(time)
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

// 滚动到底部
function scrollToBottom() {
  nextTick(() => {
    if (messagesRef.value) {
      messagesRef.value.scrollTop = messagesRef.value.scrollHeight
    }
  })
}

const allowedImageTypes = new Set(['image/png', 'image/jpeg', 'image/webp'])
const allowedDocumentExtensions = new Set(['txt', 'md', 'pdf', 'csv', 'docx'])

function triggerAttachmentSelect() {
  attachmentInputRef.value?.click()
}

function clearSelectedAttachment() {
  selectedAttachment.value = null
  selectedImageDataUrl.value = ''
  selectedAttachmentName.value = ''
  if (attachmentInputRef.value) {
    attachmentInputRef.value.value = ''
  }
}

function getFileExtension(file: File): string {
  const name = file.name.toLowerCase()
  return name.includes('.') ? name.split('.').pop() || '' : ''
}

function isImageAttachment(file: File): boolean {
  return allowedImageTypes.has(file.type) || ['png', 'jpg', 'jpeg', 'webp'].includes(getFileExtension(file))
}

function selectAttachment(file: File) {
  const isImage = isImageAttachment(file)
  const extension = getFileExtension(file)
  if (!isImage && !allowedDocumentExtensions.has(extension)) {
    ElMessage.warning('仅支持 PNG、JPEG、WEBP、TXT、MD、PDF、CSV、DOCX')
    return
  }

  if (file.size > 10 * 1024 * 1024) {
    ElMessage.warning('附件大小不能超过 10MB')
    return
  }

  selectedAttachment.value = file
  selectedAttachmentName.value = file.name
  selectedImageDataUrl.value = ''

  if (!isImage) return

  const reader = new FileReader()
  reader.onload = () => {
    selectedImageDataUrl.value = String(reader.result || '')
  }
  reader.onerror = () => {
    ElMessage.error('图片读取失败')
    clearSelectedAttachment()
  }
  reader.readAsDataURL(file)
}

function handleAttachmentChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) selectAttachment(file)
}

function handleDragEnter() {
  dragDepth.value += 1
  isDraggingFile.value = true
}

function handleDragLeave() {
  dragDepth.value = Math.max(0, dragDepth.value - 1)
  if (dragDepth.value === 0) isDraggingFile.value = false
}

function handleDrop(event: DragEvent) {
  dragDepth.value = 0
  isDraggingFile.value = false
  const file = event.dataTransfer?.files?.[0]
  if (file) selectAttachment(file)
}

// 获取或初始化会话消息
function getOrInitSessionMessages(sessionId: string): ChatMessage[] {
  if (!sessionMessagesCache.value.has(sessionId)) {
    sessionMessagesCache.value.set(sessionId, [])
  }
  return sessionMessagesCache.value.get(sessionId)!
}

// 创建新对话
async function handleNewChat() {
  if (isSwitchingBase.value) return
  isSwitchingBase.value = true
  try {
    const sessionId = await chatStore.newSession(undefined, selectedBaseId.value)
    if (sessionId) {
      clearSelectedAttachment()
      sessionMessagesCache.value.set(sessionId, [])
    } else ElMessage.error('创建对话失败')
  } finally {
    isSwitchingBase.value = false
  }
}

// 选择会话
async function handleSelectSession(sessionId: string) {
  if (isSwitchingBase.value) return
  // 如果切换到同一个会话，不做处理
  if (sessionId === chatStore.currentSessionId) return
  
  isSwitchingBase.value = true
  try {
    const loaded = await chatStore.loadSession(sessionId)
    if (!loaded) {
      ElMessage.error('加载对话失败')
      return
    }
    selectedBaseId.value = chatStore.sessions.find(item => item.session_id === sessionId)?.knowledge_base_id || 'default'
    if (!sessionMessagesCache.value.has(sessionId)) sessionMessagesCache.value.set(sessionId, [...loaded])
    scrollToBottom()
  } finally {
    isSwitchingBase.value = false
  }
}

// 删除会话
async function handleDeleteSession(sessionId: string) {
  if (isSwitchingBase.value) return
  if (respondingSessionIds.value.has(sessionId)) {
    ElMessage.warning('请等待该对话回复完成后再删除')
    return
  }
  let ownsNavigation = false
  try {
    await ElMessageBox.confirm('确定要删除这个对话吗？', '提示', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    
    if (isSwitchingBase.value || respondingSessionIds.value.has(sessionId)) return
    isSwitchingBase.value = true
    ownsNavigation = true
    const removed = await chatStore.removeSession(sessionId)
    if (!removed) {
      ElMessage.error('删除对话失败')
      return
    }
    sessionMessagesCache.value.delete(sessionId)
    sessionStreamContent.value.delete(sessionId)
    sessionProcessSteps.value.delete(sessionId)
    respondingSessionIds.value.delete(sessionId)
    selectedBaseId.value = chatStore.currentSession?.knowledge_base_id || selectedBaseId.value
    if (chatStore.currentSessionId && !sessionMessagesCache.value.has(chatStore.currentSessionId)) {
      const loaded = await chatStore.loadSession(chatStore.currentSessionId)
      if (loaded) sessionMessagesCache.value.set(chatStore.currentSessionId, [...loaded])
    }
    ElMessage.success('删除成功')
  } catch {
    // 取消删除
  } finally {
    if (ownsNavigation) isSwitchingBase.value = false
  }
}

// 发送快捷问题
function sendQuickQuestion(question: string) {
  inputMessage.value = question
  handleSend()
}

// 重复发送消息
async function handleRepeatMessage(msg: ChatMessage) {
  if (isSwitchingBase.value) return
  if (msg.attachment_type === 'document') {
    ElMessage.warning('文档附件不会保存在聊天历史中，请重新上传该文件后再分析')
    return
  }
  const message = msg.content.trim()
  if (!message) return
  
  // 获取当前会话ID，如果没有则需要创建
  let targetSessionId = chatStore.currentSessionId
  const targetBaseId = activeBaseId.value
  
  // 如果当前会话正在响应，不允许发送新消息
  if (targetSessionId && respondingSessionIds.value.has(targetSessionId)) {
    ElMessage.warning('请等待当前回复完成')
    return
  }

  try {
    // 初始化目标会话的消息列表（确保缓存存在）
    getOrInitSessionMessages(targetSessionId || 'temp')
    respondingSessionIds.value.add(targetSessionId || 'temp')
    
    // 流式接收响应，直接使用原消息内容
    await sendMessageStream(message, targetSessionId || undefined, {
      onContent: (char) => {
        // 获取实际的会话ID（可能在 onSessionId 中更新）
        const actualSessionId = targetSessionId || 'temp'
        
        // 更新该会话的流式内容
        const currentContent = sessionStreamContent.value.get(actualSessionId) || ''
        sessionStreamContent.value.set(actualSessionId, currentContent + char)
        
        // 只有当前显示的会话才滚动
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onProcess: (step) => {
        const actualSessionId = targetSessionId || 'temp'
        upsertProcessStep(actualSessionId, step)
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onDone: () => {
        const actualSessionId = targetSessionId || 'temp'
        const finalContent = sessionStreamContent.value.get(actualSessionId) || ''
        const processSteps = [...(sessionProcessSteps.value.get(actualSessionId) || [])]
        
        // 获取该会话的消息列表
        const sessionMessages = sessionMessagesCache.value.get(actualSessionId)
        if (sessionMessages) {
          const assistantMessage: ChatMessage = {
            role: 'assistant',
            content: finalContent,
            process_steps: processSteps,
            created_at: new Date().toISOString()
          }
          sessionMessages.push(assistantMessage)
        }
        
        // 清理状态
        sessionStreamContent.value.delete(actualSessionId)
        sessionProcessSteps.value.delete(actualSessionId)
        respondingSessionIds.value.delete(actualSessionId)
        
        // 刷新会话列表以获取更新后的标题
        chatStore.fetchSessions()

        // 只有当前显示的会话才滚动
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onSessionId: (sessionId) => {
        // 更新目标会话ID
        const oldSessionId = targetSessionId || 'temp'
        targetSessionId = sessionId
        migrateProcessSteps(oldSessionId, sessionId)
        
        // 如果之前是临时会话，需要迁移数据
        if (oldSessionId === 'temp' || oldSessionId !== sessionId) {
          // 迁移流式内容
          const oldContent = sessionStreamContent.value.get(oldSessionId)
          if (oldContent) {
            sessionStreamContent.value.set(sessionId, oldContent)
            sessionStreamContent.value.delete(oldSessionId)
          }
          
          // 迁移响应状态
          if (respondingSessionIds.value.has(oldSessionId)) {
            respondingSessionIds.value.delete(oldSessionId)
          }
        }
        
        // 标记该会话正在响应
        respondingSessionIds.value.add(sessionId)
        
        // 更新 store 中的会话ID 并刷新会话列表（获取更新后的标题）
        if (!chatStore.currentSessionId) {
          chatStore.setSessionId(sessionId)
        }
        // 刷新会话列表以获取新标题
        chatStore.fetchSessions()
      },
      onError: (error) => {
        console.error('发送消息失败:', error)
        
        const actualSessionId = targetSessionId || 'temp'
        
        // 获取该会话的消息列表
        const sessionMessages = sessionMessagesCache.value.get(actualSessionId)
        if (sessionMessages) {
          const errorMessage: ChatMessage = {
            role: 'assistant',
            content: error.message || '抱歉，发送消息时出现错误，请稍后重试。',
            created_at: new Date().toISOString()
          }
          sessionMessages.push(errorMessage)
        }
        
        // 清理状态
        sessionStreamContent.value.delete(actualSessionId)
        sessionProcessSteps.value.delete(actualSessionId)
        respondingSessionIds.value.delete(actualSessionId)
        
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      }
    }, 'hybrid', msg.image_url, targetBaseId, selectedMcpId.value || undefined)
  } catch (error: any) {
    console.error('发送消息失败:', error)
    
    const actualSessionId = targetSessionId || 'temp'
    sessionStreamContent.value.delete(actualSessionId)
    respondingSessionIds.value.delete(actualSessionId)
  }
}

// 发送消息
async function handleSend() {
  if (isSwitchingBase.value) return
  if (commandPaletteOpen.value && inputMessage.value.trimStart().startsWith('/') && hasVisiblePaletteAction.value) return
  const attachment = selectedAttachment.value || undefined
  const imageDataUrl = selectedImageDataUrl.value || undefined
  const attachmentName = selectedAttachmentName.value || undefined
  const attachmentType = attachment
    ? (isImageAttachment(attachment) ? 'image' : 'document')
    : undefined
  const message = inputMessage.value.trim() || (
    attachment
      ? (attachmentType === 'image' ? '请分析这张图片' : '请分析这个文件')
      : ''
  )
  if (!message) return
  
  // 获取当前会话ID，如果没有则需要创建
  let targetSessionId = chatStore.currentSessionId
  const targetBaseId = activeBaseId.value
  
  // 如果当前会话正在响应，不允许发送新消息
  if (targetSessionId && respondingSessionIds.value.has(targetSessionId)) {
    ElMessage.warning('请等待当前回复完成')
    return
  }

  inputMessage.value = ''
  clearSelectedAttachment()
  
  // 获取目标会话的消息列表
  const targetMessages = getOrInitSessionMessages(targetSessionId || 'temp')

  // 添加用户消息
  const userMessage: ChatMessage = {
    role: 'user',
    content: message,
    image_url: imageDataUrl,
    attachment_name: attachmentName,
    attachment_type: attachmentType,
    created_at: new Date().toISOString()
  }
  targetMessages.push(userMessage)
  respondingSessionIds.value.add(targetSessionId || 'temp')
  scrollToBottom()

  try {
    const sendCurrentMessage = attachment
      ? (callbacks: Parameters<typeof sendAttachmentMessageStream>[3]) => sendAttachmentMessageStream(
          attachment,
          message,
          targetSessionId || undefined,
          callbacks,
          'hybrid',
          targetBaseId,
          selectedMcpId.value || undefined
        )
      : (callbacks: Parameters<typeof sendMessageStream>[2]) => sendMessageStream(
          message,
          targetSessionId || undefined,
          callbacks,
          'hybrid',
          imageDataUrl,
          targetBaseId,
          selectedMcpId.value || undefined
        )

    // 流式接收响应
    await sendCurrentMessage({
      onContent: (char) => {
        // 获取实际的会话ID（可能在 onSessionId 中更新）
        const actualSessionId = targetSessionId || 'temp'
        
        // 更新该会话的流式内容
        const currentContent = sessionStreamContent.value.get(actualSessionId) || ''
        sessionStreamContent.value.set(actualSessionId, currentContent + char)
        
        // 只有当前显示的会话才滚动
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onProcess: (step) => {
        const actualSessionId = targetSessionId || 'temp'
        upsertProcessStep(actualSessionId, step)
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onDone: () => {
        const actualSessionId = targetSessionId || 'temp'
        const finalContent = sessionStreamContent.value.get(actualSessionId) || ''
        const processSteps = [...(sessionProcessSteps.value.get(actualSessionId) || [])]
        
        // 获取该会话的消息列表
        const sessionMessages = sessionMessagesCache.value.get(actualSessionId)
        if (sessionMessages) {
          const assistantMessage: ChatMessage = {
            role: 'assistant',
            content: finalContent,
            process_steps: processSteps,
            created_at: new Date().toISOString()
          }
          sessionMessages.push(assistantMessage)
        }
        
        // 清理状态
        sessionStreamContent.value.delete(actualSessionId)
        sessionProcessSteps.value.delete(actualSessionId)
        respondingSessionIds.value.delete(actualSessionId)
        
        // 刷新会话列表以获取更新后的标题
        chatStore.fetchSessions()

        // 只有当前显示的会话才滚动
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      },
      onSessionId: (sessionId) => {
        // 更新目标会话ID
        const oldSessionId = targetSessionId || 'temp'
        targetSessionId = sessionId
        migrateProcessSteps(oldSessionId, sessionId)
        
        // 如果之前是临时会话，需要迁移数据
        if (oldSessionId === 'temp' || oldSessionId !== sessionId) {
          // 迁移消息
          const oldMessages = sessionMessagesCache.value.get(oldSessionId)
          if (oldMessages) {
            sessionMessagesCache.value.set(sessionId, oldMessages)
            sessionMessagesCache.value.delete(oldSessionId)
          }
          
          // 迁移流式内容
          const oldContent = sessionStreamContent.value.get(oldSessionId)
          if (oldContent) {
            sessionStreamContent.value.set(sessionId, oldContent)
            sessionStreamContent.value.delete(oldSessionId)
          }
          
          // 迁移响应状态
          if (respondingSessionIds.value.has(oldSessionId)) {
            respondingSessionIds.value.delete(oldSessionId)
          }
        }
        
        // 标记该会话正在响应
        respondingSessionIds.value.add(sessionId)
        
        // 更新 store 中的会话ID 并刷新会话列表（获取更新后的标题）
        if (!chatStore.currentSessionId) {
          chatStore.setSessionId(sessionId)
        }
        // 刷新会话列表以获取新标题
        chatStore.fetchSessions()
      },
      onError: (error) => {
        console.error('发送消息失败:', error)
        
        const actualSessionId = targetSessionId || 'temp'
        
        // 获取该会话的消息列表
        const sessionMessages = sessionMessagesCache.value.get(actualSessionId)
        if (sessionMessages) {
          const errorMessage: ChatMessage = {
            role: 'assistant',
            content: error.message || '抱歉，发送消息时出现错误，请稍后重试。',
            created_at: new Date().toISOString()
          }
          sessionMessages.push(errorMessage)
        }
        
        // 清理状态
        sessionStreamContent.value.delete(actualSessionId)
        sessionProcessSteps.value.delete(actualSessionId)
        respondingSessionIds.value.delete(actualSessionId)
        
        if (actualSessionId === chatStore.currentSessionId) {
          scrollToBottom()
        }
      }
    })
  } catch (error: any) {
    console.error('发送消息失败:', error)
    
    const actualSessionId = targetSessionId || 'temp'
    sessionStreamContent.value.delete(actualSessionId)
    respondingSessionIds.value.delete(actualSessionId)
  }
}

// 监听消息变化
watch(messages, () => {
  scrollToBottom()
}, { deep: true })

// 清空所有会话
async function handleClearAllSessions() {
  if (isSwitchingBase.value) return
  if (respondingSessionIds.value.size) {
    ElMessage.warning('请等待回复完成后再清空对话')
    return
  }
  let ownsNavigation = false
  try {
    await ElMessageBox.confirm('确定要删除所有对话记录吗？此操作不可恢复！', '清空所有对话', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    })
    if (isSwitchingBase.value || respondingSessionIds.value.size) return
    isSwitchingBase.value = true
    ownsNavigation = true
    const baseId = selectedBaseId.value
    // 逐个删除所有会话
    const allIds = chatStore.sessions.map(s => s.session_id)
    for (const id of allIds) {
      if (!await chatStore.removeSession(id)) {
        ElMessage.error('部分对话删除失败')
        return
      }
      sessionMessagesCache.value.delete(id)
      sessionStreamContent.value.delete(id)
      sessionProcessSteps.value.delete(id)
    }
    // 创建新会话
    await chatStore.newSession(undefined, baseId)
    const newId = chatStore.currentSessionId
    if (newId) sessionMessagesCache.value.set(newId, [])
    ElMessage.success('已清空所有对话')
  } catch {
    // 用户取消
  } finally {
    if (ownsNavigation) isSwitchingBase.value = false
  }
}

// 清空当前会话
async function handleClearSession() {
  if (isSwitchingBase.value) return
  if (isTyping.value) {
    ElMessage.warning('请等待回复完成后再清空对话')
    return
  }
  let ownsNavigation = false
  try {
    await ElMessageBox.confirm('确定要清空当前对话吗？此操作不可恢复！', '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'error'
    })
    
    if (isSwitchingBase.value || isTyping.value) return
    isSwitchingBase.value = true
    ownsNavigation = true
    const baseId = selectedBaseId.value
    const currentSessionId = chatStore.currentSessionId
    if (currentSessionId) {
      if (!await chatStore.removeSession(currentSessionId)) {
        ElMessage.error('清空对话失败')
        return
      }
      // 清理缓存
      sessionMessagesCache.value.delete(currentSessionId)
      sessionStreamContent.value.delete(currentSessionId)
      sessionProcessSteps.value.delete(currentSessionId)
      respondingSessionIds.value.delete(currentSessionId)
      
      // 创建新会话
      await chatStore.newSession(undefined, baseId)
      const newSessionId = chatStore.currentSessionId
      if (newSessionId) {
        sessionMessagesCache.value.set(newSessionId, [])
      }
      
      ElMessage.success('会话已清空')
    }
  } catch {
    // 取消操作
  } finally {
    if (ownsNavigation) isSwitchingBase.value = false
  }
}

// 初始化
onMounted(async () => {
  const [knowledgeResult, mcpResult] = await Promise.allSettled([getKnowledgeBases(), listAvailableMcpServers()])
  if (knowledgeResult.status === 'fulfilled') bases.value = knowledgeResult.value.data || []
  else bases.value = [{ id: 'default', name: '默认知识库' }]
  if (mcpResult.status === 'fulfilled') mcpServers.value = (mcpResult.value.data || []).filter(server => server.enabled)
  await chatStore.fetchSessions()
  
  if (chatStore.sessions.length === 0) {
    await chatStore.newSession(undefined, selectedBaseId.value)
    const sessionId = chatStore.currentSessionId
    if (sessionId) {
      sessionMessagesCache.value.set(sessionId, [])
    }
  } else if (!chatStore.currentSessionId) {
    await chatStore.loadSession(chatStore.sessions[0].session_id)
    selectedBaseId.value = chatStore.sessions[0].knowledge_base_id || 'default'
    const sessionId = chatStore.currentSessionId
    if (sessionId) {
      sessionMessagesCache.value.set(sessionId, [...chatStore.messages])
    }
  } else {
    // 如果已有当前会话ID，确保加载其消息
    await chatStore.loadSession(chatStore.currentSessionId)
    selectedBaseId.value = chatStore.currentSession?.knowledge_base_id || 'default'
    const sessionId = chatStore.currentSessionId
    if (sessionId) {
      sessionMessagesCache.value.set(sessionId, [...chatStore.messages])
    }
  }
})
</script>

<style lang="scss" scoped>
/* 柔和的阴影变量 */
$card-shadow: var(--box-shadow);
$card-hover-shadow: 0 0px 0px rgba(0, 0, 0, 0.08);
$radius: 12px;

.chat-page {
  display: flex;
  height: 100%;
  background: var(--bg-color-container);
  overflow: hidden;
  transition: background-color 0.3s;
}

/* 侧边栏 */
.chat-sidebar {
  width: 250px;
  position: relative;
  background: transparent;
  border: none;
  border-radius: 0;
  display: flex;
  flex-direction: column;
  padding-right: 0;
  margin-right: 0;
  transition: background-color 0.3s;

  .sidebar-header {
    padding: 15px;
    display: flex;
    flex-direction: row;
    gap: 8px;

    .new-chat-card {
      flex: 1;
      width: auto;
      background: linear-gradient(
        135deg,
        rgba(64, 158, 255, 0.1) 0%,
        rgba(64, 158, 255, 0.02) 100%
      );
      height: 46px;
      border-radius: $radius;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      cursor: pointer;
      box-shadow: none;
      transition: all 0.3s;
      border: 1px solid rgba(64, 158, 255, 0.2);

      .icon-wrapper {
        width: 25px;
        height: 25px;
        background: linear-gradient(135deg, #409eff, #2f7ff6);
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #fff;
        font-size: 14px;
      }

      .text {
        font-weight: 600;
        color: var(--text-color-primary);
        font-size: 15px;
      }

      &:hover {
        transform: translateY(-1px);
        background: linear-gradient(
          135deg,
          rgba(64, 158, 255, 0.16) 0%,
          rgba(64, 158, 255, 0.04) 100%
        );
        border-color: rgba(64, 158, 255, 0.35);
      }
      
      &:active {
        transform: scale(0.98);
      }
    }

    .clear-all-card {
      flex: 0 0 auto;
      width: 50%;
      background: linear-gradient(
        135deg,
        rgba(245, 108, 108, 0.1) 0%,
        rgba(245, 108, 108, 0.02) 100%
      );
      height: 46px;
      border-radius: $radius;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      cursor: pointer;
      transition: all 0.3s;
      border: 1px solid rgba(245, 108, 108, 0.2);

      .icon-wrapper {
        width: 25px;
        height: 25px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #fff;
        font-size: 14px;
      }

      .text {
        font-weight: 600;
        color: var(--text-color-primary);
        font-size: 15px;
      }

      &:hover {
        transform: translateY(-1px);
        background: linear-gradient(
          135deg,
          rgba(245, 108, 108, 0.16) 0%,
          rgba(245, 108, 108, 0.04) 100%
        );
        border-color: rgba(245, 108, 108, 0.35);
      }

      &:active {
        transform: scale(0.98);
      }
    }
  }

  .session-list {
    flex: 1;
    overflow-y: auto;
    padding: 0 12px 12px;

    .session-item {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 12px 16px;
      border-radius: 10px;
      border: 1px solid transparent;
      cursor: pointer;
      transition: all 0.2s;
      margin-bottom: 6px;
      color: var(--text-color-regular);

      &:hover {
        background: var(--bg-color-overlay);
        border-color: var(--border-color-light);
        box-shadow: none;
      }

      &.active {
        background: var(--bg-color-overlay);
        border-color: rgba(64, 158, 255, 0.35);
        color: #409EFF;
        box-shadow: inset 0 0 0 1px rgba(64, 158, 255, 0.1);
        font-weight: 500;
        
        .session-icon { color: #409EFF; }
      }
      
      &.responding {
        .session-title {
          &::after {
            content: '...';
            animation: dots 1.5s infinite;
          }
        }
      }

      .session-icon { 
        font-size: 16px; 
        color: var(--text-color-primary);
      }
      
      .responding-icon {
        animation: spin 1s linear infinite;
        color: #67C23A;
      }
      .session-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
      .session-delete {
        font-size: 14px;
        opacity: 0;
        transition: opacity 0.3s;
        color: var(--text-color-secondary);
        &:hover { color: #F56C6C; }
      }
      
      &:hover .session-delete { opacity: 1; }
    }
  }
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  position: relative;
  background: transparent;
  transition: background-color 0.3s;

  .drag-upload-overlay {
    position: absolute;
    inset: 18px;
    z-index: 20;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    color: #409EFF;
    background: rgba(64, 158, 255, 0.08);
    border: 2px dashed rgba(64, 158, 255, 0.55);
    border-radius: 18px;
    backdrop-filter: blur(4px);
    pointer-events: none;

    strong { font-size: 18px; }
    span { color: var(--text-color-secondary); font-size: 13px; }
  }
}

.chat-header {
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-color-light);
  .chat-header-left { display: flex; align-items: center; gap: 10px; color: var(--text-color-secondary); font-size: 14px; }
  .chat-base-select { width: min(260px, 55vw); }
}

.messages-container {
  flex: 1;
  overflow-y: auto;
  padding: 0px;

  .messages-wrapper {
    max-width: 100%;
    margin: 0;
    padding: 0 16px;
  }
}

/* 欢迎页 */
.welcome-message {
  padding: 40px 20px;

  .welcome-header {
    text-align: center;
    margin-bottom: 40px;
    
    .logo-box {
      width: 64px;
      height: 64px;
      background: linear-gradient(135deg, #409EFF, #00B4DB);
      border-radius: 16px;
      display: flex;
      align-items: center;
      justify-content: center;
      margin: 0 auto 20px;
      box-shadow: 0 10px 20px rgba(64, 158, 255, 0.3);
    }
    
    h2 { font-size: 24px; color: var(--text-color-primary); margin-bottom: 8px; }
    p { color: var(--text-color-secondary); font-size: 14px; }
  }

  .quick-questions-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 20px;

    .quick-card {
      background: var(--bg-color-container);
      border: 1px solid var(--border-color-light);
      border-radius: $radius;
      padding: 20px;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 16px;
      transition: all 0.3s ease;
      box-shadow: 0 2px 8px rgba(0,0,0,0.02);

      &:hover {
        transform: translateY(-3px);
        box-shadow: $card-hover-shadow;
        border-color: #409EFF;
      }

      .card-icon {
        width: 44px;
        height: 44px;
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 20px;
        
        &.icon-style-0 { background: rgba(64, 158, 255, 0.1); color: #409EFF; }
        &.icon-style-1 { background: rgba(103, 194, 58, 0.1); color: #67C23A; }
        &.icon-style-2 { background: rgba(230, 162, 60, 0.1); color: #E6A23C; }
        &.icon-style-3 { background: rgba(245, 108, 108, 0.1); color: #F56C6C; }
      }

      .card-content {
        flex: 1;
        display: flex;
        flex-direction: column;
        
        .card-text { font-size: 14px; color: var(--text-color-primary); font-weight: 500; margin-bottom: 4px; }
        .card-sub { font-size: 12px; color: var(--text-color-secondary); }
      }
    }
  }
}

.message-item {
  display: flex;
  gap: 6px;
  margin-bottom: 30px;

  &.user {
    flex-direction: row-reverse;
    padding-left: 8px;
    
    .message-content { 
      align-items: flex-end; 
      
      .message-bubble { 
        background: var(--chat-bg-assistant); 
        color: var(--chat-text-assistant); 
        border-radius: 16px 16px 16px 16px;
        box-shadow: 0 2px 5px rgba(0,0,0,0.08);
      }
      
      .message-bubble-wrapper {
        align-self: flex-end;
      }
    }
  }

  &.assistant {
    padding-right: 8px;
    
    .message-content {
      align-items: flex-start;
      width: 100%;
      max-width: 88%;

      .message-bubble-wrapper {
        width: 100%;
        display: block;
      }
      
      .message-bubble { 
        width: 100%;
        padding: 4px 0 0;
        background: transparent;
        color: var(--chat-text-assistant);
        border-radius: 0;
        box-shadow: none;

        :deep(p) {
          text-indent: 1.25em;
          line-height: 1.8;
          margin: 0.45em 0 0.7em;
        }

        :deep(li p),
        :deep(blockquote p),
        :deep(td p),
        :deep(th p) {
          text-indent: 0;
        }

        :deep(ul),
        :deep(ol) {
          margin: 0.45em 0 0.8em;
          margin-left: 1.25em;
          padding-left: 1.4em;
        }

        :deep(li) {
          margin: 0.45em 0;
          padding-left: 0.15em;
          line-height: 1.75;
        }

        :deep(table) {
          width: auto;
          max-width: calc(100% - 1.25em);
          margin: 0.45em 0 0.85em 1.25em;
          border-collapse: collapse;
          table-layout: auto;
        }

        :deep(th),
        :deep(td) {
          padding: 0.2em 1.35em 0.2em 0;
          text-align: left;
          vertical-align: top;
          text-indent: 0;
          line-height: 1.7;
          white-space: nowrap;
        }

        :deep(th:last-child),
        :deep(td:last-child) {
          padding-right: 0;
        }

        :deep(.assistant-list-detail) {
          display: block;
          margin-top: 0.2em;
          margin-left: 1.8em;
          text-indent: 0;
          line-height: 1.75;
        }
      }
    }
  }

  .message-avatar {
    flex-shrink: 0;
    .user-avatar { background: var(--user-avatar-bg); color: #fff; }
    .bot-avatar { background: #eebb84; color: #fff; }
  }

  .message-content {
      display: flex;
      flex-direction: column;
      max-width: 75%;

      .message-header {
        display: flex;
        align-items: center;
        gap: 8px;
        margin-bottom: 6px;
        font-size: 12px;
        .message-role { color: var(--text-color-regular); font-weight: 500; }
        .message-time { color: var(--text-color-secondary); }
      }

      .process-list {
        width: 100%;
        margin: 2px 0 10px;
        color: var(--text-color-regular);

        .process-step {
          border-left: 1px solid var(--border-color-light);
          padding-left: 12px;
          margin: 0 0 7px 6px;

          summary {
            position: relative;
            display: flex;
            align-items: center;
            gap: 8px;
            min-height: 28px;
            cursor: pointer;
            list-style: none;
            color: var(--text-color-secondary);
            font-size: 13px;
            user-select: none;

            &::-webkit-details-marker { display: none; }

            &::after {
              content: '›';
              margin-left: 2px;
              color: var(--text-color-placeholder);
              transition: transform 0.18s ease;
            }
          }

          &[open] summary::after {
            transform: rotate(90deg);
          }

          .process-status {
            width: 18px;
            height: 18px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            border-radius: 50%;
            color: #67c23a;
            font-size: 12px;

            &.start { color: #409eff; }
            &.error { color: #f56c6c; }
          }

          .process-loading {
            animation: process-spin 1s linear infinite;
          }

          .process-title {
            min-width: 0;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
          }

          .process-duration {
            margin-left: auto;
            color: var(--text-color-placeholder);
            font-variant-numeric: tabular-nums;
            font-size: 12px;
          }

          .process-detail {
            margin: 5px 0 8px 26px;
            padding: 9px 11px;
            border-radius: 8px;
            background: rgba(127, 127, 127, 0.06);
            font-size: 12px;

            .process-detail-block + .process-detail-block {
              margin-top: 9px;
            }

            .process-detail-label {
              display: block;
              margin-bottom: 4px;
              color: var(--text-color-secondary);
              font-weight: 500;
            }

            pre {
              max-height: 240px;
              margin: 0;
              overflow: auto;
              white-space: pre-wrap;
              overflow-wrap: anywhere;
              color: var(--text-color-regular);
              font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            }
          }
        }
      }

      .message-bubble-wrapper {
        position: relative;
        display: inline-block;

        .message-image {
          display: block;
          max-width: 320px;
          max-height: 260px;
          object-fit: contain;
          border-radius: 12px;
          margin: 0 0 8px auto;
          border: 1px solid var(--border-color-light);
          background: var(--bg-color-container);
        }

        .message-document {
          display: flex;
          align-items: center;
          gap: 8px;
          max-width: 320px;
          padding: 10px 12px;
          margin: 0 0 8px auto;
          border: 1px solid var(--border-color-light);
          border-radius: 12px;
          background: var(--bg-color-container);
          color: var(--text-color-primary);
          font-size: 13px;

          span {
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
          }
        }

        .repeat-button {
          position: absolute;
          bottom: -24px;
          right: 0;
          font-size: 12px;
          padding: 0;
          margin: 0;
          opacity: 0.7;
          
          &:hover {
            opacity: 1;
          }
        }
      }

      .message-bubble {
        padding: 14px 18px;
        line-height: 1.6;
        font-size: 15px;
        transition: background-color 0.3s, color 0.3s;

        :deep(p) { margin: 0; &:not(:last-child) { margin-bottom: 10px; } }
        :deep(a) { color: #409EFF; text-decoration: underline; }
        :deep(pre) {
          background: #282c34;
          color: #abb2bf;
          padding: 12px;
          border-radius: 8px;
          overflow-x: auto;
          margin: 10px 0;
        }
      }
    }
}

@keyframes process-spin {
  to { transform: rotate(360deg); }
}

/* 正在思考中文字 */
.thinking-text {
  color: var(--text-color-secondary);
  font-style: italic;
}

/* 底部输入框 */
.input-container {
  padding: 0px 30px;
  background: var(--bg-color-container);
  position: relative;
  transition: background-color 0.3s;

  .active-tool-strip {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 0 0 8px 4px;
    min-height: 24px;
    color: var(--text-color-secondary);
    font-size: 12px;

    .active-tool-chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 4px 9px;
      border-radius: 999px;
      color: #409eff;
      background: rgba(64, 158, 255, 0.1);
      border: 1px solid rgba(64, 158, 255, 0.2);
    }

    .mcp-chip { color: #9b7bff; background: rgba(155, 123, 255, 0.1); border-color: rgba(155, 123, 255, 0.2); }
    :deep(.el-button) { padding: 2px 4px; font-size: 12px; }
  }

  .command-palette {
    position: absolute;
    z-index: 30;
    left: 30px;
    right: 30px;
    bottom: calc(100% - 1px);
    max-height: min(420px, 55vh);
    overflow-y: auto;
    padding: 8px;
    border: 1px solid var(--border-color-light);
    border-radius: 16px;
    background: var(--bg-color-container);
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.24);

    .palette-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 10px 6px;
      color: var(--text-color-secondary);
      font-size: 12px;
    }

    .palette-item {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 11px 12px;
      border: 0;
      border-radius: 10px;
      color: var(--text-color-primary);
      background: transparent;
      text-align: left;
      cursor: pointer;
      font: inherit;

      &:hover, &.selected { background: var(--bg-color-overlay); }
      > .el-icon:first-child { color: var(--text-color-secondary); font-size: 18px; }
      > span { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
      b { font-size: 14px; font-weight: 500; }
      small { color: var(--text-color-secondary); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .palette-arrow, .choice-check { margin-left: auto; color: #409eff; }
    }

    .palette-choice > span { display: block; }
    .palette-empty { padding: 24px 12px; color: var(--text-color-secondary); text-align: center; font-size: 13px; }
  }

  .hidden-attachment-input {
    display: none;
  }

  .selected-attachment-preview {
    width: fit-content;
    max-width: 420px;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    margin-bottom: 8px;
    border: 1px solid var(--border-color-light);
    border-radius: 14px;
    background: var(--bg-color-container);
    box-shadow: var(--box-shadow);

    img {
      width: 58px;
      height: 58px;
      object-fit: cover;
      border-radius: 10px;
      flex-shrink: 0;
    }

    .document-preview-icon {
      width: 58px;
      height: 58px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      border-radius: 10px;
      background: rgba(64, 158, 255, 0.1);
      color: #409EFF;
      font-size: 26px;
    }

    .selected-attachment-info {
      min-width: 0;
      display: flex;
      flex-direction: column;
      gap: 2px;

      .selected-attachment-name {
        max-width: 250px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        color: var(--text-color-primary);
        font-size: 13px;
      }

      .selected-attachment-hint {
        color: var(--text-color-secondary);
        font-size: 12px;
      }
    }

    .remove-attachment-btn {
      margin-left: auto;
    }
  }
  
  .input-box-shadow {
    background: var(--bg-color-container);
    border-radius: 24px;
    padding: 6px;
    display: flex;
    align-items: center;
    box-shadow: var(--box-shadow);
    border: 1px solid var(--border-color-light);
    transition: all 0.3s;

    &:focus-within {
      box-shadow: 0 6px 20px rgba(64, 158, 255, 0.15);
      border-color: #409EFF;
    }

    .custom-input {
      flex: 1;
      :deep(.el-textarea__inner) {
        border: none;
        box-shadow: none;
        background: transparent;
        padding: 10px 16px;
        font-size: 15px;
        color: var(--text-color-primary);

        /* 内容超过最大行数时不再显示右侧滚动条（仍可滚动） */
        overflow-y: auto;
        scrollbar-width: none;

        &::-webkit-scrollbar {
          display: none;
        }
      }
    }

    .attachment-btn {
      margin-left: 2px;
      width: 36px;
      height: 36px;
      flex-shrink: 0;
    }

    .send-btn {
      margin: 0 4px 0 0;
      width: 36px;
      height: 36px;
      transition: transform 0.2s;
      
      &:hover { transform: scale(1.05); }
    }
    
    .clear-btn {
      margin: 0 0 0 0;
      width: 36px;
      height: 36px;
      transition: transform 0.2s;
      
      &:hover { transform: scale(1.05); }
    }
    
    .settings-btn {
      margin: 0 4px 0 0;
      width: 36px;
      height: 36px;
      transition: transform 0.2s;
      
      &:hover { transform: scale(1.05); }
    }
  }

}

/* 动画 */
.typing-cursor { 
  animation: blink 0.8s infinite; 
  margin-left: 2px;
  color: #409EFF;
  font-weight: bold;
}
@keyframes blink { 
  0%, 100% { opacity: 1; }
  50% { opacity: 0; } 
}
@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
@keyframes dots {
  0%, 20% { content: '.'; }
  40% { content: '..'; }
  60%, 100% { content: '...'; }
}

/* 响应式 */
@media (max-width: 768px) {
  .welcome-message .quick-questions-grid { grid-template-columns: 1fr; }
  .chat-sidebar {
    width: 64px;
    margin-right: 0;
    padding-right: 0;
    &::after { display: none; }
  }
  .sidebar-header .new-chat-card .text { display: none; }
  .sidebar-header .new-chat-card { width: 36px; height: 36px; padding: 0; border-radius: 50%; }
  .session-title, .session-delete { display: none; }
  .messages-container { padding: 12px; }
}

html.dark .message-item.assistant .message-bubble {
  a { color: #60a5fa !important; }
}

html.dark .message-item.user .message-bubble {
  a { color: #bfdbfe !important; }
}
</style>
<style lang="scss">
</style>
