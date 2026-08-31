import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/admin/login' },
  { path: '/admin/login', component: () => import('../views/admin/LoginView.vue') },
  { path: '/admin', component: () => import('../views/admin/AdminHome.vue') },
  { path: '/p/:token', component: () => import('../views/p/ProjectListView.vue') },
  { path: '/p/:token/new', component: () => import('../views/p/NewDeckView.vue') },
  { path: '/p/:token/deck/:deckId', component: () => import('../views/p/DeckEditorView.vue') },
]

export default createRouter({ history: createWebHistory(), routes })
