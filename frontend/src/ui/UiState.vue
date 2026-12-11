<script setup lang="ts">
import { CircleAlert, ClipboardList, Info, LoaderCircle } from 'lucide-vue-next'
const icons = { loading: LoaderCircle, empty: ClipboardList, warning: CircleAlert, error: CircleAlert, info: Info }
withDefaults(defineProps<{ tone?: keyof typeof icons; title?: string }>(), { tone: 'info' })
</script>

<template>
  <div class="ui-state" :data-tone="tone" :role="tone === 'error' ? 'alert' : 'status'">
    <component :is="icons[tone]" :size="19" aria-hidden="true" />
    <div><strong v-if="title">{{ title }}</strong><slot /></div>
  </div>
</template>
