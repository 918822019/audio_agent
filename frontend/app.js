const statusEl = document.getElementById('status');
const logEl = document.getElementById('log');
const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');

function log(msg) {
  const ts = new Date().toLocaleTimeString();
  logEl.textContent = `[${ts}] ${msg}\n` + logEl.textContent;
}

const BASE = 'http://127.0.0.1:9000';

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
