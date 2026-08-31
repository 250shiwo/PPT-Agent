<template>
  <div class="admin">
    <header>
      <h2>PPTAgent 管理端</h2>
      <el-button @click="$router.push('/admin/login')">退出</el-button>
    </header>

    <el-row :gutter="16" class="stats">
      <el-col :span="6" v-for="s in statCards" :key="s.label">
        <el-card><div class="stat-num">{{ s.value }}</div><div>{{ s.label }}</div></el-card>
      </el-col>
    </el-row>

    <el-card>
      <div style="margin-bottom:12px">
        <el-button type="primary" @click="dialog = true">生成 Token</el-button>
      </div>
      <el-table :data="items" stripe>
        <el-table-column prop="token" label="Token">
          <template #default="{ row }">
            <el-link type="primary" @click="copyLink(row)">{{ row.token }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="用量" width="100">
          <template #default="{ row }">{{ row.used_count }} / {{ row.max_uses }}</template>
        </el-table-column>
        <el-table-column prop="deck_count" label="项目数" width="80" />
        <el-table-column prop="note" label="备注" width="140" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.disabled ? 'danger' : 'success'">{{ row.disabled ? '已禁用' : '有效' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170">
          <template #default="{ row }">{{ (row.created_at || '').replace('T', ' ').slice(0, 19) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" @click="copyLink(row)">复制链接</el-button>
            <el-button size="small" :type="row.disabled ? 'success' : 'danger'" @click="toggle(row)">
              {{ row.disabled ? '启用' : '禁用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialog" title="生成 Token" width="420">
      <el-form label-width="90px">
        <el-form-item label="可生成次数">
          <el-input-number v-model="form.max_uses" :min="1" :max="999" />
        </el-form-item>
        <el-form-item label="有效期(天)">
          <el-input-number v-model="form.expires_days" :min="0" :max="3650" placeholder="0=永久" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" placeholder="如：闲鱼订单号" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="create">生成并复制链接</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../api'

const stats = ref({})
const items = ref([])
const dialog = ref(false)
const creating = ref(false)
const form = ref({ max_uses: 1, expires_days: 0, note: '' })

const statCards = computed(() => [
  { label: 'Token 总数', value: stats.value.tokens_total ?? 0 },
  { label: 'PPT 项目', value: stats.value.decks_total ?? 0 },
  { label: '生成成功', value: stats.value.gen_success ?? 0 },
  { label: '生成失败', value: stats.value.gen_failed ?? 0 },
])

async function load() {
  stats.value = await api.get('/admin/stats')
  const data = await api.get('/admin/tokens')
  items.value = data.items
}

async function create() {
  creating.value = true
  try {
    const data = await api.post('/admin/tokens', {
      max_uses: form.value.max_uses,
      expires_days: form.value.expires_days || null,
      note: form.value.note || null,
    })
    copyLink(data)
    dialog.value = false
    await load()
  } finally {
    creating.value = false
  }
}

async function copyLink(row) {
  const link = `${location.origin}/p/${row.token}`
  try {
    await navigator.clipboard.writeText(link)
    ElMessage.success(`链接已复制：${link}`)
  } catch {
    // 非 HTTPS 环境 clipboard 不可用：弹窗展示链接，保证不丢
    ElMessageBox.alert(link, '请手动复制链接')
  }
}

async function toggle(row) {
  await api.patch(`/admin/tokens/${row.id}`, { disabled: !row.disabled })
  await load()
}

onMounted(load)
</script>

<style scoped>
.admin { max-width: 1100px; margin: 0 auto; padding: 20px; }
header { display: flex; justify-content: space-between; align-items: center; }
.stats { margin: 16px 0; }
.stat-num { font-size: 24px; font-weight: bold; }
</style>
