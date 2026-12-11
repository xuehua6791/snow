<script setup lang="ts">
defineProps<{ scores: { label: string; score?: number | null; primary?: boolean }[] }>()
</script>

<template>
  <dl class="scoreboard">
    <div v-for="item in scores" :key="item.label" :data-primary="item.primary || undefined">
      <dt>{{ item.label }}</dt>
      <dd v-if="item.score != null"><strong>{{ item.score.toFixed(2) }}</strong><small> / 100</small></dd>
      <dd v-else class="muted">暂缺</dd>
    </div>
  </dl>
</template>
