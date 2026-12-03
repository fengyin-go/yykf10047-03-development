# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              20个业务模块配置
│   ├── src/views/RectificationBoardView.vue  整改责任看板
│   ├── src/views/DeviationBoardView.vue      偏差两区核对
│   ├── src/views/DeviationChecklistView.vue  偏差整改清单
│   ├── src/views/DeviationLookupView.vue     按单号查回执
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/rectification.py  整改看板/偏差清单/按单号查询接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/rect_ledger.py  整改项与回执的清单汇总
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          持久化数据仓库（SQLite）与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 偏差整改与回执

偏差记录按区域拆成整改事项，安全巡检人员从整改责任看板领取事项、填写回执，
回执签收后由偏差页核对两个区域是否都已办妥。

- 整改责任看板：`GET /api/rectification/board` 或 `GET /api/safety/board`
  （支持 `region`、`status`、`keyword`、`actionable` 筛选）
- 偏差核对视图：`GET /api/deviation/rectification/board`
- 偏差整改清单：`GET /api/deviation/{id}/checklist`
- 凭单号查回执：`GET /api/deviation/lookup?number=D31`（旧号、重复登记号同样可查）
- 合并重复偏差：`POST /api/deviation/merges`，表单：`偏差编号`、`重复单号`
- 看板办理回执：`POST /api/rectification/{整改项id}/actions`，
  动作 `领取整改` / `提交回执` / `恢复整改` / `签收回执`，表单带 `整改意见`、`巡检人`

规则要点：

- 同一偏差的东区、西区整改事项互相独立，某一区回执到达或中断都不影响另一区继续办理。
- 每个区域只有最新一份有效回执计入本轮；两区各有一份可对应的回执才算"本轮收齐"。
- 回执回包中断（回执撤回）会把原整改事项退回"整改中"，可以恢复原事项续做。
- 重复偏差合并后，原单号仍可查到登记来源、合并记录与已签收意见，且一份回执只计入一个有效事项。
- 偏差"偏差确认"会核对整改清单，区域未办妥时拒绝确认。
- 示例数据里的偏差 D31 分为东区、西区两件整改事项，另有一张描述重复的 D312 登记可供合并演示。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |
| 整改事项 | `rectification` | 整改事项 | 偏差单号、整改区域、整改要求 |
| 整改回执 | `rectification_receipt` | 整改回执 | 回执编号、整改意见、签收状态 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
