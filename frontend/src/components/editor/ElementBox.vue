<template>
  <div v-if="visible" class="elbox" :class="{ selected: store.selId === el.id }"
       :style="boxStyle" @pointerdown.stop="onDown" @dblclick="startEdit"
       :data-elid="el.id">
    <!-- 文本 -->
    <template v-if="el.type === 'text'">
      <div v-if="!editing" class="txt" :style="txtStyle">{{ el.text }}</div>
      <div v-else ref="editRef" class="txt editing" :style="txtStyle" contenteditable
           @blur="finishEdit" @keydown.delete.stop @pointerdown.stop></div>
    </template>
    <!-- 图片 -->
    <img v-else-if="el.type === 'image' && src" :src="src" class="img" draggable="false" />
    <div v-else-if="el.type === 'image'" class="img empty">图片</div>
    <!-- 形状 -->
    <div v-else class="shape" :style="{ background: el.fill }"></div>
    <!-- 控制点 -->
    <template v-if="store.selId === el.id && !el.locked">
      <div v-for="h in handles" :key="h" class="handle" :class="h"
           :style="handleStyle(h)" @pointerdown.stop="startResize($event, h)"></div>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { useDeckStore } from '../../stores/deck'

const props = defineProps({ el: Object, scale: Number })
const store = useDeckStore()
const editing = ref(false)
const editRef = ref(null)

const visible = computed(() => !editing.value || true)
const src = computed(() => props.el.type === 'image' ? store.imageUrl(props.el.image_upload_id) : '')

const boxStyle = computed(() => ({
  position: 'absolute',
  left: props.el.x * props.scale + 'px',
  top: props.el.y * props.scale + 'px',
  width: props.el.w * props.scale + 'px',
  height: props.el.h * props.scale + 'px',
  outline: store.selId === props.el.id ? '2px solid #409eff' : 'none',
  cursor: props.el.locked ? 'default' : 'move',
}))

const txtStyle = computed(() => {
  const st = props.el.style || {}
  return {
    fontSize: st.font_size * props.scale + 'px',
    fontWeight: st.bold ? 'bold' : 'normal',
    color: st.color,
    textAlign: st.align || 'left',
    width: '100%', height: '100%',
    display: 'flex', alignItems: 'flex-start',
    overflow: 'hidden', outline: 'none',
    lineHeight: 1.35,
    justifyContent: st.align === 'center' ? 'center' : 'flex-start',
  }
})

const handles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']
function handleStyle(h) {
  const size = 10
  const pos = {
    nw: [0, 0], n: [0.5, 0], ne: [1, 0], e: [1, 0.5], se: [1, 1],
    s: [0.5, 1], sw: [0, 1], w: [0, 0.5],
  }[h]
  return {
    position: 'absolute',
    width: size + 'px', height: size + 'px',
    background: '#fff', border: '1px solid #409eff', borderRadius: '2px',
    left: `calc(${pos[0] * 100}% - ${size / 2}px)`,
    top: `calc(${pos[1] * 100}% - ${size / 2}px)`,
    cursor: h + '-resize',
  }
}

function onDown(e) {
  if (props.el.locked || editing.value) return
  store.selId = props.el.id
  const startX = e.clientX, startY = e.clientY
  const ox = props.el.x, oy = props.el.y
  let moved = false
  const move = (ev) => {
    const dx = (ev.clientX - startX) / props.scale
    const dy = (ev.clientY - startY) / props.scale
    if (!moved && (Math.abs(dx) > 1 || Math.abs(dy) > 1)) { moved = true; store.snapshot() }
    if (moved) store.patchElement(props.el.id, {
      x: Math.max(0, Math.min(960 - props.el.w, ox + dx)),
      y: Math.max(0, Math.min(540 - props.el.h, oy + dy)),
    })
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

function startResize(e, h) {
  e.preventDefault()
  const startX = e.clientX, startY = e.clientY
  const o = { x: props.el.x, y: props.el.y, w: props.el.w, h: props.el.h }
  store.snapshot()
  const move = (ev) => {
    let dx = (ev.clientX - startX) / props.scale
    let dy = (ev.clientY - startY) / props.scale
    let { x, y, w, h: hh } = o
    if (h.includes('e')) w = Math.max(40, o.w + dx)
    if (h.includes('s')) hh = Math.max(20, o.h + dy)
    if (h.includes('w')) { w = Math.max(40, o.w - dx); x = o.x + (o.w - w) }
    if (h.includes('n')) { hh = Math.max(20, o.h - dy); y = o.y + (o.h - hh) }
    store.patchElement(props.el.id, { x, y, w, h: hh })
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

async function startEdit() {
  if (props.el.locked || props.el.type !== 'text' || editing.value) return
  editing.value = true
  await nextTick()
  const node = editRef.value
  if (node) {
    node.innerText = props.el.text || ''
    node.focus()
  }
}

function finishEdit(e) {
  editing.value = false
  const text = e.target.innerText.trim()
  if (text !== props.el.text) {
    store.snapshot()
    store.patchElement(props.el.id, { text })
  }
}
</script>

<style scoped>
.elbox { box-sizing: border-box; }
.txt.editing { cursor: text; background: rgba(64, 158, 255, 0.05); }
.img { width: 100%; height: 100%; object-fit: cover; }
.img.empty { display: flex; align-items: center; justify-content: center;
             background: #eef1f6; color: #999; }
.shape { width: 100%; height: 100%; }
.handle { z-index: 5; }
</style>
