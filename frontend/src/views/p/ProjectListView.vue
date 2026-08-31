<template>
  <div class="plist">
    <el-card class="head">
      <div class="head-row">
        <h2>AI PPT 生成服务</h2>
        <div>
          <el-tag>剩余生成次数：{{ info.remaining }} / {{ info.max_uses }}</el-tag>
          <el-button type="primary" style="margin-left:12px" :disabled="!info.can_generate"
                     @click="$router.push(`/p/${token}/new`)">新建 PPT</el-button>
        </div>
      </div>
    </el-card>

    <el-empty v-if="!info.decks?.length" description="还没有项目，点击右上角新建" />

    <el-row :gutter="16">
      <el-col :span="8" v-for="d in info.decks" :key="d.id" style="margin-top:16px">
        <el-card>
          <h3>{{ d.title }}</h3>
          <el-tag size="small" :type="statusType(d.status)">{{ statusText(d.status) }}</el-tag>
          <div class="ops">
            <el-button size="small" type="primary" @click="$router.push(`/p/${token}/deck/${d.id}`)">
              {{ d.status === 'ready' ? '编辑' : '查看' }}
            </el-button>
            <el-button size="small" :disabled="d.status !== 'ready'"
                       @click="download(d.id)">下载</el-button>
            <el-button size="small" type="danger" @click="del(d.id)">删除</el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../api'

const route = useRoute()
const token = route.params.token
const info = ref({ decks: [] })

const statusText = (s) => ({ draft: '草稿', generating: '生成中', ready: '已完成', failed: '失败' }[s] || s)
const statusType = (s) => ({ draft: 'info', generating: 'warning', ready: 'success', failed: 'danger' }[s] || 'info')

async function load() {
  info.value = await api.get(`/p/${token}`)
}

function download(id) {
  window.open(`/api/p/${token}/decks/${id}/download`)
}

async function del(id) {
  await ElMessageBox.confirm('删除后不可恢复，确定？', '提示', { type: 'warning' })
  await api.delete(`/p/${token}/decks/${id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.plist { max-width: 1100px; margin: 0 auto; padding: 20px; }
.head-row { display: flex; justify-content: space-between; align-items: center; }
.ops { margin-top: 12px; }
</style>
