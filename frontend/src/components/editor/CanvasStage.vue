<template>
  <div class="stage" ref="wrap">
    <div class="canvas" :style="{ width: 960 * scale + 'px', height: 540 * scale + 'px' }"
         @pointerdown="store.selId = null">
      <ElementBox v-for="el in store.page.elements" :key="el.id" :el="el" :scale="scale" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useDeckStore } from '../../stores/deck'
import ElementBox from './ElementBox.vue'

const store = useDeckStore()
const wrap = ref(null)
const scale = ref(1)

function fit() {
  if (wrap.value) scale.value = Math.min((wrap.value.clientWidth - 40) / 960, (wrap.value.clientHeight - 40) / 540, 1.5)
}
onMounted(() => { fit(); window.addEventListener('resize', fit) })
onUnmounted(() => window.removeEventListener('resize', fit))
</script>

<style scoped>
.stage { flex: 1; overflow: auto; display: flex; align-items: center; justify-content: center;
         background: #e8ebf0; height: 100%; }
.canvas { background: #fff; box-shadow: 0 2px 12px rgba(0,0,0,.15); position: relative; flex-shrink: 0; }
</style>
