<script setup lang="ts">
import { Building2, Compass, Gauge, Layers3, MoonStar, Sun, Monitor } from 'lucide-vue-next'
import { preference, setTheme } from './theme'
import UiButton from './UiButton.vue'
defineProps<{ route: 'company' | 'research' | 'board' }>()
function focusMain() { document.getElementById('content')?.focus() }
const routes = [
  { key: 'board', label: '价值榜', href: '#board', icon: Gauge },
  { key: 'company', label: '公司数据', href: '#', icon: Building2 },
  { key: 'research', label: '批量评测', href: '#research', icon: Layers3 },
] as const
const modes = { system: { icon: Monitor, label: '跟随系统', next: 'light' }, light: { icon: Sun, label: '浅色', next: 'dark' }, dark: { icon: MoonStar, label: '深色', next: 'system' } } as const
</script>

<template>
  <a class="skip-link" href="#content" @click.prevent="focusMain()">跳到主要内容</a>
  <header class="app-brand">
    <a class="brand" href="#" aria-label="价值罗盘 · 公司数据"><Compass :size="31" aria-hidden="true" /><span>价值罗盘<small>VALUECOMPASS</small></span></a>
    <UiButton variant="secondary" class="theme-control" :aria-label="'切换主题，当前' + modes[preference].label"
      @click="setTheme(modes[preference].next)"><component :is="modes[preference].icon" :size="18" aria-hidden="true" />
      <span>{{ modes[preference].label }}</span>
    </UiButton>
  </header>
  <nav aria-label="研究导航" class="app-nav">
    <a v-for="item in routes" :key="item.key" :href="item.href" :aria-current="route === item.key ? 'page' : undefined">
      <component :is="item.icon" :size="21" aria-hidden="true" /><span>{{ item.label }}</span>
    </a>
  </nav>
  <main id="content" class="shell" tabindex="-1"><slot /></main>
</template>
