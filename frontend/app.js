const statusEl = document.getElementById('status');
const logEl = document.getElementById('log');
const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');

// draggable log panel elements (may not exist in older builds)
const dragContainer = document.getElementById('draggableLogs');
const dragHandle = document.getElementById('logHandle');

function log(msg) {
  const ts = new Date().toLocaleTimeString();
  logEl.textContent = `[${ts}] ${msg}\n` + logEl.textContent;
}

// Use relative base so UI works regardless of host/port and avoids hard-coded origins
const BASE = '';

async function doFetch(path, method = 'POST') {
  const url = `${BASE}${path}`;
  try {
    const res = await fetch(url, { method });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json().catch(() => null);
    return { ok: true, data };
  } catch (err) {
    return { ok: false, err };
  }
}

async function startAgent() {
  log('尝试启动 agent...');
  const r = await doFetch('/api/start', 'POST');
  if (r.ok) {
    statusEl.textContent = '运行中';
    log('启动成功');
  } else {
    statusEl.textContent = '本地/脱离后端';
    log('启动请求失败：' + r.err);
  }
}

async function stopAgent() {
  log('尝试停止 agent...');
  const r = await doFetch('/api/stop', 'POST');
  if (r.ok) {
    statusEl.textContent = '已停止';
    log('停止成功');
  } else {
    statusEl.textContent = '本地/脱离后端';
    log('停止请求失败：' + r.err);
  }
}

async function pollStatus() {
  const r = await doFetch('/api/status', 'GET');
  if (r.ok && r.data && r.data.status) {
    statusEl.textContent = r.data.status;
  }
}

startBtn.addEventListener('click', startAgent);
stopBtn.addEventListener('click', stopAgent);

// 轮询（若后端不存在则不会改变状态）
setInterval(pollStatus, 3000);
log('UI 已就绪');

// 硬件信息相关
const hwInfoEl = document.getElementById('hwInfo');
const refreshHwBtn = document.getElementById('refreshHwBtn');
const autoRefresh = document.getElementById('autoRefresh');
const hwSummary = document.getElementById('hwSummary');
const hwTable = document.getElementById('hwTable');
const cardModelsEl = document.getElementById('cardModels');

function renderDevices(devices) {
  hwSummary.textContent = `设备数量: ${devices.length}`;
  // table header
  hwTable.innerHTML = '';
  const header = document.createElement('tr');
  ['id', 'name', 'in', 'out', 'default_sr'].forEach(h => {
    const th = document.createElement('th');
    th.textContent = h;
    th.style.textAlign = 'left';
    th.style.padding = '6px';
    header.appendChild(th);
  });
  hwTable.appendChild(header);

  devices.forEach(d => {
    const tr = document.createElement('tr');
    tr.style.borderTop = '1px solid #eef2f7';
    const vals = [d.id ?? '-', d.name ?? '-', d.max_input_channels ?? 0, d.max_output_channels ?? 0, d.default_samplerate ?? '-'];
    vals.forEach(v => {
      const td = document.createElement('td');
      td.textContent = String(v);
      td.style.padding = '6px';
      tr.appendChild(td);
    });
    hwTable.appendChild(tr);
  });
}

async function fetchHardware() {
  const r = await doFetch('/api/hardware', 'GET');
  if (r.ok && r.data && r.data.ok) {
    const hw = r.data.hardware || {};
    const devices = hw.devices || [];
    renderDevices(devices);
    cardModelsEl.textContent = JSON.stringify(hw.card_models || [], null, 2);
    log('已更新硬件信息');
  } else {
    hwSummary.textContent = '无法获取硬件信息';
    hwTable.innerHTML = '';
    cardModelsEl.textContent = '无法获取';
    log('获取硬件信息失败');
  }
}

refreshHwBtn.addEventListener('click', fetchHardware);
let autoInterval = null;
autoRefresh.addEventListener('change', () => {
  if (autoRefresh.checked) {
    autoInterval = setInterval(fetchHardware, 5000);
  } else {
    clearInterval(autoInterval);
    autoInterval = null;
  }
});

// 尝试在 UI 加载后获取一次
fetchHardware();

// 日志面板
const clearLogsBtn = document.getElementById('clearLogsBtn');
const autoLog = document.getElementById('autoLog');

async function fetchLogs() {
  const r = await doFetch('/api/logs?limit=500', 'GET');
  if (r.ok && r.data && r.data.ok) {
    const items = r.data.logs || [];
    // 按时间降序显示 newest first at top; we want newest at bottom for scroll, so reverse
    const lines = items.slice().reverse().map(i => `[${new Date(i.ts*1000).toLocaleTimeString()}] ${i.level} ${i.msg}`);
    logEl.textContent = lines.join('\n');
    if (autoLog && autoLog.checked) {
      logEl.scrollTop = logEl.scrollHeight;
    }
  } else {
    logEl.textContent = '无法获取日志';
  }
}

clearLogsBtn.addEventListener('click', async () => {
  const r = await doFetch('/api/logs/clear', 'POST');
  if (r.ok && r.data && r.data.ok) {
    logEl.textContent = '';
    log('已清空日志');
  } else {
    log('清空日志失败');
  }
});

// 自动轮询日志
setInterval(fetchLogs, 3000);
fetchLogs();

// --- 拖拽逻辑 ---
if (dragContainer && dragHandle) {
  let isDragging = false;
  let offsetX = 0;
  let offsetY = 0;

  function makeAbsoluteIfNeeded(rect) {
    // when first dragging, convert from right/bottom to explicit left/top
    if (getComputedStyle(dragContainer).right !== 'auto' || getComputedStyle(dragContainer).bottom !== 'auto') {
      dragContainer.style.left = rect.left + 'px';
      dragContainer.style.top = rect.top + 'px';
      dragContainer.style.right = 'auto';
      dragContainer.style.bottom = 'auto';
    }
  }

  function onDown(e) {
    const rect = dragContainer.getBoundingClientRect();
    makeAbsoluteIfNeeded(rect);
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    offsetX = clientX - rect.left;
    offsetY = clientY - rect.top;
    isDragging = true;
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    document.addEventListener('touchmove', onMove, { passive: false });
    document.addEventListener('touchend', onUp);
  }

  function onMove(e) {
    if (!isDragging) return;
    e.preventDefault();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    dragContainer.style.left = (clientX - offsetX) + 'px';
    dragContainer.style.top = (clientY - offsetY) + 'px';
  }

  function onUp() {
    isDragging = false;
    document.removeEventListener('mousemove', onMove);
    document.removeEventListener('mouseup', onUp);
    document.removeEventListener('touchmove', onMove);
    document.removeEventListener('touchend', onUp);
  }

  // 双击把面板停靠到右下角
  function onDblClick() {
    dragContainer.style.left = 'auto';
    dragContainer.style.top = 'auto';
    dragContainer.style.right = '20px';
    dragContainer.style.bottom = '20px';
  }

  dragHandle.addEventListener('mousedown', onDown);
  dragHandle.addEventListener('touchstart', onDown, { passive: false });
  dragHandle.addEventListener('dblclick', onDblClick);
}
