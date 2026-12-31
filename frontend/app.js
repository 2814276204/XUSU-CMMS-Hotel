const STATUS_LABELS = {
  open: "待处理",
  in_progress: "处理中",
  pending: "挂起",
  completed: "待验收",
  closed: "已关闭",
  canceled: "已取消",
};

const PRIORITY_LABELS = { low: "低", medium: "中", high: "高", urgent: "紧急" };
const ROLE_LABELS = {
  admin: "管理员",
  engineering_manager: "工程主管",
  technician: "技术员",
  department_manager: "部门主管",
  requester: "报修人",
};
const SOURCE_LABELS = {
  manual: "手工创建",
  phone: "电话报修",
  qr_code: "扫码报修",
  inspection: "巡检发现",
  pms: "PMS",
  other: "其他",
};
const AREA_LABELS = {
  room: "客房",
  public: "公共区域",
  back_of_house: "后勤区域",
  outdoor: "室外区域",
};
const IMPACT_LABELS = { none: "无影响", low: "轻微", medium: "中等", high: "严重影响" };
const ROOM_STATUS_LABELS = { saleable: "正常可售", oos: "停售 OOS", ooo: "维修 OOO" };
const KIND_LABELS = { onsite: "现场照片", completion: "完工照片", invoice: "票据", other: "其他" };
const DEPARTMENT_KIND_LABELS = {
  engineering: "工程",
  housekeeping: "客房",
  front_office: "前厅",
  fnb: "餐饮",
  security: "安保",
  other: "其他",
};
const EVENT_LABELS = {
  created: "创建工单",
  updated: "修改工单",
  assigned: "指派负责人",
  status_changed: "状态变更",
  returned: "验收退回",
  reopened: "重新打开",
  commented: "添加评论",
  comment_deleted: "删除评论",
  attachment_added: "上传附件",
  attachment_deleted: "删除附件",
  deleted: "移入回收站",
  restored: "恢复工单",
};

const ACTION_LABELS = {
  start: "开始处理",
  pending: "挂起",
  complete: "完成处理",
  accept: "验收通过",
  return: "退回返工",
  close: "关闭工单",
  reopen: "重新打开",
  cancel: "取消工单",
};

const DEFAULT_BRANDING = {
  property_name: "",
  app_title: "酒店工单系统",
  login_subtitle: "客房报修、工程派工、验收与 SLA 管理",
  primary_color: "#0f766e",
  logo_url: null,
  favicon_url: null,
};

const state = {
  token: localStorage.getItem("workorder_token"),
  user: null,
  branding: { ...DEFAULT_BRANDING },
  meta: { property: null, departments: [], categories: [], sla_policies: [], technicians: [], rooms: [] },
  workOrders: [],
  pagination: { page: 1, pages: 1, total: 0, pageSize: 20 },
  users: [],
  assignableUsers: [],
  currentDetail: null,
  pendingAction: null,
  view: "workorders",
  forcedPasswordChange: false,
  qrToken: null,
  qrRoom: null,
  adminData: { departments: [], categories: [], routines: [], rooms: [] },
  editingDetailId: null,
  reportSummary: null,
};

function $(selector) {
  return document.querySelector(selector);
}

const elements = {
  loginView: $("#login-view"),
  appView: $("#app-view"),
  loginForm: $("#login-form"),
  loginEmail: $("#login-email"),
  loginPassword: $("#login-password"),
  loginError: $("#login-error"),
  loginBrandMark: $("#login-brand-mark"),
  loginBrandImage: $("#login-brand-image"),
  loginBrandText: $("#login-brand-text"),
  loginTitle: $("#login-title"),
  loginSubtitle: $("#login-subtitle"),
  pageTitle: $("#page-title"),
  faviconLink: $("#favicon-link"),
  themeColorMeta: $("#theme-color-meta"),
  topbarBrandMark: $("#topbar-brand-mark"),
  topbarBrandImage: $("#topbar-brand-image"),
  topbarBrandText: $("#topbar-brand-text"),
  propertyTitle: $("#property-title"),
  userLabel: $("#user-label"),
  changePasswordButton: $("#change-password-button"),
  logoutButton: $("#logout-button"),
  changePasswordDialog: $("#change-password-dialog"),
  changePasswordForm: $("#change-password-form"),
  changePasswordTitle: $("#change-password-title"),
  changePasswordCurrent: $("#change-password-current"),
  changePasswordNew: $("#change-password-new"),
  changePasswordConfirm: $("#change-password-confirm"),
  changePasswordError: $("#change-password-error"),
  changePasswordCancel: $("#change-password-cancel"),
  usersTab: $("#users-tab"),
  reportsTab: $("#reports-tab"),
  adminTab: $("#admin-tab"),
  workordersView: $("#workorders-view"),
  reportsView: $("#reports-view"),
  adminView: $("#admin-view"),
  usersView: $("#users-view"),
  recycleButton: $("#recycle-button"),
  workorderList: $("#workorder-list"),
  workorderMessage: $("#workorder-message"),
  pagination: $("#pagination"),
  prevPageButton: $("#prev-page-button"),
  nextPageButton: $("#next-page-button"),
  pageLabel: $("#page-label"),
  filtersForm: $("#filters-form"),
  filterQ: $("#filter-q"),
  filterStatus: $("#filter-status"),
  filterPriority: $("#filter-priority"),
  filterCategory: $("#filter-category"),
  filterBuilding: $("#filter-building"),
  filterRoom: $("#filter-room"),
  filterAssignee: $("#filter-assignee"),
  filterSort: $("#filter-sort"),
  filterUnassigned: $("#filter-unassigned"),
  filterOverdue: $("#filter-overdue"),
  filterMine: $("#filter-mine"),
  filterAssignedToMe: $("#filter-assigned-to-me"),
  resetFiltersButton: $("#reset-filters-button"),
  newWorkorderButton: $("#new-workorder-button"),
  workorderDialog: $("#workorder-dialog"),
  workorderForm: $("#workorder-form"),
  workorderDialogTitle: $("#workorder-dialog-title"),
  workorderId: $("#workorder-id"),
  workorderQrToken: $("#workorder-qr-token"),
  qrRoomHint: $("#qr-room-hint"),
  workorderTitle: $("#workorder-title"),
  workorderDescription: $("#workorder-description"),
  workorderCategory: $("#workorder-category"),
  workorderPriority: $("#workorder-priority"),
  workorderSource: $("#workorder-source"),
  workorderDepartment: $("#workorder-department"),
  workorderBuilding: $("#workorder-building"),
  workorderFloor: $("#workorder-floor"),
  workorderRoom: $("#workorder-room"),
  workorderAreaType: $("#workorder-area-type"),
  workorderLocationNote: $("#workorder-location-note"),
  workorderImpact: $("#workorder-impact"),
  workorderRoomStatus: $("#workorder-room-status"),
  workorderDue: $("#workorder-due"),
  workorderAssigneeField: $("#workorder-assignee-field"),
  workorderAssignee: $("#workorder-assignee"),
  workorderEditHint: $("#workorder-edit-hint"),
  workorderFormError: $("#workorder-form-error"),
  saveWorkorderButton: $("#save-workorder-button"),
  detailDialog: $("#detail-dialog"),
  detailTitle: $("#detail-title"),
  detailBadges: $("#detail-badges"),
  detailMessage: $("#detail-message"),
  detailActions: $("#detail-actions"),
  detailContent: $("#detail-content"),
  detailEditButton: $("#edit-detail-button"),
  detailDeleteButton: $("#delete-detail-button"),
  transitionForm: $("#transition-form"),
  transitionTitle: $("#transition-title"),
  transitionFields: $("#transition-fields"),
  transitionCancelButton: $("#transition-cancel-button"),
  commentList: $("#comment-list"),
  commentForm: $("#comment-form"),
  commentContent: $("#comment-content"),
  commentInternalWrap: $("#comment-internal-wrap"),
  commentInternal: $("#comment-internal"),
  attachmentList: $("#attachment-list"),
  attachmentForm: $("#attachment-form"),
  attachmentFile: $("#attachment-file"),
  attachmentKind: $("#attachment-kind"),
  eventList: $("#event-list"),
  recycleDialog: $("#recycle-dialog"),
  recycleList: $("#recycle-list"),
  recycleMessage: $("#recycle-message"),
  reportFiltersForm: $("#report-filters-form"),
  reportFrom: $("#report-from"),
  reportTo: $("#report-to"),
  reportBuilding: $("#report-building"),
  reportPriority: $("#report-priority"),
  reportStatus: $("#report-status"),
  reportCategory: $("#report-category"),
  reportMessage: $("#report-message"),
  reportCards: $("#report-cards"),
  reportBuckets: $("#report-buckets"),
  exportCsvButton: $("#export-csv-button"),
  adminMessage: $("#admin-message"),
  propertyForm: $("#property-form"),
  propertyName: $("#property-name"),
  propertyAppTitle: $("#property-app-title"),
  propertyLoginSubtitle: $("#property-login-subtitle"),
  propertyPrimaryColor: $("#property-primary-color"),
  propertyPrimaryColorPicker: $("#property-primary-color-picker"),
  propertyTimezone: $("#property-timezone"),
  propertyBusinessDayHour: $("#property-business-day-hour"),
  logoFile: $("#logo-file"),
  removeLogoButton: $("#remove-logo-button"),
  logoPreview: $("#logo-preview"),
  logoPreviewImage: $("#logo-preview-image"),
  logoPreviewText: $("#logo-preview-text"),
  faviconFile: $("#favicon-file"),
  removeFaviconButton: $("#remove-favicon-button"),
  faviconPreview: $("#favicon-preview"),
  faviconPreviewImage: $("#favicon-preview-image"),
  faviconPreviewText: $("#favicon-preview-text"),
  departmentForm: $("#department-form"),
  departmentName: $("#department-name"),
  departmentCode: $("#department-code"),
  departmentKind: $("#department-kind"),
  departmentList: $("#department-list"),
  categoryForm: $("#category-form"),
  categoryName: $("#category-name"),
  categoryPriority: $("#category-priority"),
  categoryTeam: $("#category-team"),
  categoryList: $("#category-list"),
  slaForm: $("#sla-form"),
  slaName: $("#sla-name"),
  slaPriority: $("#sla-priority"),
  slaResponse: $("#sla-response"),
  slaResolution: $("#sla-resolution"),
  slaList: $("#sla-list"),
  roomForm: $("#room-form"),
  roomBuilding: $("#room-building"),
  roomFloor: $("#room-floor"),
  roomNumber: $("#room-number"),
  roomAreaType: $("#room-area-type"),
  roomStatus: $("#room-status"),
  roomList: $("#room-list"),
  usersMessage: $("#users-message"),
  createUserForm: $("#create-user-form"),
  newUserName: $("#new-user-name"),
  newUserEmail: $("#new-user-email"),
  newUserPassword: $("#new-user-password"),
  newUserRole: $("#new-user-role"),
  newUserDepartment: $("#new-user-department"),
  newUserPhone: $("#new-user-phone"),
  newUserJob: $("#new-user-job"),
  newUserDuty: $("#new-user-duty"),
  userList: $("#user-list"),
  userDialog: $("#user-dialog"),
  userEditForm: $("#user-edit-form"),
  editUserId: $("#edit-user-id"),
  editUserName: $("#edit-user-name"),
  editUserRole: $("#edit-user-role"),
  editUserDepartment: $("#edit-user-department"),
  editUserPhone: $("#edit-user-phone"),
  editUserJob: $("#edit-user-job"),
  editUserDuty: $("#edit-user-duty"),
  editUserActive: $("#edit-user-active"),
  userEditError: $("#user-edit-error"),
  resetPasswordButton: $("#reset-password-button"),
};

function create(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2), value);
    } else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of Array.isArray(children) ? children : [children]) {
    if (child === null || child === undefined) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

function fillSelect(select, options, selectedValue) {
  select.replaceChildren();
  for (const [value, label] of options) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    option.selected = value === String(selectedValue ?? "");
    select.append(option);
  }
}

function notify(element, message, isError = false) {
  if (!element) return;
  element.textContent = message || "";
  element.classList.toggle("error", Boolean(isError));
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function toLocalInput(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (number) => String(number).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatDuration(minutes) {
  if (minutes === null || minutes === undefined) return "—";
  const rounded = Math.round(minutes);
  if (rounded < 60) return `${rounded} 分钟`;
  const hours = Math.floor(rounded / 60);
  const mins = rounded % 60;
  return mins ? `${hours} 小时 ${mins} 分` : `${hours} 小时`;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function roleIn(roles) {
  return Boolean(state.user && roles.includes(state.user.role));
}

function canManageWork() {
  return roleIn(["admin", "engineering_manager", "technician"]);
}

function canManageConfig() {
  return roleIn(["admin", "engineering_manager"]);
}

function canViewReports() {
  return roleIn(["admin", "engineering_manager", "department_manager"]);
}

function isAdmin() {
  return state.user?.role === "admin";
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  const isFormData = options.body instanceof FormData;
  if (options.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401 && path !== "/api/auth/login") {
    logout();
    throw new Error("登录已过期，请重新登录");
  }
  let data = null;
  if (response.status !== 204) {
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { detail: text };
      }
    }
  }
  if (!response.ok) {
    let message = "请求失败，请稍后重试";
    if (Array.isArray(data?.detail)) {
      message = data.detail
        .map((item) => {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
          return field ? `${field}: ${item.msg}` : item.msg;
        })
        .join("；");
    } else if (typeof data?.detail === "string") {
      message = data.detail;
    }
    throw new Error(message);
  }
  return data;
}

async function downloadWithAuth(path, fallbackFilename) {
  const response = await fetch(path, {
    headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
  });
  if (response.status === 401) {
    logout();
    throw new Error("登录已过期，请重新登录");
  }
  if (!response.ok) {
    let message = "下载失败";
    try {
      const data = await response.json();
      if (typeof data.detail === "string") message = data.detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }
  const disposition = response.headers.get("content-disposition") || "";
  const match = /filename\*?=(?:UTF-8''|")?([^";]+)/i.exec(disposition);
  let filename = fallbackFilename;
  if (match) {
    try {
      filename = decodeURIComponent(match[1].replace(/"/g, ""));
    } catch {
      filename = match[1];
    }
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = create("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function showLogin() {
  elements.appView.hidden = true;
  elements.loginView.hidden = false;
  elements.loginPassword.value = "";
}

function logout() {
  state.token = null;
  state.user = null;
  state.workOrders = [];
  state.users = [];
  state.currentDetail = null;
  state.forcedPasswordChange = false;
  localStorage.removeItem("workorder_token");
  for (const dialog of document.querySelectorAll("dialog")) {
    if (dialog.open) dialog.close();
  }
  showLogin();
}

function openChangePasswordDialog({ forced = false } = {}) {
  state.forcedPasswordChange = forced;
  elements.changePasswordForm.reset();
  elements.changePasswordError.textContent = "";
  elements.changePasswordTitle.textContent = forced ? "首次登录请修改初始密码" : "修改密码";
  elements.changePasswordCancel.hidden = forced;
  if (!elements.changePasswordDialog.open) {
    elements.changePasswordDialog.showModal();
  }
  elements.changePasswordCurrent.focus();
}

async function enterApp(user) {
  state.user = user;
  elements.loginView.hidden = true;
  elements.appView.hidden = false;
  elements.userLabel.textContent = `${user.display_name} · ${ROLE_LABELS[user.role] || user.role}${user.department_name ? ` · ${user.department_name}` : ""}`;
  elements.usersTab.hidden = !isAdmin();
  elements.reportsTab.hidden = !canViewReports();
  elements.adminTab.hidden = !canManageConfig();
  elements.recycleButton.hidden = !canManageConfig();
  await loadMeta();
  switchView("workorders");
  await loadWorkOrders(1);
  if (state.qrToken) {
    const token = state.qrToken;
    state.qrToken = null;
    await openQrRoom(token);
  }
}

function isHexColor(value) {
  return /^#[0-9a-fA-F]{6}$/.test(value || "");
}

function mixHexColor(hex, targetHex, ratio) {
  const parse = (value) => [1, 3, 5].map((index) => parseInt(value.slice(index, index + 2), 16));
  const [redA, greenA, blueA] = parse(hex);
  const [redB, greenB, blueB] = parse(targetHex);
  const channel = (a, b) => Math.round(a + (b - a) * ratio).toString(16).padStart(2, "0");
  return `#${channel(redA, redB)}${channel(greenA, greenB)}${channel(blueA, blueB)}`;
}

function applyThemeColor(color) {
  const primary = isHexColor(color) ? color.toLowerCase() : DEFAULT_BRANDING.primary_color;
  const root = document.documentElement.style;
  root.setProperty("--primary", primary);
  root.setProperty("--primary-hover", mixHexColor(primary, "#000000", 0.2));
  root.setProperty("--primary-soft", mixHexColor(primary, "#ffffff", 0.86));
  elements.themeColorMeta.setAttribute("content", primary);
}

function setBrandMark(mark, image, text, imageUrl, fallbackChar) {
  if (imageUrl) {
    image.src = imageUrl;
    image.hidden = false;
    text.hidden = true;
    mark.classList.add("has-image");
  } else {
    image.removeAttribute("src");
    image.hidden = true;
    text.hidden = false;
    text.textContent = fallbackChar;
    mark.classList.remove("has-image");
  }
}

function applyBranding() {
  const branding = { ...DEFAULT_BRANDING, ...state.branding };
  const appTitle = branding.app_title || DEFAULT_BRANDING.app_title;
  const subtitle = branding.login_subtitle || DEFAULT_BRANDING.login_subtitle;
  const propertyName = state.meta.property?.name || branding.property_name || "";
  const logoUrl = state.meta.property?.logo_url || branding.logo_url;
  const faviconUrl = state.meta.property?.favicon_url || branding.favicon_url;
  const fallbackChar = Array.from(appTitle.trim())[0] || "酒";

  applyThemeColor(branding.primary_color);
  elements.pageTitle.textContent = propertyName ? `${appTitle} · ${propertyName}` : appTitle;
  elements.loginTitle.textContent = appTitle;
  elements.loginSubtitle.textContent = subtitle;
  elements.propertyTitle.textContent = propertyName || appTitle;
  elements.faviconLink.href = faviconUrl || "data:,";

  setBrandMark(elements.loginBrandMark, elements.loginBrandImage, elements.loginBrandText, logoUrl, fallbackChar);
  setBrandMark(elements.topbarBrandMark, elements.topbarBrandImage, elements.topbarBrandText, logoUrl, fallbackChar);
  setBrandMark(elements.logoPreview, elements.logoPreviewImage, elements.logoPreviewText, logoUrl, fallbackChar);
  setBrandMark(elements.faviconPreview, elements.faviconPreviewImage, elements.faviconPreviewText, faviconUrl, "图");
  elements.removeLogoButton.hidden = !logoUrl;
  elements.removeFaviconButton.hidden = !faviconUrl;
}

async function loadBranding() {
  try {
    const data = await api("/api/branding");
    state.branding = { ...DEFAULT_BRANDING, ...data };
  } catch {
    state.branding = { ...DEFAULT_BRANDING };
  }
  applyBranding();
}

async function loadMeta() {
  try {
    state.meta = await api("/api/meta");
  } catch (error) {
    state.meta = { property: null, departments: [], categories: [], sla_policies: [], technicians: [], rooms: [] };
    notify(elements.workorderMessage, `加载基础配置失败：${error.message}`, true);
  }
  state.assignableUsers = state.meta.technicians || [];
  const categoryOptions = [["", "全部类别"], ...state.meta.categories.map((item) => [item.id, item.name])];
  fillSelect(elements.filterCategory, categoryOptions, elements.filterCategory.value || "");
  fillSelect(elements.reportCategory, categoryOptions, elements.reportCategory.value || "");
  fillSelect(
    elements.workorderCategory,
    [["", "未分类"], ...state.meta.categories.map((item) => [item.id, item.name])],
    elements.workorderCategory.value || "",
  );
  const departmentOptions = [
    ["", "未指定"],
    ...state.meta.departments.map((item) => [item.id, item.name]),
  ];
  fillSelect(elements.workorderDepartment, departmentOptions, elements.workorderDepartment.value || "");
  fillSelect(elements.newUserDepartment, departmentOptions, elements.newUserDepartment.value || "");
  fillSelect(elements.editUserDepartment, departmentOptions, elements.editUserDepartment.value || "");
  fillSelect(
    elements.categoryTeam,
    [["", "无默认部门"], ...state.meta.departments.map((item) => [item.id, item.name])],
    elements.categoryTeam.value || "",
  );
  const assigneeOptions = [
    ["", "全部"],
    ...state.assignableUsers.map((item) => [item.id, item.display_name]),
  ];
  fillSelect(elements.filterAssignee, assigneeOptions, elements.filterAssignee.value || "");
  const property = state.meta.property || {};
  elements.propertyName.value = property.name || "示例酒店";
  elements.propertyAppTitle.value = property.app_title || "";
  elements.propertyLoginSubtitle.value = property.login_subtitle || "";
  elements.propertyPrimaryColor.value = property.primary_color || "";
  elements.propertyPrimaryColorPicker.value = property.primary_color || DEFAULT_BRANDING.primary_color;
  elements.propertyTimezone.value = property.timezone || "Asia/Shanghai";
  elements.propertyBusinessDayHour.value = property.business_day_start_hour ?? 0;
  applyBranding();
  if (state.view === "admin") renderAdminLists();
  renderAdminLists();
}

async function openQrRoom(token) {
  try {
    const room = await api(`/api/rooms/qr/${encodeURIComponent(token)}`);
    state.qrRoom = room;
    openWorkOrderDialog(null, room, token);
  } catch (error) {
    notify(elements.workorderMessage, `房间二维码无效：${error.message}`, true);
  }
}

function currentFilters() {
  const params = new URLSearchParams();
  const q = elements.filterQ.value.trim();
  if (q) params.set("q", q);
  for (const [key, value] of [
    ["status", elements.filterStatus.value],
    ["priority", elements.filterPriority.value],
    ["category_id", elements.filterCategory.value],
    ["building", elements.filterBuilding.value.trim()],
    ["room_no", elements.filterRoom.value.trim()],
    ["assignee_id", elements.filterAssignee.value],
    ["sort", elements.filterSort.value],
  ]) {
    if (value) params.set(key, value);
  }
  if (elements.filterUnassigned.checked) params.set("unassigned", "true");
  if (elements.filterOverdue.checked) params.set("overdue", "true");
  if (elements.filterMine.checked) params.set("mine", "true");
  if (elements.filterAssignedToMe.checked) params.set("assigned_to_me", "true");
  return params;
}

async function loadWorkOrders(page = 1) {
  notify(elements.workorderMessage, "正在加载工单…");
  const params = currentFilters();
  params.set("page", String(page));
  params.set("page_size", String(state.pagination.pageSize));
  try {
    const data = await api(`/api/work-orders?${params.toString()}`);
    state.workOrders = data.items;
    state.pagination = {
      page: data.page,
      pages: data.pages,
      total: data.total,
      pageSize: data.page_size,
    };
    renderWorkOrders();
    renderPagination();
    notify(elements.workorderMessage, data.total ? `共 ${data.total} 条工单` : "当前条件下没有工单");
  } catch (error) {
    notify(elements.workorderMessage, error.message, true);
  }
}

function renderPagination() {
  const { page, pages, total } = state.pagination;
  elements.pagination.hidden = total <= state.pagination.pageSize;
  elements.pageLabel.textContent = `第 ${page} / ${pages} 页，共 ${total} 条`;
  elements.prevPageButton.disabled = page <= 1;
  elements.nextPageButton.disabled = page >= pages;
}

function locationText(order) {
  const parts = [order.building, order.floor, order.room_no].filter(Boolean);
  return parts.length ? parts.join(" ") : "未填写位置";
}

function renderWorkOrders() {
  elements.workorderList.replaceChildren();
  if (state.workOrders.length === 0) {
    elements.workorderList.append(
      create("div", { class: "card muted", text: "当前筛选条件下没有工单，点击“新建工单”创建报修。" }),
    );
    return;
  }
  for (const order of state.workOrders) {
    const badges = create("div", { class: "badges" }, [
      create("span", { class: "badge", text: order.number }),
      create("span", { class: `badge status-${order.status}`, text: STATUS_LABELS[order.status] || order.status }),
      create("span", {
        class: `badge priority-${order.priority}`,
        text: `${PRIORITY_LABELS[order.priority] || order.priority}优先级`,
      }),
      order.category_name ? create("span", { class: "badge badge-soft", text: order.category_name }) : null,
      order.is_resolution_overdue || order.is_response_overdue
        ? create("span", { class: "badge overdue", text: "SLA 超时" })
        : null,
    ]);
    const title = create("h3", { text: order.title });
    const meta = create("div", { class: "card-meta" }, [
      create("span", { text: `位置：${locationText(order)}${order.location_note ? `（${order.location_note}）` : ""}` }),
      create("span", { text: `报修人：${order.creator_name}` }),
      create("span", { text: `负责人：${order.assignee_name || "未分配"}` }),
      create("span", { text: `响应截止：${formatDate(order.response_due_at)}` }),
      create("span", { text: `解决截止：${formatDate(order.resolution_due_at)}` }),
      create("span", { text: `创建：${formatDate(order.created_at)}` }),
    ]);
    const viewButton = create("button", {
      type: "button",
      class: "secondary",
      text: "查看详情",
      onclick: () => openDetail(order.id),
    });
    const main = create("div", { class: "card-main" }, [
      create("div", {}, [badges, title, meta]),
      viewButton,
    ]);
    elements.workorderList.append(create("article", { class: "card" }, [main]));
  }
}

function resetWorkOrderForm() {
  elements.workorderForm.reset();
  elements.workorderId.value = "";
  elements.workorderQrToken.value = "";
  delete elements.workorderPriority.dataset.touched;
  elements.workorderDue.value = "";
  elements.workorderFormError.textContent = "";
  elements.qrRoomHint.hidden = true;
  elements.qrRoomHint.textContent = "";
  for (const field of [
    elements.workorderTitle,
    elements.workorderDescription,
    elements.workorderCategory,
    elements.workorderPriority,
    elements.workorderSource,
    elements.workorderDepartment,
    elements.workorderBuilding,
    elements.workorderFloor,
    elements.workorderRoom,
    elements.workorderAreaType,
    elements.workorderLocationNote,
    elements.workorderImpact,
    elements.workorderRoomStatus,
    elements.workorderDue,
    elements.workorderAssignee,
  ]) {
    field.disabled = false;
  }
  elements.workorderAssigneeField.hidden = true;
  elements.saveWorkorderButton.hidden = false;
  elements.saveWorkorderButton.disabled = false;
}

function openWorkOrderDialog(order = null, qrRoom = null, qrToken = null) {
  resetWorkOrderForm();
  const isNew = order === null;
  const staff = canManageWork();
  const editableRequester = !isNew && !staff && order.creator_id === state.user.id && order.status === "open";
  elements.workorderDialogTitle.textContent = isNew ? "新建报修工单" : `编辑工单 ${order.number}`;
  elements.workorderId.value = order?.id || "";
  state.editingDetailId = !isNew && state.currentDetail?.id === order?.id ? order.id : null;

  if (qrRoom) {
    elements.workorderQrToken.value = qrToken || "";
    elements.qrRoomHint.hidden = false;
    elements.qrRoomHint.textContent = `扫码房间：${qrRoom.building || ""} ${qrRoom.floor || ""} ${qrRoom.room_no} · ${AREA_LABELS[qrRoom.area_type] || qrRoom.area_type}`;
  }

  const data = order || {};
  elements.workorderTitle.value = data.title || "";
  elements.workorderDescription.value = data.description || "";
  elements.workorderCategory.value = data.category_id || "";
  elements.workorderPriority.value = data.priority || "medium";
  elements.workorderSource.value = qrRoom ? "qr_code" : data.source || "manual";
  elements.workorderDepartment.value = data.reporter_department_id || state.user.department_id || "";
  elements.workorderBuilding.value = qrRoom ? qrRoom.building : data.building || "";
  elements.workorderFloor.value = qrRoom ? qrRoom.floor : data.floor || "";
  elements.workorderRoom.value = qrRoom ? qrRoom.room_no : data.room_no || "";
  elements.workorderAreaType.value = qrRoom ? qrRoom.area_type : data.area_type || "";
  elements.workorderLocationNote.value = data.location_note || "";
  elements.workorderImpact.value = data.impact || "none";
  elements.workorderRoomStatus.value = qrRoom
    ? qrRoom.room_status === "saleable"
      ? ""
      : qrRoom.room_status
    : data.room_status || "";
  elements.workorderDue.value = toLocalInput(data.due_at);

  if (staff && !isNew) {
    elements.workorderAssigneeField.hidden = false;
    fillSelect(
      elements.workorderAssignee,
      [["", "未分配"], ...state.assignableUsers.map((item) => [item.id, `${item.display_name}（${item.email}）`])],
      data.assignee_id || "",
    );
  }

  if (!isNew && !staff) {
    const editable = editableRequester;
    for (const field of [
      elements.workorderCategory,
      elements.workorderSource,
      elements.workorderDepartment,
      elements.workorderBuilding,
      elements.workorderFloor,
      elements.workorderRoom,
      elements.workorderAreaType,
      elements.workorderLocationNote,
      elements.workorderImpact,
      elements.workorderRoomStatus,
    ]) {
      field.disabled = true;
    }
    for (const field of [
      elements.workorderTitle,
      elements.workorderDescription,
      elements.workorderPriority,
      elements.workorderDue,
    ]) {
      field.disabled = !editable;
    }
    elements.saveWorkorderButton.hidden = !editable;
    elements.saveWorkorderButton.disabled = !editable;
    elements.workorderEditHint.textContent = editable
      ? "工单开始处理后，报修人不能再修改基本信息。"
      : "工单已进入处理流程，当前仅可查看。";
  } else if (isNew) {
    elements.workorderEditHint.textContent = "请填写位置与维修信息；类别默认优先级会自动带入。";
  } else {
    elements.workorderEditHint.textContent = "可修改工单位置、类别、优先级和负责人等信息，状态流转请使用详情页操作按钮。";
  }
  elements.workorderDialog.showModal();
}

function buildWorkOrderPayload(isNew) {
  const dueValue = elements.workorderDue.value;
  const dueAt = dueValue ? new Date(dueValue).toISOString() : null;
  const base = {
    title: elements.workorderTitle.value.trim(),
    description: elements.workorderDescription.value.trim(),
    priority: elements.workorderPriority.value,
    due_at: dueAt,
  };
  const staff = canManageWork();
  if (!isNew && !staff) return base;
  return {
    ...base,
    category_id: elements.workorderCategory.value || null,
    source: elements.workorderSource.value,
    reporter_department_id: elements.workorderDepartment.value || null,
    building: elements.workorderBuilding.value.trim() || null,
    floor: elements.workorderFloor.value.trim() || null,
    room_no: elements.workorderRoom.value.trim() || null,
    area_type: elements.workorderAreaType.value || null,
    location_note: elements.workorderLocationNote.value.trim() || null,
    impact: elements.workorderImpact.value,
    room_status: elements.workorderRoomStatus.value || null,
  };
}

async function submitWorkOrder(event) {
  event.preventDefault();
  elements.workorderFormError.textContent = "";
  const workOrderId = elements.workorderId.value;
  const isNew = !workOrderId;
  const payload = buildWorkOrderPayload(isNew);
  const qrToken = elements.workorderQrToken.value;
  if (isNew && qrToken) payload.room_qr_token = qrToken;
  if (isNew && elements.workorderCategory.value && !elements.workorderPriority.dataset.touched) {
    const category = state.meta.categories.find((item) => item.id === elements.workorderCategory.value);
    if (category?.default_priority) payload.priority = category.default_priority;
  }
  if (!isNew && elements.workorderAssigneeField.hidden === false) {
    payload.assignee_id = elements.workorderAssignee.value || null;
  }
  elements.saveWorkorderButton.disabled = true;
  try {
    if (isNew) {
      await api("/api/work-orders", { method: "POST", body: JSON.stringify(payload) });
    } else {
      await api(`/api/work-orders/${workOrderId}`, { method: "PATCH", body: JSON.stringify(payload) });
    }
    elements.workorderDialog.close();
    await loadWorkOrders(state.pagination.page);
    const reopenId = state.editingDetailId;
    state.editingDetailId = null;
    if (reopenId) await openDetail(reopenId);
  } catch (error) {
    notify(elements.workorderFormError, error.message, true);
    elements.saveWorkorderButton.disabled = false;
  }
}

function detailField(label, value) {
  return create("div", { class: "detail-field" }, [
    create("span", { class: "detail-label", text: label }),
    create("span", { class: "detail-value", text: value || "—" }),
  ]);
}

function availableActions(order) {
  const staff = canManageWork();
  const isCreator = order.creator_id === state.user.id;
  const canActAsManager = state.user.role === "department_manager";
  const actions = [];
  const status = order.status;
  if (staff) {
    if (["open", "pending"].includes(status)) actions.push("start");
    if (["open", "in_progress"].includes(status)) actions.push("pending");
    if (["open", "in_progress", "pending"].includes(status)) actions.push("complete");
    if (["open", "in_progress", "pending", "completed"].includes(status)) actions.push("close");
    if (["open", "pending", "in_progress"].includes(status)) actions.push("cancel");
    if (["closed", "canceled"].includes(status)) actions.push("reopen");
  } else if (isCreator || canActAsManager) {
    if (status === "completed") actions.push("accept", "return");
    if (["open", "pending"].includes(status)) actions.push("cancel");
    if (status === "closed") actions.push("reopen");
  }
  return actions;
}

function renderDetail() {
  const order = state.currentDetail;
  if (!order) return;
  elements.detailTitle.textContent = `${order.number} · ${order.title}`;
  elements.detailBadges.replaceChildren(
    ...[
      create("span", { class: `badge status-${order.status}`, text: STATUS_LABELS[order.status] || order.status }),
      create("span", {
        class: `badge priority-${order.priority}`,
        text: `${PRIORITY_LABELS[order.priority] || order.priority}优先级`,
      }),
      order.category_name ? create("span", { class: "badge badge-soft", text: order.category_name }) : null,
      order.is_resolution_overdue || order.is_response_overdue
        ? create("span", { class: "badge overdue", text: "SLA 超时" })
        : null,
      order.deleted_at ? create("span", { class: "badge overdue", text: "已在回收站" }) : null,
    ].filter(Boolean),
  );

  elements.detailActions.replaceChildren();
  const actions = availableActions(order);
  for (const action of actions) {
    const buttonClass = action === "cancel" || action === "return" ? "danger" : action === "complete" || action === "accept" || action === "start" ? "primary" : "secondary";
    elements.detailActions.append(
      create("button", {
        type: "button",
        class: buttonClass,
        text: ACTION_LABELS[action],
        onclick: () => showTransitionForm(action),
      }),
    );
  }
  if (order.deleted_at) elements.detailActions.append(create("span", { class: "muted", text: "工单已删除，仅可查看" }));

  elements.detailContent.replaceChildren(
    ...[
    detailField("位置", `${locationText(order)}${order.location_note ? ` · ${order.location_note}` : ""}`),
    detailField("区域类型", AREA_LABELS[order.area_type] || order.area_type),
    detailField("报修人", order.creator_name),
    detailField("报修部门", order.reporter_department_name),
    detailField("负责人", order.assignee_name || "未分配"),
    detailField("来源", SOURCE_LABELS[order.source] || order.source),
    detailField("影响程度", IMPACT_LABELS[order.impact] || order.impact),
    detailField("房态", ROOM_STATUS_LABELS[order.room_status] || order.room_status),
    detailField("响应截止", formatDate(order.response_due_at)),
    detailField("解决截止", formatDate(order.resolution_due_at)),
    detailField("首次响应", formatDate(order.first_responded_at)),
    detailField("完成时间", formatDate(order.completed_at)),
    detailField("关闭时间", formatDate(order.closed_at)),
    detailField("验收评分", order.acceptance_rating ? `${order.acceptance_rating} 星` : null),
    detailField("验收备注", order.acceptance_note),
    detailField("重开次数", String(order.reopen_count || 0)),
    detailField("创建时间", formatDate(order.created_at)),
    order.cancel_reason ? detailField("取消原因", order.cancel_reason) : null,
    create("div", { class: "detail-field detail-wide" }, [
      create("span", { class: "detail-label", text: "描述" }),
      create("span", { class: "detail-value pre-wrap", text: order.description || "—" }),
    ]),
    ].filter(Boolean),
  );

  const staff = canManageWork();
  const editableRequester = !staff && order.creator_id === state.user.id && order.status === "open";
  elements.detailEditButton.hidden = order.deleted_at || !(staff || editableRequester);
  elements.detailDeleteButton.hidden = !canManageConfig() || Boolean(order.deleted_at);

  elements.commentInternalWrap.hidden = !staff;
  elements.commentInternal.checked = false;
  elements.commentList.replaceChildren();
  if (order.comments.length === 0) {
    elements.commentList.append(create("p", { class: "muted", text: "暂无评论" }));
  }
  for (const comment of order.comments) {
    const canDelete = canManageConfig() || comment.author_id === state.user.id;
    elements.commentList.append(
      create("article", { class: `thread-item ${comment.is_internal ? "internal" : ""}` }, [
        create("div", { class: "thread-head" }, [
          create("strong", { text: comment.author_name }),
          comment.is_internal ? create("span", { class: "badge badge-internal", text: "内部备注" }) : null,
          create("span", { class: "muted", text: formatDate(comment.created_at) }),
          canDelete
            ? create("button", {
                type: "button",
                class: "link-button",
                text: "删除",
                onclick: () => deleteComment(comment.id),
              })
            : null,
        ]),
        create("p", { class: "pre-wrap", text: comment.content }),
      ]),
    );
  }

  elements.attachmentList.replaceChildren();
  if (order.attachments.length === 0) {
    elements.attachmentList.append(create("p", { class: "muted", text: "暂无附件" }));
  }
  for (const attachment of order.attachments) {
    const canDelete = canManageConfig() || attachment.uploaded_by_id === state.user.id;
    elements.attachmentList.append(
      create("div", { class: "attachment-item" }, [
        create("button", {
          type: "button",
          class: "link-button",
          text: `${KIND_LABELS[attachment.kind] || attachment.kind}：${attachment.filename}`,
          onclick: () =>
            downloadWithAuth(
              `/api/work-orders/${order.id}/attachments/${attachment.id}/download`,
              attachment.filename,
            ).catch((error) => notify(elements.detailMessage, error.message, true)),
        }),
        create("span", { class: "muted", text: `${formatBytes(attachment.size_bytes)} · ${attachment.uploaded_by_name} · ${formatDate(attachment.created_at)}` }),
        canDelete
          ? create("button", {
              type: "button",
              class: "link-button danger-text",
              text: "删除",
              onclick: () => deleteAttachment(attachment.id),
            })
          : null,
      ]),
    );
  }

  elements.eventList.replaceChildren();
  for (const event of [...order.events].reverse()) {
    const transition = event.from_value || event.to_value
      ? `（${event.from_value || "—"} → ${event.to_value || "—"}）`
      : "";
    elements.eventList.append(
      create("li", {}, [
        create("div", { class: "event-head" }, [
          create("strong", { text: EVENT_LABELS[event.event_type] || event.event_type }),
          create("span", { class: "muted", text: `${event.actor_name} · ${formatDate(event.created_at)}` }),
        ]),
        create("div", { class: "muted", text: `${transition}${event.note ? ` ${event.note}` : ""}`.trim() }),
      ]),
    );
  }
}

async function openDetail(id) {
  notify(elements.detailMessage, "正在加载详情…");
  try {
    const order = await api(`/api/work-orders/${id}`);
    state.currentDetail = order;
    elements.transitionForm.hidden = true;
    state.pendingAction = null;
    renderDetail();
    notify(elements.detailMessage, "");
    if (!elements.detailDialog.open) elements.detailDialog.showModal();
  } catch (error) {
    notify(elements.workorderMessage, error.message, true);
  }
}

async function reloadDetail() {
  if (!state.currentDetail) return;
  const id = state.currentDetail.id;
  try {
    state.currentDetail = await api(`/api/work-orders/${id}`);
    elements.transitionForm.hidden = true;
    state.pendingAction = null;
    renderDetail();
    await loadWorkOrders(state.pagination.page);
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

function showTransitionForm(action) {
  const order = state.currentDetail;
  if (!order) return;
  state.pendingAction = action;
  elements.transitionTitle.textContent = ACTION_LABELS[action];
  elements.transitionFields.replaceChildren();

  if (action === "accept") {
    elements.transitionFields.append(
      create("label", {}, [
        "验收评分",
        (() => {
          const select = create("select");
          fillSelect(
            select,
            [["5", "5 星 - 非常满意"], ["4", "4 星 - 满意"], ["3", "3 星 - 一般"], ["2", "2 星 - 不满意"], ["1", "1 星 - 很差"]],
            "5",
          );
          select.id = "transition-rating";
          return select;
        })(),
      ]),
      create("label", {}, [
        "验收备注",
        create("textarea", { id: "transition-acceptance-note", rows: 2, maxlength: 500 }),
      ]),
    );
  } else {
    if (action === "start" || action === "reopen") {
      if (canManageWork() && (!order.assignee_id || action === "reopen")) {
        const select = create("select");
        select.id = "transition-assignee";
        fillSelect(
          select,
          [["", "保持/自动分配"], ...state.assignableUsers.map((item) => [item.id, `${item.display_name}（${item.email}）`])],
          order.assignee_id || "",
        );
        elements.transitionFields.append(create("label", {}, ["负责人（可选）", select]));
      }
    }
    if (action === "cancel") {
      elements.transitionFields.append(
        create("label", {}, ["取消原因", create("input", { id: "transition-reason", maxlength: 200, required: true })]),
      );
    }
    const label = action === "return" ? "退回原因（必填）" : "处理说明";
    elements.transitionFields.append(
      create("label", {}, [
        label,
        create("textarea", {
          id: "transition-note",
          rows: 3,
          maxlength: 2000,
          required: action === "return",
        }),
      ]),
    );
  }
  elements.transitionForm.hidden = false;
}

async function submitTransition(event) {
  event.preventDefault();
  const order = state.currentDetail;
  const action = state.pendingAction;
  if (!order || !action) return;
  const payload = { action };
  const note = $("#transition-note")?.value.trim();
  if (note) payload.note = note;
  const reason = $("#transition-reason")?.value.trim();
  if (reason) payload.reason = reason;
  const rating = $("#transition-rating")?.value;
  if (rating) payload.rating = Number(rating);
  const acceptanceNote = $("#transition-acceptance-note")?.value.trim();
  if (acceptanceNote) payload.acceptance_note = acceptanceNote;
  const assignee = $("#transition-assignee")?.value;
  if (assignee) payload.assignee_id = assignee;
  try {
    await api(`/api/work-orders/${order.id}/transitions`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await reloadDetail();
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function deleteComment(commentId) {
  const order = state.currentDetail;
  if (!order || !window.confirm("确定删除这条评论吗？")) return;
  try {
    await api(`/api/work-orders/${order.id}/comments/${commentId}`, { method: "DELETE" });
    await reloadDetail();
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function submitComment(event) {
  event.preventDefault();
  const order = state.currentDetail;
  if (!order) return;
  const content = elements.commentContent.value.trim();
  if (!content) return;
  try {
    await api(`/api/work-orders/${order.id}/comments`, {
      method: "POST",
      body: JSON.stringify({
        content,
        is_internal: canManageWork() && elements.commentInternal.checked,
      }),
    });
    elements.commentContent.value = "";
    elements.commentInternal.checked = false;
    await reloadDetail();
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function submitAttachment(event) {
  event.preventDefault();
  const order = state.currentDetail;
  const file = elements.attachmentFile.files[0];
  if (!order || !file) return;
  const formData = new FormData();
  formData.append("file", file);
  formData.append("kind", elements.attachmentKind.value);
  try {
    await api(`/api/work-orders/${order.id}/attachments`, {
      method: "POST",
      body: formData,
    });
    elements.attachmentForm.reset();
    await reloadDetail();
    notify(elements.detailMessage, "附件上传成功");
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function deleteAttachment(attachmentId) {
  const order = state.currentDetail;
  if (!order || !window.confirm("确定删除该附件吗？")) return;
  try {
    await api(`/api/work-orders/${order.id}/attachments/${attachmentId}`, { method: "DELETE" });
    await reloadDetail();
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function deleteCurrentDetail() {
  const order = state.currentDetail;
  if (!order || !window.confirm("确定将该工单移入回收站吗？")) return;
  try {
    await api(`/api/work-orders/${order.id}`, { method: "DELETE" });
    elements.detailDialog.close();
    state.currentDetail = null;
    await loadWorkOrders(state.pagination.page);
  } catch (error) {
    notify(elements.detailMessage, error.message, true);
  }
}

async function openRecycle() {
  notify(elements.recycleMessage, "正在加载回收站…");
  elements.recycleList.replaceChildren();
  if (!elements.recycleDialog.open) elements.recycleDialog.showModal();
  try {
    const data = await api("/api/work-orders/deleted?page_size=100");
    notify(elements.recycleMessage, data.total ? `回收站共 ${data.total} 条工单` : "回收站为空");
    for (const order of data.items) {
      elements.recycleList.append(
        create("article", { class: "card" }, [
          create("div", { class: "card-main" }, [
            create("div", {}, [
              create("div", { class: "badges" }, [
                create("span", { class: "badge", text: order.number }),
                create("span", { class: `badge status-${order.status}`, text: STATUS_LABELS[order.status] || order.status }),
                create("span", { class: "badge overdue", text: `删除于 ${formatDate(order.deleted_at)}` }),
              ]),
              create("h3", { text: order.title }),
              create("div", { class: "card-meta", text: `位置：${locationText(order)} · 报修人：${order.creator_name}` }),
            ]),
            create("button", {
              type: "button",
              class: "primary",
              text: "恢复工单",
              onclick: async () => {
                try {
                  await api(`/api/work-orders/${order.id}/restore`, { method: "POST" });
                  await openRecycle();
                  await loadWorkOrders(1);
                } catch (error) {
                  notify(elements.recycleMessage, error.message, true);
                }
              },
            }),
          ]),
        ]),
      );
    }
  } catch (error) {
    notify(elements.recycleMessage, error.message, true);
  }
}

function switchView(view) {
  state.view = view;
  elements.workordersView.hidden = view !== "workorders";
  elements.reportsView.hidden = view !== "reports";
  elements.adminView.hidden = view !== "admin";
  elements.usersView.hidden = view !== "users";
  for (const tab of document.querySelectorAll(".tab")) {
    tab.classList.toggle("active", tab.dataset.view === view);
  }
  if (view === "users" && isAdmin()) loadUsers();
  if (view === "reports" && canViewReports()) loadReports();
  if (view === "admin" && canManageConfig()) loadAdminData();
}

function reportParams() {
  const params = new URLSearchParams();
  const pairs = [
    ["date_from", elements.reportFrom.value ? new Date(elements.reportFrom.value).toISOString() : ""],
    ["date_to", elements.reportTo.value ? new Date(elements.reportTo.value).toISOString() : ""],
    ["building", elements.reportBuilding.value.trim()],
    ["priority", elements.reportPriority.value],
    ["status", elements.reportStatus.value],
    ["category_id", elements.reportCategory.value],
  ];
  for (const [key, value] of pairs) if (value) params.set(key, value);
  return params;
}

async function loadReports() {
  notify(elements.reportMessage, "正在生成报表…");
  try {
    const params = reportParams();
    state.reportSummary = await api(`/api/reports/summary?${params.toString()}`);
    renderReports();
    notify(elements.reportMessage, "报表已更新");
  } catch (error) {
    notify(elements.reportMessage, error.message, true);
  }
}

function statCard(label, value) {
  return create("div", { class: "stat-card" }, [
    create("span", { class: "muted", text: label }),
    create("strong", { text: value }),
  ]);
}

function renderBucket(title, buckets) {
  const section = create("section", { class: "panel" }, [create("h3", { text: title })]);
  if (!buckets || buckets.length === 0) {
    section.append(create("p", { class: "muted", text: "暂无数据" }));
    return section;
  }
  const max = Math.max(...buckets.map((item) => item.count), 1);
  for (const bucket of buckets) {
    section.append(
      create("div", { class: "bucket-row" }, [
        create("span", { class: "bucket-label", text: bucket.label }),
        create("div", { class: "bucket-bar" }, [
          create("span", { style: `width: ${Math.max(4, (bucket.count / max) * 100)}%` }),
        ]),
        create("strong", { text: String(bucket.count) }),
      ]),
    );
  }
  return section;
}

function renderReports() {
  const data = state.reportSummary;
  if (!data) return;
  elements.reportCards.replaceChildren(
    statCard("工单总数", String(data.total)),
    statCard("待处理", String(data.open)),
    statCard("处理中", String(data.in_progress)),
    statCard("挂起", String(data.pending)),
    statCard("待验收", String(data.completed)),
    statCard("已关闭", String(data.closed)),
    statCard("已取消", String(data.canceled)),
    statCard("响应超时", String(data.overdue_response)),
    statCard("解决超时", String(data.overdue_resolution)),
    statCard("平均解决时长", formatDuration(data.avg_resolution_minutes)),
    statCard("平均验收评分", data.avg_acceptance_rating === null ? "—" : `${data.avg_acceptance_rating} 星`),
    statCard("验收率", data.acceptance_rate === null ? "—" : `${(data.acceptance_rate * 100).toFixed(1)}%`),
  );
  elements.reportBuckets.replaceChildren(
    renderBucket("按维修类别", data.by_category),
    renderBucket("按报修部门", data.by_department),
    renderBucket("按楼栋", data.by_building),
    renderBucket("按优先级", data.by_priority),
  );
}

async function exportReportsCsv() {
  try {
    await downloadWithAuth(`/api/reports/export.csv?${reportParams().toString()}`, "workorders.csv");
    notify(elements.reportMessage, "CSV 已导出");
  } catch (error) {
    notify(elements.reportMessage, error.message, true);
  }
}

async function loadUsers() {
  notify(elements.usersMessage, "正在加载用户…");
  try {
    state.users = await api("/api/users");
    renderUsers();
    notify(elements.usersMessage, `共 ${state.users.length} 个用户`);
    if (!state.meta.departments.length) await loadMeta();
  } catch (error) {
    notify(elements.usersMessage, error.message, true);
  }
}

function renderUsers() {
  elements.userList.replaceChildren();
  for (const user of state.users) {
    const info = create("div", { class: "user-info" }, [
      create("strong", { text: `${user.display_name}${user.is_on_duty ? "（值班）" : ""}` }),
      create("div", { class: "muted", text: `${user.email} · ${ROLE_LABELS[user.role] || user.role} · ${user.department_name || "未指定部门"}` }),
      create("div", { class: "muted", text: `${user.job_title || "未填写职位"} · ${user.phone || "未填写电话"} · ${user.is_active ? "有效" : "停用"}` }),
    ]);
    const actions = create("div", { class: "row-actions" }, [
      create("button", {
        type: "button",
        class: "secondary",
        text: "编辑",
        onclick: () => openUserDialog(user),
      }),
    ]);
    elements.userList.append(create("article", { class: "card user-row" }, [info, actions]));
  }
}

function openUserDialog(user) {
  elements.editUserId.value = user.id;
  elements.editUserName.value = user.display_name;
  elements.editUserRole.value = user.role;
  fillSelect(
    elements.editUserDepartment,
    [["", "未指定"], ...state.meta.departments.map((item) => [item.id, item.name])],
    user.department_id || "",
  );
  elements.editUserPhone.value = user.phone || "";
  elements.editUserJob.value = user.job_title || "";
  elements.editUserDuty.checked = user.is_on_duty;
  elements.editUserActive.checked = user.is_active;
  elements.userEditError.textContent = "";
  elements.userDialog.showModal();
}

async function submitCreateUser(event) {
  event.preventDefault();
  notify(elements.usersMessage, "");
  try {
    await api("/api/users", {
      method: "POST",
      body: JSON.stringify({
        display_name: elements.newUserName.value.trim(),
        email: elements.newUserEmail.value.trim(),
        password: elements.newUserPassword.value,
        role: elements.newUserRole.value,
        department_id: elements.newUserDepartment.value || null,
        phone: elements.newUserPhone.value.trim() || null,
        job_title: elements.newUserJob.value.trim() || null,
        is_on_duty: elements.newUserDuty.checked,
      }),
    });
    elements.createUserForm.reset();
    fillSelect(elements.newUserDepartment, [["", "未指定"], ...state.meta.departments.map((item) => [item.id, item.name])], "");
    await loadUsers();
  } catch (error) {
    notify(elements.usersMessage, error.message, true);
  }
}

async function submitUserEdit(event) {
  event.preventDefault();
  const userId = elements.editUserId.value;
  const payload = {
    display_name: elements.editUserName.value.trim(),
    role: elements.editUserRole.value,
    department_id: elements.editUserDepartment.value || null,
    phone: elements.editUserPhone.value.trim() || null,
    job_title: elements.editUserJob.value.trim() || null,
    is_on_duty: elements.editUserDuty.checked,
    is_active: elements.editUserActive.checked,
  };
  try {
    await api(`/api/users/${userId}`, { method: "PATCH", body: JSON.stringify(payload) });
    elements.userDialog.close();
    await loadUsers();
  } catch (error) {
    notify(elements.userEditError, error.message, true);
  }
}

async function resetUserPassword() {
  const userId = elements.editUserId.value;
  const password = window.prompt("请输入新密码（至少 12 位）：");
  if (!password) return;
  try {
    await api(`/api/users/${userId}/reset-password`, {
      method: "POST",
      body: JSON.stringify({ password }),
    });
    notify(elements.usersMessage, "密码已重置");
    elements.userDialog.close();
  } catch (error) {
    notify(elements.userEditError, error.message, true);
  }
}

async function loadAdminData() {
  notify(elements.adminMessage, "正在加载基础配置…");
  try {
    const [departments, categories, policies, rooms] = await Promise.all([
      api("/api/admin/departments"),
      api("/api/admin/categories"),
      api("/api/admin/sla-policies"),
      api("/api/admin/rooms"),
    ]);
    state.adminData = { departments, categories, routines: policies, rooms };
    renderAdminLists();
    notify(elements.adminMessage, "");
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

function renderAdminLists() {
  const { departments, categories, routines, rooms } = state.adminData;
  elements.departmentList.replaceChildren();
  for (const item of departments || []) {
    elements.departmentList.append(
      create("div", { class: "admin-row" }, [
        create("span", { text: `${item.name}（${item.code}）· ${DEPARTMENT_KIND_LABELS[item.kind] || item.kind}${item.is_active ? "" : " · 已停用"}` }),
        create("button", {
          type: "button",
          class: "link-button",
          text: item.is_active ? "停用" : "启用",
          onclick: () =>
            toggleAdminItem(`/api/admin/departments/${item.id}`, { is_active: !item.is_active }),
        }),
      ]),
    );
  }
  if (!(departments || []).length) elements.departmentList.append(create("p", { class: "muted", text: "暂无部门" }));

  elements.categoryList.replaceChildren();
  for (const item of categories || []) {
    elements.categoryList.append(
      create("div", { class: "admin-row" }, [
        create("span", {
          text: `${item.name} · ${item.default_priority ? `${PRIORITY_LABELS[item.default_priority]}优先级` : "无默认优先级"} · ${item.default_team_name || "无默认部门"}${item.is_active ? "" : " · 已停用"}`,
        }),
        create("button", {
          type: "button",
          class: "link-button",
          text: item.is_active ? "停用" : "启用",
          onclick: () =>
            toggleAdminItem(`/api/admin/categories/${item.id}`, { is_active: !item.is_active }),
        }),
      ]),
    );
  }
  if (!(categories || []).length) elements.categoryList.append(create("p", { class: "muted", text: "暂无类别" }));

  elements.slaList.replaceChildren();
  for (const item of routines || []) {
    elements.slaList.append(
      create("div", { class: "admin-row" }, [
        create("span", {
          text: `${item.name} · ${item.priority ? `${PRIORITY_LABELS[item.priority] || item.priority}` : "通用"} · 响应 ${item.response_minutes} 分 / 解决 ${item.resolution_minutes} 分${item.is_active ? "" : " · 已停用"}`,
        }),
        create("button", {
          type: "button",
          class: "link-button",
          text: item.is_active ? "停用" : "启用",
          onclick: () =>
            toggleAdminItem(`/api/admin/sla-policies/${item.id}`, { is_active: !item.is_active }),
        }),
      ]),
    );
  }
  if (!(routines || []).length) elements.slaList.append(create("p", { class: "muted", text: "暂无 SLA 策略" }));

  elements.roomList.replaceChildren();
  for (const item of rooms || []) {
    const qrUrl = `${window.location.origin}/?qr=${encodeURIComponent(item.qr_token)}`;
    elements.roomList.append(
      create("div", { class: "admin-row room-row" }, [
        create("span", {
          text: `${item.building || "—"} ${item.floor || ""} ${item.room_no} · ${AREA_LABELS[item.area_type] || item.area_type} · ${ROOM_STATUS_LABELS[item.room_status] || item.room_status}${item.is_active ? "" : " · 已停用"}`,
        }),
        create("span", { class: "qr-link muted", text: qrUrl }),
        create("div", { class: "row-actions" }, [
          create("button", {
            type: "button",
            class: "link-button",
            text: "复制报修链接",
            onclick: async () => {
              try {
                await navigator.clipboard.writeText(qrUrl);
                notify(elements.adminMessage, `已复制 ${item.room_no} 报修链接`);
              } catch {
                window.prompt("请复制报修链接：", qrUrl);
              }
            },
          }),
          create("button", {
            type: "button",
            class: "link-button",
            text: item.is_active ? "停用" : "启用",
            onclick: () =>
              toggleAdminItem(`/api/admin/rooms/${item.id}`, { is_active: !item.is_active }),
          }),
        ]),
      ]),
    );
  }
  if (!(rooms || []).length) elements.roomList.append(create("p", { class: "muted", text: "暂无房间" }));
}

async function toggleAdminItem(path, payload) {
  try {
    await api(path, { method: "PATCH", body: JSON.stringify(payload) });
    await Promise.all([loadAdminData(), loadMeta()]);
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function submitProperty(event) {
  event.preventDefault();
  const colorValue = elements.propertyPrimaryColor.value.trim();
  if (colorValue && !isHexColor(colorValue)) {
    notify(elements.adminMessage, "主题色必须为 #RRGGBB 格式，例如 #0f766e", true);
    return;
  }
  const businessDayStart = Number.parseInt(elements.propertyBusinessDayHour.value, 10);
  try {
    await api("/api/admin/property", {
      method: "PATCH",
      body: JSON.stringify({
        name: elements.propertyName.value.trim(),
        app_title: elements.propertyAppTitle.value.trim() || null,
        login_subtitle: elements.propertyLoginSubtitle.value.trim() || null,
        primary_color: colorValue ? colorValue.toLowerCase() : null,
        timezone: elements.propertyTimezone.value.trim(),
        business_day_start_hour: Number.isNaN(businessDayStart) ? 0 : businessDayStart,
      }),
    });
    await Promise.all([loadMeta(), loadBranding()]);
    notify(elements.adminMessage, "物业信息已保存");
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function uploadBrandingImage(kind, input) {
  const file = input.files?.[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  try {
    await api(`/api/admin/property/${kind}`, { method: "POST", body: formData });
    await Promise.all([loadMeta(), loadBranding()]);
    notify(elements.adminMessage, kind === "logo" ? "徽标已更新" : "浏览器图标已更新");
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  } finally {
    input.value = "";
  }
}

async function removeBrandingImage(kind) {
  try {
    await api(`/api/admin/property/${kind}`, { method: "DELETE" });
    await Promise.all([loadMeta(), loadBranding()]);
    notify(elements.adminMessage, kind === "logo" ? "已恢复默认徽标" : "已恢复默认浏览器图标");
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function submitDepartment(event) {
  event.preventDefault();
  try {
    await api("/api/admin/departments", {
      method: "POST",
      body: JSON.stringify({
        name: elements.departmentName.value.trim(),
        code: elements.departmentCode.value.trim(),
        kind: elements.departmentKind.value,
      }),
    });
    elements.departmentForm.reset();
    await Promise.all([loadAdminData(), loadMeta()]);
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function submitCategory(event) {
  event.preventDefault();
  try {
    const payload = {
      name: elements.categoryName.value.trim(),
      default_priority: elements.categoryPriority.value || null,
      default_team_id: elements.categoryTeam.value || null,
    };
    await api("/api/admin/categories", { method: "POST", body: JSON.stringify(payload) });
    elements.categoryForm.reset();
    await Promise.all([loadAdminData(), loadMeta()]);
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function submitSla(event) {
  event.preventDefault();
  try {
    await api("/api/admin/sla-policies", {
      method: "POST",
      body: JSON.stringify({
        name: elements.slaName.value.trim(),
        priority: elements.slaPriority.value || null,
        response_minutes: Number(elements.slaResponse.value),
        resolution_minutes: Number(elements.slaResolution.value),
      }),
    });
    elements.slaForm.reset();
    await loadAdminData();
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

async function submitRoom(event) {
  event.preventDefault();
  try {
    await api("/api/admin/rooms", {
      method: "POST",
      body: JSON.stringify({
        building: elements.roomBuilding.value.trim(),
        floor: elements.roomFloor.value.trim(),
        room_no: elements.roomNumber.value.trim(),
        area_type: elements.roomAreaType.value,
        room_status: elements.roomStatus.value,
      }),
    });
    elements.roomForm.reset();
    elements.roomBuilding.value = "主楼";
    await Promise.all([loadAdminData(), loadMeta()]);
  } catch (error) {
    notify(elements.adminMessage, error.message, true);
  }
}

function bindEvents() {
  elements.loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    elements.loginError.textContent = "";
    const button = elements.loginForm.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const data = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: elements.loginEmail.value.trim(),
          password: elements.loginPassword.value,
        }),
      });
      state.token = data.access_token;
      state.user = data.user;
      localStorage.setItem("workorder_token", state.token);
      elements.loginPassword.value = "";
      if (data.must_change_password || data.user.must_change_password) {
        openChangePasswordDialog({ forced: true });
        return;
      }
      await enterApp(data.user);
    } catch (error) {
      notify(elements.loginError, error.message, true);
    } finally {
      button.disabled = false;
    }
  });
  elements.changePasswordButton.addEventListener("click", () => openChangePasswordDialog());
  elements.changePasswordCancel.addEventListener("click", () => elements.changePasswordDialog.close());
  elements.changePasswordForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    elements.changePasswordError.textContent = "";
    const currentPassword = elements.changePasswordCurrent.value;
    const newPassword = elements.changePasswordNew.value;
    if (newPassword !== elements.changePasswordConfirm.value) {
      notify(elements.changePasswordError, "两次输入的新密码不一致", true);
      return;
    }
    if (newPassword === currentPassword) {
      notify(elements.changePasswordError, "新密码不能与当前密码相同", true);
      return;
    }
    const button = elements.changePasswordForm.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const data = await api("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      state.token = data.access_token;
      state.user = data.user;
      localStorage.setItem("workorder_token", state.token);
      const wasForced = state.forcedPasswordChange;
      state.forcedPasswordChange = false;
      elements.changePasswordDialog.close();
      elements.changePasswordForm.reset();
      if (wasForced) {
        await enterApp(data.user);
      } else {
        elements.userLabel.textContent = `${data.user.display_name} · ${ROLE_LABELS[data.user.role] || data.user.role}${data.user.department_name ? ` · ${data.user.department_name}` : ""}`;
      }
    } catch (error) {
      notify(elements.changePasswordError, error.message, true);
    } finally {
      button.disabled = false;
    }
  });
  elements.changePasswordDialog.addEventListener("cancel", (event) => {
    if (state.forcedPasswordChange) event.preventDefault();
  });
  elements.logoutButton.addEventListener("click", logout);
  elements.newWorkorderButton.addEventListener("click", () => openWorkOrderDialog());
  elements.recycleButton.addEventListener("click", openRecycle);
  elements.filtersForm.addEventListener("submit", (event) => {
    event.preventDefault();
    loadWorkOrders(1);
  });
  elements.resetFiltersButton.addEventListener("click", () => {
    elements.filtersForm.reset();
    loadWorkOrders(1);
  });
  elements.prevPageButton.addEventListener("click", () => loadWorkOrders(state.pagination.page - 1));
  elements.nextPageButton.addEventListener("click", () => loadWorkOrders(state.pagination.page + 1));
  elements.workorderForm.addEventListener("submit", submitWorkOrder);
  elements.workorderPriority.addEventListener("input", () => {
    elements.workorderPriority.dataset.touched = "true";
  });
  elements.workorderCategory.addEventListener("change", () => {
    if (!elements.workorderId.value && !elements.workorderPriority.dataset.touched) {
      const category = state.meta.categories.find((item) => item.id === elements.workorderCategory.value);
      if (category?.default_priority) elements.workorderPriority.value = category.default_priority;
    }
  });
  elements.transitionForm.addEventListener("submit", submitTransition);
  elements.transitionCancelButton.addEventListener("click", () => {
    elements.transitionForm.hidden = true;
    state.pendingAction = null;
  });
  elements.commentForm.addEventListener("submit", submitComment);
  elements.attachmentForm.addEventListener("submit", submitAttachment);
  elements.detailEditButton.addEventListener("click", () => {
    if (!state.currentDetail) return;
    elements.detailDialog.close();
    openWorkOrderDialog(state.currentDetail);
  });
  elements.detailDeleteButton.addEventListener("click", deleteCurrentDetail);
  elements.reportFiltersForm.addEventListener("submit", (event) => {
    event.preventDefault();
    loadReports();
  });
  elements.exportCsvButton.addEventListener("click", exportReportsCsv);
  elements.propertyForm.addEventListener("submit", submitProperty);
  elements.propertyPrimaryColorPicker.addEventListener("input", () => {
    elements.propertyPrimaryColor.value = elements.propertyPrimaryColorPicker.value;
  });
  elements.propertyPrimaryColor.addEventListener("input", () => {
    const value = elements.propertyPrimaryColor.value.trim();
    if (isHexColor(value)) elements.propertyPrimaryColorPicker.value = value.toLowerCase();
  });
  elements.logoFile.addEventListener("change", () => uploadBrandingImage("logo", elements.logoFile));
  elements.faviconFile.addEventListener("change", () => uploadBrandingImage("favicon", elements.faviconFile));
  elements.removeLogoButton.addEventListener("click", () => removeBrandingImage("logo"));
  elements.removeFaviconButton.addEventListener("click", () => removeBrandingImage("favicon"));
  elements.departmentForm.addEventListener("submit", submitDepartment);
  elements.categoryForm.addEventListener("submit", submitCategory);
  elements.slaForm.addEventListener("submit", submitSla);
  elements.roomForm.addEventListener("submit", submitRoom);
  elements.createUserForm.addEventListener("submit", submitCreateUser);
  elements.userEditForm.addEventListener("submit", submitUserEdit);
  elements.resetPasswordButton.addEventListener("click", resetUserPassword);
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => switchView(tab.dataset.view));
  }
  for (const button of document.querySelectorAll("[data-close-dialog]")) {
    button.addEventListener("click", () => {
      const dialog = document.getElementById(button.dataset.closeDialog);
      if (dialog?.open) dialog.close();
    });
  }
  elements.detailDialog.addEventListener("close", () => {
    elements.transitionForm.hidden = true;
    state.pendingAction = null;
  });
}

async function init() {
  bindEvents();
  await loadBranding();
  const params = new URLSearchParams(window.location.search);
  let qr = params.get("qr");
  if (!qr) {
    const match = /^\/qr\/([^/]+)\/?$/.exec(window.location.pathname);
    if (match) qr = decodeURIComponent(match[1]);
  }
  state.qrToken = qr;
  if (!state.token) {
    showLogin();
    return;
  }
  try {
    const user = await api("/api/auth/me");
    if (user.must_change_password) {
      state.user = user;
      openChangePasswordDialog({ forced: true });
      return;
    }
    await enterApp(user);
  } catch {
    logout();
  }
}

init();
