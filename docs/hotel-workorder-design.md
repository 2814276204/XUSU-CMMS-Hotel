# 酒店行业工单系统详细设计

- 版本：v1.1（Phase 1 实施验收 + 品牌定制 + 上线加固）
- 日期：2026-12-31
- 项目：`workorder`（FastAPI + PostgreSQL + 原生 HTML/JavaScript + Nginx + Docker Compose）
- 文档状态：与当前代码、迁移脚本和部署配置保持一致
- 说明：第 1–12 节为酒店行业化设计方案，第 15 节记录 Phase 1 的实际落地内容、与设计稿的差异及验收结果。
- 相关文档：[README](../README.md)、[.env.example](../.env.example)

## 目录

- [1. 目标与范围](#1-目标与范围)
- [2. 业务角色与权限模型](#2-业务角色与权限模型)
- [3. 核心业务流程](#3-核心业务流程)
- [4. 数据模型设计](#4-数据模型设计)
- [5. 状态机与事件设计](#5-状态机与事件设计)
- [6. SLA 与超时设计](#6-sla-与超时设计)
- [7. 接口设计（Phase 1）](#7-接口设计phase-1)
- [8. 前端与交互设计](#8-前端与交互设计)
- [9. 安全、隐私与运维设计](#9-安全隐私与运维设计)
- [10. 通知与外部集成](#10-通知与外部集成)
- [11. 报表与指标定义](#11-报表与指标定义)
- [12. 分阶段实施路线](#12-分阶段实施路线)
- [13. 风险与待确认问题](#13-风险与待确认问题)
- [14. 附：现有接口/模型与改造映射](#14-附现有接口模型与改造映射)
- [15. Phase 1 实施与验收记录](#15-phase-1-实施与验收记录2026-12-31)

## 1. 目标与范围

### 1.1 背景

当前系统已具备：

- 本地账号 + LDAP（iRedMail/OpenLDAP）登录，本地管理员后备账号
- 三种角色：管理员（admin）、技术员（technician）、报修人（requester）
- 工单字段：编号、标题、描述、状态、优先级、创建人、负责人、截止时间
- 状态：`open`、`in_progress`、`pending`、`closed`
- 权限：报修人仅能查看和修改本人未处理工单；管理员/技术员可管理全部工单；仅管理员可删除工单和管理用户

面向酒店行业后，需要补充的核心能力是：**空间定位（楼栋/楼层/房号/区域）、维修类别、房态影响（OOO/OOS）、SLA 与超时升级、现场照片与沟通记录、移动端现场作业、部门/主管协作、巡检与预防性维护、备件与外包维保、经营报表**。

### 1.2 本期设计范围

本文档覆盖完整目标架构，并通过“阶段划分”区分首期与后续。首期（Phase 1）聚焦：

1. 酒店空间与分类模型（楼栋、楼层、房间、区域、维修类别）
2. 工单扩展字段（位置、类别、来源、影响范围、房态标记、SLA 时间）
3. 评论与操作历史（时间线）
4. 附件（现场照片，本地存储）
5. 状态机优化（增加待验收、取消、重新打开规则）
6. 部门与角色扩展（部门、主管、数据范围）
7. 移动端适配与扫码报修
8. 超时提醒与邮件通知（使用现有 iRedMail）
9. 基础统计报表（响应时长、修复时长、超时率、类别/楼层分布、导出 CSV）

不在首期：完整资产台账、备件库存、PMS 实时对接、多门店隔离、复杂巡检排程。但数据模型为其预留。

> **实施状态（2026-12-31）**：以上 9 项 Phase 1 能力已全部实现并通过验收（部分能力以简化方式落地，差异见 15.2）。核心代码位于 `app/`、`frontend/`，数据库迁移链为 `0001_initial → 0002_hotel_mvp → 0003_branding → 0004_password_security`。

### 1.3 设计原则

- 向后兼容：现有数据与 API 行为尽量保持，新增字段可空或有默认值，通过 Alembic 增量迁移。
- 简单优先：酒店 24 小时运营，操作路径要短；移动端单手可完成接单、拍照、完工。
- 最小隐私：工单中不记录住客姓名、手机号、身份证等个人信息，只记录房号与问题描述。
- 可审计：状态、指派、验收、删除等关键操作全部留痕。
- 可扩展：单店先用，表结构预留 `property_id`，避免未来拆分为多门店时大改。

## 2. 业务角色与权限模型

### 2.1 组织维度

- **门店（Property）**：首期固定单店，表结构预留 `property_id`。
- **部门（Department）**：工程部、客房部、前厅部、餐饮部、安保部、财务/行政等。
- **岗位角色（Role）**：
  - `admin`：系统管理员，拥有全部权限，管理用户、组织、分类、删除/归档。
  - `engineering_manager`：工程主管/值班经理，可查看全店工单、派单、升级处理、查看报表、使用巡检计划。
  - `technician`：维修工程师，查看指派给本人及本人可见范围的工单，接单、上传照片、填写处理结果、申请挂起。
  - `requester`：报修人，通常属于客房部/前厅部/餐饮部等部门，创建工单、查看本人提交的工单、确认验收、评价。
  - 可选 `department_manager`：部门主管，查看本部门全部工单（代部门确认），不管理系统配置。

兼容现有账号：现有 `admin` 保持；现有 `technician` 映射为 `technician`；现有 `requester` 保持。新角色通过 `users.role` 扩展或新增 `is_supervisor` 标志，推荐扩展角色枚举以保证清晰。

> **实施说明**：五种角色（`admin`、`engineering_manager`、`technician`、`department_manager`、`requester`）已全部落地，并通过数据库检查约束、JWT 和接口权限校验强制执行；`department_manager` 已纳入正式角色枚举。

### 2.2 权限矩阵（Phase 1）

| 能力 | admin | engineering_manager | technician | requester | department_manager |
| --- | --- | --- | --- | --- | --- |
| 查看全店工单 | 是 | 是 | 否（默认仅本人相关） | 否（仅本人） | 本部门 |
| 查看指派给自己 | 是 | 是 | 是 | 否 | 否 |
| 创建工单 | 是 | 是 | 是 | 是 | 是 |
| 编辑工单基础信息 | 是 | 是 | 负责人为本人时可编辑 | 仅本人且未受理 | 本部门且未受理（可选） |
| 派单/改派 | 是 | 是 | 否 | 否 | 否 |
| 状态流转 | 是 | 是 | 本人负责工单 | 取消/验收/重新打开（受状态机约束） | 验收本部门（可选） |
| 添加评论 | 是 | 是 | 是 | 是（可见工单） | 是（本部门） |
| 上传附件 | 是 | 是 | 是 | 是（可见工单） | 是（本部门） |
| 查看报表 | 是 | 是 | 可选（个人） | 否 | 本部门（可选） |
| 删除/归档工单 | 删除/归档 | 归档 | 否 | 否 | 否 |
| 用户与组织管理 | 是 | 否 | 否 | 否 | 否 |
| 巡检计划/供应商/备件配置 | 是 | 是（业务配置） | 否 | 否 | 否 |

数据范围规则（服务端强制，不能只靠前端）：

- `requester`：`creator_id == 当前用户`，或（若开放）“我代报的 + 我部门且我可见的”需明确配置；首期保持仅本人创建。
- `technician`：`assignee_id == 当前用户` 或 `creator_id == 当前用户`；是否允许抢单未分配工单可配置（默认只能被指派或查看本店未分配工单的摘要）。
- `department_manager`：`reporter_department_id == 本人部门`。
- `admin` / `engineering_manager`：全店。

> **实际权限实现**：
> - 管理岗（`admin`、`engineering_manager`、`technician`）可查看并处理全部工单；`technician` 不可维护基础配置、不可软删除/恢复工单。
> - `department_manager` 可查看报修部门属于本人部门或本人创建的工单，可验收/退回/取消/重开及查看报表（数据范围同列表）。
> - `requester` 仅能查看本人创建的工单，可创建、在待处理阶段编辑/取消本人工单，对已完成工单验收或退回。
> - 基础配置（物业、部门、类别、SLA、房间）与工单软删除/恢复仅 `admin` / `engineering_manager` 可用；用户管理仅 `admin` 可用。

## 3. 核心业务流程

### 3.1 报修到闭环主流程

```mermaid
flowchart LR
    A[报修人/扫码/巡检创建工单] --> B{open 待受理}
    B -->|派单/接单| C[in_progress 处理中]
    B -->|报修人取消| F[canceled 已取消]
    C -->|待料/待外援/挂起| D[pending 挂起]
    D -->|恢复| C
    C -->|填写处理结果| E[completed 待验收]
    E -->|报修人/主管验收通过| G[closed 已关闭]
    E -->|验收不通过| C
    E -->|超时未验收自动关闭| G
    G -->|管理员/主管重新打开| C
```

状态定义：

| 状态 | 含义 | 可操作角色 |
| --- | --- | --- |
| `open` | 新报修，待受理/派单 | 可编辑、派单、取消 |
| `in_progress` | 已受理，有人处理 | 上传照片、评论、挂起、提交完工 |
| `pending` | 挂起：待备件、待外包、待供应商、待停水停电等 | 填写挂起原因与预计恢复时间，恢复处理 |
| `completed` | 已完工，待报修人/部门验收 | 验收通过、退回返工、自动关闭计时 |
| `closed` | 已关闭归档 | 仅查看；有权限可重新打开并留痕 |
| `canceled` | 取消（误报、重复报修等） | 仅查看；可重新提交为新工单 |

### 3.2 状态流转表

| 当前状态 | 允许流转 | 触发角色 | 必填信息 |
| --- | --- | --- | --- |
| open | in_progress | 管理员/工程主管/被指派技术员 | 接单/派单可选备注 |
| open | pending | 管理员/工程主管 | 挂起原因 |
| open | canceled | 报修人本人（受理前）、管理员/主管 | 取消原因 |
| in_progress | pending | 负责人/管理员/主管 | 挂起原因、预计恢复时间 |
| in_progress | completed | 负责人/管理员/主管 | 处理结果、至少一张完工照片（可配置） |
| pending | in_progress | 负责人/管理员/主管 | 恢复说明 |
| pending | canceled | 管理员/主管 | 取消原因 |
| completed | closed | 报修人/部门主管/管理员/工程主管 | 验收结论，可选评分与评论 |
| completed | in_progress | 报修人/部门主管/管理员/工程主管 | 退回原因 |
| closed | in_progress | 管理员/工程主管 | 重新打开原因 |
| 任意 | 不变 | 所有 | 幂等处理，不报错或不记录空事件 |

说明：现有实现中 `open → closed` 可直接关闭，属于管理员快速关闭场景；新状态机中建议改为必须经 `completed` 验收，管理员可通过“验收通过”一步完成 `open → in_progress → completed → closed` 合并操作并记录事件。若需兼容旧 API，可在服务端将直接 `closed` 解释为“快速关闭”并按角色限制。

> **实际实现（Phase 1）**：`POST /api/work-orders/{id}/transitions` 接受 `action` 字段，实际支持 8 个动作：
>
> | 动作 | 允许的源状态 | 说明 |
> | --- | --- | --- |
> | `start` | `open`、`pending` | 进入 `in_progress`；可指定负责人，未指定时处理岗自动指派为本人；写入首次响应时间 |
> | `pending` | `open`、`in_progress` | 进入 `pending`；写入首次响应时间 |
> | `complete` | `open`、`in_progress`、`pending` | 进入 `completed`，记录完成时间 |
> | `accept` | `completed` | 进入 `closed`，可填 1–5 星评分与验收备注 |
> | `return` | `completed` | 退回 `in_progress`，**必须填写原因**，`reopen_count += 1`，清空完成/验收信息 |
> | `close` | `open`、`in_progress`、`pending`、`completed` | 快速关闭，补齐首次响应/完成/关闭时间 |
> | `reopen` | `closed`、`canceled` | 有负责人回 `in_progress`，否则回 `open`；`reopen_count += 1`，清空关闭/验收信息 |
> | `cancel` | `open`、`pending`、`in_progress` | 进入 `canceled`，记录取消原因 |
>
> 所有动作均写入事件时间线；`open→in_progress` / `pending` / `complete` 仅处理岗可执行，取消/关闭/重开由处理岗、创建人或可见的部门主管按权限执行。旧 `PATCH /api/work-orders/{id}` 兼容保留 `status` 字段，但新前端全部走 `/transitions`。

### 3.3 其他流程

- **扫码报修**：房间/设备二维码内容为固定 URL（如 `/report?room=A-0812`），打开后带出楼栋、楼层、房号、区域与设备，报修人提交后进入 `open`；可限制仅登录用户可提交（推荐，便于验收与通知）。
  - **实际实现**：每间房在初始化或新增时生成唯一 `qr_token`，报修链接为 `/?qr={token}`（兼容 `/qr/{token}`）；未登录时调用 `GET /api/rooms/qr/{qr_token}` 查询房间信息，登录后自动打开新建工单弹窗并带入楼栋、楼层、房号、区域类型，创建请求携带 `room_qr_token`，来源记为 `qr_code`。
- **代报修**：前台/客房部员工可为客房创建工单，`creator_id` 为员工，`reporter_department_id` 为员工部门，`room_no` 为房号，`contact_note` 可填“客人外出，可随时进房”等提示，不填客人信息。
- **巡检自动建单**：巡检计划到期生成工单，`source=inspection`，`creator_id` 为计划创建人或系统账号，工单自动指派给默认负责人。
- **验收自动关闭**：`completed` 后 N 小时（默认 24，可配置）未验收自动关闭，并记录系统事件与通知。
- **夜班交班**：值班视图展示本班次创建、处理、未闭环工单；交班备注记录在班次表或工单事件中。

## 4. 数据模型设计

以下字段按“现有表扩展 + 新增表”组织。所有 ID 延续现有字符串 UUID（36 位）；时间统一 `DateTime(timezone=True)`，存 UTC，前端按酒店时区展示。

### 4.1 现有表扩展

#### 4.1.1 users 扩展

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| department_id | String(36) FK departments.id | 是 | 所属部门 |
| phone | String(32) | 是 | 工作电话（非住客信息） |
| job_title | String(100) | 是 | 岗位，如“空调工” |
| is_on_duty | Boolean 默认 false | 否 | 是否当前值班（简单版，后续可换排班表） |
| language | String(8) 默认 zh-CN | 否 | 界面语言，后续多语言使用 |
| must_change_password | Boolean 默认 false | 否 | 首次登录/管理员重置后必须改密 |
| token_version | Integer 默认 0 | 否 | 改密或重置密码后递增，使旧 JWT 立即失效 |

角色枚举扩展：`admin`, `engineering_manager`, `technician`, `requester`, `department_manager`。检查约束同步更新。

#### 4.1.2 work_orders 扩展

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| property_id | String(36) FK properties.id | 否（迁移后默认单店 ID 或空串占位） | 门店，首期单店 |
| building | String(32) | 是 | 楼栋，如 A、主楼 |
| floor | String(16) | 是 | 楼层，用字符串兼容 B1、夹层 |
| room_no | String(32) | 是 | 房号，如 0812 |
| area_type | String(24) | 是 | room/public/back_of_house/outdoor 等枚举 |
| location_note | String(200) | 是 | 具体位置补充，如“卫生间马桶” |
| category_id | String(36) FK categories.id | 是 | 维修类别 |
| source | String(24) | 否，默认 `manual` | manual/phone/qr_code/inspection/pms/email |
| reporter_department_id | String(36) FK departments.id | 是 | 报修部门 |
| impact | String(16) | 否，默认 `none` | 对运营/客人影响：none/low/medium/high |
| room_status | String(16) | 是 | 可售/维修中OOS/停售OOO：saleable/oos/ooo；非客房为空 |
| sla_policy_id | String(36) FK sla_policies.id | 是 | 命中的 SLA 策略 |
| response_due_at | DateTime | 是 | 首次响应截止 |
| resolution_due_at | DateTime | 是 | 解决截止（原 due_at 可继续作为“希望完成时间”，或合并） |
| first_responded_at | DateTime | 是 | 首次接单/响应时间 |
| completed_at | DateTime | 是 | 提交完工时间 |
| closed_at | DateTime | 是 | 关闭时间 |
| cancel_reason | String(200) | 是 | 取消原因 |
| reopen_count | Integer 默认 0 | 否 | 重新打开次数 |
| assignee_team_id | String(36) FK departments.id | 是 | 可选的班组/外包供应商 |
| vendor_id | String(36) FK vendors.id | 是 | 外包维保供应商 |
| created_by_source / 操作人 | 通过事件表记录 | - | - |

现有 `due_at`：保留为“报修人期望完成时间”。酒店 SLA 用 `response_due_at`、`resolution_due_at` 独立计算，避免混淆。

> **实际模型差异**：已按本表落地 `property_id`、位置字段、`category_id`、`source`、`reporter_department_id`、`impact`、`room_status`、SLA 时间、`first_responded_at`、`completed_at`、`closed_at`、`cancel_reason`、`reopen_count`；另新增验收字段 `acceptance_rating`（1–5）、`acceptance_note`、`accepted_at` 及软删除字段 `deleted_at`、`deleted_by_id`。`assignee_team_id`、`vendor_id` 属于后续阶段，本期未加入。`property_id` 当前可空以兼容旧数据，新增工单由服务端自动补齐默认门店。

索引建议：

- `(property_id, status, created_at)`
- `(creator_id, created_at)`
- `(assignee_id, status)`
- `(reporter_department_id, status)`
- `(room_no, created_at)`
- `(category_id, created_at)`
- `(response_due_at)`、`(resolution_due_at)`（超时扫描）
- `(building, floor, room_no)`

### 4.2 新增基础表

#### properties（门店）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| name | 门店名称 |
| code | 门店编码，唯一 |
| timezone | 时区，默认 `Asia/Shanghai` |
| business_day_start_hour | 营业日切换小时，默认 0 或 6（可配置） |
| app_title / login_subtitle | 系统标题与登录页副标题（品牌配置） |
| primary_color | 主题色 HEX，前端据此派生 hover/soft 色 |
| logo_storage_key / favicon_storage_key | 自定义徽标 / 浏览器图标存储键，可空 |
| created_at / updated_at | 时间戳 |

#### departments（部门）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| property_id | 门店 |
| name | 名称，如“工程部” |
| code | 编码，门店内唯一 |
| kind | engineering/rooms/front_office/fb/security/other |
| is_active | 是否启用 |
| sort_order | 排序 |

#### categories（维修类别，可两级）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| property_id | 门店 |
| name | 名称，如“空调”“门锁” |
| parent_id | 父类别，可空 |
| default_priority | 默认优先级 |
| default_team_id | 默认负责班组/部门 |
| sla_policy_id | 默认 SLA 策略 |
| is_active / sort_order | 启用与排序 |

首期内置示例：水电、空调、卫浴、门锁、网络、电视、家具、消防、电梯、弱电、其他。管理员可维护。

> **实际实现**：内置 11 个类别为：客房设施、空调暖通、给排水、电气照明、门锁钥匙、卫浴设施、网络电视、公共区域、消防安全、家政清洁、其他；每个类别可配置 `default_priority` 与 `default_team_id`（默认负责部门）。本期未实现 `parent_id` 两级类别与类别级 `sla_policy_id`，SLA 通过策略的 `priority`/`category_id` 匹配。

#### rooms（房间/点位，支撑扫码与房态）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| property_id | 门店 |
| building / floor | 楼栋、楼层 |
| room_no | 房号 |
| area_type | room/public/back_of_house/outdoor |
| qr_token | 二维码 token（唯一、可重置） |
| room_status | saleable/oos/ooo |
| is_active | 启用 |
| notes | 备注 |

唯一约束：`(property_id, building, room_no)`；`qr_token` 唯一。首期可不做完整房态系统，只维护需要用二维码报修的房号；也可以提供批量导入 CSV。

> **实际实现**：初始化默认只创建物业（名称/编码由 `BOOTSTRAP_PROPERTY_NAME` / `BOOTSTRAP_PROPERTY_CODE` 指定），不再生成示例房；仅当 `BOOTSTRAP_SEED_SAMPLE_ROOMS=true` 时才创建 10 间示例房（主楼 101–105、201–205）。每间房生成唯一二维码 token，管理员可在基础配置中新增/停用房间并复制报修链接；未实现房号批量 CSV 导入。

#### sla_policies（SLA 策略）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| property_id | 门店 |
| name | 策略名称，如“客房急修” |
| priority | 适用优先级（low/medium/high/urgent）或适用影响级别 |
| category_id | 可空，特定类别覆盖 |
| response_minutes | 首次响应时限（分钟） |
| resolution_minutes | 解决时限（分钟） |
| business_hours_only | 是否只计营业时间（首期建议 false，24h 计算） |
| escalate_to_user_id / role | 超时升级对象 |
| is_active | 启用 |

> **实际实现**：初始化 5 条 SLA：紧急（响应 5 分 / 解决 30 分）、高（15 / 120）、中（30 / 480）、低（60 / 1440）、通用默认（30 / 480）；全部按 24 小时自然时间计算，未实现仅营业时间计算。`business_hours_only` 未加入模型，`escalate_role` 字段已保留但超时升级通知与自动派单未实现，仅动态计算响应/解决超时标记。

#### attachments（附件）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| work_order_id | 工单 |
| comment_id | 可空，关联评论 |
| uploaded_by_id | 上传人 |
| kind | before/after/receipt/other |
| filename | 原始文件名 |
| content_type | MIME |
| size_bytes | 大小 |
| storage_key | 本地存储相对路径，如 `2026/12/<uuid>.jpg` |
| created_at | 时间 |

约束：仅允许图片（jpg/png/webp）与 PDF；单文件默认 ≤ 10MB，每工单 ≤ 20 个；上传时校验 MIME 与扩展名，服务端重命名存储，不暴露原始路径。存储目录挂载为 Docker 卷（如 `uploads_data:/data/uploads`）。

> **实际实现**：`kind` 枚举为 `onsite`（现场照片）、`completion`（完工照片）、`invoice`（票据）、`other`（其他）；允许类型为 JPG/JPEG/PNG/WebP/HEIC/HEIF、PDF、TXT，默认单文件上限 10MB（`MAX_UPLOAD_BYTES`），未限制单工单附件总数。上传时按文件头魔数识别真实类型，并与扩展名、`Content-Type` 交叉核对，不匹配返回 422；识别出的真实类型写回附件记录。文件以随机 UUID 重命名保存到 `UPLOAD_DIR`（容器内 `/data/uploads`，Docker 卷 `uploads_data`）；下载校验工单可见性并使用 basename 防路径穿越。本期未做图片转码、EXIF 清除和对象存储。

#### work_order_comments（评论/沟通记录）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| work_order_id | 工单 |
| author_id | 作者 |
| content | 文本，最大 4000 字 |
| is_internal | 是否内部备注（不向报修人展示），默认 false |
| created_at / updated_at | 时间戳，已发布评论不鼓励编辑，编辑留事件 |

#### work_order_events（操作历史/审计时间线）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| work_order_id | 工单 |
| actor_id | 操作人，可空（系统事件） |
| event_type | created/updated/assigned/status_changed/commented/attachment_added/verified/reopened/canceled/deleted 等 |
| from_value / to_value | 变化前后值（JSON 字符串，存关键字段快照） |
| note | 备注或原因 |
| created_at | 时间 |

事件表只追加不修改；删除工单改为软删除后事件保留。

#### notifications（通知记录，可选首期）

| 字段 | 说明 |
| --- | --- |
| id | UUID |
| user_id | 接收人 |
| work_order_id | 关联工单 |
| channel | email/in_app/webhook |
| template | 模板类型 |
| status | pending/sent/failed |
| error | 失败原因 |
| created_at / sent_at | 时间 |

### 4.3 后续阶段表（预留）

#### assets（设备资产）

字段：id、property_id、asset_code（唯一）、name、category_id、building/floor/room_no、qr_token、brand、model、serial_no、install_date、warranty_until、vendor_id、status、notes、created_at。工单增加 `asset_id` 可空外键。

#### maintenance_plans（巡检/预防性维护计划）

字段：id、property_id、name、category_id、frequency（daily/weekly/monthly/quarterly/yearly 或 cron 表达式）、next_run_at、assignee_id 或 team_id、checklist（JSON 检查项）、is_active、last_generated_at。

配套 `maintenance_plan_items`（检查项与结果）与 `work_order_checklists`（工单检查项结果）。首期只预留，不做。

#### parts（备件）与 work_order_parts（领用）

parts：id、property_id、sku、name、unit、stock_qty、min_qty、location、unit_cost、is_active。
work_order_parts：work_order_id、part_id、qty、unit_cost、recorded_by_id、created_at。领用时扣减库存并记事件，低库存告警。

#### vendors（外包供应商）与 contracts（维保合同）

vendors：id、property_id、name、contact_name、phone、email、service_scope、is_active。
contracts：id、vendor_id、title、start_date、end_date、remind_days、attachment_id、notes。到期前自动提醒工程主管。

#### duty_shifts（值班/交接班，可选）

字段：id、property_id、shift_date（营业日）、shift_type（day/night/middle）、leader_id、members（JSON）、handover_note、created_at。

#### users 排班：首期用 `is_on_duty` 简化，后续再由 duty_shifts 决定。

### 4.4 关系摘要

```mermaid
erDiagram
    PROPERTIES ||--o{ DEPARTMENTS : has
    PROPERTIES ||--o{ ROOMS : has
    PROPERTIES ||--o{ CATEGORIES : has
    PROPERTIES ||--o{ SLA_POLICIES : has
    DEPARTMENTS ||--o{ USERS : contains
    CATEGORIES ||--o{ WORK_ORDERS : classifies
    ROOMS ||--o{ WORK_ORDERS : located_at
    USERS ||--o{ WORK_ORDERS : creates
    USERS ||--o{ WORK_ORDERS : assigned_to
    WORK_ORDERS ||--o{ WORK_ORDER_COMMENTS : has
    WORK_ORDERS ||--o{ ATTACHMENTS : has
    WORK_ORDERS ||--o{ WORK_ORDER_EVENTS : logs
    WORK_ORDERS ||--o{ WORK_ORDER_PARTS : uses
    VENDORS ||--o{ WORK_ORDERS : services
    VENDORS ||--o{ CONTRACTS : has
```

### 4.5 迁移兼容策略

- 新增字段全部可空或有服务端默认值；`work_orders.property_id` 迁移时创建默认门店并回填，随后设为非空。
- 现有状态 `open/in_progress/pending/closed` 保持；新增 `completed`、`canceled` 通过检查约束扩展（PostgreSQL 需先删除旧约束再建新约束）。
- 现有 `priority` 四级不变，新增 `impact` 作为补充。
- 删除改为软删除：`work_orders.deleted_at`（可空）、`deleted_by_id`（可空），列表默认过滤；仅管理员可删除/恢复。现有物理删除 API 保留仅管理员，或改为软删除以向后兼容响应码 204。
- 每个迁移提供 `downgrade`，迁移脚本在测试中验证升降级。

> **实际实现**：增量迁移链 `0001_initial → 0002_hotel_mvp → 0003_branding → 0004_password_security` 已在 PostgreSQL 容器执行成功。`0002_hotel_mvp` 创建物业/部门/类别/SLA/房间/评论/附件/事件/通知表并扩展用户与工单字段；`0003_branding` 增加品牌字段；`0004_password_security` 增加 `must_change_password`、`token_version`。`property_id` 保持可空并由创建接口补齐默认门店。删除改为软删除（`deleted_at` + `deleted_by_id`），`DELETE /api/work-orders/{id}` 返回 204，仅 `admin` / `engineering_manager` 可删除与恢复。测试使用内存 SQLite + `Base.metadata.create_all`，未在自动化测试中执行 Alembic 升降级。

## 5. 状态机与事件设计

### 5.1 状态流转实现

服务端集中定义允许转换表与角色校验，禁止直接 PATCH 任意状态绕过规则。建议：

- `PATCH /api/work-orders/{id}` 仅允许编辑基础字段（标题、描述、类别、位置、优先级、截止时间、影响、房态、负责人）；旧请求中的 `status` 仅作兼容保留。
- 状态变更走专用端点 `POST /api/work-orders/{id}/transitions`，携带 `action`、备注、可选 `assignee_id`、`reason`、验收评分 `rating` 与 `acceptance_note`。
- 每次状态变化强制写入 `work_order_events`，并在同一事务内更新工单字段与 SLA 时间戳：
  - 首次进入 `in_progress`：若 `first_responded_at` 为空则写入当前时间。
  - 进入 `completed`：写入 `completed_at`。
  - 进入 `closed`：写入 `closed_at`。
  - 重新打开：`reopen_count += 1`，清空 `completed_at`/`closed_at`，重置解决截止时间（按剩余 SLA 或新策略，需在配置中明确，默认重新计算）。
- 自动关闭任务：后台定时扫描 `status=completed` 且 `completed_at + auto_close_hours < now` 的工单，系统身份关闭并记录事件；设计上可采用简单定时任务（如容器内 APScheduler 或独立 cron 命令），保证多实例下幂等（实际实现采用 FastAPI 后台 `housekeeping` 协程，见下方实施说明）。

> **实际实现**：FastAPI lifespan 启动后台 `housekeeping` 协程，启动后立即执行一次，之后每小时执行一次：先自动关闭超过 `AUTO_CLOSE_HOURS`（默认 24）的 `completed` 工单并记录系统事件，再尝试投递待发送通知（仅 `SMTP_ENABLED=true` 时真正发送，默认关闭）。`PATCH /api/work-orders/{id}` 仅编辑基础字段并保留旧 `status` 兼容，状态主流程走 `/transitions`；首次响应、完成、关闭、验收、退回、重开时间戳与事件在同一事务内更新。

### 5.2 事件内容要求

- `status_changed`：from、to、reason、actor。
- `assigned`：assignee_id 前后值、指派方式（手动/自动/抢单）。
- `updated`：仅记录变更字段的前后值。
- `attachment_added` / `comment_added`：关联 ID 与摘要，不重复存全文。
- `deleted` / `restored`：软删除与恢复。
- 时间线在前端按时间倒序/正序展示，内部备注仅管理员、主管、技术员可见。

## 6. SLA 与超时设计

### 6.1 优先级与影响

保留现有四级优先级（低/中/高/紧急），新增 `impact`：

- `none`：无客人影响、无营业影响（如后勤区灯泡）
- `low`：轻微体验影响（如电视遥控器）
- `medium`：影响客房使用但可换房（如空调不制冷）
- `high`：影响营业、安全或高价值设备（如电梯困人、漏水、跳闸、门锁故障）

默认优先级建议：`urgent` 用于安全/困人/大面积停水停电；`high` 用于影响可售房或客人安全；`medium` 用于普通客房维修；`low` 用于后勤/非紧急。

### 6.2 SLA 策略示例（可在后台配置）

| 名称 | 适用 | 首次响应 | 解决时限 | 超时升级 |
| --- | --- | --- | --- | --- |
| 紧急安全类 | urgent | 5 分钟 | 30 分钟 | 工程主管 + 值班经理 |
| 客房急修 | high / 客房 | 10 分钟 | 2 小时 | 工程主管 |
| 一般客房 | medium / 客房 | 30 分钟 | 8 小时 | 值班主管 |
| 后勤一般 | low | 2 小时 | 24 小时 | 工程主管（次日） |

说明：酒店 24 小时运营，首期 SLA 按自然时间计算；若后续需要“仅营业时间”，再引入工作日历表。房态为 OOO 的工单可关联更高优先级与更短解决时限，具体由策略匹配。

### 6.3 超时与升级

- 定时任务每分钟或每 5 分钟扫描：
  - `status=open` 且超过 `response_due_at` 未响应：标记逾期并通知升级对象。
  - 未关闭且超过 `resolution_due_at`：标记逾期并通知负责人与升级对象。
- 逾期状态不新增独立状态字段，可由时间戳动态计算，也可增加 `sla_breached_at` 便于查询统计（推荐增加 `first_response_breached_at`、`resolution_breached_at` 可空时间字段，幂等写入）。
- 通知首期用邮件（复用 iRedMail SMTP，环境变量配置 `SMTP_HOST/PORT/USER/PASSWORD/FROM/TLS`）；后续扩展企业微信/钉钉 Webhook。
- 邮件模板：新工单通知负责人、超时提醒、待验收通知报修人、自动关闭通知、验收退回通知。所有通知写入 `notifications` 便于失败重试与审计。

> **实际实现**：响应超时（`is_response_overdue`）与解决超时（`is_resolution_overdue`）为动态计算属性，列表/详情/报表均可用；未实现定时扫描后主动升级通知或自动改派。通知记录表与模板（`commented`、`status_changed` 等）已实现，邮件仅在配置 `SMTP_ENABLED=true` 及 SMTP 参数后由后台任务投递；本期未做重试次数上限与升级对象配置。

## 7. 接口设计（Phase 1）

保持 `/api` 前缀与现有 JWT 认证。列表统一分页、筛选、排序；默认 `page=1,size=20`，最大 100，返回 `{items,total,page,size}`。现有无分页列表可保留兼容期，或直接升级并同步修改前端。

> **实际落地接口（与下文设计稿的差异以此为准）**：
> - 认证与用户：`POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/change-password`；`GET/POST /api/users`、`PATCH /api/users/{id}`、`POST /api/users/{id}/reset-password`、`PATCH /api/users/{id}/role`、`GET /api/users/assignable`。`must_change_password=true` 时除 `/api/auth/me` 与 `/api/auth/change-password` 外所有接口返回 403。
> - 元数据与配置：`GET /api/meta`；`GET/PATCH /api/admin/property`；`POST/DELETE /api/admin/property/logo|favicon`；`GET /api/branding`、`GET /api/branding/logo`、`GET /api/branding/favicon`（公开）；`GET/POST/PATCH/DELETE /api/admin/departments`、`/categories`、`/sla-policies`、`/rooms`（DELETE 为停用）；`GET /api/rooms`、`GET /api/rooms/qr/{qr_token}`（扫码查询无需登录）。
> - 工单：`GET/POST /api/work-orders`（列表参数 `page`、`page_size`，响应 `{items,total,page,page_size,pages}`）；`GET /api/work-orders/deleted`；`GET/PATCH/DELETE /api/work-orders/{id}`；`POST /api/work-orders/{id}/restore`；`POST /api/work-orders/{id}/transitions`；`GET/POST /api/work-orders/{id}/comments`、`DELETE .../comments/{comment_id}`；`GET/POST /api/work-orders/{id}/attachments`、`GET .../attachments/{attachment_id}/download`、`DELETE .../attachments/{attachment_id}`；`GET /api/work-orders/{id}/events`。
> - 报表与运维：`GET /api/reports/summary`、`GET /api/reports/export.csv`、`GET /health`。
> - `POST /api/work-orders/{id}/assign` 未单独实现，负责人通过 `PATCH /api/work-orders/{id}` 的 `assignee_id` 或 `start`/`reopen` 动作的 `assignee_id` 设置；`room-status` 未单独实现，通过工单 `PATCH` 的 `room_status` 字段维护。

### 7.1 认证与当前用户

- `POST /api/auth/login`：本地或 LDAP 登录，返回 JWT，并在 `must_change_password=true` 时要求先改密。
- `GET /api/auth/me`：当前登录用户（含部门、角色、值班状态、`must_change_password`）。
- `POST /api/auth/change-password`：本地用户校验当前密码后自助改密，新密码需满足密码策略且不能与当前密码相同；成功后 `token_version` 递增并返回轮换后的 JWT。LDAP 用户密码由目录服务管理，返回 409。
- 密码策略：至少 12 位，同时包含字母和数字，不得与邮箱或原密码相同。管理员创建用户、重置密码与 bootstrap 初始管理员均置 `must_change_password=true`。
- `POST /api/auth/logout`：未实现服务端注销；前端清理 token 即可（当前使用 Bearer JWT，无服务端会话）。

### 7.2 参考数据与配置

- `GET /api/meta`：实际返回 `{property, departments, categories, sla_policies, technicians, rooms}` 供前端字典使用。
- `GET/PATCH /api/admin/property`（管理员/工程主管；含名称、系统标题、登录副标题、主题色、营业日切换小时、时区）
- `POST/DELETE /api/admin/property/logo`、`POST/DELETE /api/admin/property/favicon`（上传或恢复默认品牌图片；PNG/JPG/WebP/ICO，按魔数校验，默认上限 2 MB）
- `GET /api/branding`、`GET /api/branding/logo`、`GET /api/branding/favicon`：公开品牌配置与图片，登录页无需认证即可读取
- `GET/POST/PATCH/DELETE /api/admin/departments`（管理员/工程主管；DELETE 为停用）
- `GET/POST/PATCH/DELETE /api/admin/categories`（管理员/工程主管；DELETE 为停用）
- `GET/POST/PATCH/DELETE /api/admin/rooms`（管理员/工程主管；DELETE 为停用；未实现 CSV 导入）
- `GET/POST/PATCH/DELETE /api/admin/sla-policies`（管理员/工程主管；DELETE 为停用）
- `GET /api/rooms/qr/{qr_token}`：扫码后返回房间信息，**无需登录**；前端扫码链接 `/?qr={qr_token}`（兼容 `/qr/{qr_token}`），登录后创建工单携带 `room_qr_token` 并自动产生 `source=qr_code`。

### 7.3 工单接口

- `GET /api/work-orders`
  - 查询参数：`page`、`page_size`、`q`、`status`、`priority`、`category_id`、`assignee_id`、`unassigned`、`mine`、`assigned_to_me`、`building`、`floor`、`room_no`、`source`、`room_status`、`date_from`、`date_to`、`overdue`、`sort`；返回 `{items,total,page,page_size,pages}`。
  - 权限范围在服务端叠加，任何筛选都不能越权。
- `POST /api/work-orders`
  - 请求体：`title`、`description`、`priority`、`due_at`、`building`、`floor`、`room_no`、`area_type`、`location_note`、`category_id`、`source`、`reporter_department_id`、`impact`、`room_status`、`room_qr_token`。
  - 服务端校验：类别与房间存在/启用；自动匹配 SLA 与默认部门；`due_at` 可手工指定，未指定时按 SLA 计算；写入创建事件。
- `GET /api/work-orders/{id}`：返回工单、类别名、位置、部门名、SLA 截止与动态逾期标记、创建人/负责人、房态与验收字段。
- `PATCH /api/work-orders/{id}`：基础字段编辑（含 `assignee_id`、`room_status`、位置/类别等），保留旧 `status` 字段兼容但不作为主状态流转入口；报修人仅可在 `open` 状态编辑本人且未派单工单（按实际权限校验）。
- `POST /api/work-orders/{id}/transitions`：请求体 `{action, note?, assignee_id?, reason?, rating?, acceptance_note?}`，其中 `action` 为 `start|pending|complete|accept|return|close|reopen|cancel`；按动作校验源状态、权限与必填字段（`return` 需 `reason`）。
- 未提供独立 `POST /api/work-orders/{id}/assign`，通过 `PATCH` 的 `assignee_id` 或 `start`/`reopen` 的 `assignee_id` 指派。
- `GET/POST /api/work-orders/{id}/comments`：添加/获取评论；`DELETE /api/work-orders/{id}/comments/{comment_id}` 删除；内部备注字段 `is_internal`（仅内部角色可见）。
- `GET/POST /api/work-orders/{id}/attachments`：multipart 上传（`kind`、`file`）；`GET /api/work-orders/{id}/attachments/{attachment_id}/download` 下载（校验工单可见性）；`DELETE /api/work-orders/{id}/attachments/{attachment_id}` 删除。
- `GET /api/work-orders/{id}/events`：操作时间线。
- `DELETE /api/work-orders/{id}`：软删除（仅 `admin`/`engineering_manager`，返回 204）；`GET /api/work-orders/deleted` 查看回收站；`POST /api/work-orders/{id}/restore` 恢复。
- 未提供独立 `room-status` 接口，房态通过 `POST/PATCH` 工单的 `room_status` 字段维护。

### 7.4 报表接口

- `GET /api/reports/summary?date_from=&date_to=&building=&priority=&status=&category_id=`：实际返回总量、各状态计数、响应/解决超时数、平均解决时长、平均验收评分、验收率，以及按类别/报修部门/楼栋/优先级分布。
- `GET /api/reports/export.csv?...`：按相同筛选条件导出 CSV（UTF-8 BOM 兼容 Excel）。
- 数据范围：`admin`/`engineering_manager` 全店；`department_manager` 本部门或本人创建；`technician`/`requester` 无报表权限。

### 7.5 错误与校验规范

- 统一错误格式 `{detail, code, field_errors?}`，HTTP 状态语义：400/422 校验、401 认证、403 权限、404 不可见或不存在（报修人越权统一 404 避免泄露）、409 状态冲突（如已被他人接单、版本冲突）、429 限流。
- 工单列表与详情对大文本字段可做截断，详情返回完整内容。

## 8. 前端与交互设计

### 8.1 信息架构

- 顶部导航：工单、看板/值班（可选）、巡检（Phase 2）、报表、管理（用户/部门/类别/房间/SLA/供应商/备件，按权限显示）。
- 工单页：筛选栏（状态、优先级、类别、楼栋/楼层、是否逾期、关键词）、列表/卡片视图、分页、新建按钮。
- 工单详情页/抽屉/弹窗：基础信息、位置与房态、SLA 倒计时/逾期标记、负责人与报修部门、处理流程时间线、评论区、附件（维修前/后照片对比）、操作按钮（接单、挂起、完工、验收、退回、关闭、重新打开）。
- 移动端：优先重排为单列卡片；底部固定主操作按钮（接单/完工/上传照片）；图片支持直接调用相机；列表滚动加载或分页；触控目标 ≥ 44px。

### 8.2 新建工单表单

字段顺序（移动端友好）：

1. 位置：楼栋 → 楼层 → 房号（支持扫码自动填充）或选择公共区域 + 位置补充
2. 类别：图标/色块快捷选择，支持搜索
3. 问题描述：文本 + 快捷标签（如“空调不制冷”“门锁没电”“漏水”）+ 拍照
4. 优先级/影响：默认由类别与房态推荐，报修人可调整但受限（不能随意把普通报修设为紧急？可允许但提示）
5. 期望完成时间（可选）
6. 提交

扫码入口：`/report?room=...&token=...` 打开登录后直接进入预填表单。

### 8.3 状态与反馈

- 提交按钮防重复提交；状态流转按钮显示 loading 与成功提示。
- 状态变更、指派、删除、关闭、验收退回需二次确认并填写原因（按状态机必填）。
- 报修人界面隐藏内部备注、成本与供应商信息。
- 空状态、错误态、403/404 提示明确；token 过期统一跳转登录并保留当前页面路径。
- 时间显示：按门店时区展示，服务端返回 ISO 时间；逾期用颜色/图标标识，不仅靠颜色。

### 8.4 可访问性与多语言

- 表单 label、键盘可操作、弹窗焦点管理。
- 文案集中到前端字典文件，为后续中英切换预留；首期中文。

> **实际实现**：前端为原生单页应用（`frontend/index.html`、`frontend/app.js`、`frontend/styles.css`），由 Nginx 托管；顶部导航为「工单 / 报表 / 基础配置 / 用户管理」，按角色隐藏无权限入口。已实现筛选分页、新建/编辑工单（含酒店字段与扫码预填）、详情弹窗（状态操作、评论与内部备注、附件上传下载删除、事件时间线）、二维码报修入口、回收站、报表统计卡/条形图/CSV 导出、基础配置（物业与品牌/部门/类别/SLA/房间与复制报修链接）、用户管理；登录页与顶栏的徽标、标题、副标题、浏览器标题/favicon 与主题色均由品牌配置动态渲染。首次登录或被重置密码后强制弹出不可取消的改密对话框，顶栏提供“修改密码”入口。响应式断点为 900px 与 640px，390px 视口已验证无横向溢出。未实现底部固定操作栏、相机直传、PWA 离线与多语言切换。

## 9. 安全、隐私与运维设计

### 9.1 安全

- 全站 HTTPS：Nginx 配置证书或由前置反向代理终止 TLS；HTTP 自动跳转 HTTPS。
- 登录限流：Nginx `limit_req` + 应用侧失败计数（按邮箱/IP 短时锁定或退避）；LDAP 不可用与密码错误区分提示，但不暴露账号是否存在。
- 安全响应头：CSP、X-Content-Type-Options、X-Frame-Options、Referrer-Policy、Permissions-Policy。
- 附件安全：限制类型与大小，图片可做二次转码/压缩（去除 EXIF），下载使用 `Content-Disposition` 与正确 `Content-Type`，禁止 SVG/HTML/可执行文件。
- 容器：API 以非 root 用户运行；数据库与上传目录使用持久卷；定期备份 PostgreSQL 与上传目录。
- 审计：登录失败、LDAP 异常、权限拒绝、工单删除/恢复、用户角色变更记录结构化日志。
- 健康检查：`/health` 检查数据库连通性；Compose 配置 healthcheck 与 Nginx `depends_on` 条件启动，避免启动瞬间 502。

> **实际实现**：
> - **认证与密码**：登录失败按 IP + 邮箱滑动窗口限流（默认 10 次 / 300 秒，`LOGIN_RATE_LIMIT`、`LOGIN_RATE_WINDOW_SECONDS`）；密码至少 12 位且含字母和数字，不得与邮箱或原密码相同；管理员建用户/重置密码与初始管理员强制首次改密，改密或重置后 `token_version` 递增使旧 JWT 立即失效。LDAP 仅允许 LDAPS 或 StartTLS，不进行明文绑定。
> - **HTTPS 与响应头**：默认 `nginx.conf` 已启用 CSP、`X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`server_tokens off` 与 `client_max_body_size 12m`；生产使用 `docker-compose.prod.yml` + `nginx.prod.conf`，监听 80（301 跳转 HTTPS）与 443（TLS 1.2/1.3、HSTS、安全头），并提供 `/nginx-health` 健康检查。`scripts/generate-self-signed-cert.sh` 可生成测试证书；正式证书放入 `certs/tls/`（已 `.gitignore`）。未内置 ACME 自动签发。
> - **上传安全**：附件与品牌图片均按文件头魔数识别真实类型并核对扩展名/`Content-Type`，拒绝 SVG/HTML/可执行文件与伪装文件；下载使用工单可见性校验与 basename 防路径穿越。
> - **容器与日志**：API 镜像以非 root 用户（uid 10001）运行；数据库与上传目录使用持久卷；各服务配置 `json-file` 日志轮转（`LOG_MAX_SIZE`/`LOG_MAX_FILE`，默认 10 MB × 5）；Compose 中 db/api/nginx 均配置 healthcheck；有 `.dockerignore`。
> - **备份恢复**：`scripts/backup.sh` 打包 PostgreSQL 自定义格式 dump、附件卷 tar 与 sha256 清单，并按 `BACKUP_RETENTION_DAYS`（默认 14 天）清理；`scripts/restore.sh` 停止 `nginx`/`api`、覆盖附件卷、`pg_restore --clean --if-exists --single-transaction` 重建数据库后重启服务。已完成真实环境恢复演练；未实现异机/对象存储自动复制。
> - **审计日志**：应用记录登录失败、LDAP 异常、权限拒绝等日志，但尚未接入集中式日志平台或提供审计查询页面。

### 9.2 隐私与合规

- 工单描述、评论、附件中不得记录住客姓名、手机号、证件号、支付信息；界面提供提示文案。
- 如必须联系客人，只记录“已通知前台/客人外出”等抽象状态。
- 工单保留期限与删除策略由酒店制定；软删除后仍建议可配置定期归档/匿名化。
- 导出报表不包含任何客人信息。

### 9.3 运维与性能

- 数据库：为高频筛选建组合索引；列表分页基于 `created_at,id` 游标或 offset（数据量大时用游标）；避免 N+1（当前 `joinedload` 方式延续）。
- 导出与报表：按月聚合可加汇总表或物化视图（后期）；首期实时查询加日期范围限制。
- 附件：本地卷存储首期足够；后续可迁对象存储（MinIO/S3），表保留 `storage_key` 即可。
- 日志：统一 JSON 日志可选，保留 `uvicorn` 访问日志；错误上报到集中日志（按部署条件）。
- 备份：`pg_dump` + 上传目录打包（已提供 `scripts/backup.sh` / `scripts/restore.sh` 并完成恢复演练），建议配置定时任务并将备份复制到异机/对象存储。

## 10. 通知与外部集成

### 10.1 邮件（Phase 1）

- 使用酒店 iRedMail SMTP 发送：新工单指派给技术员、工单待验收给报修人、超时提醒给负责人与主管、自动关闭通知、验收退回通知。
- 环境变量：`SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`、`SMTP_TLS`。
- 通知异步化：先写入 `notifications`，由后台任务发送并重试（最多 3 次），失败不影响主流程提交。

> **实际实现**：环境变量为 `SMTP_ENABLED`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM`、`SMTP_USE_TLS`、`SMTP_USE_SSL`，默认关闭；通知记录随工单事件写入，后台 housekeeping 任务调用投递逻辑，尚未实现失败重试次数上限。企业微信/钉钉、PMS 对接、多门店、值班/排班均未实施，仅保留模型扩展空间。

### 10.2 企业微信/钉钉（Phase 2）

- Webhook 通知值班群：新紧急工单、超时未响应；@负责人可选。
- 复用通知记录表与模板，新增 channel。

### 10.3 PMS 房态集成（Phase 2/3）

- 目标：工单标记 OOO/OOS 后可同步到 PMS，或从 PMS 读取房态避免手工维护。
- 方式取决于 PMS 厂商（Opera、西软、别样红等）：常见为 REST API、数据库视图或中间库。需先确认酒店实际 PMS 与接口能力。
- 设计：定义 `PmsAdapter` 接口（查询房态、推送维修状态、接收回调），首期不做实现，仅保留房间表与房态字段。

### 10.4 与现有 LDAP 结合

- 保持 iRedMail LDAP 登录；首次登录默认为 `requester`，管理员/工程主管在用户管理中分配部门、角色、值班状态。
- 可配置 LDAP 属性映射 `department`（如 `departmentNumber` 或 `ou`）用于首次建档时自动填部门（可选）。

## 11. 报表与指标定义

| 指标 | 定义 |
| --- | --- |
| 工单总量 | 时间范围内创建的工单数（不含已取消可单列） |
| 首次响应时长 | `first_responded_at - created_at`，按工单或中位数/平均 |
| 修复时长（MTTR） | `completed_at - created_at`，或从首次响应到完工（需明确口径，建议同时提供“总修复时长”） |
| 解决超时率 | 超过 `resolution_due_at` 才完成的工单 / 已完成工单 |
| 响应超时率 | 超过 `response_due_at` 才首次响应的工单 / 已响应工单 |
| 重新打开率 | `reopen_count > 0` 的工单 / 已关闭工单 |
| 验收满意度 | 已验收工单评分均值与分布（1–5 星） |
| 分布统计 | 按类别、楼栋/楼层、报修部门、来源、负责人 |
| 高故障点位 | 按 `room_no`/`asset_id` 统计工单数与 MTTR（资产上线后按设备） |

> **实际实现**：`GET /api/reports/summary` 返回总数、各状态计数、响应超时数、解决超时数、平均解决时长（`completed_at` 或 `closed_at` − `created_at`）、平均验收评分、验收率（已验收数 / 已完成或已关闭数），以及按类别、报修部门、楼栋、优先级的分布；支持 `date_from`、`date_to`、`building`、`priority`、`status`、`category_id` 筛选。报表权限为 `admin`、`engineering_manager`、`department_manager`（部门主管仅本部门/本人创建数据）。`GET /api/reports/export.csv` 导出当前筛选结果。首次响应时长、重新打开率、来源/负责人分布、高故障点位、按营业日切分尚未实现。

统计口径需与酒店工程主管确认，尤其是跨夜班次的营业日归属（建议按营业日 `business_day_start_hour` 切分）。

## 12. 分阶段实施路线

### Phase 1：酒店化基础（优先）

目标：让酒店客房/工程日常报修闭环可用、可统计。

> **实施状态：已完成（2026-12-31）**。以下列出的 Phase 1 数据库、后端、前端、运维范围均已落地（品牌定制与上线加固见 15.5、15.6），验收结果见第 15 节。

- 数据库迁移：门店默认记录、部门、类别、房间、SLA 策略、工单扩展字段、评论、附件、事件、软删除、用户扩展。
- 后端：参考数据接口、工单分页筛选搜索、新状态机与事件、评论、附件上传下载、SLA 计算、验收与自动关闭定时任务、基础报表与 CSV 导出、邮件通知、登录限流与 `/health` 数据库检查。
- 前端：筛选栏与分页、新建表单（位置/类别/拍照）、详情时间线与评论/附件、移动端适配、扫码报修落地页、验收与退回操作、管理页面（部门/类别/房间/SLA 基础维护）。
- 运维：HTTPS 生产覆盖配置、上传卷、备份恢复脚本、Nginx 安全头与限制、日志轮转与健康检查。
- 验收标准：
  - 客房员工手机扫码创建工单并自动带出房号；
  - 技术员移动端接单、上传前后照片、填写结果并提交完工；
  - 报修人验收通过/退回，超时未验收自动关闭；
  - 主管可按楼层/类别/状态/逾期筛选并导出月度报表；
  - 报修人无法看到他人或内部信息；越权访问返回 404/403；
  - 自动化测试全部通过；当前共 25 项（认证/LDAP 7 项、工单基础 4 项、酒店功能 7 项、品牌定制 3 项、密码与附件安全 4 项）；
  - Alembic 增量迁移已在 PostgreSQL 容器执行成功（`0001_initial → 0002_hotel_mvp → 0003_branding → 0004_password_security`），旧数据兼容策略生效；自动化测试使用内存 SQLite，未覆盖 Alembic 升降级。

### Phase 2：效率与闭环增强

- 巡检/预防性维护计划与自动建单、检查项清单
- 设备资产台账与设备二维码
- 值班/交接班视图、排班与值班自动分派
- 企业微信/钉钉通知、超时升级自动化
- 部门主管数据范围与部门验收
- 评价与满意度统计完善、看板
- 登录限流完善、操作日志查询页面

### Phase 3：运营深化与系统集成

- 备件库存与领用扣减、低库存提醒
- 供应商与维保合同到期提醒、委外工单
- PMS 房态对接（OOO/OOS 同步）
- 多门店隔离、集团汇总报表
- 对象存储附件、性能优化与归档策略
- 中英双语界面

## 13. 风险与待确认问题

1. **实际 PMS 与接口能力**：需要确认酒店使用哪家 PMS、是否允许读取/写入房态；Phase 1 先手工维护房态。
2. **验收人规则**：由报修人本人验收，还是允许部门主管代验收？客人报修场景下，报修人是员工，验收建议由报修人/部门主管完成。
3. **自动关闭时长**：默认 24 小时是否合适（部分酒店希望 48 小时或由主管手动关闭）。
4. **SLA 计算方式**：首期按 24 小时自然时间；是否需要仅营业时间/排除夜间，需与工程部确认。
5. **组织与角色**：是否需要部门主管角色、是否允许技术员抢未分配工单、是否有多门店/集团需求。
6. **通知渠道**：酒店是否统一使用 iRedMail，是否已有企业微信/钉钉组织。
7. **附件存储与保留**：照片保留期限、存储容量、是否允许导出；后续是否上对象存储。
8. **历史数据**：现有工单只有标题/描述，迁移后位置与类别为空，是否需要人工补录或保持“未分类”。
9. **时区与营业日**：酒店时区是否固定 `Asia/Shanghai`，营业日切换时间点（0 点还是凌晨 6 点）。
10. **安全合规**：HTTPS 证书来源（自有域名/内网证书）、备份与等保要求。

> **当前处理情况（Phase 1 落地）**：
> 1. PMS：未对接，房态由工单字段手工维护（`saleable/oos/ooo`）。
> 2. 验收人：报修人本人、部门主管（可见范围内）及处理岗可验收/退回；评分 1–5 可选。
> 3. 自动关闭：默认 24 小时，可通过 `AUTO_CLOSE_HOURS` 配置；由后台任务每小时执行。
> 4. SLA：按 24 小时自然时间；暂不支持仅营业时间。
> 5. 组织与角色：已实现 `department_manager`；暂不支持抢单、多门店/集团。
> 6. 通知渠道：SMTP 默认关闭，可配置启用；未接入企业微信/钉钉。
> 7. 附件：单文件 ≤ 10MB，保存到 `uploads_data` 卷；未实现保留期限与对象存储。
> 8. 历史数据：新增位置/类别等字段可空，未填时展示“未分类/未填写”。
> 9. 时区与营业日：默认 `Asia/Shanghai`；`business_day_start_hour` 字段已存在但报表尚未按营业日切分。
> 10. 安全合规：Nginx 安全头、上传魔数校验、应用侧登录限流、非 root 容器、强制首次改密、HTTPS 生产配置与备份恢复脚本均已落地；正式受信任证书、ACME 自动签发、异机备份与等保要求由部署环境落实。

## 14. 附：现有接口/模型与改造映射

| 现有 | 改造后 |
| --- | --- |
| `User.role` 三值 | 扩展角色 + `department_id` 等字段 |
| `WorkOrder` 基础字段 | 增加位置、类别、来源、impact、房态、SLA 时间与软删除 |
| `PATCH /api/work-orders/{id}` 直接改 status | 状态变更走 `/transitions`，`PATCH` 编辑基础字段并兼容旧 `status` 字段 |
| `GET /api/work-orders` 全量返回 | 分页（`page`/`page_size`）+ 筛选 + 排序，响应 `{items,total,page,page_size,pages}` |
| `DELETE /api/work-orders/{id}` 物理删除 | 软删除（`deleted_at`）+ `/restore` 恢复，管理员/工程主管可用 |
| 前端本地状态筛选 | 服务端筛选，前端展示分页与筛选条件 |
| 本地磁盘无附件 | `uploads_data` 卷存储（`/data/uploads`），元数据表与权限校验 |
| 无通知 | SMTP 邮件队列 + 通知记录表（默认关闭，可配置启用） |
| 无 SLA | SLA 策略表 + 响应/解决截止时间与动态超时标记（升级通知未实施） |
| 无报表 | `/api/reports/summary` 汇总统计接口 + CSV 导出 |

---

## 15. Phase 1 实施与验收记录（2026-12-31）

### 15.1 交付内容

| 模块 | 实现文件 | 说明 |
| --- | --- | --- |
| 数据模型与迁移 | `app/models.py`、`alembic/versions/0001_initial.py`～`0004_password_security.py` | 门店/部门/类别/SLA/房间、用户与工单扩展、评论/附件/事件/通知、软删除与验收字段、品牌字段、密码安全字段 |
| 登录与用户 | `app/routes_auth.py`、`app/routes_users.py`、`app/passwords.py`、`app/auth.py`、`app/rate_limit.py`、`app/ldap_auth.py` | 本地账号 + LDAP（LDAPS/StartTLS）+ 本地管理员后备；JWT + `token_version`；登录失败限流；密码策略与强制首次改密；管理端用户 CRUD、角色/部门/值班/停用、重置密码 |
| 工单与状态机 | `app/routes_work_orders.py`、`app/services.py` | 分页筛选、创建/编辑/指派、8 个状态动作、事件时间线、评论与内部备注、附件魔数校验、回收站、SLA 匹配与超时计算 |
| 基础配置、品牌与二维码 | `app/routes_admin.py`、`app/bootstrap.py` | `/api/meta`、公开品牌接口、物业/部门/类别/SLA/房间管理、扫码房间查询、初始化物业及 5 部门/11 类别/5 SLA（示例房默认不生成） |
| 报表 | `app/routes_reports.py` | 汇总统计、筛选与 CSV 导出 |
| 后台任务与运维 | `app/main.py`、`Dockerfile`、`docker-compose.yml`、`docker-compose.prod.yml`、`nginx.conf`、`nginx.prod.conf`、`scripts/*.sh` | 启动即执行并每小时运行的 housekeeping、`/health` 与 `/nginx-health`、非 root 容器、上传卷、日志轮转、healthcheck、Nginx 安全头/HTTPS/上传限制、证书生成与备份恢复脚本 |
| 前端 | `frontend/index.html`、`frontend/app.js`、`frontend/styles.css` | 原生中文单页应用：登录与首次改密、品牌动态渲染、工单列表/详情/新建/编辑、评论附件、状态操作、扫码入口、回收站、报表、基础配置、用户管理、移动端响应式 |
| 文档与配置 | `docs/hotel-workorder-design.md`、`README.md`、`.env.example` | 详细设计、部署、环境变量、LDAP（iRedMail/OpenLDAP）配置、备份恢复与 API 清单 |

### 15.2 与设计稿的主要差异

1. **权限模型**：`technician` 与 `admin` / `engineering_manager` 同属处理岗，可处理全部工单；`department_manager` 按报修部门或本人创建范围查看并可验收/退回/取消/重开/查看报表；报修人仅本人创建工单。基础配置与软删除/恢复仅 `admin` / `engineering_manager`，用户管理仅 `admin`。
2. **状态流转**：动作枚举为 `start`、`pending`、`complete`、`accept`、`return`、`close`、`reopen`、`cancel`；无独立 `assign` 端点（PATCH `assignee_id` 或 `start`/`reopen` 指定负责人）；`close` 支持处理岗快速关闭；`accept` 评分与验收备注可选；`return` 必填原因。
3. **SLA 与逾期**：按自然时间计算，未实现仅营业时间；超时仅动态标记，未实现定时升级通知/自动改派；自动关闭由每小时 housekeeping 执行，默认 24 小时可配置。
4. **附件**：类型枚举为 `onsite`/`completion`/`invoice`/`other`；支持 JPG/JPEG/PNG/WebP/HEIC/HEIF/PDF/TXT，默认单文件 10MB；上传按文件头魔数校验并与扩展名/`Content-Type` 交叉核对；未限制单工单数量，未做图片转码/EXIF 清除。
5. **基础配置**：类别支持默认优先级与默认部门，未实现两级父子类别与类别级 SLA；房间管理支持新增/停用/复制报修链接，未实现 CSV 批量导入；删除均为停用。
6. **报表**：已实现状态计数、响应/解决超时、平均解决时长、平均验收评分、验收率及类别/部门/楼栋/优先级分布；未实现首次响应时长、重新打开率、来源/负责人分布、高故障点位与营业日切分。
7. **暂未实施（后续阶段）**：资产台账、备件库存、供应商合同、巡检/预防性维护、值班排班、PMS 对接、多门店隔离、企业微信/钉钉、对象存储、证书自动签发（ACME）、异机备份复制、多实例共享登录限流。
8. **接口路径**：以第 7 节“实际落地接口”说明及 `README.md` 为准；`/api/rooms/qr/{qr_token}` 允许未登录查询，登录后创建工单携带 `room_qr_token`。
9. **品牌与安全加固**：品牌配置（15.5）与生产上线加固（15.6）为 Phase 1 验收后的增补，已包含在当前版本中。

### 15.3 验证结果

- 自动化测试：25 项全部通过（`tests/test_auth.py` 7 项、`tests/test_work_orders.py` 4 项、`tests/test_hotel_features.py` 7 项、`tests/test_branding.py` 3 项、`tests/test_security.py` 4 项），覆盖本地/LDAP 登录与 LDAP 故障降级、权限与可见范围、状态机与验收、评论内部备注、附件校验与下载、SLA/筛选/软删除、报表与部门主管范围、用户管理与登录限流、自动关闭与健康检查、品牌定制、首次改密与令牌失效、密码策略、附件伪装拦截。
- 代码检查：Python `compileall` 通过。
- 真实环境：Docker Compose 中 PostgreSQL 依次执行 `0002_hotel_mvp`、`0003_branding`、`0004_password_security` 迁移成功；db/api/nginx 均为 healthy；`GET /health` 与 `GET /nginx-health` 返回 200；Nginx 安全响应头与 12m 上传限制生效。
- 生产覆盖配置：`docker-compose.prod.yml` + `nginx.prod.conf` 在真实环境验证：HTTP 80 返回 301 跳转 HTTPS，HTTPS `GET /health` 返回 200，`GET /nginx-health` 返回 200；自签证书测试通过。
- 备份恢复：真实环境完成一次“备份→恢复→健康检查”演练，附件与数据库恢复一致。
- 接口冒烟：管理员登录、`/api/auth/me`、`/api/meta`、`/api/branding`、工单列表、报表、扫码房间查询、前端静态资源均返回 200；真实附件上传、下载内容一致并删除成功（写入 `/data/uploads` 卷）；伪装附件与非法品牌图片返回 422。
- 浏览器验收：登录与首次改密、从 `/?qr={token}` 扫码自动带入房间并创建来源为 `qr_code` 的工单、类别默认优先级带入（空调暖通→高）、SLA 截止时间计算、开始处理流转、详情时间线、报表统计、品牌上传/恢复默认、基础配置列表、用户管理、390px 移动端布局均正常，控制台无 JS 错误。
- 当前实例已清理验收阶段的示例工单与 10 间示例房，新部署默认不再生成示例房。

### 15.4 运行方式

- **本地/演示（HTTP）**：`docker compose up -d --build`（旧版 Docker 用 `docker-compose`），访问 `http://127.0.0.1:8080`（可通过 `HTTP_PORT` 修改）。API 容器启动时自动执行数据库迁移与初始化。
- **生产（HTTPS）**：准备 `certs/tls/fullchain.pem` 与 `certs/tls/privkey.pem`（测试可用 `TLS_HOSTNAME=workorder.example.com bash scripts/generate-self-signed-cert.sh`），执行 `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`，对外监听 80/443。
- **初始管理员**：由 `.env` 中 `BOOTSTRAP_ADMIN_EMAIL` 指定（默认示例 `admin@example.com`），初始密码由 `BOOTSTRAP_ADMIN_PASSWORD` 指定；首次登录必须修改密码。
- **初始化数据**：物业名称/编码由 `BOOTSTRAP_PROPERTY_NAME` / `BOOTSTRAP_PROPERTY_CODE` 决定；示例房默认不生成，仅在 `BOOTSTRAP_SEED_SAMPLE_ROOMS=true` 时创建。
- **备份恢复**：`sudo -A ./scripts/backup.sh` 备份数据库与附件卷，`sudo -A ./scripts/restore.sh <db.dump> <uploads.tar.gz>` 恢复。
- 配置与部署细节参考 `.env.example` 与 `README.md`。

### 15.5 后续增补：品牌定制（2026-12-31）

- 数据模型：`properties` 表新增 `app_title`、`login_subtitle`、`primary_color`、`logo_storage_key`、`favicon_storage_key`（迁移 `alembic/versions/0003_branding.py`）。
- 接口：公开 `GET /api/branding`、`GET /api/branding/logo`、`GET /api/branding/favicon`；管理员/工程主管通过 `PATCH /api/admin/property` 更新标题、副标题、主题色与营业日切换小时，通过 `POST/DELETE /api/admin/property/logo|favicon` 上传或恢复默认图片。
- 上传校验：仅 PNG/JPG/WebP/ICO，按文件头魔数识别真实类型，拒绝 SVG 与伪装文件，默认上限 2 MB（`MAX_BRANDING_BYTES`）；文件存于 `UPLOAD_DIR/branding/`，替换或删除时清理旧文件。
- 前端：登录页徽标/标题/副标题、顶栏徽标、浏览器标题与 favicon、主题色（派生 hover/soft 色）均由品牌配置动态渲染；基础配置页提供预览、上传与恢复默认操作。
- 验证：新增 `tests/test_branding.py` 3 项测试，当时全套 21 项测试通过（加入安全测试后现为 25 项）。

### 15.6 上线加固（生产化，2026-12-31）

- **HTTPS/TLS**：新增 `docker-compose.prod.yml` 与 `nginx.prod.conf`，对外监听 80（301 跳转 HTTPS）与 443（TLS 1.2/1.3、HSTS、保持原有 CSP/安全头）；新增 `scripts/generate-self-signed-cert.sh` 生成测试证书到 `certs/tls/`（已 `.gitignore`），正式环境改用受信任证书；容器健康检查改用 `GET /nginx-health`，避免自签证书导致误判。
- **备份恢复**：新增 `scripts/backup.sh`（`pg_dump` 自定义格式 + 附件卷打包 + sha256 清单 + `BACKUP_RETENTION_DAYS` 保留清理，默认 14 天）与 `scripts/restore.sh`（确认后停 `nginx`/`api`，覆盖附件卷并用 `pg_restore --clean --if-exists --single-transaction` 重建数据库，随后自动重启服务），已在真实环境完成一次“备份→恢复→健康检查”演练。
- **示例数据清理与初始化**：bootstrap 支持 `BOOTSTRAP_PROPERTY_NAME`/`BOOTSTRAP_PROPERTY_CODE`；示例房间默认不再生成（`BOOTSTRAP_SEED_SAMPLE_ROOMS=false`）；当前实例已清理示例工单与 10 间示例房。
- **账户安全**：`users` 新增 `must_change_password`、`token_version`（迁移 `alembic/versions/0004_password_security.py`）；管理员创建用户、重置密码与 bootstrap 初始管理员均置 `must_change_password=true`，该状态除 `/api/auth/me`、`/api/auth/change-password` 外拒绝其他接口（403）；新增 `POST /api/auth/change-password`，密码策略为 ≥12 位且含字母与数字、不得与邮箱或原密码相同；改密/重置后 `token_version` 递增使旧 JWT 立即失效；前端拦截并弹出首次改密对话框，顶栏新增“修改密码”入口。
- **附件魔数校验**：`save_upload` 增加按文件头识别 PNG/JPEG/WebP/HEIC/HEIF/PDF/TXT（TXT 按 UTF-8/GB18030 可打印文本判断），并与扩展名、Content-Type 交叉核对，不匹配返回 422；识别出的真实类型会写回附件记录。
- **运维加固**：各服务配置 `json-file` 日志轮转（`LOG_MAX_SIZE`/`LOG_MAX_FILE`，默认 10 MB × 5）；housekeeping 循环改为启动即执行一次后再每小时执行；新增 `.dockerignore`，`.env` 权限改为 600，`certs/tls/`、`backups/`、私钥等加入 `.gitignore`；初始化 git 版本库。
- **验证**：新增 `tests/test_security.py` 4 项测试（首次改密与令牌失效、重置密码使旧会话失效、密码策略、附件伪装校验），全套 25 项测试通过；Docker Compose 生产覆盖配置在真实环境验证：80→443 301、HTTPS `/health` 200、`/nginx-health` 200、nginx/api/db 均为 healthy，迁移 `0003_branding → 0004_password_security` 成功。

---

本文档（v1.1，2026-12-31）对应 Phase 1（酒店化基础）实施验收、品牌定制与上线加固后的版本；后续阶段需求与第 13 节待确认事项在进入 Phase 2 前再行评审与更新。
