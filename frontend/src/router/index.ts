import { createRouter, createWebHistory } from 'vue-router'

import DeviationBoardView from '@/views/DeviationBoardView.vue'
import DeviationChecklistView from '@/views/DeviationChecklistView.vue'
import DeviationLookupView from '@/views/DeviationLookupView.vue'
import Overview from '@/views/Overview.vue'
import RectificationBoardView from '@/views/RectificationBoardView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 固定路径必须排在 /:moduleKey 前面，否则会被动态参数抢先匹配。
    {
      path: '/safety/board',
      name: 'safety-board',
      component: RectificationBoardView,
      props: { boardKey: 'rectification' },
    },
    {
      path: '/deviation/board',
      name: 'deviation-board',
      component: DeviationBoardView,
    },
    {
      path: '/deviation/:deviationKey/lookup',
      name: 'deviation-lookup',
      component: DeviationLookupView,
      props: true,
    },
    {
      path: '/deviation/:deviationKey/checklist',
      name: 'deviation-checklist',
      component: DeviationChecklistView,
      props: (route) => ({
        deviationKey: String(route.params.deviationKey ?? ''),
        entryId: route.query.entryId ? String(route.query.entryId) : undefined,
      }),
    },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
