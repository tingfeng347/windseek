<template>
  <div class="mcp-page">
    <header class="page-head">
      <h2>MCP 配置</h2>
      <el-button type="primary" :icon="Plus" @click="openCreate">添加服务</el-button>
    </header>

    <el-table v-loading="loading" :data="servers" row-key="id" class="server-table">
      <el-table-column prop="name" label="名称" min-width="160" />
      <el-table-column label="连接方式" width="130">
        <template #default="{ row }">{{ row.transport === 'stdio' ? '本地命令' : '云端 HTTP' }}</template>
      </el-table-column>
      <el-table-column label="地址 / 命令" min-width="240">
        <template #default="{ row }"><span class="endpoint">{{ row.transport === 'stdio' ? row.command : row.url }}</span></template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }"><el-tag :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag></template>
      </el-table-column>
      <el-table-column label="连接检测" min-width="210">
        <template #default="{ row }">
          <el-tag v-if="results[row.id]" :type="results[row.id].connected ? 'success' : 'danger'">
            {{ results[row.id].connected ? `已连接 · ${results[row.id].tools.length} 个工具` : '连接失败' }}
          </el-tag>
          <span v-else class="muted">未检测</span>
          <div v-if="results[row.id]?.connected && results[row.id].tools.length" class="test-detail">{{ results[row.id].tools.join('、') }}</div>
          <div v-if="results[row.id]?.error" class="test-error">{{ results[row.id].error }}</div>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" :loading="testingId === row.id" :disabled="!!testingId && testingId !== row.id" @click="checkConnection(row)">检测</el-button>
          <el-button link type="primary" :disabled="testingId === row.id" @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" :disabled="testingId === row.id" @click="removeServer(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty><el-empty description="暂无 MCP 服务" /></template>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑 MCP 服务' : '添加 MCP 服务'" width="min(640px, 95vw)" destroy-on-close>
      <el-form label-position="top" class="server-form">
        <el-form-item label="名称" required><el-input v-model="form.name" maxlength="80" placeholder="例如：文件系统" /></el-form-item>
        <el-form-item label="连接方式">
          <el-radio-group v-model="form.transport">
            <el-radio-button value="stdio">本地命令</el-radio-button>
            <el-radio-button value="streamable_http">云端 HTTP</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <template v-if="form.transport === 'stdio'">
          <p class="muted">本地命令在后端服务所在机器运行，请确保该机器已安装对应程序。</p>
          <el-form-item label="启动命令" required><el-input v-model="form.command" placeholder="例如：npx" /></el-form-item>
          <el-form-item label="命令参数"><el-input v-model="argsText" type="textarea" :rows="3" placeholder="每行一个参数" /></el-form-item>
          <div class="field-heading">环境变量 <el-button link type="primary" :icon="Plus" @click="envRows.push({ key: '', value: '' })">添加</el-button></div>
          <div v-for="(item, index) in envRows" :key="index" class="pair-row">
            <el-input v-model="item.key" placeholder="变量名" />
            <el-input v-model="item.value" type="password" show-password :placeholder="editingId ? '留空则保留原值' : '变量值'" />
            <el-button :icon="Delete" title="移除" @click="envRows.splice(index, 1)" />
          </div>
        </template>
        <template v-else>
          <el-form-item label="服务 URL" required><el-input v-model="form.url" placeholder="https://example.com/mcp" /></el-form-item>
          <div class="field-heading">请求头 <el-button link type="primary" :icon="Plus" @click="headerRows.push({ key: '', value: '' })">添加</el-button></div>
          <div v-for="(item, index) in headerRows" :key="index" class="pair-row">
            <el-input v-model="item.key" placeholder="例如：Authorization" />
            <el-input v-model="item.value" type="password" show-password :placeholder="editingId ? '留空则保留原值' : '请求头值'" />
            <el-button :icon="Delete" title="移除" @click="headerRows.splice(index, 1)" />
          </div>
        </template>
        <el-form-item label="启用服务"><el-switch v-model="form.enabled" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveServer">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Delete } from '@element-plus/icons-vue'
import { listMcpServers, createMcpServer, updateMcpServer, deleteMcpServer, testMcpServer, type McpServer, type McpServerInput, type McpTestResult } from '@/api/mcp'

type Pair = { key: string; value: string }
const servers = ref<McpServer[]>([])
const results = reactive<Record<string, McpTestResult>>({})
const loading = ref(false)
const saving = ref(false)
const testingId = ref('')
const dialogVisible = ref(false)
const editingId = ref('')
const argsText = ref('')
const envRows = ref<Pair[]>([])
const headerRows = ref<Pair[]>([])
const originalEnvKeys = ref<string[]>([])
const originalHeaderKeys = ref<string[]>([])
const form = reactive<McpServerInput>({ name: '', transport: 'stdio', enabled: true, command: '', args: [], env: {}, url: '', headers: {} })

async function loadServers() {
  loading.value = true
  try { servers.value = (await listMcpServers()).data || [] }
  finally { loading.value = false }
}

function openCreate() {
  editingId.value = ''
  Object.assign(form, { name: '', transport: 'stdio', enabled: true, command: '', args: [], env: {}, url: '', headers: {} })
  argsText.value = ''
  envRows.value = []
  headerRows.value = []
  originalEnvKeys.value = []
  originalHeaderKeys.value = []
  dialogVisible.value = true
}

function openEdit(server: McpServer) {
  editingId.value = server.id
  Object.assign(form, server)
  argsText.value = server.args.join('\n')
  originalEnvKeys.value = Object.keys(server.env)
  originalHeaderKeys.value = Object.keys(server.headers)
  envRows.value = originalEnvKeys.value.map(key => ({ key, value: '' }))
  headerRows.value = originalHeaderKeys.value.map(key => ({ key, value: '' }))
  dialogVisible.value = true
}

function pairValues(rows: Pair[], original: string[]): Record<string, string | null> {
  const values: Record<string, string | null> = {}
  for (const key of original) if (!rows.some(row => row.key.trim() === key)) values[key] = null
  for (const row of rows) if (row.key.trim()) values[row.key.trim()] = row.value
  return values
}

async function saveServer() {
  if (!form.name.trim() || (form.transport === 'stdio' ? !form.command.trim() : !/^https?:\/\//.test(form.url.trim()))) {
    ElMessage.warning('请填写名称和有效的连接参数')
    return
  }
  const rows = form.transport === 'stdio' ? envRows.value : headerRows.value
  const keys = rows.map(row => row.key.trim())
  if (keys.some(key => !key) || new Set(keys).size !== keys.length) {
    ElMessage.warning('环境变量或请求头名称不能为空或重复')
    return
  }
  const payload: McpServerInput = {
    name: form.name.trim(), transport: form.transport, enabled: form.enabled,
    command: form.command.trim(), args: argsText.value.split('\n').map(arg => arg.trim()).filter(Boolean),
    env: pairValues(envRows.value, originalEnvKeys.value), url: form.url.trim(),
    headers: pairValues(headerRows.value, originalHeaderKeys.value)
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateMcpServer(editingId.value, payload)
      delete results[editingId.value]
    } else await createMcpServer(payload)
    dialogVisible.value = false
    await loadServers()
    ElMessage.success('MCP 服务已保存')
  } finally { saving.value = false }
}

async function removeServer(server: McpServer) {
  try { await ElMessageBox.confirm(`删除「${server.name}」？`, '删除 MCP 服务', { type: 'warning' }) }
  catch { return }
  await deleteMcpServer(server.id)
  delete results[server.id]
  await loadServers()
  ElMessage.success('已删除')
}

async function checkConnection(server: McpServer) {
  if (testingId.value) return
  testingId.value = server.id
  try {
    results[server.id] = (await testMcpServer(server.id)).data || { connected: false, tools: [], error: '无响应' }
  } finally { testingId.value = '' }
}

onMounted(loadServers)
</script>

<style scoped lang="scss">
.mcp-page { padding: 20px; }
.page-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; }
.page-head h2 { margin: 0; font-size: 20px; color: var(--text-color-primary); }
.server-table { width: 100%; }
.endpoint { font-family: monospace; overflow-wrap: anywhere; }
.muted, .test-detail { color: var(--text-color-secondary); font-size: 12px; }
.test-detail, .test-error { margin-top: 5px; overflow-wrap: anywhere; }
.test-error { color: var(--el-color-danger); font-size: 12px; }
.field-heading { display: flex; align-items: center; gap: 8px; margin: 2px 0 10px; }
.pair-row { display: grid; grid-template-columns: minmax(100px, 1fr) minmax(120px, 1.5fr) auto; gap: 8px; margin-bottom: 8px; }
@media (max-width: 600px) { .mcp-page { padding: 12px; } .pair-row { grid-template-columns: 1fr 1fr auto; } }
</style>
