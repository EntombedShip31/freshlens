/* 食安慧眼 · 全站公共交互：深浅色、导出确认弹窗、滚动显现、顶栏阴影、数字滚动、自定义下拉框、轻提示 */
(function () {
  // 深浅色
  var KEY = 'shian-theme';
  var root = document.documentElement;
  var btn = document.getElementById('themeBtn');
  function paint() {
    if (!btn) return;
    btn.textContent = root.dataset.theme === 'light' ? '☾' : '☀';
  }
  if (btn) {
    btn.addEventListener('click', function () {
      var t = root.dataset.theme === 'light' ? 'dark' : 'light';
      root.dataset.theme = t;
      try { localStorage.setItem(KEY, t); } catch (e) {}
      paint();
      window.dispatchEvent(new CustomEvent('themechange', { detail: t }));
    });
    paint();
  }

  // 导出确认（打开时记住焦点、设焦点在弹窗内、Esc 关闭后把焦点还回去）
  var mask = document.getElementById('exportMask');
  var okBtn = document.getElementById('exportOk');
  var cancelBtn = document.getElementById('exportCancel');
  var exportMeta = document.querySelector('meta[name="export-url"]');
  var exportUrl = exportMeta ? exportMeta.content : '/records.csv';
  var lastFocus = null;
  function closeDlg() {
    if (!mask || !mask.classList.contains('on')) return;
    mask.classList.remove('on');
    mask.setAttribute('aria-hidden', 'true');
    if (lastFocus && lastFocus.focus) { try { lastFocus.focus(); } catch (e) {} }
  }
  document.querySelectorAll('[data-export]').forEach(function (t) {
    t.addEventListener('click', function (e) {
      e.preventDefault();
      exportUrl = t.dataset.export || exportUrl;
      lastFocus = document.activeElement;
      if (mask) {
        mask.classList.add('on');
        mask.setAttribute('aria-hidden', 'false');
        if (okBtn) okBtn.focus();
      }
    });
  });
  if (cancelBtn) cancelBtn.addEventListener('click', closeDlg);
  if (mask) mask.addEventListener('click', function (e) { if (e.target === mask) closeDlg(); });
  if (okBtn) okBtn.addEventListener('click', function () {
    closeDlg();
    window.location.href = exportUrl;
  });
  document.addEventListener('keydown', function (e) {
    if (!mask || !mask.classList.contains('on')) return;
    if (e.key === 'Escape') { closeDlg(); return; }
    if (e.key === 'Tab') {
      var focusable = [cancelBtn, okBtn].filter(function (el) { return el && !el.disabled; });
      if (!focusable.length) return;
      var idx = focusable.indexOf(document.activeElement);
      e.preventDefault();
      var next = e.shiftKey ? focusable[(idx - 1 + focusable.length) % focusable.length]
                            : focusable[(idx + 1) % focusable.length];
      next.focus();
    }
  });

  // 滚动显现
  var items = document.querySelectorAll('[data-reveal]');
  if ('IntersectionObserver' in window && items.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add('in'); });
  }

  // 顶栏滚动阴影
  var top = document.querySelector('.v3-top');
  if (top) {
    var onScroll = function () { top.classList.toggle('is-scrolled', window.scrollY > 8); };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  // 指标数字滚动
  function animateNumber(el) {
    var node = el.firstChild;
    if (!node || node.nodeType !== 3) return;
    var raw = node.nodeValue;
    var m = raw.match(/\d+(?:\.\d+)?/);
    if (!m) return;
    var target = parseFloat(m[0]);
    var dec = (m[0].split('.')[1] || '').length;
    var t0 = performance.now();
    var done = false;
    function settle() { if (!done) { done = true; node.nodeValue = raw; } }
    function tick(now) {
      if (done) return;
      var p = Math.min(1, Math.max(0, (now - t0) / 900));
      var v = target * (1 - Math.pow(1 - p, 3));
      node.nodeValue = raw.replace(m[0], v.toFixed(dec));
      if (p < 1) requestAnimationFrame(tick); else settle();
    }
    requestAnimationFrame(tick);
    setTimeout(settle, 1400);
  }
  var nums = document.querySelectorAll('.v3-stat b');
  if ('IntersectionObserver' in window && nums.length) {
    var io2 = new IntersectionObserver(function (es) {
      es.forEach(function (en) { if (en.isIntersecting) { animateNumber(en.target); io2.unobserve(en.target); } });
    }, { threshold: 0.5 });
    nums.forEach(function (n) { io2.observe(n); });
  }

  // 下拉框换成统一的自定义菜单
  function closeAll(except) {
    document.querySelectorAll('.v3-select.open').forEach(function (w) {
      if (w !== except) w.classList.remove('open');
    });
  }
  function buildSelect(sel) {
    if (sel.dataset.v3 || sel.multiple || sel.disabled) return;
    sel.dataset.v3 = '1';
    var wrap = document.createElement('div');
    wrap.className = 'v3-select';
    sel.parentNode.insertBefore(wrap, sel);
    wrap.appendChild(sel);
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'v3-select-btn';
    btn.innerHTML = '<span></span><i></i>';
    var menu = document.createElement('div');
    menu.className = 'v3-select-menu';
    wrap.appendChild(btn);
    wrap.appendChild(menu);

    function paint() {
      var cur = sel.options[sel.selectedIndex];
      btn.firstChild.textContent = cur ? cur.text : '';
      menu.innerHTML = '';
      Array.prototype.forEach.call(sel.options, function (o) {
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = o.text;
        if (o.value === sel.value) b.setAttribute('aria-selected', 'true');
        b.addEventListener('click', function () {
          sel.value = o.value;
          sel.dispatchEvent(new Event('change', { bubbles: true }));
          wrap.classList.remove('open');
          paint();
        });
        menu.appendChild(b);
      });
    }
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      closeAll(wrap);
      wrap.classList.toggle('open');
    });
    sel.addEventListener('change', paint);
    paint();
  }
  document.querySelectorAll('select').forEach(buildSelect);
  document.addEventListener('click', function () { closeAll(null); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeAll(null); });

  // 轻提示
  var toastEl = document.getElementById('shToast');
  var toastT = null;
  window.shToast = function (msg, kind) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.className = 'sh-toast on' + (kind ? ' ' + kind : '');
    clearTimeout(toastT);
    toastT = setTimeout(function () { toastEl.className = 'sh-toast'; }, 2600);
  };
})();