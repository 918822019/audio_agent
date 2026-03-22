// control_core.js - shared helpers and websocket glue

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

/**
 * 结构化日志面板
 * 目标：
 * 1) 把 ws 事件（尤其 trace_event）解析成可读行；
 * 2) 提供级别筛选（all/info/warn/error）；
 * 3) 支持清空、暂停滚动、限制条数，避免页面卡顿。
 */
const _logPanel = {
  rows: [],
  maxRows: 500,
  paused: false,
  level: 'all', // all|info|warn|error
  initialized: false,
  refs: {
    root: null,
    body: null,
    counter: null,
    level: null,
    pause: null,
    clear: null,
  },

  init() {
    if (this.initialized) return;
    this._ensureDom();
    this._bindEvents();
    this.initialized = true;
    this._appendSystem('日志面板已就绪');
  },

  _ensureDom() {
    let root = document.getElementById('ws-log-panel');
    if (!root) {
      root = document.createElement('div');
      root.id = 'ws-log-panel';
      root.style.marginTop = '12px';
      root.style.border = '1px solid var(--line, #e5e7eb)';
      root.style.borderRadius = '8px';
      root.style.background = 'var(--surface-strong, #fff)';
      root.style.overflow = 'hidden';

      const toolbar = document.createElement('div');
      toolbar.style.display = 'flex';
      toolbar.style.gap = '8px';
      toolbar.style.alignItems = 'center';
      toolbar.style.padding = '8px 10px';
      toolbar.style.borderBottom = '1px solid var(--line, #f0f0f0)';
      toolbar.style.background = 'var(--surface-subtle, #fafafa)';

      const title = document.createElement('strong');
      title.textContent = '实时日志面板';
      title.style.marginRight = '8px';

      const counter = document.createElement('span');
      counter.id = 'ws-log-counter';
      counter.textContent = '0';
      counter.style.color = 'var(--text-muted, #6b7280)';
      counter.style.fontSize = '12px';

      const level = document.createElement('select');
      level.id = 'ws-log-level';
      level.innerHTML = `
        <option value="all">全部</option>
        <option value="info">信息</option>
        <option value="warn">警告</option>
        <option value="error">错误</option>
      `;

      const pause = document.createElement('button');
      pause.id = 'ws-log-pause';
      pause.textContent = '暂停滚动';

      const clear = document.createElement('button');
      clear.id = 'ws-log-clear';
      clear.textContent = '清空';

      const body = document.createElement('div');
      body.id = 'ws-log-body';
      body.style.maxHeight = '360px';
      body.style.overflow = 'auto';
      body.style.padding = '8px 10px';
      body.style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
      body.style.fontSize = '12px';
      body.style.lineHeight = '1.5';
      body.style.background = 'var(--surface-subtle, #fcfcfd)';

      toolbar.appendChild(title);
      toolbar.appendChild(counter);
      toolbar.appendChild(level);
      toolbar.appendChild(pause);
      toolbar.appendChild(clear);
      root.appendChild(toolbar);
      root.appendChild(body);

      const anchor =
        document.getElementById('dev-panel-log') ||
        document.querySelector('.container') ||
        document.body;
      if (anchor && anchor.parentNode && anchor !== document.body) {
        anchor.parentNode.insertBefore(root, anchor.nextSibling);
      } else {
        document.body.appendChild(root);
      }
    }

    this.refs.root = root;
    this.refs.body = document.getElementById('ws-log-body');
    this.refs.counter = document.getElementById('ws-log-counter');
    this.refs.level = document.getElementById('ws-log-level');
    this.refs.pause = document.getElementById('ws-log-pause');
    this.refs.clear = document.getElementById('ws-log-clear');
  },

  _bindEvents() {
    if (this.refs.level) {
      this.refs.level.addEventListener('change', () => {
        this.level = this.refs.level.value || 'all';
        this.render();
      });
    }
    if (this.refs.pause) {
      this.refs.pause.addEventListener('click', () => {
        this.paused = !this.paused;
        this.refs.pause.textContent = this.paused ? '恢复滚动' : '暂停滚动';
      });
    }
    if (this.refs.clear) {
      this.refs.clear.addEventListener('click', () => {
        this.rows = [];
        this.render();
      });
    }
  },

  _appendSystem(text) {
    this.push({
      ts: Date.now(),
      level: 'info',
      tag: 'system',
      text,
      raw: null,
    });
  },

  _eventLevel(evt) {
    const status = String((evt && evt.status) || (evt && evt.payload && evt.payload.status) || '').toLowerCase();
    if (status === 'error') return 'error';

    const t = String((evt && evt.event_type) || (evt && evt.type) || '').toLowerCase();
    if (t.includes('error') || t.includes('failed')) return 'error';
    if (t.includes('warn')) return 'warn';
    return 'info';
  },

  _formatTrace(evt) {
    const p = evt.payload || {};
    const span = evt.span || p.span || '-';
    const stage = evt.stage || p.stage || '-';
    const status = evt.status || p.status || '-';
    const elapsed = evt.elapsed_ms != null ? `${evt.elapsed_ms}ms` : (p.elapsed_ms != null ? `${p.elapsed_ms}ms` : '-');
    const req = evt.request_id || '-';
    const trc = evt.trace_id || '-';
    return `[trace] ${span} | stage=${stage} status=${status} elapsed=${elapsed} | req=${req} trace=${trc}`;
  },

  _formatGeneric(evt) {
    const type = evt.event_type || evt.type || 'unknown';
    const req = evt.request_id || '-';
    const trc = evt.trace_id || '-';
    const payload = evt.payload && typeof evt.payload === 'object'
      ? JSON.stringify(evt.payload)
      : String(evt.payload || '');
    return `[${type}] req=${req} trace=${trc} payload=${payload}`;
  },

  parseEventToRow(evt) {
    const eventType = String((evt && (evt.event_type || evt.type)) || '');
    const isTrace = eventType === 'trace_span' || (!!evt && !!evt.span && !!evt.stage);
    const text = isTrace ? this._formatTrace(evt) : this._formatGeneric(evt);
    return {
      ts: Date.now(),
      level: this._eventLevel(evt),
      tag: isTrace ? 'trace' : eventType || 'event',
      text,
      raw: evt,
    };
  },

  push(row) {
    this.rows.push(row);
    if (this.rows.length > this.maxRows) {
      this.rows.splice(0, this.rows.length - this.maxRows);
    }
    this.render();
  },

  _levelPass(level) {
    if (this.level === 'all') return true;
    return this.level === level;
  },

  render() {
    const body = this.refs.body;
    if (!body) return;

    const visible = this.rows.filter(r => this._levelPass(r.level));
    if (this.refs.counter) {
      this.refs.counter.textContent = `${visible.length}/${this.rows.length}`;
    }

    const html = visible.map(r => {
      const t = new Date(r.ts).toLocaleTimeString();
      const color =
        r.level === 'error' ? '#dc2626'
          : r.level === 'warn' ? '#d97706'
            : '#374151';
      const safe = String(r.text)
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;');
      return `<div style="color:${color};white-space:pre-wrap;word-break:break-word;">[${t}] ${safe}</div>`;
    }).join('');

    body.innerHTML = html || '<div style="color:var(--text-muted, #9ca3af);">暂无日志</div>';
    if (!this.paused) {
      body.scrollTop = body.scrollHeight;
    }
  },
};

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

        if (data && typeof data === 'object') {
          _logPanel.push(_logPanel.parseEventToRow(data));
        } else {
          _logPanel.push({
            ts: Date.now(),
            level: 'info',
            tag: 'text',
            text: `[ws_text] ${String(data)}`,
            raw: data,
          });
        }

        for (const h of this.handlers) {
          try { h(data); } catch (e) { console.warn('ws handler err', e); }
        }
      };
      this.ws.onopen = () => {
        setWsStatus('已连接', '#16a34a');
        devLog('ws_connected');
        _logPanel.push({
          ts: Date.now(),
          level: 'info',
          tag: 'ws',
          text: '[ws] 连接已建立',
          raw: null,
        });
      };
      this.ws.onclose = () => {
        setWsStatus('已断开', '#dc2626');
        devLog('ws_closed');
        _logPanel.push({
          ts: Date.now(),
          level: 'warn',
          tag: 'ws',
          text: '[ws] 连接已关闭',
          raw: null,
        });
      };
      this.ws.onerror = () => {
        setWsStatus('连接异常', '#dc2626');
        devLog('ws_error');
        _logPanel.push({
          ts: Date.now(),
          level: 'error',
          tag: 'ws',
          text: '[ws] 连接异常',
          raw: null,
        });
      };
    } catch (e) {
      console.debug('ws not available', e);
      setWsStatus('不可用', '#dc2626');
      devLog(`ws_unavailable: ${String(e)}`);
      _logPanel.push({
        ts: Date.now(),
        level: 'error',
        tag: 'ws',
        text: `[ws] 不可用: ${String(e)}`,
        raw: null,
      });
    }
  },
  addHandler(fn) {
    if (typeof fn === 'function') this.handlers.push(fn);
  },
};

document.addEventListener('DOMContentLoaded', ()=>{
  _logPanel.init();
  _agentWS.connect();
  window._agentWS = _agentWS;
  window._logPanel = _logPanel;
  devLog('developer_panel_ready');
});

// expose utilities
window.agentWS = _agentWS;
window.addAgentWSHandler = (fn) => _agentWS.addHandler(fn);
window.devLog = devLog;
window.setWsStatus = setWsStatus;
