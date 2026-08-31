<template>
  <div class="props">
    <template v-if="store.selectedEl && !store.selectedEl.locked">
      <template v-if="store.selectedEl.type === 'text'">
        <h4>文本</h4>
        <el-input type="textarea" :rows="3" :model-value="store.selectedEl.text"
                  @update:model-value="onText" />
        <div class="row"><span>字号</span>
          <el-input-number :model-value="store.selectedEl.style?.font_size" :min="10" :max="80"
                           @update:model-value="(v) => onStyle('font_size', v)" /></div>
        <div class="row"><span>加粗</span>
          <el-switch :model-value="store.selectedEl.style?.bold"
                     @update:model-value="(v) => onStyle('bold', v)" /></div>
        <div class="row"><span>颜色</span>
          <el-color-picker :model-value="store.selectedEl.style?.color"
                           @update:model-value="(v) => onStyle('color', v)" /></div>
        <div class="row"><span>对齐</span>
          <el-radio-group size="small" :model-value="store.selectedEl.style?.align"
                          @update:model-value="(v) => onStyle('align', v)">
            <el-radio-button value="left">左</el-radio-button>
            <el-radio-button value="center">中</el-radio-button>
            <el-radio-button value="right">右</el-radio-button>
          </el-radio-group></div>
      </template>
      <template v-else-if="store.selectedEl.type === 'image'">
        <h4>图片</h4>
        <img v-if="url" :src="url" style="max-width:100%" />
        <el-upload :auto-upload="false" :show-file-list="false" accept="image/*"
                   :on-change="replaceImage">
          <el-button size="small">替换图片</el-button>
        </el-upload>
      </template>
      <el-button type="danger" plain style="margin-top:16px"
                 @click="store.removeElement(store.selectedEl.id)">删除元素</el-button>
    </template>
    <el-empty v-else description="点击画布中的元素编辑属性" :image-size="60" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useDeckStore } from '../../stores/deck'
import api from '../../api'

const store = useDeckStore()
const url = computed(() => store.selectedEl?.type === 'image' ? store.imageUrl(store.selectedEl.image_upload_id) : '')

// patchElement 不自动快照：面板编辑前按"每个元素一次"补快照，避免 undo 吞掉面板修改
const snappedFor = ref(null)
watch(() => store.selId, () => { snappedFor.value = null })

function snapOnce() {
  if (snappedFor.value !== store.selectedEl.id) {
    store.snapshot()
    snappedFor.value = store.selectedEl.id
  }
}

function onText(v) { snapOnce(); store.patchElement(store.selectedEl.id, { text: v }) }
function onStyle(key, v) {
  const el = store.selectedEl
  snapOnce()
  const style = { ...(el.style || {}), [key]: v }
  store.patchElement(el.id, { style })
}

async function replaceImage(file) {
  const fd = new FormData()
  fd.append('file', file.raw, file.name)
  const up = await api.post(`/p/${store.token}/decks/${store.deckId}/uploads`, fd)
  store.uploads.push(up)
  store.snapshot()
  store.patchElement(store.selectedEl.id, { image_upload_id: up.id })
}
</script>

<style scoped>
.props { width: 260px; padding: 14px; border-left: 1px solid #e5e7eb; overflow-y: auto; }
.row { display: flex; align-items: center; justify-content: space-between; margin-top: 12px; }
h4 { margin: 8px 0; }
</style>
