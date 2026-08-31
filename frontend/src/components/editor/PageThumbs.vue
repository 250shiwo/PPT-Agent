<template>
  <div class="thumbs">
    <div v-for="(p, i) in store.deck.pages" :key="p.id" class="thumb"
         :class="{ active: i === store.pageIdx }" @click="store.pageIdx = i">
      <div class="mini">
        <div v-for="el in p.elements" :key="el.id" class="mini-el"
             :style="{ left: el.x / 960 * 100 + '%', top: el.y / 540 * 100 + '%',
                       width: el.w / 960 * 100 + '%', height: el.h / 540 * 100 + '%',
                       background: el.type === 'shape' ? (el.fill || '#ccc')
                         : el.type === 'image' ? '#b3d8ff' : '#dcdfe6' }"></div>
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
import { ArrowUp, ArrowDown, Delete } from '@element-plus/icons-vue'
import { useDeckStore } from '../../stores/deck'
const store = useDeckStore()
</script>

<style scoped>
.thumbs { width: 170px; overflow-y: auto; padding: 10px; background: #f7f8fa; height: 100%; }
.thumb { margin-bottom: 10px; cursor: pointer; border: 2px solid transparent; border-radius: 4px; }
.thumb.active { border-color: #409eff; }
.mini { width: 100%; aspect-ratio: 16/9; background: #fff; position: relative; border-radius: 3px; overflow: hidden; }
.mini-el { position: absolute; border-radius: 1px; }
.ops { display: flex; gap: 8px; justify-content: center; padding: 2px; color: #909399; }
.add { width: 100%; }
</style>
