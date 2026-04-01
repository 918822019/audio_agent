// 兼容代理，规范实现文件： frontend/controls/live_control.js
(function () {
  const script = document.createElement('script');
  script.src = '/static/controls/live_control.js';
  script.defer = true;
  document.head.appendChild(script);
})();
