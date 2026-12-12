<script setup lang="ts">
defineProps<{ label: string }>()
</script>

<template>
  <div class="table-container">
    <table class="ui-table" :aria-label="label"><slot /></table>
  </div>
</template>
