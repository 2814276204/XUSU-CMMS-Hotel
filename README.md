# 酒店工单系统（Hotel MVP）

面向酒店行业的轻量工单系统，使用 FastAPI、PostgreSQL、原生 HTML/JavaScript、Nginx 与 Docker Compose。覆盖客房/公区扫码报修、工程派工、SLA 跟踪、验收退回、评论附件、基础配置、报表导出和本地/LDAP 登录。

本项目为独立实现，业务模型参考通用工单流程设计，未复制 Atlas CMMS 的源码、界面资源或品牌内容。

## 当前范围

- 角色：`admin` 管理员、`engineering_manager` 工程主管、`technician` 技术员、`department_manager` 部门主管、`requester` 报修人
- 登录：本地账号密码 + 可选 LDAP 登录；LDAP 用户首次登录自动创建为报修人
- 工单字段：编号、标题、描述、类别、来源、报修部门、楼栋/楼层/房号/区域类型/位置说明、影响程度、房态（正常可售/OOS/OOO）、优先级、负责人、截止时间、SLA 到期时间
- 状态流转：待处理 `open`、处理中 `in_progress`、挂起 `pending`、待验收 `completed`、已关闭 `closed`、已取消 `canceled`
- 流转动作：开始处理、挂起、完成处理、验收通过（1-5 星评分）、退回返工、关闭、重新打开、取消；所有流转写入事件时间线
- SLA：按优先级与维修类别匹配最具体的启用策略，自动计算响应/解决截止时间并标记超时；类别可配置默认优先级和默认维修部门
- 评论：公开评论与内部备注（仅管理员、工程主管、技术员可见）
- 附件：支持 JPG/JPEG/PNG/WebP/HEIC/HEIF、PDF、TXT，默认单文件上限 10 MB，可配置存储目录；上传时按文件头魔数校验真实类型并核对 Content-Type，拒绝伪装文件（返回 422）
- 房间二维码：每间房生成唯一报修入口 `/?qr={token}` 或 `/qr/{token}`，登录后自动带入房间位置并创建扫码报修
- 报表：按时间、楼栋、优先级、状态、类别筛选汇总，统计超时、平均解决时长、验收评分/验收率和分布，并导出 CSV
- 基础配置：物业信息、部门、维修类别、SLA 策略、房间与二维码（管理员/工程主管）
- 品牌定制：系统标题、登录页副标题、主题色、自定义徽标与浏览器图标（PNG/JPG/WebP/ICO，≤ 2 MB），未上传徽标时使用标题首字；登录页无需登录即可读取品牌配置
- 回收站：工单软删除与恢复（管理员/工程主管）
- 用户管理：本地账号创建、角色/部门/值班/停用、重置密码；始终保留至少一名有效管理员
- 健康检查 `GET /health` 会检查数据库连接；定时任务自动关闭完成超过 `AUTO_CLOSE_HOURS` 的待验收工单，并在启用 SMTP 时投递通知队列
- 登录限流：按 IP + 邮箱滑动窗口限制失败登录次数

### 权限与可见范围

- 报修人：查看本人创建的工单，可创建、在待处理阶段编辑/取消本人工单，对已完成工单验收或退回
- 部门主管：额外查看报修部门属于本人部门（或本人创建）的工单，可验收/退回/取消/重开，可查看报表
- 技术员：查看并处理全部工单、维护负责人和附件，但不能修改基础配置或删除工单
- 工程主管：技术员权限 + 基础配置、软删除/恢复、报表
- 管理员：全部权限 + 用户管理

## Docker Compose 启动

1. 准备环境文件并修改其中的密码：

```bash
cp .env.example .env
# 至少修改 POSTGRES_PASSWORD、JWT_SECRET_KEY、BOOTSTRAP_ADMIN_EMAIL、BOOTSTRAP_ADMIN_PASSWORD
openssl rand -hex 32  # 可用于生成数据库密码和 JWT 密钥
```

`BOOTSTRAP_ADMIN_PASSWORD` 至少 12 个字符且需同时包含字母和数字，`JWT_SECRET_KEY` 至少 32 个字符。`.env` 已加入 `.gitignore`，不要提交到版本库；建议同时执行 `chmod 600 .env`。

2. 启动服务：

```bash
docker compose up -d --build
```

旧版 Docker 可使用 `docker-compose up -d --build`。如需在构建镜像时使用国内 PyPI 镜像，可先设置 `PIP_INDEX_URL`（例如 `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`）或写入 `.env`。

3. 打开 `http://服务器地址:8080`。容器启动时会执行 `alembic upgrade head`、初始化物业/部门/类别/SLA，并创建本地管理员后备账号（初始密码为 `BOOTSTRAP_ADMIN_PASSWORD`，首次登录后必须修改）；即使 LDAP 暂时不可用，也可用该本地管理员登录。

- 物业名称与编码由 `BOOTSTRAP_PROPERTY_NAME` / `BOOTSTRAP_PROPERTY_CODE` 决定，仅在首次初始化时生效，之后可在“基础配置”中修改。
- 示例房间（101–205）默认不再生成；仅当 `BOOTSTRAP_SEED_SAMPLE_ROOMS=true` 时创建，生产环境请保持 `false`。
- 可通过 `HTTP_PORT` 修改对外端口。PostgreSQL 数据位于 `postgres_data` 卷，附件位于 `uploads_data` 卷（容器内 `/data/uploads`）。应用容器以非 root 用户运行；Nginx 已配置上传大小限制与基础安全响应头。

## 生产部署（HTTPS）

生产环境使用 `docker-compose.prod.yml` 覆盖文件，对外监听 80（跳转 HTTPS）与 443，并挂载 `nginx.prod.conf` 与 `certs/tls/`：

```bash
# 生成自签证书（仅用于测试；正式环境请替换为受信任证书）
TLS_HOSTNAME=workorder.example.com bash scripts/generate-self-signed-cert.sh
# 或直接放入证书：certs/tls/fullchain.pem 与 certs/tls/privkey.pem（私钥权限 600）

docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

要点：

- `nginx.prod.conf` 启用 TLS 1.2/1.3、HSTS、HTTP→HTTPS 301 跳转，保留既有的 CSP 与安全响应头；容器内健康检查使用 `GET /nginx-health`。
- 证书文件位于 `certs/tls/`（已在 `.gitignore` 中忽略），替换证书后执行 `docker compose ... restart nginx` 即可生效。
- 各服务已配置 `json-file` 日志轮转，默认单文件 10 MB、保留 5 个（`LOG_MAX_SIZE` / `LOG_MAX_FILE`）。
- 上线前请同步修改 `.env` 中的 `BOOTSTRAP_PROPERTY_NAME`、`BOOTSTRAP_ADMIN_EMAIL`、`BOOTSTRAP_ADMIN_PASSWORD`，并确认 `BOOTSTRAP_SEED_SAMPLE_ROOMS=false`。

## 备份与恢复

备份脚本会把 PostgreSQL（自定义格式 `pg_dump`）与附件卷打包到 `backups/`，并生成校验清单、按 `BACKUP_RETENTION_DAYS`（默认 14 天）清理旧备份：

```bash
chmod +x scripts/*.sh
sudo -A ./scripts/backup.sh
# 建议定时执行，例如每天 02:30：
# 30 2 * * * cd /opt/workorder && ./scripts/backup.sh >> /var/log/workorder-backup.log 2>&1
```

恢复会停止 `nginx`/`api`、覆盖附件卷并重建数据库，执行前需输入 `RESTORE` 确认：

```bash
sudo -A ./scripts/restore.sh backups/db-YYYYMMDD-HHMMSS.dump backups/uploads-YYYYMMDD-HHMMSS.tar.gz
```

恢复后脚本会自动重启 `api` 与 `nginx`；请检查 `GET /health` 与登录是否正常。建议每月至少做一次恢复演练，并将备份复制到异机/对象存储。

## 环境变量

核心变量见 [.env.example](./.env.example)：

- `POSTGRES_*`、`JWT_SECRET_KEY`、`JWT_EXPIRE_MINUTES`、`BOOTSTRAP_ADMIN_EMAIL`、`BOOTSTRAP_ADMIN_PASSWORD`
- `BOOTSTRAP_PROPERTY_NAME` / `BOOTSTRAP_PROPERTY_CODE`：首次初始化的物业名称与编码，默认“示例酒店”/`HOTEL-001`
- `BOOTSTRAP_SEED_SAMPLE_ROOMS`：是否生成示例房间（101–205），默认 `false`
- `LOG_MAX_SIZE` / `LOG_MAX_FILE`：容器日志轮转大小与保留数量，默认 `10m` / `5`
- `BACKUP_RETENTION_DAYS`：备份保留天数，默认 `14`
- `UPLOAD_DIR`：附件存储目录，容器默认 `/data/uploads`
- `MAX_UPLOAD_BYTES`：单个附件大小上限，默认 `10485760`
- `MAX_BRANDING_BYTES`：徽标/浏览器图标上传大小上限，默认 `2097152`（2 MB）
- `AUTO_CLOSE_HOURS`：完成工单自动关闭时长，默认 `24`
- `LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW_SECONDS`：登录失败限流阈值与窗口，默认 `10` 次 / `300` 秒
- `SMTP_ENABLED`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM`、`SMTP_USE_TLS`、`SMTP_USE_SSL`：邮件通知队列投递；默认关闭

## LDAP 配置（iRedMail / OpenLDAP）

在 `.env` 中配置以下变量，修改后重新启动 `api` 服务：

```dotenv
LDAP_ENABLED=true
LDAP_URL=ldap://mail.example.com:389
LDAP_STARTTLS=true
LDAP_BASE_DN=dc=example,dc=com
LDAP_MANAGER_DN=cn=workorder-readonly,dc=example,dc=com
LDAP_MANAGER_PASSWORD=替换为服务账号密码
LDAP_USER_SEARCH_BASES=o=domains,dc=example,dc=com
LDAP_USER_SEARCH_FILTER=(&(objectClass=mailUser)(mail={username}))
LDAP_ATTR_EMAIL=mail
LDAP_ATTR_USERNAME=mail
LDAP_ATTR_DISPLAY_NAME=cn
LDAP_ATTR_FIRST_NAME=givenName
LDAP_ATTR_LAST_NAME=sn
```

说明：

- 应用只允许 LDAPS 或 StartTLS，不会以明文方式绑定 LDAP。iRedMail 的 389 端口如只提供明文，需要先在 OpenLDAP 配置 TLS 并使用 `LDAP_STARTTLS=true`，或配置 LDAPS 后填写 `ldaps://...:636`。
- 如果使用自签名证书，把 CA 证书放到项目 `certs/ldap-ca.pem`，然后在 `.env` 设置 `LDAP_CA_CERT_FILE=/etc/ssl/certs/ldap/ldap-ca.pem`。
- `LDAP_MANAGER_DN` 建议使用单独的只读服务账号，不要复用邮件管理员账号。
- iRedMail 用户登录时应输入完整邮箱地址，过滤条件中的 `{username}` 会经过 LDAP 过滤器转义。
- 首次 LDAP 登录的用户默认是“报修人”，管理员可在“用户管理”中调整角色和部门。
- LDAP 用户与本地账号按邮箱区分，已存在的本地账号不会因 LDAP 登录被覆盖或改成 LDAP 账号。

## 本地开发与测试

需要 Python 3.13（或兼容版本）：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q
```

测试使用内存 SQLite 和模拟 LDAP，不会连接真实邮件服务器。应用本身使用 PostgreSQL。

本地启动 API（需要可用的 PostgreSQL，并设置数据库和 JWT 环境变量）：

```bash
alembic upgrade head
python -m app.bootstrap
uvicorn app.main:app --reload
```

本地预览前端可使用静态服务器并将 `/api` 代理到 API；生产环境使用 Docker Compose 中的 Nginx。

## 主要 API

认证与用户：

- `POST /api/auth/login`：本地或 LDAP 登录，返回 JWT；`must_change_password=true` 时只能访问 `/api/auth/me` 与改密接口
- `GET /api/auth/me`：当前登录用户
- `POST /api/auth/change-password`：本地用户自助修改密码，校验当前密码与密码强度，成功后轮换 JWT 令牌版本
- 密码策略：至少 12 位且同时包含字母和数字，不允许与邮箱相同；管理员创建用户或重置密码后，用户首次登录必须改密，旧令牌立即失效
- `GET /api/users`、`POST /api/users`、`PATCH /api/users/{id}`、`POST /api/users/{id}/reset-password`：管理员用户管理
- `GET /api/users/assignable`：可分配负责人列表（管理员、主管、技术员）

工单：

- `GET /api/work-orders`：分页筛选列表（`q`、`status`、`priority`、`category_id`、`building`、`room_no`、`assignee_id`、`unassigned`、`overdue`、`mine`、`assigned_to_me`、`sort`、`page`、`page_size`）
- `POST /api/work-orders`：创建工单（支持 `room_qr_token`）
- `GET /api/work-orders/{id}`：工单详情（含评论、附件、事件）
- `PATCH /api/work-orders/{id}`：编辑工单或分配负责人（兼容旧 `status` 字段）
- `POST /api/work-orders/{id}/transitions`：执行状态流转动作
- `DELETE /api/work-orders/{id}`、`POST /api/work-orders/{id}/restore`：移入回收站/恢复
- `GET /api/work-orders/deleted`：回收站列表
- `GET/POST /api/work-orders/{id}/comments`、`DELETE .../comments/{comment_id}`：评论与内部备注
- `GET/POST /api/work-orders/{id}/attachments`、`GET .../attachments/{attachment_id}/download`、`DELETE .../attachments/{attachment_id}`：附件
- `GET /api/work-orders/{id}/events`：事件时间线

基础配置、房态与报表：

- `GET /api/branding`：公开的品牌配置（系统标题、登录副标题、主题色、徽标与浏览器图标地址）
- `GET /api/branding/logo`、`GET /api/branding/favicon`：公开读取已上传的徽标/浏览器图标
- `GET /api/meta`：当前物业、部门、类别、SLA、可分配人员与房间元数据
- `GET /api/rooms`、`GET /api/rooms/qr/{qr_token}`：房间查询与扫码入口（扫码房间查询不要求登录）
- `GET/PATCH /api/admin/property`：物业信息与品牌配置（名称、系统标题、登录副标题、主题色、营业日切换小时、时区）
- `POST/DELETE /api/admin/property/logo`、`POST/DELETE /api/admin/property/favicon`：上传或恢复默认徽标/浏览器图标
- `GET/POST/PATCH/DELETE /api/admin/departments`、`.../categories`、`.../sla-policies`、`.../rooms`：基础配置管理（删除为停用）
- `GET /api/reports/summary`、`GET /api/reports/export.csv`：报表汇总与导出
- `GET /health`：健康检查

接口文档可在 API 容器内访问 `/docs`；通过 Nginx 默认未对外开放。
