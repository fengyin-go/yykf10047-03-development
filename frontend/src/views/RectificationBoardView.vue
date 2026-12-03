<template>
  <section class="page" data-testid="rectification-board">
    <header class="page-head">
      <div>
        <h2>整改责任看板</h2>
        <p class="page-desc">
          安全巡检人员按整改项领取各区域的整改事项并填写回执；回执提交后同步到偏差的整改清单。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink v-if="boardKey === 'rectification'" class="btn" data-testid="board-deviation-link" to="/deviation">
          返回偏差记录
        </RouterLink>
        <RouterLink v-else class="btn" data-testid="board-safety-link" to="/safety">
          返回安全巡检
        </RouterLink>
        <RouterLink class="btn" data-testid="board-lookup-link" to="/deviation/D31/lookup">
          按单号查回执
        </RouterLink>
        <button class="btn" data-testid="board-refresh" type="button" @click="reload">刷新看板</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">整改事项总数</span>
        <strong class="stat-value" data-testid="board-total">{{ board?.total ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待办整改项</span>
        <strong class="stat-value" data-testid="board-pending">{{ board?.待办总数 ?? 0 }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>整改区域</span>
        <input v-model="region" data-testid="board-region" placeholder="全部区域，如 东区 / 西区" />
      </label>
      <label class="filter-item">
        <span>关键字</span>
        <input v-model="keyword" data-testid="board-keyword" placeholder="偏差单号、描述、负责人" />
      </label>
      <label class="filter-item">
        <span>只看待办</span>
        <input v-model="actionable" type="checkbox" data-testid="board-actionable" />
      </label>
      <button class="btn" data-testid="board-query" type="submit">查询</button>
      <button class="btn ghost" data-testid="board-reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="board-error">{{ errorMessage }}</p>

    <div v-for="group in board?.groups ?? []" :key="group.偏差编号" class="board-group" :data-deviation="group.偏差编号">
      <h3 class="board-group-title">
        偏差 {{ group.偏差编号 }}
        <span class="board-group-desc">{{ group.偏差描述 }}</span>
        <span class="legend-item">待办 {{ group.待办 }}</span>
      </h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>整改事项</th>
            <th>整改区域</th>
            <th>整改要求</th>
            <th>所属偏差</th>
            <th>当前状态</th>
            <th>最新回执</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in group.整改项"
            :key="String(item.id)"
            :data-testid="`board-item-${item.id}`"
            :data-region="String(item.整改区域)"
            :data-status="String(item.status)"
          >
            <td>{{ item.id }}</td>
            <td>
              <span class="region-chip" :data-testid="`board-region-${item.id}`">{{ item.整改区域 }}</span>
            </td>
            <td>{{ item.整改要求 }}</td>
            <td>
              {{ item.有效偏差单号 || item.偏差单号 }}
              <small v-if="item.原偏差单号" class="muted">（原 {{ item.原偏差单号 }}）</small>
            </td>
            <td>{{ item.status }}</td>
            <td>
              <span v-if="item.回执编号" :data-testid="`board-receipt-${item.id}`">{{ item.回执编号 }}</span>
              <span v-else class="muted">未提交</span>
            </td>
            <td class="row-actions">
              <button
                v-for="action in item.可执行动作 ?? []"
                :key="action"
                class="link"
                type="button"
                :data-testid="`board-action-${item.id}-${action}`"
                @click="startAction(action, item)"
              >
                {{ action }}
              </button>
            </td>
          </tr>
        </tbody>
      </table></div>
    </div>
    <p v-if="loaded && !(board?.items ?? []).length" class="empty-state" data-testid="board-empty">
      当前没有需要办理的整改事项
    </p>

    <div v-if="activeItem && actionName" class="modal-backdrop" data-testid="rectification-modal">
      <form class="modal" @submit.prevent="confirmAction">
        <h3>{{ actionName }}：{{ activeItem.整改区域 }} · 偏差 {{ activeItem.有效偏差单号 || activeItem.偏差单号 }}</h3>
        <label class="create-field">
          <span>巡检人</span>
          <input v-model="inspector" data-testid="rectification-inspector" placeholder="安全巡检人员" />
        </label>
        <label v-if="actionName === '提交回执'" class="create-field">
          <span>整改意见</span>
          <textarea
            v-model="opinion"
            data-testid="rectification-opinion"
            rows="4"
            placeholder="填写本区域的整改结果与复核情况"
          ></textarea>
        </label>
        <p class="page-desc" data-testid="rectification-region-hint">
          本次操作只作用于{{ activeItem.整改区域 }}的整改事项，不回填其他区域。
        </p>
        <p v-if="modalError" class="error-text" role="alert">{{ modalError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="closeModal">取消</button>
          <button class="btn primary" data-testid="rectification-confirm" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '提交' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>{{ board?.items.length ?? 0 }} 个整改事项</span>
      <span v-if="lastMessage" data-testid="board-message">{{ lastMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { loadRectificationBoard, runAction } from '@/api/backend-service'
import { type BoardResult, type RectificationItem } from '@/data/rectification'

const props = defineProps<{ boardKey?: 'safety' | 'rectification' }>()
// 安全巡检看板与偏差页共用同一份整改账；默认取安全巡检视角。
const boardKey = props.boardKey ?? 'safety'
const board = ref<BoardResult | null>(null)
const region = ref('')
const keyword = ref('')
const actionable = ref(false)
const loaded = ref(false)
const errorMessage = ref('')
const lastMessage = ref('')

const activeItem = ref<RectificationItem | null>(null)
const actionName = ref('')
const inspector = ref('安全巡检员')
const opinion = ref('')
const modalError = ref('')
const submitting = ref(false)

async function reload() {
  errorMessage.value = ''
  try {
    board.value = await loadRectificationBoard(boardKey, {
      region: region.value.trim(),
      keyword: keyword.value.trim(),
      actionable: actionable.value,
    })
    loaded.value = true
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '整改看板读取失败'
  }
}

function resetFilters() {
  region.value = ''
  keyword.value = ''
  actionable.value = false
  void reload()
}

function startAction(action: string, item: RectificationItem) {
  if (action === '查看回执' || action === '查看并入回执') {
    lastMessage.value = item.回执编号
      ? `${item.整改区域}最新回执：${item.回执编号}（${item.整改意见 ?? ''}）`
      : `${item.整改区域}暂无回执`
    return
  }
  activeItem.value = item
  actionName.value = action
  inspector.value = item.巡检人 ?? item.领取人 ?? item.负责人 ?? '安全巡检员'
  opinion.value = action === '提交回执' ? String(item.整改意见 ?? '') : ''
  modalError.value = ''
}

function closeModal() {
  activeItem.value = null
  actionName.value = ''
  modalError.value = ''
}

async function confirmAction() {
  if (!activeItem.value) return
  submitting.value = true
  modalError.value = ''
  try {
    const values: Record<string, string> = {}
    if (inspector.value.trim()) values['巡检人'] = inspector.value.trim()
    if (actionName.value === '提交回执') {
      if (!opinion.value.trim()) throw new Error('请填写整改意见')
      values['整改意见'] = opinion.value.trim()
    }
    const result = await runAction('rectification', Number(activeItem.value.id), actionName.value, values)
    if (!result.ok) throw new Error(result.message)
    lastMessage.value = result.message
    closeModal()
    await reload()
  } catch (error) {
    modalError.value = error instanceof Error ? error.message : '整改操作失败'
  } finally {
    submitting.value = false
  }
}

onMounted(reload)
</script>
