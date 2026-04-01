// 兼容代理，规范实现文件： frontend/controls/control_radar.js
(function () {
  const script = document.createElement('script');
  script.src = '/static/controls/control_radar.js';
  script.defer = true;
  document.head.appendChild(script);
})();
