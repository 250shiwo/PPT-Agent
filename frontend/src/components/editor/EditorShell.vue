<template>
  <div class="shell">
    <div class="topbar">
      <div class="left">
        <el-button size="small" @click="back">← 返回</el-button>
        <span class="title">{{ title }}</span>
      </div>
      <div class="right">
        <el-button size="small" :disabled="!store.history.length" @click="store.undo()">撤销</el-button>
        <el-button size="small" :disabled="!store.future.length" @click="store.redo()">重做</el-button>
        <el-button size="small" type="success" :loading="exporting" @click="doExport">
          下载 PPTX
        </el-button>
      </div>
    </div>
    <div class="body">
      <PageThumbs />
      <CanvasStage />
      <PropsPanel />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDeckStore } from '../../stores/deck'
import api from '../../api'
import PageThumbs from './PageThumbs.vue'
import CanvasStage from './CanvasStage.vue'
import PropsPanel from './PropsPanel.vue'

const route = useRoute()
const router = useRouter()
const store = useDeckStore()
const exporting = ref(false)
const title = ref('')

onMounted(async () => {
  store.token = route.params.token
  store.deckId = route.params.deckId
  const d = await api.get(`/p/${store.token}/decks/${store.deckId}`)
  title.value = d.title
  store.load(d)
  window.addEventListener('keydown', onKeydown)
})

// Delete/Backspace 删除选中元素（Step 8）；输入框/编辑态中不触发
function onKeydown(e) {
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  const ae = document.activeElement
  if (ae && (ae.tagName === 'INPUT' || ae.tagName === 'TEXTAREA' || ae.isContentEditable)) return
  if (store.selId) store.removeElement(store.selId)
}

function back() {
  store.save()
  router.push(`/p/${store.token}`)
}

async function doExport() {
  exporting.value = true
  try { await store.export() } finally { exporting.value = false }
}

onUnmounted(() => window.removeEventListener('keydown', onKeydown))
onBeforeUnmount(() => store.save())
</script>

<style scoped>
.shell { height: 100vh; display: flex; flex-direction: column; }
.topbar { height: 48px; display: flex; justify-content: space-between; align-items: center;
          padding: 0 14px; border-bottom: 1px solid #e5e7eb; background: #fff; }
.title { margin-left: 10px; font-weight: bold; }
.body { flex: 1; display: flex; overflow: hidden; }
</style>
