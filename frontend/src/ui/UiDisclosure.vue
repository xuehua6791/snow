<script setup lang="ts">
import { ChevronDown } from 'lucide-vue-next'
</script>

<template>
  <details class="ui-disclosure">
    <summary><span><slot name="title" /></span><ChevronDown :size="18" aria-hidden="true" /></summary>
    <div class="disclosure-body"><slot /></div>
  </details>
</template>
