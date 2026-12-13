<script setup lang="ts">
import { ref, useId } from 'vue'
import { X } from 'lucide-vue-next'
import UiButton from './UiButton.vue'
defineProps<{ label: string; title: string }>()
const dialog = ref<HTMLDialogElement>()
const trigger = ref<HTMLButtonElement>()
const titleId = useId()
</script>

<template>
  <button ref="trigger" type="button" class="ui-button" data-variant="secondary"
    aria-haspopup="dialog" @click="dialog?.showModal()">{{ label }}</button>
  <dialog ref="dialog" :aria-labelledby="titleId" class="ui-dialog" @close="trigger?.focus()">
    <header class="section-heading">
      <h2 :id="titleId">{{ title }}</h2>
      <UiButton variant="quiet" class="icon-button" aria-label="关闭" @click="dialog?.close()">
        <X :size="20" aria-hidden="true" />
      </UiButton>
    </header>
    <slot />
  </dialog>
</template>
