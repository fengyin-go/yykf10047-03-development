<template>
  <section class="page" data-testid="deviation-board">
    <header class="page-head">
      <div>
        <h2>偏差整改核对</h2>
        <p class="page-desc">
          按偏差汇总两个区域的整改项与回执：两区都办妥且各有一份可对应的回执，才显示本轮收齐。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" data-testid="deviation-board-back" to="/deviation">返回偏差记录</RouterLink>
        <RouterLink class="btn" data-testid="deviation-board-lookup" to="/deviation/D31/lookup">按单号查回执</RouterLink>
        <button class="btn" data-testid="deviation-board-refresh" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="deviation-board-error">{{ errorMessage }}</p>

    <div class="table-scroll"><table class="data-table" data-testid="deviation-board-table">
      <thead>
        <tr>
          <th>偏差编号</th>
          <th>偏差描述</th>
          <th>状态</th>
          <th>区域与回执</th>
          <th>待办区域</th>
          <th>本轮收齐</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="String(row.id)"
          :data-testid="`deviation-board-row-${row.偏差编号}`"
          :data-collected="String(row.本轮收齐)"
        >
          <td>{{ row.偏差编号 }}</td>
          <td>{{ row.偏差描述 }}</td>
          <td>{{ row.状态 }}</td>
          <td>
            <ul class="region-list">
              <li
                v-for="region in row.分区"
                :key="region.区域"
                :data-testid="`deviation-board-region-${row.偏差编号}-${region.区域}`"
                :data-done="String(region.办妥)"
              >
                <span class="region-chip">{{ region.区域 }}</span>
                <span>{{ region.办妥 ? '已办妥' : '待办理' }}</span>
                <span class="muted">{{ region.回执编号 ?? '暂无回执' }}</span>
                <span v-if="region.整改意见" class="muted">｜{{ region.整改意见 }}</span>
              </li>
            </ul>
          </td>
          <td>{{ row.待办区域.join('、') || '无' }}</td>
          <td>
            <strong :data-testid="`deviation-board-collected-${row.偏差编号}`">
              {{ row.本轮收齐 ? '已收齐' : '未收齐' }}
            </strong>
          </td>
          <td class="row-actions">
            <RouterLink
              class="link"
              :to="`/deviation/${row.偏差编号}/checklist?entryId=${row.id}`"
              :data-testid="`deviation-board-checklist-${row.偏差编号}`"
            >
              整改清单
            </RouterLink>
            <RouterLink
              class="link"
              :to="`/deviation/${row.偏差编号}/lookup`"
              :data-testid="`deviation-board-lookup-${row.偏差编号}`"
            >
              查回执
            </RouterLink>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td colspan="7" class="empty-state">暂无偏差记录</td>
        </tr>
      </tbody>
    </table></div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { loadDeviationBoard } from '@/api/backend-service'
import type { DeviationBoardRow } from '@/data/rectification'

const rows = ref<DeviationBoardRow[]>([])
const errorMessage = ref('')

async function reload() {
  errorMessage.value = ''
  try {
    rows.value = (await loadDeviationBoard()).items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '偏差整改核对视图读取失败'
  }
}

onMounted(reload)
</script>
