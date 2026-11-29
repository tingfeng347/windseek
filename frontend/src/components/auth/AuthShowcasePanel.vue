<template>
  <section class="auth-showcase" :class="{ 'is-dark': themeStore.isDark }">
    <!-- 主题切换按钮 -->
    <button
      class="theme-btn"
      type="button"
      :aria-label="themeStore.isDark ? '切换为浅色模式' : '切换为深色模式'"
      @click="themeStore.toggleTheme"
    >
      <el-icon>
        <Sunny v-if="themeStore.isDark" />
        <MoonNight v-else />
      </el-icon>
    </button>

    <!-- 中央内容 -->
    <div class="showcase-center">
      <img class="showcase-logo" src="/windseek.svg" width="88" height="88" alt="" />
      <h1 class="showcase-title">{{ content.title }}</h1>
      <p class="showcase-desc">{{ content.description }}</p>
      <div class="showcase-tags">
        <span>知识管理</span>
        <span>智能问答</span>
        <span>知识增强</span>
      </div>
    </div>

  </section>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { MoonNight, Sunny } from '@element-plus/icons-vue'
import { useThemeStore } from '@/stores/theme'

const props = defineProps<{
  variant: 'login' | 'register'
}>()

const themeStore = useThemeStore()

onMounted(() => {
  themeStore.initTheme()
})

const content = computed(() => {
  if (props.variant === 'register') {
    return {
      title: 'windseek',
      description: '使用智能问答与知识库检索，让已有资料成为可用的知识。',
    }
  }
  return {
    title: 'windseek',
    description: '在一个工作区中进行智能问答、管理知识资料与持续对话。',
  }
})
</script>

<style lang="scss" scoped>
.auth-showcase {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  overflow: hidden;
  background: url('@/assets/1.jpg') center/cover no-repeat;

  &::before {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(
      160deg,
      rgba(5, 15, 40, 0.72) 0%,
      rgba(10, 30, 60, 0.55) 50%,
      rgba(5, 15, 40, 0.68) 100%
    );
    z-index: 0;
  }
}

.theme-btn {
  position: absolute;
  top: 24px;
  right: 24px;
  z-index: 2;
  width: 38px;
  height: 38px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.25);
  color: #fff;
  cursor: pointer;
  backdrop-filter: blur(8px);
  transition: background 0.2s, transform 0.2s;

  .el-icon { font-size: 18px; }

  &:hover {
    background: rgba(255, 255, 255, 0.25);
    transform: translateY(-1px);
  }
}

.showcase-center {
  position: relative;
  z-index: 1;
  text-align: center;
  padding: 0 40px;
  max-width: 560px;
}

.showcase-badge {
  display: inline-block;
  padding: 6px 18px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.3);
  backdrop-filter: blur(8px);
  color: rgba(255, 255, 255, 0.9);
  font-size: 12px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  margin-bottom: 28px;
}

.showcase-logo {
  display: block;
  margin: 0 auto 24px;
}

.showcase-title {
  margin: 0 0 20px;
  color: #ffffff;
  font-size: clamp(26px, 2.4vw, 40px);
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.02em;
  text-shadow: 0 2px 20px rgba(0, 0, 0, 0.4);
}

.showcase-desc {
  margin: 0 0 36px;
  color: rgba(255, 255, 255, 0.82);
  font-size: 14px;
  line-height: 1.9;
  text-shadow: 0 1px 6px rgba(0, 0, 0, 0.3);
}

.showcase-tags {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 10px;

  span {
    padding: 6px 16px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(255, 255, 255, 0.22);
    backdrop-filter: blur(6px);
    color: rgba(255, 255, 255, 0.88);
    font-size: 13px;
    transition: background 0.2s;

    &:hover {
      background: rgba(255, 255, 255, 0.22);
    }
  }
}

.showcase-footer {
  position: absolute;
  bottom: 24px;
  left: 0;
  right: 0;
  z-index: 1;
  text-align: center;
  color: rgba(255, 255, 255, 0.45);
  font-size: 12px;
  letter-spacing: 0.06em;
}

@media (max-width: 992px) {
  .auth-showcase {
    display: none;
  }
}
</style>
