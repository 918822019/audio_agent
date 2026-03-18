(function (global) {
  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  function include(path) {
    var xhr = new XMLHttpRequest();
    try {
      // Parse-time synchronous include keeps existing DOMContentLoaded-based scripts working.
      xhr.open('GET', path, false);
      xhr.send(null);
      if (xhr.status >= 200 && xhr.status < 300) {
        document.write(xhr.responseText);
        return true;
      }
      document.write(
        '<div class="card result-error">片段加载失败：' +
          escapeHtml(path) +
          ' (HTTP ' +
          escapeHtml(xhr.status) +
          ')</div>'
      );
      return false;
    } catch (error) {
      document.write(
        '<div class="card result-error">片段加载异常：' +
          escapeHtml(path) +
          ' (' +
          escapeHtml(String(error)) +
          ')</div>'
      );
      return false;
    }
  }

  global.FragmentInclude = {
    include,
  };
})(window);
