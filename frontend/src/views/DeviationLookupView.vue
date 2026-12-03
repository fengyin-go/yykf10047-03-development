<template>
  <section class="page" data-testid="deviation-lookup">
    <header class="page-head">
      <div>
        <h2>按单号查偏差回执</h2>
        <p class="page-desc">
          重复偏差合并后仍可用旧单号查询：能看到登记来源、合并去向和已签收的整改意见。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" data-testid="lookup-back" to="/deviation">返回偏差记录</RouterLink>
      </div>
    </header>

    <form class="filter-bar" @submit.prevent="search">
      <label class="filter-item">
        <span>偏差单号</span>
        <input v-model="number" data-testid="lookup-number" placeholder="如 D31 或旧单号 D312" />
      </label>
      <button class="btn primary" data-testid="lookup-submit" type="submit" :disabled="loading">
        {{ loading ? '查询中…' : '查询' }}
      </button>
    </form>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="lookup-error">{{ errorMessage }}</p>

    <div v-if="result" class="stat-row">
      <article class="stat-card">
        <span class="stat-label">查询单号</span>
        <strong class="stat-value" data-testid="lookup-query-number">{{ result.单号 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">有效偏差</span>
        <strong class="stat-value" data-testid="lookup-effective-number">{{ result.有效单号 ?? '—' }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">登记来源</span>
        <strong class="stat-value" data-testid="lookup-source">{{ result.登记来源 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">本轮收齐</span>
        <strong class="stat-value" data-testid="lookup-collected" :data-collected="String(result.本轮收齐)">
          {{ result.本轮收齐 ? '已收齐' : '未收齐' }}
        </strong>
      </article>
    </div>

    <p v-if="result?.已合并" data-testid="lookup-merged-hint">
      该登记已合并到 <strong>{{ result.合并到 }}</strong>，原单号下的回执仍保留并可查询。
    </p>

    <div v-if="result" class="merge-log">
      <h3>合并记录</h3>
      <ul>
        <li v-for="log in result.合并记录" :key="log.id" :data-testid="`lookup-merge-${log.id}`">
          原单号 {{ log.原单号 }} 并入 {{ log.目标单号 }}
          <span v-if="log.原登记来源">（来源：{{ log.原登记来源 }}）</span>
          <span v-if="log.合并人">，合并人：{{ log.合并人 }}</span>
        </li>
        <li v-if="!result.合并记录.length" class="muted">无合并记录</li>
      </ul>
    </div>

    <h3>已有回执</h3>
    <div class="table-scroll"><table class="data-table" data-testid="lookup-receipts">
      <thead>
        <tr>
          <th>回执编号</th>
          <th>原单号</th>
          <th>区域</th>
          <th>整改意见</th>
          <th>巡检人</th>
          <th>签收状态</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="receipt in result?.已有回执 ?? []" :key="String(receipt.id)" :data-testid="`lookup-receipt-${receipt.id}`">
          <td>{{ receipt.回执编号 }}</td>
          <td>{{ receipt.原偏差单号 ?? '—' }}</td>
          <td>{{ receipt.区域 }}</td>
          <td>{{ receipt.整改意见 }}</td>
          <td>{{ receipt.巡检人 ?? '—' }}</td>
          <td>{{ receipt.签收状态 }}</td>
        </tr>
        <tr v-if="!(result?.已有回执 ?? []).length">
          <td colspan="6" class="empty-state">该单号下还没有回执</td>
        </tr>
      </tbody>
    </table></div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { lookupDeviation } from '@/api/backend-service'
import type { LookupResult } from '@/data/rectification'

const props = defineProps<{ deviationKey?: string }>()
const number = ref(props.deviationKey ?? 'D31')
const result = ref<LookupResult | null>(null)
const errorMessage = ref('')
const loading = ref(false)

async function search() {
  const query = number.value.trim()
  if (!query) {
    errorMessage.value = '请输入偏差单号'
    return
  }
  loading.value = true
  errorMessage.value = ''
  try {
    result.value = await lookupDeviation(query)
  } catch (error) {
    result.value = null
    errorMessage.value = error instanceof Error ? error.message : '查询失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (number.value) void search()
})
</script>
