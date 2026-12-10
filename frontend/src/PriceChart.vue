<script setup lang="ts">
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { init, use, type EChartsType } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])
const props = defineProps<{ points: { date: string; value: number }[] }>()
const element = ref<HTMLElement>()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined

function draw() {
  chart?.setOption({
    animation: false,
    grid: { left: 58, right: 20, top: 24, bottom: 30 },
    xAxis: { type: 'category', data: props.points.map(p => p.date), axisLabel: { formatter: (s: string) => s.slice(5) } },
    yAxis: { type: 'value', scale: true, name: '元' },
    series: [{ type: 'line', showSymbol: false, data: props.points.map(p => p.value), color: '#12665a' }],
    tooltip: { trigger: 'axis' },
  })
}

onMounted(() => {
  if (!element.value) return
  chart = init(element.value)
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(element.value)
  draw()
})
watch(() => props.points, draw)
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template><div ref="element" class="chart" role="img" aria-label="最近不复权收盘价走势图"></div></template>
