/* CSRF 防护脚本
   作用：页面里所有用 JS 发出的同源请求（fetch），自动在请求头里带上 X-CSRF-Token，
        后端据此确认请求来自本站页面，防止跨站伪造请求。
   说明：普通 <form> 表单提交不走这里，靠页面中的隐藏字段 _csrf。 */
(function () {
  const meta = document.querySelector('meta[name="csrf-token"]');
  const token = meta ? meta.content : '';
  if (!token || !window.fetch) return;

  const nativeFetch = window.fetch.bind(window);

  window.fetch = function (input, init = {}) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    // 相对路径或与当前站点同域的地址才算同源
    const sameOrigin = !/^https?:\/\//i.test(url) || url.startsWith(location.origin);

    if (sameOrigin) {
      const headers = new Headers(init.headers || (input && input.headers) || undefined);
      if (!headers.has('X-CSRF-Token')) headers.set('X-CSRF-Token', token);
      init = { ...init, headers };
    }
    return nativeFetch(input, init);
  };
})();