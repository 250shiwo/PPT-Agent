<template>
  <div class="editor-view">
    <!-- 生成中 -->
    <div v-if="deck.status === 'generating'" class="center">
      <el-progress type="circle" :percentage="stagePercent" />
      <h3>{{ stageText }}</h3>
      <p>通常需要 1~3 分钟，请勿关闭页面</p>
    </div>

    <!-- 失败 -->
    <div v-else-if="deck.status === 'failed'" class="center">
      <el-result icon="error" title="生成失败" :sub-title="deck.error || '未知错误'">
        <template #extra>
          <el-button @click="$router.back()">返回</el-button>
          <el-button type="primary" @click="retry">重试（不消耗次数）</el-button>
        </template>
      </el-result>
    </div>

    <!-- 完成：画布编辑器 -->
    <div v-else-if="deck.status === 'ready'">
      <EditorShell />
    </div>
    <div v-else class="center"><el-empty description="草稿，请先提交生成" /></div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../../api'
import EditorShell from '../../components/editor/EditorShell.vue'

const route = useRoute()
const router = useRouter()
const token = route.params.token
const deckId = route.params.deckId
const deck = ref({ status: 'generating' })
let timer = null

const stageMap = { parsing: 10, outlining: 35, filling: 65, rendering: 90 }
const stagePercent = ref(10)
const stageText = ref('正在解析资料...')

const stageTexts = { parsing: '正在解析资料...', outlining: '正在规划大纲...',
                     filling: '正在撰写内容...', rendering: '正在渲染 PPT...' }

async function load() {
  try {
    const d = await api.get(`/p/${token}/decks/${deckId}`)
    deck.value = d
    if (d.stage && stageMap[d.stage] !== undefined) {
      stagePercent.value = stageMap[d.stage]
      stageText.value = stageTexts[d.stage]
    }
    if (d.status === 'generating') {
      timer = setTimeout(load, 2000)
    }
  } catch {
    // 瞬时网络错误（拦截器已弹 toast）：仍在生成中则 3 秒后重试，避免进度页卡死
    if (!deck.value.status || deck.value.status === 'generating') {
      timer = setTimeout(load, 3000)
    }
  }
}

async function retry() {
  await api.post(`/p/${token}/decks/${deckId}/generate`,
    { prompt: localStorage.getItem('lastPrompt:' + deckId) || '重新生成', template_id: deck.value.template_id || 'business_blue' })
  deck.value.status = 'generating'
  load()
}

onMounted(load)
onUnmounted(() => clearTimeout(timer))
</script>

<style scoped>
.center { height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; }
</style>
