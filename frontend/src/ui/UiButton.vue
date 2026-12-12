<script setup lang="ts">
withDefaults(defineProps<{ variant?: 'primary' | 'secondary' | 'quiet'; type?: 'submit' | 'button' | 'reset' }>(), {
  variant: 'primary', type: 'button',
})
</script>

<template><button class="ui-button" :data-variant="variant" :type="type"><slot /></button></template>
