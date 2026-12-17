/* 给同源 fetch 请求自动附带 CSRF 令牌（表单走隐藏域 _csrf） */
(function () {
  var meta = document.querySelector('meta[name="csrf-token"]');
  var token = meta ? meta.content : '';
  var nativeFetch = window.fetch ? window.fetch.bind(window) : null;
  if (!nativeFetch || !token) return;
  window.fetch = function (input, init) {
    init = init || {};
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var sameOrigin = !/^https?:\/\//i.test(url) || url.indexOf(location.origin) === 0;
    if (sameOrigin) {
      var headers = new Headers(init.headers || (input && input.headers) || undefined);
      if (!headers.has('X-CSRF-Token')) headers.set('X-CSRF-Token', token);
      init.headers = headers;
    }
    return nativeFetch(input, init);
  };
})();