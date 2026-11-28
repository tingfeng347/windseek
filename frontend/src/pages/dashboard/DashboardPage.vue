<template>
  <div class="dashboard-page">
    <div class="welcome-card">
      <div class="welcome-content">
        <div class="welcome-info">
          <el-tag type="danger" effect="dark" class="role-tag">{{ dashboardInfo.role }}</el-tag>
          <span class="department">{{ dashboardInfo.department }}</span>
        </div>
        <h1 class="welcome-title">{{ dashboardInfo.greeting }}，{{ dashboardInfo.username }}！</h1>
        <div class="time-info">
          <span class="time">{{ currentTime }}</span>
          <span class="date">{{ dashboardInfo.current_date }}</span>
        </div>
      </div>
    </div>
    <div class="stats-row" :class="{ 'stats-row-user': !isSuperuser }">
      <div class="stat-card" v-if="isSuperuser">
        <div class="stat-content"><div class="stat-number">{{ statistics.today_login_count }}</div><div class="stat-label">今日登录人数</div></div>
        <div class="stat-icon" style="background:rgba(103,194,58,0.1)"><el-icon :size="28" color="#67C23A"><User /></el-icon></div>
      </div>
      <div class="stat-card" v-if="isSuperuser">
        <div class="stat-content"><div class="stat-number">{{ statistics.knowledge_file_count }}</div><div class="stat-label">知识库文件数</div></div>
        <div class="stat-icon" style="background:rgba(0,206,209,0.1)"><el-icon :size="28" color="#00CED1"><Document /></el-icon></div>
      </div>
      <div class="stat-card">
        <div class="stat-content"><div class="stat-number">{{ statistics.total_sessions }}</div><div class="stat-label">累计会话数</div></div>
        <div class="stat-icon" style="background:rgba(64,158,255,0.1)"><el-icon :size="28" color="#409EFF"><ChatDotRound /></el-icon></div>
      </div>
    </div>
    <div class="quick-access-row">
      <div class="quick-access-card quick-access-links">
        <div class="card-header"><h3>快捷入口</h3></div>
        <div class="quick-links">
          <div class="quick-link-item" @click="router.push('/user/profile')">
            <div class="link-icon" style="background:linear-gradient(135deg,#f093fb,#f5576c)"><el-icon :size="24" color="#fff"><User /></el-icon></div>
            <span>个人中心</span>
          </div>
          <div class="quick-link-item" @click="router.push('/chat')">
            <div class="link-icon" style="background:linear-gradient(135deg,#f6d365,#fda085)"><el-icon :size="24" color="#fff"><ChatDotRound /></el-icon></div>
            <span>问答助手</span>
          </div>
          <div class="quick-link-item" @click="router.push('/knowledge')">
            <div class="link-icon" style="background:linear-gradient(135deg,#4facfe,#00f2fe)"><el-icon :size="24" color="#fff"><Document /></el-icon></div>
            <span>知识库</span>
          </div>
        </div>
      </div>
    </div>
    <div class="bottom-row">
      <div class="activity-card">
        <div class="card-header">
          <h3>最近会话</h3>
          <el-link type="primary" :underline="false" @click.prevent="router.push('/chat')">查看更多</el-link>
        </div>
        <div class="activity-list">
          <div v-for="(activity, index) in recentActivities" :key="index" class="activity-item">
            <div class="activity-icon"><el-icon :size="16" color="#409EFF"><ChatLineRound /></el-icon></div>
            <div class="activity-content">
              <div class="activity-title">{{ activity.title }}</div>
              <div class="activity-desc">{{ activity.content }}</div>
            </div>
            <div class="activity-time">{{ formatTime(activity.created_at) }}</div>
          </div>
          <el-empty v-if="recentActivities.length === 0" description="暂无活动记录" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, onUnmounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { User, Document, ChatDotRound, ChatLineRound } from '@element-plus/icons-vue'
import { getDashboardStatistics, getDashboardUserInfo, getRecentActivities } from '@/api/dashboard'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const currentTime = ref('')
let timeInterval: number | null = null
const isSuperuser = computed(() => !!userStore.userInfo?.is_superuser)

const dashboardInfo = reactive({ greeting: '下午好', username: '用户', role: '普通用户', department: 'windseek', current_date: '' })
const statistics = reactive({ unread_notifications: 0, total_notifications: 0, today_login_count: 0, knowledge_file_count: 0, total_sessions: 0 })
const recentActivities = ref<any[]>([])
function formatTime(time: string): string {
  if (!time) return ''
  const date = new Date(time)
  const now = new Date()
  const diff = now.getTime() - date.getTime()
  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`
  if (diff < 86400000) return `${Math.floor(diff / 3600000)}小时前`
  return date.toLocaleDateString('zh-CN')
}

function updateTime() {
  const now = new Date()
  currentTime.value = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

async function fetchData() {
  try {
    const [userResult, statsResult, activityResult] = await Promise.allSettled([
      getDashboardUserInfo(), getDashboardStatistics(), getRecentActivities(5)
    ])

    if (userResult.status === 'fulfilled' && userResult.value.code === 200 && userResult.value.data) {
      Object.assign(dashboardInfo, userResult.value.data)
    }

    if (statsResult.status === 'fulfilled' && statsResult.value.code === 200 && statsResult.value.data) {
      Object.assign(statistics, statsResult.value.data)
    }

    if (activityResult.status === 'fulfilled' && activityResult.value.code === 200 && activityResult.value.data) {
      recentActivities.value = activityResult.value.data
    }

  } catch (error) { console.error('获取仪表盘数据失败:', error) }
}

onMounted(() => { updateTime(); timeInterval = window.setInterval(updateTime, 1000); fetchData() })
onUnmounted(() => { if (timeInterval) window.clearInterval(timeInterval) })
</script>

<style lang="scss" scoped>
.dashboard-page {
  max-width: 1400px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
  --card-radius: 16px;
  --card-shadow: 0 2px 12px rgba(15,23,42,0.06);
  --card-border: 1px solid var(--border-color-light);
  --card-padding: 24px;
}

.welcome-card {
  background: url("@/assets/1.jpg") center/cover no-repeat;
  border-radius: var(--card-radius);
  padding: 30px;
  box-shadow: var(--card-shadow);
  border: var(--card-border);
  .welcome-content {
    .welcome-info {
      display: flex; align-items: center; gap: 12px; margin-bottom: 12px;
      .department { font-size: 14px; color: rgba(255,255,255,0.9); }
    }
    .welcome-title { font-size: 28px; font-weight: 600; margin: 0 0 15px; color: #fff; text-shadow: 0 2px 8px rgba(0,0,0,0.4); }
    .time-info {
      display: flex; align-items: center; gap: 20px;
      .time { font-size: 24px; font-weight: 500; font-family: Consolas, monospace; color: #fff; }
      .date { color: rgba(255,255,255,0.85); font-size: 14px; }
    }
  }
}

.stats-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  &.stats-row-user { grid-template-columns: 1fr; }
  .stat-card {
    background: var(--bg-color-container);
    border-radius: var(--card-radius);
    padding: var(--card-padding);
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: var(--card-shadow);
    border: var(--card-border);
    transition: all 0.3s;
    &:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(15,23,42,0.1); }
    .stat-content {
      .stat-number { font-size: 32px; font-weight: 600; color: var(--text-color-primary); margin-bottom: 6px; }
      .stat-label { font-size: 13px; color: var(--text-color-secondary); }
    }
    .stat-icon { width: 56px; height: 56px; border-radius: 16px; display: flex; align-items: center; justify-content: center; }
  }
}

.quick-access-row {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
  .quick-access-card {
    background: var(--bg-color-container);
    border-radius: var(--card-radius);
    padding: var(--card-padding);
    box-shadow: var(--card-shadow);
    border: var(--card-border);
    .card-header {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;
      h3 { font-size: 15px; font-weight: 600; color: var(--text-color-primary); margin: 0; }
      .card-hint { font-size: 12px; color: var(--text-color-secondary); }
    }
  }
  .quick-access-links {
    display: flex;
    flex-direction: column;
    .quick-links {
      flex: 1;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 12px;
      align-content: center;
      .quick-link-item {
        display: flex; flex-direction: column; align-items: center; gap: 8px;
        padding: 16px 8px; border-radius: 12px; cursor: pointer; transition: all 0.3s;
        &:hover { background: var(--bg-color-muted); transform: translateY(-2px); }
        .link-icon { width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; }
        span { font-size: 13px; color: var(--text-color-regular); }
      }
    }
  }
}

.bottom-row {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
  .activity-card {
    background: var(--bg-color-container);
    border-radius: var(--card-radius);
    padding: var(--card-padding);
    box-shadow: var(--card-shadow);
    border: var(--card-border);
    .card-header {
      display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;
      h3 { font-size: 15px; font-weight: 600; color: var(--text-color-primary); margin: 0; }
    }
  }
  .activity-list {
    .activity-item {
      display: flex; align-items: flex-start; gap: 12px; padding: 12px 0;
      border-bottom: 1px solid var(--border-color-light);
      &:last-child { border-bottom: none; }
      .activity-icon { width: 30px; height: 30px; background: rgba(64,158,255,0.1); border-radius: 50%; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
      .activity-content {
        flex: 1; min-width: 0;
        .activity-title { font-size: 13px; color: var(--text-color-primary); margin-bottom: 3px; }
        .activity-desc { font-size: 12px; color: var(--text-color-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      }
      .activity-time { font-size: 12px; color: var(--text-color-placeholder); flex-shrink: 0; }
    }
  }
}

@media (max-width: 1200px) {
  .stats-row { grid-template-columns: repeat(2, 1fr); }
  .quick-access-row { grid-template-columns: 1fr; }
  .bottom-row { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .stats-row { grid-template-columns: 1fr; }
  .quick-access-row { grid-template-columns: 1fr; }
}
</style>
