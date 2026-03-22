document.addEventListener('DOMContentLoaded', () => {
  const canvas = document.getElementById('radar-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const DPR = window.devicePixelRatio || 1;
  const width = canvas.width;
  const height = canvas.height;
  canvas.style.width = width + 'px';
  canvas.style.height = height + 'px';
  canvas.width = width * DPR;
  canvas.height = height * DPR;
  ctx.scale(DPR, DPR);

  const labels = ['存在感','温暖度','动态','响度'];
  const maxValue = 1.0;
  let values = [0.6, 0.7, 0.5, 0.8];
  const center = { x: width/2 - 20, y: height/2 };
  const radius = Math.min(width, height) * 0.38;
  const levels = 4;

  function _cssVar(name, fallback) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
  }

  function drawGrid() {
    ctx.save();
    ctx.clearRect(0,0,width,height);
    ctx.translate(0,0);
    ctx.strokeStyle = _cssVar('--line', '#e6eef8');
    ctx.lineWidth = 1;
    for (let lvl=levels; lvl>=1; lvl--) {
      const r = (radius * lvl) / levels;
      ctx.beginPath();
      for (let i=0;i<labels.length;i++){
        const angle = (Math.PI * 2 / labels.length) * i - Math.PI/2;
        const x = center.x + Math.cos(angle) * r;
        const y = center.y + Math.sin(angle) * r;
        if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
      }
      ctx.closePath();
      ctx.stroke();
    }
    // axes
    for (let i=0;i<labels.length;i++){
      const angle = (Math.PI * 2 / labels.length) * i - Math.PI/2;
      const x = center.x + Math.cos(angle) * radius;
      const y = center.y + Math.sin(angle) * radius;
      ctx.beginPath(); ctx.moveTo(center.x, center.y); ctx.lineTo(x,y); ctx.stroke();
    }
    ctx.restore();
  }

  function drawLabels() {
    ctx.save();
    ctx.fillStyle = _cssVar('--text', '#10203a');
    ctx.font = '13px sans-serif';
    for (let i=0;i<labels.length;i++){
      const angle = (Math.PI * 2 / labels.length) * i - Math.PI/2;
      const x = center.x + Math.cos(angle) * (radius + 18);
      const y = center.y + Math.sin(angle) * (radius + 18) + 4;
      ctx.fillText(labels[i], x - (labels[i].length*6), y);
    }
    ctx.restore();
  }

  function drawPolygon(vals) {
    ctx.save();
    ctx.beginPath();
    for (let i=0;i<vals.length;i++){
      const v = Math.max(0, Math.min(1, vals[i]));
      const r = v * radius;
      const angle = (Math.PI * 2 / labels.length) * i - Math.PI/2;
      const x = center.x + Math.cos(angle) * r;
      const y = center.y + Math.sin(angle) * r;
      if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
    }
    ctx.closePath();
    ctx.fillStyle = 'rgba(11,105,255,0.18)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(11,105,255,0.9)';
    ctx.lineWidth = 2;
    ctx.stroke();
    // draw points
    for (let i=0;i<vals.length;i++){
      const v = Math.max(0, Math.min(1, vals[i]));
      const r = v * radius;
      const angle = (Math.PI * 2 / labels.length) * i - Math.PI/2;
      const x = center.x + Math.cos(angle) * r;
      const y = center.y + Math.sin(angle) * r;
      ctx.beginPath(); ctx.arc(x,y,4,0,Math.PI*2); ctx.fillStyle='#0b69ff'; ctx.fill();
    }
    ctx.restore();
  }

  function render(vals){
    drawGrid();
    drawPolygon(vals);
    drawLabels();
    updateLegend(vals);
  }

  function updateLegend(vals){
    const el = document.getElementById('radar-legend');
    if (!el) return;
    el.innerHTML = '';
    for (let i=0;i<labels.length;i++){
      const d = document.createElement('div');
      d.className = 'radar-value';
      d.textContent = labels[i] + ': ' + Math.round(vals[i]*100) + '%';
      el.appendChild(d);
    }
  }

  // simple animation between arrays
  function animateTo(target, duration=400){
    const start = values.slice();
    const startTime = performance.now();
    function step(now){
      const t = Math.min(1, (now - startTime)/duration);
      const ease = t*(2-t);
      const cur = start.map((s,i)=> s + (target[i]-s)*ease );
      render(cur);
      if (t<1) requestAnimationFrame(step); else values = target.slice();
    }
    requestAnimationFrame(step);
  }

  // initial render
  render(values);

  document.getElementById('radar-random').addEventListener('click', ()=>{
    const rnd = values.map(()=> Math.random()*0.5 + 0.2);
    animateTo(rnd);
  });

  // expose update method for external integration
  window.radarUpdate = (newVals)=>{
    if (!Array.isArray(newVals) || newVals.length !== labels.length) return;
    animateTo(newVals.map(v=>Math.max(0, Math.min(1, v))));
  };
});
