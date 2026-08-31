<template>
  <div class="thumbs" ref="thumbsRef">
    <div v-for="(p, i) in store.deck.pages" :key="p.id" class="thumb"
         :class="{ active: i === store.pageIdx }" @click="store.pageIdx = i">
      <div class="mini">
  <!-- 960x540 内页整体缩放：真实渲染文字/图片/色块，所见即所得 -->
        <div class="mini-inner" :style="{ transform: `scale(${miniScale})` }">
          <div v-for="el in p.elements" :key="el.id" class="mini-el" :style="elStyle(el)">
            <img v-if="el.type === 'image' && imgSrc(el)" :src="imgSrc(el)" class="mini-img" draggable="false" />
            <template v-else-if="el.type === 'text'">{{ el.text }}</template>
          </div>
        </div>
      </div>
      <div class="ops">
        <el-icon @click.stop="store.movePage(i, -1)"><ArrowUp /></el-icon>
        <el-icon @click.stop="store.movePage(i, 1)"><ArrowDown /></el-icon>
        <el-icon @click.stop="store.delPage(i)"><Delete /></el-icon>
      </div>
    </div>
    <el-button class="add" @click="store.addPage('content')">+ 添加页</el-button>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { ArrowUp, ArrowDown, Delete } from '@element-plus/icons-vue'
import { useDeckStore } from '../../stores/deck'

const store = useDeckStore()
const thumbsRef = ref(null)
const miniScale = ref(0.15)
let ro = null

function imgSrc(el) {
  return el.type === 'image' ? store.imageUrl(el.image_upload_id) : ''
}

// 元素样式与画布一致：960x540 坐标 + 原始字号，靠外层 transform 整体缩小
//（图形缩放不受浏览器最小字号限制，缩略图里小字依然平滑）
function elStyle(el) {
  const base = { left: el.x + 'px', top: el.y + 'px', width: el.w + 'px', height: el.h + 'px' }
  if (el.type === 'shape') return { ...base, background: el.fill || '#ccc' }
  if (el.type === 'image') return base
  const st = el.style || {}
  return {
    ...base,
    fontSize: (st.font_size || 18) + 'px',
    fontWeight: st.bold ? 'bold' : 'normal',
    color: st.color || '#333333',
    textAlign: st.align || 'left',
    lineHeight: 1.35,
    overflow: 'hidden',
  }
}

onMounted(() => {
  ro = new ResizeObserver((entries) => {
    for (const e of entries) miniScale.value = e.contentRect.width / 960
  })
  ro.observe(thumbsRef.value)
})
onUnmounted(() => ro && ro.disconnect())
</script>

<style scoped>
.thumbs { width: 170px; overflow-y: auto; padding: 10px; background: #f7f8fa; height: 100%; }
.thumb { margin-bottom: 10px; cursor: pointer; border:  2px solid transparent; border-radius: 4px; }
.thumb.active { border-color: #409eff; }
.mini { width: 100%; aspect-ratio: 16/9; background: #fff; position: relative; border-radius: 3px;
        overflow: hidden; box-shadow: inset 0 0 0 1px #e5e7eb; }
.mini-inner { width: 960px; height: 540px; transform-origin: top left; position: relative; }
.mini-el { position: absolute; word-break: break-all; }
.mini-img { width: 100%; height: 100%; object-fit: cover; }
.ops { display: flex; gap: 8px; justify-content: center; padding: 2px; color: #909399; }
.add { width: 100%; }
</style>
