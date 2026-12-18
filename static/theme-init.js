/* 主题初始化脚本
   作用：在页面画出第一帧之前就把"深色/浅色"定下来，避免打开页面时先白后黑闪一下。
   规则：地址栏带 ?theme=dark 或 ?theme=light 时临时切换并记住；
        否则读取上次保存在 localStorage 里的选择；都没有就默认浅色。 */
try {
  const fromUrl = new URLSearchParams(location.search).get('theme');
  if (fromUrl === 'light' || fromUrl === 'dark') {
    localStorage.setItem('shian-theme', fromUrl);
  }
  document.documentElement.dataset.theme = localStorage.getItem('shian-theme') || 'light';
} catch (e) {
  /* 浏览器禁用本地存储时直接忽略，页面保持默认的浅色主题 */
}