async function fetchJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`fetch ${path} failed: ${r.status}`);
  return r.json();
}

async function loadCapabilities() {
  try {
    const j = await fetchJSON('/api/decision/capabilities');
    document.getElementById('capabilities-json').textContent = JSON.stringify(j, null, 2);
  } catch (e) {
    document.getElementById('capabilities-json').textContent = String(e);
  }
}

async function loadHwInfo() {
  try {
    const j = await fetchJSON('/api/decision/hw_info');
    document.getElementById('hwinfo-json').textContent = JSON.stringify(j, null, 2);
  } catch (e) {
    document.getElementById('hwinfo-json').textContent = String(e);
  }
}

async function loadActions() {
  try {
    const j = await fetchJSON('/api/decision/actions');
    const list = document.getElementById('actions-list');
    list.innerHTML = '';
    if (j.ok && Array.isArray(j.actions)) {
      j.actions.forEach(a => {
        const li = document.createElement('li');
        li.textContent = `${a.name} ${JSON.stringify(a.params || {})}`;
        list.appendChild(li);
      });
    } else {
      list.innerHTML = `<li>${JSON.stringify(j)}</li>`;
    }
  } catch (e) {
    document.getElementById('actions-list').innerHTML = `<li>${String(e)}</li>`;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadCapabilities();
  loadHwInfo();
  loadActions();

  // WebSocket realtime updates
  try {
    const proto = (location.protocol === 'https:') ? 'wss' : 'ws';
    const ws = new WebSocket(proto + '://' + location.host + '/ws/agent');
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.type === 'action_executed') {
          // prepend to actions list
          const list = document.getElementById('actions-list');
          const li = document.createElement('li');
          li.textContent = `${data.action.name} ${JSON.stringify(data.action.params || {})}`;
          list.insertBefore(li, list.firstChild);
        }
      } catch (e) {
        console.warn('ws message parse', e);
      }
    };
    ws.onopen = () => console.debug('ws connected');
    ws.onclose = () => console.debug('ws closed');
  } catch (e) {
    console.debug('ws not available', e);
  }

  document.getElementById('refresh-actions').addEventListener('click', (e) => {
    e.preventDefault();
    loadActions();
  });

  document.getElementById('execute-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const name = document.getElementById('action-name').value.trim();
    const paramsText = document.getElementById('action-params').value.trim();
    let params = {};
    if (paramsText) {
      try {
        params = JSON.parse(paramsText);
      } catch (e) {
        document.getElementById('exec-result').textContent = '参数 JSON 解析失败: ' + e;
        return;
      }
    }
    try {
      const r = await fetch('/api/decision/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, params }),
      });
      const j = await r.json();
      document.getElementById('exec-result').textContent = JSON.stringify(j, null, 2);
      loadActions();
    } catch (e) {
      document.getElementById('exec-result').textContent = String(e);
    }
  });
});
