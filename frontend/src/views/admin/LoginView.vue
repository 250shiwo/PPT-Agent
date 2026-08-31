<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2>PPTAgent 管理端</h2>
      <el-form @submit.prevent="login">
        <el-form-item>
          <el-input v-model="password" type="password" placeholder="管理密码" show-password @keyup.enter="login" />
        </el-form-item>
        <el-button type="primary" style="width:100%" :loading="loading" @click="login">登录</el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../../api'

const password = ref('')
const loading = ref(false)
const router = useRouter()

async function login() {
  if (!password.value) return
  loading.value = true
  try {
    const data = await api.post('/admin/login', { password: password.value })
    localStorage.setItem('admin_token', data.access_token)
    router.push('/admin')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-wrap { display: flex; justify-content: center; align-items: center; height: 100vh; background: #f0f2f5; }
.login-card { width: 360px; text-align: center; }
</style>
