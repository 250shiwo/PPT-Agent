import { defineStore } from 'pinia'
import api from '../api'

export const useDeckStore = defineStore('deck', {
  state: () => ({
    token: '', deckId: null,
    deck: { pages: [] },
    uploads: [],
    pageIdx: 0,
    selId: null,
    history: [], future: [],
    dirty: false,
  }),
  getters: {
    page(state) { return state.deck.pages[state.pageIdx] || { elements: [] } },
    selectedEl(state) {
      return this.page.elements.find((e) => e.id === state.selId) || null
    },
    imageUrl(state) {
      return (id) => {
        const up = state.uploads.find((u) => u.id === id)
        return up ? up.file_url : ''
      }
    },
  },
  actions: {
    load(deckData) {
      this.deck = deckData.deck_json || { pages: [] }
      this.uploads = deckData.uploads || []
      this.pageIdx = 0
      this.selId = null
      this.history = []
      this.future = []
    },
    snapshot() {
      this.history.push(JSON.stringify(this.deck))
      if (this.history.length > 50) this.history.shift()
      this.future = []
      this.dirty = true
      this.queueSave()
    },
    undo() {
      if (!this.history.length) return
      this.future.push(JSON.stringify(this.deck))
      this.deck = JSON.parse(this.history.pop())
      this.dirty = true
      this.queueSave()
    },
    redo() {
      if (!this.future.length) return
      this.history.push(JSON.stringify(this.deck))
      this.deck = JSON.parse(this.future.pop())
      this.dirty = true
      this.queueSave()
    },
    patchElement(elId, patch) {
      const el = this.page.elements.find((e) => e.id === elId)
      if (el) Object.assign(el, patch)
      this.dirty = true
      this.queueSave()
    },
    removeElement(elId) {
      const i = this.page.elements.findIndex((e) => e.id === elId)
      if (i >= 0 && !this.page.elements[i].locked) {
        this.snapshot()
        this.page.elements.splice(i, 1)
        if (this.selId === elId) this.selId = null
      }
    },
    addPage(layout) {
      this.snapshot()
      this.deck.pages.push({
        id: 'p' + Date.now(), layout,
        elements: [{ id: 'e' + Date.now(), type: 'text', x: 80, y: 200, w: 500, h: 60,
                     text: '点击编辑文字', style: { font_size: 24, bold: false, color: '#333333', align: 'left' } }],
      })
      this.pageIdx = this.deck.pages.length - 1
    },
    delPage(i) {
      if (this.deck.pages.length <= 1) return
      this.snapshot()
      this.deck.pages.splice(i, 1)
      this.pageIdx = Math.min(this.pageIdx, this.deck.pages.length - 1)
    },
    movePage(i, dir) {
      const j = i + dir
      if (j < 0 || j >= this.deck.pages.length) return
      this.snapshot()
      const [p] = this.deck.pages.splice(i, 1)
      this.deck.pages.splice(j, 0, p)
      this.pageIdx = j
    },
    _saveTimer: null,
    queueSave() {
      clearTimeout(this._saveTimer)
      this._saveTimer = setTimeout(() => this.save(), 1500)
    },
    async save() {
      if (!this.dirty) return
      await api.put(`/p/${this.token}/decks/${this.deckId}/json`, this.deck)
      this.dirty = false
    },
    async export() {
      await this.save()
      await api.post(`/p/${this.token}/decks/${this.deckId}/export`)
      window.open(`/api/p/${this.token}/decks/${this.deckId}/download`)
    },
  },
})
