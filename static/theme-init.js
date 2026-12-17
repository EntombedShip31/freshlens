/* 首屏前同步执行：避免深浅色闪烁，并支持 ?theme=dark 临时切换 */
try {
  var q = new URLSearchParams(location.search).get('theme');
  if (q === 'light' || q === 'dark') localStorage.setItem('shian-theme', q);
  document.documentElement.dataset.theme = localStorage.getItem('shian-theme') || 'light';
} catch (e) {}