// control_core.js - shared helpers and websocket glue
async function fetchJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`fetch ${path} failed: ${r.status}`);
  return r.json();
}

function _getDevLogEl() {
  return document.getElementById('dev-panel-log');
}

function setWsStatus(status, color) {
  const el = document.getElementById('ws-status');
  if (!el) return;
  el.textContent = status;
  el.style.background = color || '';
  el.style.color = color ? '#fff' : '';
}

function devLog(line) {
  const el = _getDevLogEl();
  if (!el) return;
  const now = new Date().toLocaleTimeString();
  const prev = el.textContent && el.textContent !== '初始化中...' ? `${el.textContent}\n` : '';
  el.textContent = `${prev}[${now}] ${line}`;
  el.scrollTop = el.scrollHeight;
}

// WebSocket manager: allow multiple listeners
const _agentWS = {
  ws: null,
  handlers: [],
  connect() {
    // avoid duplicate connections
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      devLog('ws_connect_skipped_already_active');
      return;
    }
    try {
      const proto = (location.protocol === 'https:') ? 'wss' : 'ws';
      this.ws = new WebSocket(proto + '://' + location.host + '/ws/agent');
      setWsStatus('连接中', '#6b7280');
      this.ws.onmessage = (ev) => {
        let data = null;
        try {
          data = JSON.parse(ev.data);
        } catch (e) {
          data = ev.data;
        }
        if (data && typeof data === 'object' && data.type) {
          devLog(`ws_event type=${data.type}`);
        }
        for (const h of this.handlers) {
          try { h(data); } catch (e) { console.warn('ws handler err', e); }
        }
      };
      this.ws.onopen = () => {
        setWsStatus('已连接', '#16a34a');
        devLog('ws_connected');
      };
      this.ws.onclose = () => {
        setWsStatus('已断开', '#dc2626');
        devLog('ws_closed');
      };
      this.ws.onerror = () => {
        setWsStatus('连接异常', '#dc2626');
        devLog('ws_error');
      };
    } catch (e) {
      console.debug('ws not available', e);
      setWsStatus('不可用', '#dc2626');
      devLog(`ws_unavailable: ${String(e)}`);
    }
  },
  addHandler(fn) {
    if (typeof fn === 'function') this.handlers.push(fn);
  },
};

document.addEventListener('DOMContentLoaded', ()=>{
  _agentWS.connect();
  window._agentWS = _agentWS;
  devLog('developer_panel_ready');
});

// expose utilities
window.fetchJSON = fetchJSON;
window.agentWS = _agentWS;
window.addAgentWSHandler = (fn) => _agentWS.addHandler(fn);
window.devLog = devLog;
window.setWsStatus = setWsStatus;
