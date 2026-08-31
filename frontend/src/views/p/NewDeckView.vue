<template>
  <div class="newdeck">
    <el-card>
      <el-steps :active="step" simple>
        <el-step title="① 上传资料" /><el-step title="② 填写提示词" /><el-step title="③ 选择模板" />
      </el-steps>

      <!-- Step 1 上传 -->
      <div v-if="step === 0" class="pane">
        <el-upload drag multiple :auto-upload="false" :show-file-list="false"
                   accept=".txt,.md,.docx,.pdf,.png,.jpg,.jpeg,.webp"
                   :on-change="onFilePicked" :file-list="[]">
          <div class="el-upload__text">拖拽或点击上传<br/><small>支持 txt / md / docx / pdf / 图片，最多 20 个</small></div>
        </el-upload>
        <el-tag v-for="f in files" :key="f.uid" closable style="margin:4px"
                @close="files.splice(files.indexOf(f), 1)">{{ f.name }}</el-tag>
        <div class="nav">
          <el-button @click="$router.back()">取消</el-button>
          <el-button type="primary" :loading="creating" @click="createDeckAndUpload">下一步</el-button>
        </div>
      </div>

      <!-- Step 2 提示词 -->
      <div v-else-if="step === 1" class="pane">
        <el-input v-model="prompt" type="textarea" :rows="5"
                  placeholder="例如：做一份关于 XX 产品的介绍 PPT，面向投资人，风格专业，12 页左右" />
        <div class="nav">
          <el-button @click="step = 0">上一步</el-button>
          <el-button type="primary" :disabled="!prompt.trim()" @click="step = 2">下一步</el-button>
        </div>
      </div>

      <!-- Step 3 模板 -->
      <div v-else class="pane">
        <el-row :gutter="16">
          <el-col :span="6" v-for="t in templates" :key="t.id">
            <div class="tpl" :class="{ active: templateId === t.id }" @click="templateId = t.id">
              <TemplateThumb :t="t" />
              <div class="name">{{ t.name }}</div>
            </div>
          </el-col>
        </el-row>
        <div class="nav">
          <el-button @click="step = 1">上一步</el-button>
          <el-button type="primary" :loading="generating" :disabled="!templateId"
                     @click="generate">开始生成（消耗 1 次机会）</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../../api'
import TemplateThumb from '../../components/TemplateThumb.vue'

const route = useRoute()
const router = useRouter()
const token = route.params.token
const step = ref(0)
const files = ref([])
const prompt = ref('')
const templates = ref([])
const templateId = ref('')
const generating = ref(false)
const creating = ref(false)
const deckId = ref(null)

onMounted(async () => {
  templates.value = await api.get('/templates')
  if (templates.value.length) templateId.value = templates.value[0].id
})

function onFilePicked(file) {
  if (files.value.length >= 20) return ElMessage.warning('最多 20 个文件')
  files.value.push(file.raw ? { name: file.name, raw: file.raw } : file)
}

async function createDeckAndUpload() {
  if (deckId.value) { step.value = 1; return }  // 已建过 deck（回退/重复点击）：直接进下一步
  creating.value = true
  try {
    const d = await api.post(`/p/${token}/decks`)
    deckId.value = d.id
    for (const f of files.value) {
      const fd = new FormData()
      fd.append('file', f.raw, f.name)
      await api.post(`/p/${token}/decks/${deckId.value}/uploads`, fd)
    }
    step.value = 1
  } finally {
    creating.value = false
  }
}

async function generate() {
  generating.value = true
  try {
    await api.post(`/p/${token}/decks/${deckId.value}/generate`,
      { prompt: prompt.value, template_id: templateId.value })
    localStorage.setItem('lastPrompt:' + deckId.value, prompt.value)
    router.push(`/p/${token}/deck/${deckId.value}`)
  } finally {
    generating.value = false
  }
}
</script>

<style scoped>
.newdeck { max-width: 860px; margin: 0 auto; padding: 20px; }
.pane { margin-top: 24px; }
.nav { margin-top: 20px; text-align: right; }
.tpl { cursor: pointer; border: 2px solid transparent; border-radius: 8px; padding: 6px; }
.tpl.active { border-color: #409eff; }
.tpl .name { text-align: center; margin-top: 6px; }
</style>
