<template>
  <div class="thumb" :style="{ background: t.colors.bg }">
    <div class="bar" :style="{ background: t.colors.primary }"></div>
    <div class="line" :style="{ background: t.colors.accent, width: '40%' }"></div>
    <div class="line gray" v-for="i in 3" :key="i"></div>
  </div>
</template>

<script setup>
defineProps({ t: { type: Object, required: true } })
</script>

<style scoped>
.thumb { width: 100%; aspect-ratio: 16/9; border-radius: 6px; padding: 14px; border: 1px solid #e5e7eb; }
.bar { height: 12px; width: 60%; border-radius: 3px; margin-bottom: 10px; }
.line { height: 6px; border-radius: 3px; margin-bottom: 6px; }
.line.gray { background: #d1d5db; width: 85%; }
</style>
