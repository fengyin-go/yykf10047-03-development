<template>
  <section class="page" data-testid="deviation-checklist">
    <header class="page-head">
      <div>
        <h2>偏差 {{ boardNumber }} 整改清单</h2>
        <p class="page-desc">
          两个区域的整改事项与回执各自对应；只有两区都办妥、各有一份可对应的回执，才显示本轮收齐。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="checklist-refresh" type="button" @click="reload">刷新清单</button>
        <RouterLink class="btn" data-testid="checklist-back" to="/deviation">返回偏差记录</RouterLink>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="checklist-error">{{ errorMessage }}</p>

    <div v-if="checklist" class="stat-row">
      <article class="stat-card">
        <span class="stat-label">需要办理的区域</span>
        <strong class="stat-value" data-testid="checklist-regions">{{ checklist.整改区域.join('、') || '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已办妥区域</span>
        <strong class="stat-value" data-testid="checklist-done">{{ checklist.已收齐区域.join('、') || '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待办区域</span>
        <strong class="stat-value" data-testid="checklist-pending">{{ checklist.待办区域.join('、') || '无' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">本轮收齐</span>
        <strong class="stat-value" data-testid="checklist-collected" :data-collected="String(checklist.本轮收齐)">
          {{ checklist.本轮收齐 ? '已收齐' : '未收齐' }}
        </strong>
      </article>
    </div>

    <div class="table-scroll"><table class="data-table" data-testid="checklist-table">
      <thead>
        <tr>
          <th>整改区域</th>
          <th>整改事项</th>
          <th>当前状态</th>
          <th>对应回执</th>
          <th>巡检人</th>
          <th>整改意见</th>
          <th>签收状态</th>
          <th>是否办妥</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="region in checklist?.分区 ?? []"
          :key="region.区域"
          :data-testid="`checklist-region-${region.区域}`"
          :data-region="region.区域"
          :data-done="String(region.办妥)"
        >
          <td>{{ region.区域 }}</td>
          <td>{{ region.整改项id ?? '—' }}</td>
          <td>{{ statusOf(region.整改项id) }}</td>
          <td>{{ region.回执编号 ?? '未提交' }}</td>
          <td>{{ region.巡检人 ?? '—' }}</td>
          <td>{{ region.整改意见 ?? '—' }}</td>
          <td>{{ region.签收状态 }}</td>
          <td>{{ region.办妥 ? '已办妥' : '待办理' }}</td>
        </tr>
        <tr v-if="!(checklist?.分区 ?? []).length">
          <td colspan="8" class="empty-state">该偏差还没有拆分区域的整改事项</td>
        </tr>
      </tbody>
    </table></div>

    <h3>回执记录</h3>
    <div class="table-scroll"><table class="data-table" data-testid="checklist-receipts">
      <thead>
        <tr>
          <th>回执编号</th>
          <th>偏差单号</th>
          <th>原单号</th>
          <th>区域</th>
          <th>整改意见</th>
          <th>巡检人</th>
          <th>状态</th>
          <th>是否计入本轮</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="receipt in checklist?.回执 ?? []"
          :key="String(receipt.id)"
          :data-testid="`checklist-receipt-${receipt.id}`"
          :data-counted="String(receipt.计入)"
        >
          <td>{{ receipt.回执编号 }}</td>
          <td>{{ receipt.有效偏差单号 ?? receipt.偏差单号 }}</td>
          <td>{{ receipt.原偏差单号 ?? '—' }}</td>
          <td>{{ receipt.区域 }}</td>
          <td>{{ receipt.整改意见 }}</td>
          <td>{{ receipt.巡检人 ?? '—' }}</td>
          <td>{{ receipt.状态 }}</td>
          <td>{{ receipt.计入 ? '计入' : receipt.计入说明 ?? '未计入' }}</td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="checklist?.合并记录?.length" class="merge-log" data-testid="checklist-merge-log">
      <h3>合并记录</h3>
      <ul>
        <li v-for="log in checklist.合并记录" :key="log.id">
          原单号 {{ log.原单号 }} 并入 {{ log.目标单号 }}（来源：{{ log.原登记来源 }}）
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { loadDeviationChecklist } from '@/api/backend-service'
import type { ChecklistResult } from '@/data/rectification'

const props = defineProps<{ deviationKey: string; entryId?: string }>()
const boardNumber = computed(() => props.deviationKey)

const checklist = ref<ChecklistResult | null>(null)
const errorMessage = ref('')

function statusOf(itemId: number | null | undefined): string {
  if (!itemId) return '—'
  const item = checklist.value?.整改项.find((row) => Number(row.id) === Number(itemId))
  return item ? String(item.status) : '—'
}

async function reload() {
  errorMessage.value = ''
  try {
    const entryId = Number(props.entryId)
    if (!Number.isFinite(entryId)) throw new Error('缺少偏差记录编号')
    checklist.value = await loadDeviationChecklist(entryId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '偏差整改清单读取失败'
  }
}

onMounted(reload)
</script>
