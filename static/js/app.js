// ==================== State ====================
const API = '';
let currentUser = null;
let currentPage = '';
let deviceTypes = [];
let departments = [];
let networkZones = [];
let ipStatuses = [];
let subnets = [];
let scanInstance = null;
let lastListPage = 'dashboard';
let deptFilter = null;

function qs(s, p) { return (p || document).querySelector(s); }
function qsa(s, p) { return Array.from((p || document).querySelectorAll(s)); }
function escapeHtml(s) { if (!s) return ''; return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function getIcon(t) { var m = {'电脑':'🖥','打印机':'🖨','服务器':'🖧','路由器':'📡','防火墙':'🛡','交换机':'🔀','UPS电源':'🔋','监控设备':'📹','投影仪':'📽','扫描仪':'📄','自助机':'🖥','PDA':'📱','其他':'📦'}; return m[t] || '📦'; }

function showToast(msg, type) {
  var t = document.getElementById('toast');
  t.textContent = msg;
  t.style.background = type === 'success' ? 'var(--teal)' : type === 'error' ? 'var(--red)' : 'var(--blue)';
  t.classList.remove('hidden');
  setTimeout(function() { t.classList.add('hidden'); }, 2500);
}

function showLoading() { return '<div class="loading"><div class="spinner"></div><div>加载中...</div></div>'; }

function getToken() { return currentUser ? currentUser.access_token : localStorage.getItem('access_token'); }

async function api(url, opts) {
  opts = opts || {};
  var headers = { 'Content-Type': 'application/json' };
  var token = getToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  var resp = await fetch(API + url, Object.assign({}, opts, { headers: Object.assign({}, headers, opts.headers || {}) }));
  if (resp.status === 401) {
    currentUser = null;
    localStorage.removeItem('access_token');
    navigate('login');
    showToast('请先登录', 'error');
    return null;
  }
  if (!resp.ok) {
    try { var errBody = await resp.json(); } catch(e) { errBody = {}; }
    throw new Error(errBody.detail || '请求失败');
  }
  if (resp.status === 204) return null;
  return resp.json();
}

function uploadFile(url, formData) {
  var headers = {};
  var token = getToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  return fetch(API + url, { method: 'POST', headers: headers, body: formData }).then(function(resp) {
    if (resp.status === 401) {
      currentUser = null;
      localStorage.removeItem('access_token');
      navigate('login');
      showToast('请先登录', 'error');
      return null;
    }
    if (!resp.ok) {
      return resp.json().then(function(errBody) { throw new Error(errBody.detail || '请求失败'); }).catch(function() { throw new Error('请求失败'); });
    }
    return resp.json();
  });
}

function navigate(page, data) {
  currentPage = page;
  qsa('.bottom-nav a').forEach(function(a) { a.classList.toggle('active', a.dataset.page === page); });
  var nav = document.getElementById('bottomNav');
  var hidePages = { 'login':1, 'device-detail':1, 'device-add':1, 'ip-import':1, 'ip-change-log':1, 'subnet-add':1, 'subnet-detail':1 };
  nav.classList.toggle('hidden', !!hidePages[page]);
  var bk = document.getElementById('btnBack');
  if (hidePages[page]) { bk.classList.add('show'); bk.onclick = function() { navigate(lastListPage); }; }
  else { bk.classList.remove('show'); }
  var titles = { 'dashboard':'概览','devices':'设备管理','scan':'扫码查询','ips':'IP地址管理','subnets':'子网管理','departments':'科室统计','profile':'我的' };
  document.getElementById('headerTitle').textContent = titles[page] || '系统';
  var content = document.getElementById('page-content');
  if (page === 'login') { renderLogin(content); return; }
  if (!currentUser && !localStorage.getItem('access_token')) { renderLogin(content); return; }

  var renderers = {
    'dashboard': renderDashboard,
    'devices': renderDevices,
    'scan': renderScan,
    'ips': renderIPs,
    'subnets': renderSubnets,
    'departments': renderDepartments,
    'profile': renderProfile,
    'device-detail': renderDeviceDetail,
    'device-add': renderDeviceAdd,
    'ip-import': renderIPImport,
    'ip-change-log': renderIPChangeLog,
    'subnet-add': renderSubnetAdd,
    'subnet-detail': renderSubnetDetail
  };
  if (renderers[page]) renderers[page](content, data);
  else renderDashboard(content);
}

async function loadMetadata() {
  try {
    var dt = await api('/api/device-types');
    if (dt) deviceTypes = dt;
    var dp = await api('/api/departments');
    if (dp) departments = dp;
    var nz = await api('/api/network-zones');
    if (nz) networkZones = nz;
    var st = await api('/api/ip-statuses');
    if (st) ipStatuses = st;
    var sn = await api('/api/subnets');
    if (sn) subnets = sn;
  } catch(e) { console.error('加载元数据失败', e); }
}

function renderLogin(el) {
  document.getElementById('headerTitle').textContent = '登录';
  document.getElementById('bottomNav').classList.add('hidden');
  el.innerHTML = '<div style="display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:80vh;padding:20px">' +
    '<div style="width:56px;height:56px;background:linear-gradient(135deg,var(--navy),var(--navy-light));border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:28px;margin-bottom:14px;box-shadow:0 4px 12px rgba(11,59,96,0.25)">⚕</div>' +
    '<h2 style="font-size:20px;font-weight:700;margin-bottom:2px;color:var(--text)">医院信息科 IP 地址管理系统</h2>' +
    '<p style="font-size:13px;color:var(--text-tertiary);margin-bottom:28px">请登录以访问管理后台</p>' +
    '<div style="width:100%;max-width:320px">' +
    '<div class="form-group"><label>用户名</label><input id="loginUser" placeholder="用户名" style="background:var(--surface)"></div>' +
    '<div class="form-group"><label>密码</label><input id="loginPass" type="password" placeholder="密码" style="background:var(--surface)"></div>' +
    '<button class="btn btn-primary" onclick="doLogin()" style="margin-top:4px">登 录</button></div></div>';
}

async function doLogin() {
  try {
    var r = await api('/api/auth/login', { method:'POST', body:JSON.stringify({ username:document.getElementById('loginUser').value, password:document.getElementById('loginPass').value }) });
    if (r) {
      currentUser = r;
      localStorage.setItem('access_token', r.access_token);
      await loadMetadata();
      showToast('登录成功', 'success');
      navigate('dashboard');
    }
  } catch(e) { showToast(e.message, 'error'); }
}

async function doLogout() {
  currentUser = null;
  localStorage.removeItem('access_token');
  navigate('login');
  showToast('已退出登录', 'info');
}

async function checkAuth() {
  var token = localStorage.getItem('access_token');
  if (!token) return;
  try {
    var r = await api('/api/auth/me');
    if (r) {
      currentUser = Object.assign({ access_token: token }, r);
      await loadMetadata();
      navigate('dashboard');
    }
  } catch(e) { localStorage.removeItem('access_token'); navigate('login'); }
}

function copyIP(ip) { navigator.clipboard.writeText(ip).then(function() { showToast('已复制: ' + ip, 'success'); }).catch(function() { showToast(ip, 'info'); }); }

function statusBadge(status) {
  var map = {
    'free': { label: '空闲', bg: '#e6f4ea', color: 'var(--success)' },
    'assigned': { label: '已分配', bg: '#fce8e6', color: 'var(--danger)' },
    'reserved': { label: '已预留', bg: '#fff8e1', color: '#e37400' },
    'blocked': { label: '已禁用', bg: '#f3e5f5', color: '#6a1b9a' },
    'conflict': { label: '冲突', bg: '#ffebee', color: '#c62828' },
    'online': { label: '在线', bg: '#e6f4ea', color: 'var(--success)' },
    'offline': { label: '离线', bg: '#fce8e6', color: 'var(--danger)' },
    'unknown': { label: '未知', bg: '#f5f5f5', color: 'var(--gray-500)' }
  };
  var m = map[status] || { label: status, bg: '#f5f5f5', color: 'var(--gray-500)' };
  return '<span class="badge" style="background:' + m.bg + ';color:' + m.color + '">' + m.label + '</span>';
}

function modal(title, body, onConfirm) {
  var ov = document.createElement('div'); ov.className = 'modal-overlay'; ov.id = 'modalBox';
  ov.innerHTML = '<div class="modal-box"><h3>' + escapeHtml(title) + '</h3>' + body +
    '<div class="btn-group"><button class="btn btn-outline" onclick="document.getElementById(\'modalBox\').remove()">取消</button>' +
    '<button class="btn btn-primary" id="modalConfirm">确定</button></div></div>';
  document.body.appendChild(ov);
  document.getElementById('modalConfirm').onclick = function() {
    onConfirm();
    document.getElementById('modalBox').remove();
  };
}

// ==================== Dashboard ====================
async function renderDashboard(el) {
  el.innerHTML = showLoading();
  try {
    var d = await api('/api/stats/dashboard');
    if (!d) return;
    var h = '<div class="stat-row">' +
      '<div class="stat-card accent-blue"><div class="stat-icon">🖧</div><div class="num">' + d.total_subnets + '</div><div class="label">子网</div></div>' +
      '<div class="stat-card accent-green"><div class="stat-icon">⚡</div><div class="num">' + d.total_ips + '</div><div class="label">IP总数</div></div>' +
      '<div class="stat-card accent-teal"><div class="stat-icon">✔</div><div class="num">' + d.free_ips + '</div><div class="label">空闲IP</div></div>' +
      '<div class="stat-card accent-red"><div class="stat-icon">🔒</div><div class="num">' + d.assigned_ips + '</div><div class="label">已分配</div></div>' +
      '<div class="stat-card accent-orange"><div class="stat-icon">📌</div><div class="num">' + d.reserved_ips + '</div><div class="label">已预留</div></div></div>';

    h += '<div class="card"><div class="card-title">IP 状态分布</div>';
    var st = d.ips_by_status || {};
    var stKeys = Object.keys(st);
    if (stKeys.length) {
      stKeys.forEach(function(k) { h += '<div style="display:flex;justify-content:space-between;padding:6px 0;font-size:13px"><span>' + statusBadge(k) + '</span><span style="font-weight:600">' + st[k] + '</span></div>'; });
    } else { h += '<div class="empty-state"><span class="empty-icon">📊</span><p>暂无 IP 数据</p></div>'; }
    h += '</div>';

    h += '<div class="card"><div class="card-title">子网利用率 Top 5</div>';
    var subs = (d.subnet_utilization || []).slice(0, 5);
    if (subs.length) {
      subs.forEach(function(s) {
        h += '<div style="margin-bottom:10px"><div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px"><span>' + escapeHtml(s.name) + ' <span style="color:var(--gray-500)">' + escapeHtml(s.cidr) + '</span></span><span style="font-weight:600">' + s.utilization_rate + '%</span></div>' +
          '<div style="height:6px;background:var(--gray-100);border-radius:3px;overflow:hidden"><div style="width:' + Math.min(s.utilization_rate,100) + '%;height:100%;background:' + (s.utilization_rate>80?'var(--red)':s.utilization_rate>50?'var(--orange)':'var(--success)') + '"></div></div></div>';
      });
    } else { h += '<div class="empty-state"><span class="empty-icon">🌐</span><p>暂无子网数据</p></div>'; }
    h += '</div>';

    h += '<div class="card"><div class="card-title">科室设备数量</div>';
    if (d.devices_by_department && d.devices_by_department.length) {
      d.devices_by_department.forEach(function(item) { h += '<div style="display:flex;justify-content:space-between;padding:5px 0;font-size:13px"><span>' + escapeHtml(item.name) + '</span><span style="font-weight:600">' + item.count + '</span></div>'; });
    } else { h += '<div class="empty-state"><span class="empty-icon">📚</span><p>暂无数据</p></div>'; }
    h += '</div><div class="card"><div class="card-title">最近 IP 变更</div>';
    if (d.recent_changes && d.recent_changes.length) {
      d.recent_changes.slice(0,5).forEach(function(c) { h += '<div class="change-item"><div class="change-time">' + (c.changed_at || '') + ' ' + escapeHtml(c.changed_by || '') + '</div><div class="change-detail">' + escapeHtml(c.device_name || '') + ' <span class="ip-old">' + escapeHtml(c.old_ip || '') + '</span> <span class="ip-arrow">→</span> <span class="ip-new">' + escapeHtml(c.new_ip || '') + '</span></div></div>'; });
    } else { h += '<div class="empty-state"><span class="empty-icon">🔍</span><p>暂无变更记录</p></div>'; }
    h += '</div>';
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}


// ==================== IP Management ====================
async function renderIPs(el) {
  lastListPage = 'ips';
  el.innerHTML = showLoading();
  try {
    if (!subnets.length) subnets = await api('/api/subnets') || [];
    var params = new URLSearchParams({ page: 1, page_size: 200 });
    var r = await api('/api/ips?' + params.toString());
    if (!r) return;
    var allIps = r.items || [];
    var h = '<div class="search-bar"><input id="ipSearch" placeholder="搜索 IP/MAC/备注" oninput="searchIPs()"></div>';
    h += '<div class="filter-bar">';
    h += '<select id="ipSubnetFilter" onchange="searchIPs()" style="flex:1"><option value="">全部子网</option>' + subnets.map(function(s) { return '<option value="' + escapeHtml(s.cidr) + '">' + escapeHtml(s.name + ' ' + s.cidr) + '</option>'; }).join('') + '</select>';
    h += '<select id="ipStatusFilter" onchange="searchIPs()" style="flex:1"><option value="">全部状态</option>' + ipStatuses.map(function(s) { return '<option value="' + s.value + '">' + s.label + '</option>'; }).join('') + '</select>';
    h += '</div>';
    h += '<div style="display:flex;gap:8px;margin-bottom:10px">';
    h += '<button class="btn btn-primary" onclick="navigate(\'ip-import\')" style="flex:1">＋ 批量导入</button>';
    h += '<button class="btn btn-outline" onclick="exportIPs()" style="flex:1">导出 Excel</button>';
    h += '</div>';
    h += '<div id="ipListContainer">' + _renderIPList(allIps) + '</div>';
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

function _renderIPList(items) {
  var h = '<div class="card"><div class="card-title">IP 地址列表</div>';
  if (items.length) {
    items.forEach(function(ip) {
      h += '<div class="list-item">' +
        '<div class="list-info" style="flex:1"><div class="list-name" style="font-family:monospace">' + escapeHtml(ip.ip_address) + '</div>' +
        '<div class="list-desc">' + escapeHtml(ip.device_name || '') + (ip.department_name ? ' · ' + escapeHtml(ip.department_name) : '') + (ip.mac_address ? ' · ' + escapeHtml(ip.mac_address) : '') + '</div></div>' +
        '<div style="display:flex;align-items:center;gap:8px">' + statusBadge(ip.status) +
        '<button class="btn btn-outline btn-sm" onclick="showIPActions(' + ip.id + ')">操作</button></div></div>';
    });
  } else { h += '<div class="empty-state"><span class="empty-icon">🌐</span><p>暂无 IP 数据</p></div>'; }
  h += '</div>';
  return h;
}

async function searchIPs() {
  var q = (document.getElementById('ipSearch') && document.getElementById('ipSearch').value) || '';
  var s = (document.getElementById('ipStatusFilter') && document.getElementById('ipStatusFilter').value) || '';
  var subnet = (document.getElementById('ipSubnetFilter') && document.getElementById('ipSubnetFilter').value) || '';
  var params = new URLSearchParams({ page: 1, page_size: 200 });
  if (q) params.set('search', q);
  if (s) params.set('status', s);
  if (subnet) params.set('subnet', subnet);
  try {
    var r = await api('/api/ips?' + params.toString());
    if (!r) return;
    var container = document.getElementById('ipListContainer');
    if (!container) return;
    container.innerHTML = _renderIPList(r.items || []);
  } catch(e) { showToast('搜索失败', 'error'); }
}

async function showIPActions(ipId) {
  try {
    var ip = await api('/api/ips/' + ipId);
    if (!ip) return;
    var body = '<div style="font-family:monospace;font-size:18px;font-weight:600;margin-bottom:12px">' + escapeHtml(ip.ip_address) + '</div>' +
      '<div style="margin-bottom:12px">' + statusBadge(ip.status) + (ip.subnet ? ' · ' + escapeHtml(ip.subnet) : '') + '</div>';
    if (ip.device_name) body += '<div style="font-size:13px;color:var(--gray-500);margin-bottom:8px">设备: ' + escapeHtml(ip.device_name) + '</div>';
    if (ip.mac_address) body += '<div style="font-size:13px;color:var(--gray-500);margin-bottom:8px">MAC: ' + escapeHtml(ip.mac_address) + '</div>';
    if (ip.notes) body += '<div style="font-size:13px;color:var(--gray-500);margin-bottom:12px">备注: ' + escapeHtml(ip.notes) + '</div>';

    body += '<div style="display:flex;flex-direction:column;gap:8px">';
    if (ip.status === 'free' || ip.status === 'reserved' || ip.status === 'conflict') {
      body += '<button class="btn btn-primary" onclick="assignIP(' + ip.id + ')">分配 IP</button>';
    }
    if (ip.status === 'assigned') {
      body += '<button class="btn btn-outline" onclick="releaseIP(' + ip.id + ')">释放 IP</button>';
    }
    if (ip.status !== 'reserved' && ip.status !== 'assigned') {
      body += '<button class="btn btn-outline" onclick="reserveIP(' + ip.id + ')">预留 IP</button>';
    }
    if (ip.status !== 'blocked') {
      body += '<button class="btn btn-outline" onclick="blockIP(' + ip.id + ')">禁用 IP</button>';
    }
    body += '<button class="btn btn-outline" onclick="copyIP(\'' + escapeHtml(ip.ip_address) + '\')">复制 IP</button>';
    body += '</div>';

    var ov = document.createElement('div'); ov.className = 'modal-overlay'; ov.id = 'ipActionModal';
    ov.innerHTML = '<div class="modal-box"><h3>IP 操作</h3>' + body + '<div class="btn-group"><button class="btn btn-outline" onclick="document.getElementById(\'ipActionModal\').remove()">关闭</button></div></div>';
    document.body.appendChild(ov);
  } catch(e) { showToast(e.message, 'error'); }
}

async function assignIP(ipId) {
  document.getElementById('ipActionModal').remove();
  var deptOptions = departments.map(function(d) { return '<option value="' + d.id + '">' + escapeHtml(d.name) + '</option>'; }).join('');
  var typeOptions = deviceTypes.map(function(t) { return '<option value="' + escapeHtml(t) + '">' + escapeHtml(t) + '</option>'; }).join('');
  var body = '<div class="form-group"><label>设备名称 *</label><input id="assign_device_name" placeholder="例如：张三办公电脑"></div>' +
    '<div class="form-group"><label>设备类型</label><select id="assign_device_type"><option value="">请选择</option>' + typeOptions + '</select></div>' +
    '<div class="form-group"><label>所属科室</label><select id="assign_dept_id"><option value="">请选择</option>' + deptOptions + '</select></div>' +
    '<div class="form-group"><label>使用人</label><input id="assign_user_name" placeholder="使用人姓名"></div>' +
    '<div class="form-group"><label>MAC 地址</label><input id="assign_mac" placeholder="AA:BB:CC:DD:EE:FF"></div>' +
    '<div class="form-group"><label>分配原因</label><input id="assign_reason" placeholder="分配原因"></div>';
  modal('分配 IP', body, async function() {
    try {
      var deptEl = document.getElementById('assign_dept_id');
      await api('/api/ips/' + ipId + '/assign', {
        method: 'POST',
        body: JSON.stringify({
          device_name: document.getElementById('assign_device_name').value,
          device_type: document.getElementById('assign_device_type').value || '其他',
          department_id: deptEl.value ? parseInt(deptEl.value) : null,
          user_name: document.getElementById('assign_user_name').value || null,
          mac_address: document.getElementById('assign_mac').value || null,
          reason: document.getElementById('assign_reason').value || null,
        })
      });
      showToast('分配成功', 'success');
      navigate('ips');
    } catch(e) { showToast(e.message, 'error'); }
  });
}

async function releaseIP(ipId) {
  document.getElementById('ipActionModal').remove();
  modal('释放 IP', '<div class="form-group"><label>释放原因</label><input id="release_reason" placeholder="释放原因"></div>', async function() {
    try {
      await api('/api/ips/' + ipId + '/release', { method: 'POST', body: JSON.stringify({ reason: document.getElementById('release_reason').value || null }) });
      showToast('释放成功', 'success');
      navigate('ips');
    } catch(e) { showToast(e.message, 'error'); }
  });
}

async function reserveIP(ipId) {
  document.getElementById('ipActionModal').remove();
  modal('预留 IP', '<div class="form-group"><label>预留原因 *</label><input id="reserve_reason" placeholder="例如：核心交换机预留"></div>', async function() {
    try {
      await api('/api/ips/' + ipId + '/reserve', { method: 'POST', body: JSON.stringify({ reserved_reason: document.getElementById('reserve_reason').value }) });
      showToast('预留成功', 'success');
      navigate('ips');
    } catch(e) { showToast(e.message, 'error'); }
  });
}

async function blockIP(ipId) {
  document.getElementById('ipActionModal').remove();
  modal('禁用 IP', '<div class="form-group"><label>禁用原因 *</label><input id="block_reason" placeholder="例如：IP 冲突"></div>', async function() {
    try {
      await api('/api/ips/' + ipId + '/block', { method: 'POST', body: JSON.stringify({ blocked_reason: document.getElementById('block_reason').value }) });
      showToast('禁用成功', 'success');
      navigate('ips');
    } catch(e) { showToast(e.message, 'error'); }
  });
}

async function exportIPs() {
  var s = (document.getElementById('ipSubnetFilter') && document.getElementById('ipSubnetFilter').value) || '';
  var st = (document.getElementById('ipStatusFilter') && document.getElementById('ipStatusFilter').value) || '';
  var params = new URLSearchParams();
  if (s) params.set('subnet', s);
  if (st) params.set('status', st);
  var token = getToken();
  var url = '/api/ips/export-excel?' + params.toString();
  if (token) url += '&_t=' + token.substring(0, 10);
  window.open(API + url, '_blank');
}

function renderIPImport(el) {
  document.getElementById('headerTitle').textContent = '批量导入 IP';
  lastListPage = 'ips';
  var subnetOptions = subnets.map(function(s) { return '<option value="' + escapeHtml(s.cidr) + '">' + escapeHtml(s.name + ' ' + s.cidr) + '</option>'; }).join('');
  el.innerHTML = '<div class="card"><div class="card-title">按范围导入</div>' +
    '<div class="form-group"><label>子网</label><select id="ipSubnet">' + subnetOptions + '</select></div>' +
    '<div class="form-group"><label>起始 IP</label><input id="ipStart" placeholder="例如: 192.168.1.1"></div>' +
    '<div class="form-group"><label>结束 IP</label><input id="ipEnd" placeholder="例如: 192.168.1.254"></div>' +
    '<button class="btn btn-primary" onclick="doImportIPs()">开始导入</button></div>' +
    '<div class="card"><div class="card-title">Excel 导入</div>' +
    '<p style="font-size:13px;color:var(--gray-500);margin-bottom:10px">表头：IP地址, 子网, MAC地址, 状态, 备注</p>' +
    '<input type="file" id="ipExcelFile" accept=".xlsx,.xls" style="margin-bottom:10px">' +
    '<button class="btn btn-primary" onclick="doImportExcel()">上传 Excel</button></div>' +
    '<div class="card" id="importResult" style="display:none"></div>';
}

async function doImportIPs() {
  var subnet = document.getElementById('ipSubnet').value;
  var start = document.getElementById('ipStart').value;
  var end = document.getElementById('ipEnd').value;
  if (!start || !end) { showToast('请输入起始和结束 IP', 'error'); return; }
  try {
    showToast('正在导入...', 'info');
    var r = await api('/api/ips/batch-import', { method:'POST', body:JSON.stringify({ subnet:subnet, start_ip:start, end_ip:end }) });
    var el = document.getElementById('importResult');
    el.style.display = 'block';
    el.innerHTML = '<div style="font-size:14px">导入完成: 成功 <strong>' + r.imported + '</strong> 条，总计 <strong>' + r.total + '</strong> 条' + (r.errors && r.errors.length ? '，失败 ' + r.errors.length + ' 条' : '') + '</div>';
    showToast('导入完成: ' + r.imported + ' 条', 'success');
  } catch(e) { showToast(e.message, 'error'); }
}

async function doImportExcel() {
  var fileEl = document.getElementById('ipExcelFile');
  if (!fileEl.files || !fileEl.files[0]) { showToast('请选择 Excel 文件', 'error'); return; }
  var fd = new FormData();
  fd.append('file', fileEl.files[0]);
  try {
    showToast('正在上传...', 'info');
    var r = await uploadFile('/api/ips/import-excel', fd);
    var el = document.getElementById('importResult');
    el.style.display = 'block';
    el.innerHTML = '<div style="font-size:14px">Excel 导入完成: 新增 <strong>' + r.imported + '</strong> 条，更新 <strong>' + r.updated + '</strong> 条，失败 <strong>' + r.errors + '</strong> 条</div>';
    showToast('Excel 导入完成', 'success');
  } catch(e) { showToast(e.message, 'error'); }
}

// ==================== Subnet Management ====================
async function renderSubnets(el) {
  lastListPage = 'subnets';
  el.innerHTML = showLoading();
  try {
    var subs = await api('/api/subnets');
    if (!subs) return;
    var h = '';
    if (currentUser && currentUser.role === 'admin') {
      h += '<button class="btn btn-primary" onclick="navigate(\'subnet-add\')" style="margin-bottom:10px">＋ 添加子网</button>';
    }
    h += '<div id="subnetList">' + _renderSubnetList(subs) + '</div>';
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

function _renderSubnetList(subs) {
  var h = '<div class="card"><div class="card-title">子网列表</div>';
  if (subs.length) {
    subs.forEach(function(s) {
      h += '<div class="list-item" onclick="navigate(\'subnet-detail\',' + s.id + ')">' +
        '<div class="list-info" style="flex:1"><div class="list-name">' + escapeHtml(s.name) + ' <span style="color:var(--gray-500);font-size:13px">' + escapeHtml(s.cidr) + '</span></div>' +
        '<div class="list-desc">' + (s.zone || '未分区') + (s.vlan ? ' · VLAN ' + escapeHtml(s.vlan) : '') + (s.department_name ? ' · ' + escapeHtml(s.department_name) : '') + '</div></div>' +
        '<div style="text-align:right"><div style="font-weight:600;font-size:16px">' + s.utilization_rate + '%</div><div style="font-size:11px;color:var(--gray-500)">利用率</div></div></div>';
    });
  } else { h += '<div class="empty-state"><span class="empty-icon">🌐</span><p>暂无子网，请先添加</p></div>'; }
  h += '</div>';
  return h;
}

function renderSubnetAdd(el) {
  document.getElementById('headerTitle').textContent = '添加子网';
  lastListPage = 'subnets';
  var deptOptions = departments.map(function(d) { return '<option value="' + d.id + '">' + escapeHtml(d.name) + '</option>'; }).join('');
  var zoneOptions = networkZones.map(function(z) { return '<option value="' + escapeHtml(z) + '">' + escapeHtml(z) + '</option>'; }).join('');
  el.innerHTML = '<div class="card">' +
    '<div class="form-group"><label>子网名称 *</label><input id="sub_name" placeholder="例如：办公网-内科楼"></div>' +
    '<div class="form-group"><label>CIDR *</label><input id="sub_cidr" placeholder="例如：192.168.10.0/24"></div>' +
    '<div class="form-group"><label>VLAN</label><input id="sub_vlan" placeholder="例如：10"></div>' +
    '<div class="form-group"><label>网关</label><input id="sub_gateway" placeholder="例如：192.168.10.1"></div>' +
    '<div class="form-group"><label>DNS</label><input id="sub_dns" placeholder="例如：192.168.10.10"></div>' +
    '<div class="form-group"><label>网络区域</label><select id="sub_zone"><option value="">请选择</option>' + zoneOptions + '</select></div>' +
    '<div class="form-group"><label>专属科室</label><select id="sub_dept"><option value="">无</option>' + deptOptions + '</select></div>' +
    '<div class="form-group"><label>备注</label><textarea id="sub_notes"></textarea></div>' +
    '<div class="form-group"><div class="toggle-wrap"><input type="checkbox" id="sub_active" checked><label>启用</label></div></div>' +
    '<button class="btn btn-primary" onclick="doAddSubnet()">保存子网</button></div>';
}

async function doAddSubnet() {
  var body = {
    name: document.getElementById('sub_name').value,
    cidr: document.getElementById('sub_cidr').value,
    vlan: document.getElementById('sub_vlan').value || null,
    gateway: document.getElementById('sub_gateway').value || null,
    dns: document.getElementById('sub_dns').value || null,
    zone: document.getElementById('sub_zone').value || null,
    department_id: document.getElementById('sub_dept').value ? parseInt(document.getElementById('sub_dept').value) : null,
    notes: document.getElementById('sub_notes').value || null,
    is_active: document.getElementById('sub_active').checked
  };
  try {
    await api('/api/subnets', { method:'POST', body:JSON.stringify(body) });
    showToast('子网添加成功', 'success');
    subnets = await api('/api/subnets') || [];
    navigate('subnets');
  } catch(e) { showToast(e.message, 'error'); }
}

async function renderSubnetDetail(el, id) {
  document.getElementById('headerTitle').textContent = '子网详情';
  lastListPage = 'subnets';
  el.innerHTML = showLoading();
  try {
    var s = await api('/api/subnets/' + id);
    if (!s) return;
    var h = '<div class="card"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">' +
      '<div><div style="font-size:18px;font-weight:600">' + escapeHtml(s.name) + '</div><div style="font-size:13px;color:var(--gray-500)">' + escapeHtml(s.cidr) + '</div></div>' +
      statusBadge(s.is_active ? 'online' : 'offline') + '</div>';
    h += '<div class="detail-grid">';
    [['VLAN', s.vlan], ['网关', s.gateway], ['DNS', s.dns], ['网络区域', s.zone], ['科室', s.department_name], ['备注', s.notes]].forEach(function(f) {
      h += '<div class="detail-item"><div class="detail-label">' + f[0] + '</div><div class="detail-value">' + (escapeHtml(f[1]) || '<span style="color:var(--gray-300)">未设置</span>') + '</div></div>';
    });
    h += '</div>';
    h += '<div style="margin-top:12px"><div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px"><span>利用率</span><span style="font-weight:600">' + s.utilization_rate + '%</span></div>' +
      '<div style="height:10px;background:var(--gray-100);border-radius:5px;overflow:hidden"><div style="width:' + Math.min(s.utilization_rate,100) + '%;height:100%;background:' + (s.utilization_rate>80?'var(--red)':s.utilization_rate>50?'var(--orange)':'var(--success)') + '"></div></div></div>';
    if (currentUser && currentUser.role === 'admin') {
      h += '<div style="display:flex;gap:8px;margin-top:12px">' +
        '<button class="btn btn-primary" onclick="generateSubnetIPs(' + s.id + ')" style="flex:1">自动生成 IP</button>' +
        '<button class="btn btn-outline" onclick="navigate(\'ips\')" style="flex:1">查看 IP 列表</button></div>';
    }
    h += '</div>';

    // IP 分布
    var util = await api('/api/subnets/' + id + '/utilization');
    h += '<div class="card"><div class="card-title">IP 分布</div>';
    h += '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;text-align:center">';
    [['总数', util.total_ips], ['空闲', util.free_ips], ['已分配', util.assigned_ips], ['已预留', util.reserved_ips], ['已禁用', util.blocked_ips], ['冲突', util.conflict_ips]].forEach(function(f) {
      h += '<div style="background:var(--surface);padding:10px;border-radius:8px"><div style="font-size:18px;font-weight:600">' + f[1] + '</div><div style="font-size:12px;color:var(--gray-500)">' + f[0] + '</div></div>';
    });
    h += '</div></div>';

    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

async function generateSubnetIPs(subnetId) {
  if (!confirm('将根据 CIDR 自动生成该子网的所有 IP，是否继续？')) return;
  try {
    showToast('正在生成...', 'info');
    var r = await api('/api/subnets/' + subnetId + '/generate-ips', { method:'POST', body:JSON.stringify({}) });
    showToast('生成完成: ' + r.generated + ' 条', 'success');
    navigate('subnet-detail', subnetId);
  } catch(e) { showToast(e.message, 'error'); }
}


// ==================== Device Management ====================
async function renderDevices(el, data) {
  lastListPage = 'devices';
  el.innerHTML = showLoading();
  try {
    if (!departments.length) departments = await api('/api/departments') || [];
    if (!deviceTypes.length) deviceTypes = await api('/api/device-types') || [];
    var params = new URLSearchParams({ page:1, page_size:200 });
    if (data && data.deptId) params.set('department_id', data.deptId);
    var r = await api('/api/devices?' + params.toString());
    if (!r) return;
    var items = r.items || [];
    var h = '<div class="search-bar"><input id="devSearch" placeholder="搜索名称/条码/IP/使用人" oninput="searchDevices()">' +
      '<select id="devTypeFilter" onchange="searchDevices()"><option value="">全部类型</option>' +
      deviceTypes.map(function(t) { return '<option value="' + escapeHtml(t) + '">' + escapeHtml(t) + '</option>'; }).join('') +
      '</select></div>';
    h += '<div class="filter-bar" id="deptChips"><span class="filter-chip active" onclick="filterByDept()">全部</span>';
    departments.forEach(function(d) { h += '<span class="filter-chip" onclick="filterByDept(' + d.id + ')" data-dept-id="' + d.id + '">' + escapeHtml(d.name) + '</span>'; });
    h += '</div>';
    if (currentUser && currentUser.role === 'admin') {
      h += '<button class="btn btn-primary" onclick="navigate(\'device-add\')" style="margin-bottom:10px">＋ 添加设备</button>';
    }
    h += '<div id="deviceListContainer">' + _renderDeviceList(items) + '</div>';
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

function _renderDeviceList(items) {
  var h = '<div class="card"><div class="card-title">设备列表</div>';
  if (items.length) {
    items.forEach(function(d) {
      h += '<div class="list-item" onclick="navigate(\'device-detail\',' + d.id + ')">' +
        '<div class="list-icon" style="background:var(--primary-light)">' + getIcon(d.device_type) + '</div>' +
        '<div class="list-info"><div class="list-name">' + escapeHtml(d.name) + '</div>' +
        '<div class="list-desc">' + escapeHtml(d.department_name || '') + ' · ' + escapeHtml(d.user_name || '') + ' · ' + escapeHtml(d.ip_address || '无IP') + '</div></div>' +
        '<div style="display:flex;align-items:center;gap:6px"><span class="badge badge-ip">' + escapeHtml(d.device_type) + '</span>' + statusBadge(d.status) + '</div></div>';
    });
  } else { h += '<div class="empty-state"><span class="empty-icon">📑</span><p>暂无设备记录</p></div>'; }
  h += '</div>';
  return h;
}

function filterByDept(id) {
  deptFilter = id || null;
  qsa('.filter-chip').forEach(function(c) { c.classList.toggle('active', (!id && !c.dataset.deptId) || String(c.dataset.deptId) === String(id)); });
  searchDevices();
}

async function searchDevices() {
  var q = (document.getElementById('devSearch') && document.getElementById('devSearch').value) || '';
  var t = (document.getElementById('devTypeFilter') && document.getElementById('devTypeFilter').value) || '';
  var params = new URLSearchParams({ page:1, page_size:200 });
  if (q) params.set('search', q);
  if (t) params.set('device_type', t);
  if (deptFilter) params.set('department_id', deptFilter);
  try {
    var r = await api('/api/devices?' + params.toString());
    if (!r) return;
    var container = document.getElementById('deviceListContainer');
    if (!container) return;
    container.innerHTML = _renderDeviceList(r.items || []);
  } catch(e) { showToast('搜索失败', 'error'); }
}

async function renderDeviceDetail(el, id) {
  el.innerHTML = showLoading();
  document.getElementById('headerTitle').textContent = '设备详情';
  try {
    var d = await api('/api/devices/' + id);
    if (!d) return;
    var h = '<div class="card"><div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">' +
      '<div style="font-size:32px">' + getIcon(d.device_type) + '</div>' +
      '<div><div style="font-size:18px;font-weight:600">' + escapeHtml(d.name) + '</div>' +
      '<div style="font-size:13px;color:var(--gray-500)">' + escapeHtml(d.department_name || '') + ' · ' + escapeHtml(d.device_type) + ' ' + statusBadge(d.status) + '</div></div></div>';
    h += '<div class="detail-grid">';
    var fields = [['条形码', d.barcode], ['IP地址', d.ip_address], ['MAC地址', d.mac_address], ['使用人', d.user_name], ['备注', d.notes]];
    fields.forEach(function(f) {
      h += '<div class="detail-item' + (f[0] === '备注' ? ' full' : '') + '"><div class="detail-label">' + f[0] + '</div><div class="detail-value">' + (escapeHtml(f[1]) || '<span style="color:var(--gray-300)">未设置</span>') + '</div></div>';
    });
    if (d.created_at) h += '<div class="detail-item"><div class="detail-label">创建时间</div><div class="detail-value">' + d.created_at + '</div></div>';
    if (d.updated_at) h += '<div class="detail-item"><div class="detail-label">更新时间</div><div class="detail-value">' + d.updated_at + '</div></div>';
    h += '</div>';
    if (currentUser && currentUser.role === 'admin') {
      h += '<div class="btn-group"><button class="btn btn-outline" onclick="editDevice(' + id + ')">✏ 编辑</button>' +
        '<button class="btn btn-danger" onclick="deleteDevice(' + id + ')">🗑 删除</button></div>';
    }
    h += '</div>';

    h += '<div class="card"><div class="card-title">IP 变更记录</div>';
    try {
      var logs = await api('/api/ip-changes?device_id=' + id + '&page_size=20');
      if (logs && logs.items.length) {
        logs.items.forEach(function(c) { h += '<div class="change-item"><div class="change-time">' + (c.changed_at || '') + ' ' + escapeHtml(c.changed_by || '') + '</div><div class="change-detail"><span class="ip-old">' + escapeHtml(c.old_ip || '') + '</span> <span class="ip-arrow">→</span> <span class="ip-new">' + escapeHtml(c.new_ip || '') + '</span> <span style="font-size:11px;color:var(--gray-500)">' + escapeHtml(c.reason || '') + '</span></div></div>'; });
      } else { h += '<div class="empty-state"><span class="empty-icon">🔍</span><p>暂无变更记录</p></div>'; }
    } catch(e) { h += '<p style="color:var(--danger);font-size:13px">加载失败</p>'; }
    h += '</div><button class="btn btn-outline" onclick="navigate(\'ip-change-log\',' + id + ')" style="margin-bottom:12px">查看全部变更记录</button>';
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>' + escapeHtml(e.message) + '</p></div>'; }
}

async function editDevice(id) {
  var depts = departments;
  var types = deviceTypes;
  var d = await api('/api/devices/' + id);
  if (!d) return;
  var ov = document.createElement('div'); ov.className = 'modal-overlay'; ov.id = 'editModal';
  ov.innerHTML = '<div class="modal-box"><h3>编辑设备</h3>' +
    '<div class="form-group"><label>设备名称</label><input id="edit_name" value="' + escapeHtml(d.name) + '"></div>' +
    '<div class="form-group"><label>设备类型</label><select id="edit_type">' + types.map(function(t) { return '<option value="' + escapeHtml(t) + '"' + (t === d.device_type ? ' selected' : '') + '>' + escapeHtml(t) + '</option>'; }).join('') + '</select></div>' +
    '<div class="form-group"><label>所属科室</label><select id="edit_dept">' + depts.map(function(dp) { return '<option value="' + dp.id + '"' + (dp.id === d.department_id ? ' selected' : '') + '>' + escapeHtml(dp.name) + '</option>'; }).join('') + '</select></div>' +
    '<div class="form-group"><label>条形码</label><input id="edit_barcode" value="' + escapeHtml(d.barcode || '') + '"></div>' +
    '<div class="form-group"><label>IP地址</label><input id="edit_ip" value="' + escapeHtml(d.ip_address || '') + '"></div>' +
    '<div class="form-group"><label>MAC地址</label><input id="edit_mac" value="' + escapeHtml(d.mac_address || '') + '"></div>' +
    '<div class="form-group"><label>使用人</label><input id="edit_user" value="' + escapeHtml(d.user_name || '') + '"></div>' +
    '<div class="form-group"><label>状态</label><select id="edit_status"><option value="online"' + (d.status === 'online' ? ' selected' : '') + '>在线</option><option value="offline"' + (d.status === 'offline' ? ' selected' : '') + '>离线</option><option value="unknown"' + (d.status === 'unknown' ? ' selected' : '') + '>未知</option></select></div>' +
    '<div class="form-group"><label>变更原因</label><input id="edit_reason" placeholder="修改 IP 等变更原因"></div>' +
    '<div class="form-group"><label>备注</label><textarea id="edit_notes">' + escapeHtml(d.notes || '') + '</textarea></div>' +
    '<div class="btn-group"><button class="btn btn-outline" onclick="document.getElementById(\'editModal\').remove()">取消</button><button class="btn btn-primary" onclick="saveEdit(' + id + ')">保存</button></div></div>';
  document.body.appendChild(ov);
}

async function saveEdit(id) {
  var body = {};
  ['name','barcode','ip_address','mac_address','user_name','notes'].forEach(function(f) { var v = document.getElementById('edit_' + f); if (v && v.value) body[f] = v.value; });
  var t = document.getElementById('edit_type'); if (t) body.device_type = t.value;
  var dp = document.getElementById('edit_dept'); if (dp) body.department_id = parseInt(dp.value);
  var st = document.getElementById('edit_status'); if (st) body.status = st.value;
  var reason = document.getElementById('edit_reason'); if (reason && reason.value) body.reason = reason.value;
  try {
    await api('/api/devices/' + id, { method:'PUT', body:JSON.stringify(body) });
    showToast('保存成功','success');
    document.getElementById('editModal').remove();
    renderDeviceDetail(document.getElementById('page-content'), id);
  } catch(e) { showToast(e.message,'error'); }
}

async function deleteDevice(id) {
  if (!confirm('确定删除该设备吗？关联的 IP 将被释放。')) return;
  try {
    await api('/api/devices/' + id, { method:'DELETE' });
    showToast('删除成功','success');
    navigate('devices');
  } catch(e) { showToast(e.message,'error'); }
}

async function renderDeviceAdd(el, deptId) {
  document.getElementById('headerTitle').textContent = '添加设备';
  lastListPage = 'devices';
  if (!departments.length) departments = await api('/api/departments') || [];
  if (!deviceTypes.length) deviceTypes = await api('/api/device-types') || [];
  var h = '<div class="card">';
  h += '<div class="form-group"><label>设备名称 *</label><input id="add_name" placeholder="例如：张三的办公电脑"></div>';
  h += '<div class="form-group"><label>设备类型 *</label><select id="add_type">' + deviceTypes.map(function(t) { return '<option value="' + escapeHtml(t) + '">' + escapeHtml(t) + '</option>'; }).join('') + '</select></div>';
  h += '<div class="form-group"><label>所属科室 *</label><select id="add_dept">' + departments.map(function(d) { return '<option value="' + d.id + '"' + (deptId === d.id ? ' selected' : '') + '>' + escapeHtml(d.name) + '</option>'; }).join('') + '</select></div>';
  h += '<div class="form-group"><label>条形码</label><div style="display:flex;gap:8px"><input id="add_barcode" placeholder="扫描或输入条形码" style="flex:1"><button class="btn btn-outline btn-sm" onclick="openBarcodeScanner()" style="width:auto">📷</button></div></div>';
  h += '<div class="form-group"><label>IP地址</label><input id="add_ip" placeholder="例如: 192.168.1.100"><button class="btn btn-outline btn-sm" onclick="pickFreeIP()" style="margin-top:4px">推荐空闲IP</button></div>';
  h += '<div class="form-group"><label>MAC地址</label><input id="add_mac" placeholder="例如: AA:BB:CC:DD:EE:FF"></div>';
  h += '<div class="form-group"><label>使用人</label><input id="add_user" placeholder="设备使用人姓名"></div>';
  h += '<div class="form-group"><label>状态</label><select id="add_status"><option value="unknown">未知</option><option value="online">在线</option><option value="offline">离线</option></select></div>';
  h += '<div class="form-group"><label>分配原因</label><input id="add_reason" placeholder="IP 分配原因"></div>';
  h += '<div class="form-group"><label>备注</label><textarea id="add_notes" placeholder="其他备注信息"></textarea></div>';
  h += '<button class="btn btn-primary" onclick="doAddDevice()">保存设备</button></div>';
  el.innerHTML = h;
}

async function pickFreeIP() {
  try {
    var subnetEl = document.getElementById('add_ip');
    var r = await api('/api/ips/free?limit=10');
    if (!r || !r.length) { showToast('暂无空闲IP', 'error'); return; }
    var ips = r.map(function(i) { return i.ip_address; });
    var inp = document.getElementById('add_ip');
    if (inp) inp.value = ips[0];
    showToast('推荐IP: ' + ips[0], 'success');
  } catch(e) { showToast('获取空闲IP失败', 'error'); }
}

async function doAddDevice() {
  var name = document.getElementById('add_name').value;
  if (!name) { showToast('请输入设备名称', 'error'); return; }
  var body = {
    name: name,
    device_type: document.getElementById('add_type').value,
    department_id: parseInt(document.getElementById('add_dept').value),
    barcode: document.getElementById('add_barcode').value || null,
    ip_address: document.getElementById('add_ip').value || null,
    mac_address: document.getElementById('add_mac').value || null,
    user_name: document.getElementById('add_user').value || null,
    status: document.getElementById('add_status').value,
    notes: document.getElementById('add_notes').value || null,
    assign_reason: document.getElementById('add_reason').value || null
  };
  try {
    await api('/api/devices', { method:'POST', body:JSON.stringify(body) });
    showToast('设备添加成功','success');
    navigate('devices');
  } catch(e) { showToast(e.message,'error'); }
}

// ==================== Barcode Scanner ====================
function openBarcodeScanner() {
  var ov = document.createElement('div'); ov.className = 'modal-overlay'; ov.id = 'scannerModal';
  ov.innerHTML = '<div class="modal-box" style="text-align:center"><h3>扫描条形码</h3>' +
    '<div id="scanner-box" style="width:100%;max-width:300px;min-height:200px;margin:0 auto 12px;background:#000;border-radius:var(--radius);display:none;overflow:hidden"></div>' +
    '<button class="btn btn-primary" id="scanStartBtn" style="margin-bottom:8px">启动摄像头</button>' +
    '<div style="margin:6px 0;color:var(--text-tertiary);font-size:12px">或</div>' +
    '<input type="file" accept="image/*" id="scanFileInput" style="display:none">' +
    '<button class="btn btn-outline" onclick="document.getElementById(\'scanFileInput\').click()" style="margin-bottom:8px">上传图片扫码</button>' +
    '<p style="font-size:12px;color:var(--gray-500);margin-bottom:8px">将条形码对准摄像头或上传图片</p>' +
    '<button class="btn btn-outline btn-sm" onclick="stopScanner()">取消</button></div>';
  document.body.appendChild(ov);

  document.getElementById('scanFileInput').onchange = function(e) {
    if (!e.target.files || !e.target.files[0]) return;
    if (typeof Html5Qrcode === 'undefined') { showToast('扫码库未加载', 'error'); return; }
    showToast('正在解码...', 'info');
    Html5Qrcode.scanFile(e.target.files[0], false).then(function(txt) {
      stopScanner();
      var inp = document.getElementById('add_barcode');
      if (inp) { inp.value = txt; showToast('已扫描: ' + txt, 'success'); }
    }).catch(function(err) { showToast('无法解码图片条码', 'error'); });
    e.target.value = '';
  };

  var startBtn = document.getElementById('scanStartBtn');
  function tryStartCamera() {
    startBtn.textContent = '启动中...';
    startBtn.disabled = true;
    var box = document.getElementById('scanner-box');
    box.style.display = 'block';
    if (typeof Html5Qrcode === 'undefined') {
      startBtn.textContent = '正在加载扫码库...';
      var s = document.createElement('script');
      s.src = 'https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js';
      s.onload = function() { startBtn.textContent = '点击启动摄像头'; startBtn.disabled = false; };
      document.head.appendChild(s);
      return;
    }
    if (scanInstance) { try { scanInstance.stop().catch(function() {}); } catch(e) {} }
    scanInstance = new Html5Qrcode('scanner-box');
    scanInstance.start({ facingMode:'environment' }, { fps:5, qrbox:{ width:220, height:70 } },
      function(txt) { stopScanner(); var inp = document.getElementById('add_barcode'); if (inp) { inp.value = txt; showToast('已扫描: ' + txt, 'success'); } },
      function() {}
    ).catch(function(e) {
      box.style.display = 'none';
      showToast('无法启动摄像头: ' + (e.message || '').substring(0, 50), 'error');
      startBtn.textContent = '启动摄像头';
      startBtn.disabled = false;
    });
  }
  startBtn.onclick = tryStartCamera;

  if (typeof Html5Qrcode === 'undefined') {
    startBtn.textContent = '正在加载扫码库...';
    startBtn.disabled = true;
    var s = document.createElement('script');
    s.src = 'https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js';
    s.onload = function() { startBtn.textContent = '启动摄像头'; startBtn.disabled = false; };
    document.head.appendChild(s);
  }
}

function stopScanner() {
  if (scanInstance) { try { scanInstance.stop().catch(function() {}); } catch(e) {} scanInstance = null; }
  var m = document.getElementById('scannerModal'); if (m) m.remove();
}

// ==================== Scan Page ====================
async function renderScan(el) {
  el.innerHTML = '<div class="card" style="text-align:center"><div class="card-title">扫码查询</div>' +
    '<p style="font-size:13px;color:var(--gray-500);margin-bottom:12px">扫描设备条形码，查询设备信息和 IP 变更记录</p>' +
    '<div id="scanner-box" style="width:100%;max-width:320px;margin:0 auto 12px"></div>' +
    '<input id="manualBarcode" placeholder="或手动输入条形码" style="width:100%;padding:10px 12px;border:1px solid var(--gray-200);border-radius:8px;font-size:15px;margin-bottom:8px;text-align:center">' +
    '<button class="btn btn-primary" onclick="scanByBarcode(document.getElementById(\'manualBarcode\').value)">查 询</button></div>' +
    '<div id="scan-result" class="hidden"></div>';
  if (typeof Html5Qrcode !== 'undefined') {
    try {
      if (scanInstance) { try { scanInstance.stop().catch(function() {}); } catch(e) {} }
      scanInstance = new Html5Qrcode("scanner-box");
      scanInstance.start({ facingMode:"environment" }, { fps:10, qrbox:{ width:280, height:100 } },
        function(txt) { scanByBarcode(txt); }, function() {}
      ).catch(function() {});
    } catch(e) {}
  }
}

async function scanByBarcode(code) {
  if (!code || !code.trim()) { showToast('请输入条形码','error'); return; }
  try {
    var r = await api('/api/devices/by-barcode/' + encodeURIComponent(code.trim()));
    if (!r) return;
    var d = r.device;
    stopScanner();
    var el = document.getElementById('scan-result');
    if (!el) return;
    el.classList.remove('hidden');
    var h = '<div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;flex-wrap:wrap">' +
      '<div style="font-size:28px">' + getIcon(d.device_type) + '</div>' +
      '<div style="flex:1"><div style="font-size:16px;font-weight:600">' + escapeHtml(d.name) + '</div>' +
      '<div style="font-size:12px;color:var(--gray-500)">' + escapeHtml(d.department_name || '') + ' · ' + escapeHtml(d.device_type) + '</div></div>' +
      '<button class="btn btn-outline btn-sm" onclick="navigate(\'device-detail\',' + d.id + ')">查看详情 →</button></div>';
    h += '<div class="detail-grid">';
    [['条形码', d.barcode], ['IP地址', d.ip_address], ['MAC地址', d.mac_address], ['使用人', d.user_name]].forEach(function(f) {
      h += '<div class="detail-item"><div class="detail-label">' + f[0] + '</div><div class="detail-value">' + (escapeHtml(f[1]) || '未设置') + '</div></div>';
    });
    h += '</div>';
    if (r.ip_changes && r.ip_changes.length) {
      h += '<div style="margin-top:10px"><div style="font-size:13px;font-weight:600;color:var(--gray-700);margin-bottom:6px">IP 变更记录</div>';
      r.ip_changes.forEach(function(c) { h += '<div class="change-item"><div class="change-time">' + (c.changed_at || '') + ' ' + escapeHtml(c.changed_by || '') + '</div><div class="change-detail"><span class="ip-old">' + escapeHtml(c.old_ip || '') + '</span> <span class="ip-arrow">→</span> <span class="ip-new">' + escapeHtml(c.new_ip || '') + '</span></div></div>'; });
      h += '</div>';
    }
    el.innerHTML = h;
    var inp = document.getElementById('manualBarcode');
    if (inp) inp.value = code.trim();
  } catch(e) { showToast(e.message, 'error'); }
}

// ==================== Departments ====================
async function renderDepartments(el) {
  el.innerHTML = showLoading();
  try {
    var stats = await api('/api/stats/departments');
    if (!stats) return;
    var h = '';
    if (currentUser && currentUser.role === 'admin') {
      h += '<button class="btn btn-primary" onclick="showAddDept()" style="margin-bottom:10px">＋ 添加科室</button>';
    }
    if (stats.length) {
      stats.forEach(function(s) {
        h += '<div class="card" style="cursor:pointer" onclick="navigate(\'devices\',{deptId:' + s.department_id + '})">' +
          '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">' +
          '<span style="font-size:16px;font-weight:600">' + escapeHtml(s.department_name) + '</span>' +
          '<span class="badge badge-ip">共' + s.total_devices + '台 / ' + s.total_ips + ' IP</span></div>' +
          '<div class="detail-grid">' +
          '<div class="detail-item"><div class="detail-label">电脑</div><div class="detail-value" style="color:var(--primary)">' + s.computers + '</div></div>' +
          '<div class="detail-item"><div class="detail-label">打印机</div><div class="detail-value" style="color:var(--success)">' + s.printers + '</div></div>' +
          '<div class="detail-item"><div class="detail-label">服务器</div><div class="detail-value">' + s.servers + '</div></div>' +
          '<div class="detail-item"><div class="detail-label">网络设备</div><div class="detail-value">' + s.network_devices + '</div></div>' +
          '<div class="detail-item full"><div class="detail-label">其他</div><div class="detail-value">' + s.other_devices + '</div></div></div></div>';
      });
    } else { h += '<div class="empty-state"><span class="empty-icon">📊</span><p>暂无数据</p></div>'; }
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

function showAddDept() {
  var ov = document.createElement('div'); ov.className = 'modal-overlay'; ov.id = 'deptModal';
  ov.innerHTML = '<div class="modal-box"><h3>添加科室</h3><div class="form-group"><label>科室名称</label><input id="deptName" placeholder="例如: 内科"></div><div class="form-group"><label>科室编码</label><input id="deptCode" placeholder="例如: NK"></div><div class="btn-group"><button class="btn btn-outline" onclick="document.getElementById(\'deptModal\').remove()">取消</button><button class="btn btn-primary" onclick="doAddDept()">添加</button></div></div>';
  document.body.appendChild(ov);
}

async function doAddDept() {
  var name = document.getElementById('deptName').value;
  var code = document.getElementById('deptCode').value;
  if (!name || !code) { showToast('请填写完整信息','error'); return; }
  try {
    await api('/api/departments', { method:'POST', body:JSON.stringify({ name:name, code:code }) });
    showToast('科室添加成功','success');
    document.getElementById('deptModal').remove();
    departments = await api('/api/departments') || [];
    navigate('departments');
  } catch(e) { showToast(e.message,'error'); }
}

// ==================== Profile ====================
function renderProfile(el) {
  var u = currentUser || {};
  el.innerHTML = '<div class="card" style="text-align:center;padding:30px 20px">' +
    '<div style="width:72px;height:72px;background:linear-gradient(135deg,var(--navy),var(--navy-light));border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:32px;color:#fff;margin:0 auto 14px">' + (u.display_name ? u.display_name.charAt(0) : '👤') + '</div>' +
    '<div style="font-size:18px;font-weight:600">' + escapeHtml(u.display_name || u.username || '') + '</div>' +
    '<div style="font-size:13px;color:var(--gray-500);margin-bottom:16px">' + escapeHtml(u.username || '') + ' · ' + (u.role === 'admin' ? '管理员' : '普通用户') + '</div>' +
    '<button class="btn btn-danger" onclick="doLogout()" style="width:100%">退出登录</button></div>' +
    '<div class="card"><div class="card-title">关于系统</div><p style="font-size:13px;color:var(--gray-500);line-height:1.6">医院信息科 IP 地址管理系统 v2.0<br>支持子网管理、IP 分配、审计日志、Excel 导入导出。</p></div>';
}

// ==================== IP Change Log ====================
async function renderIPChangeLog(el, deviceId) {
  document.getElementById('headerTitle').textContent = 'IP 变更记录';
  el.innerHTML = showLoading();
  try {
    var params = new URLSearchParams({ page_size:100 });
    if (deviceId) params.set('device_id', deviceId);
    var r = await api('/api/ip-changes?' + params.toString());
    if (!r) return;
    var h = '';
    if (r.items.length) {
      r.items.forEach(function(c) {
        h += '<div class="card"><div class="change-item"><div class="change-time">' + (c.changed_at || '') + ' ' + escapeHtml(c.changed_by || '') + '</div>' +
          '<div class="change-detail"><strong>' + escapeHtml(c.device_name || '') + '</strong> <span class="ip-old">' + escapeHtml(c.old_ip || '') + '</span> <span class="ip-arrow">→</span> <span class="ip-new">' + escapeHtml(c.new_ip || '') + '</span></div>' +
          '<div style="font-size:12px;color:var(--gray-500);margin-top:4px">' + escapeHtml(c.department_name || '') + ' · ' + escapeHtml(c.device_type || '') + (c.reason ? ' (' + escapeHtml(c.reason) + ')' : '') + '</div></div></div>';
      });
    } else { h = '<div class="empty-state"><span class="empty-icon">🔍</span><p>暂无变更记录</p></div>'; }
    el.innerHTML = h;
  } catch(e) { el.innerHTML = '<div class="empty-state"><p>加载失败: ' + escapeHtml(e.message) + '</p></div>'; }
}

// ==================== Init ====================
(function() {
  qsa('.bottom-nav a').forEach(function(a) { a.addEventListener('click', function() { navigate(a.dataset.page); }); });
  checkAuth();
})();
