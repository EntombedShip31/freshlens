/* 食安慧眼 · 全站公共交互脚本
   每个页面底部都会加载这个文件，负责 7 件事：
   1. 深浅色主题切换
   2. "导出"确认弹窗
   3. 元素滚动到可视区时淡入（[data-reveal]）
   4. 顶栏滚动后加阴影
   5. 指标数字从 0 滚动到目标值（.v3-stat b）
   6. 把浏览器原生 <select> 美化成统一风格的下拉菜单
   7. 轻提示函数 window.shToast(msg, kind) */
(function () {

  /* ============================================================
     一、深浅色主题切换
     主题值写在 <html data-theme="light|dark"> 上，具体颜色都由 CSS 变量控制。
     点按钮 → 切换属性 → 记到 localStorage → 通知其他脚本（themechange 事件）。
     ============================================================ */
  const THEME_KEY = 'shian-theme';
  const root = document.documentElement;
  const themeBtn = document.getElementById('themeBtn');

  function paintThemeBtn() {
    if (themeBtn) themeBtn.textContent = root.dataset.theme === 'light' ? '☾' : '☀';
  }

  if (themeBtn) {
    themeBtn.addEventListener('click', () => {
      const next = root.dataset.theme === 'light' ? 'dark' : 'light';
      root.dataset.theme = next;
      try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* 忽略存储失败 */ }
      paintThemeBtn();
      window.dispatchEvent(new CustomEvent('themechange', { detail: next }));
    });
    paintThemeBtn();
  }

  /* ============================================================
     二、导出确认弹窗
     任何带 data-export="/xxx.csv" 的按钮都会弹出确认框，点"确认下载"才跳转下载。
     为了键盘用户也能用：
       - 打开时记住原来焦点在哪，把焦点移到"确认下载"
       - Tab / Shift+Tab 只在两个按钮之间循环
       - Esc、点遮罩、点"取消"都会关闭，并把焦点还给原来的按钮
     ============================================================ */
  const mask = document.getElementById('exportMask');
  const okBtn = document.getElementById('exportOk');
  const cancelBtn = document.getElementById('exportCancel');
  const exportMeta = document.querySelector('meta[name="export-url"]');
  let exportUrl = exportMeta ? exportMeta.content : '/records.csv';
  let lastFocused = null;

  function closeExportDialog() {
    if (!mask || !mask.classList.contains('on')) return;
    mask.classList.remove('on');
    mask.setAttribute('aria-hidden', 'true');
    if (lastFocused && lastFocused.focus) {
      try { lastFocused.focus(); } catch (e) { /* 忽略 */ }
    }
  }

  document.querySelectorAll('[data-export]').forEach(btn => {
    btn.addEventListener('click', e => {
      e.preventDefault();
      exportUrl = btn.dataset.export || exportUrl;
      lastFocused = document.activeElement;
      if (mask) {
        mask.classList.add('on');
        mask.setAttribute('aria-hidden', 'false');
        if (okBtn) okBtn.focus();
      }
    });
  });

  if (cancelBtn) cancelBtn.addEventListener('click', closeExportDialog);
  if (mask) mask.addEventListener('click', e => { if (e.target === mask) closeExportDialog(); });
  if (okBtn) okBtn.addEventListener('click', () => {
    closeExportDialog();
    window.location.href = exportUrl;
  });

  document.addEventListener('keydown', e => {
    if (!mask || !mask.classList.contains('on')) return;
    if (e.key === 'Escape') { closeExportDialog(); return; }
    if (e.key !== 'Tab') return;
    const buttons = [cancelBtn, okBtn].filter(b => b && !b.disabled);
    if (!buttons.length) return;
    const i = buttons.indexOf(document.activeElement);
    const next = e.shiftKey
      ? buttons[(i - 1 + buttons.length) % buttons.length]
      : buttons[(i + 1) % buttons.length];
    e.preventDefault();
    next.focus();
  });

  /* ============================================================
     三、滚动显现
     带 [data-reveal] 的元素进入视口时加 .in 类（CSS 里负责从透明/下移变出来）。
     用 IntersectionObserver 监听，出现一次后就取消监听；老浏览器直接显示。
     ============================================================ */
  const revealEls = document.querySelectorAll('[data-reveal]');
  if (revealEls.length) {
    if ('IntersectionObserver' in window) {
      const observer = new IntersectionObserver(entries => {
        entries.forEach(en => {
          if (!en.isIntersecting) return;
          en.target.classList.add('in');
          observer.unobserve(en.target);
        });
      }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
      revealEls.forEach(el => observer.observe(el));
    } else {
      revealEls.forEach(el => el.classList.add('in'));
    }
  }

  /* ============================================================
     四、顶栏滚动阴影
     页面往下滚超过 8px 时给顶栏加 .is-scrolled，出现阴影。
     ============================================================ */
  const topbar = document.querySelector('.v3-top');
  if (topbar) {
    const updateShadow = () => topbar.classList.toggle('is-scrolled', window.scrollY > 8);
    window.addEventListener('scroll', updateShadow, { passive: true });
    updateShadow();
  }

  /* ============================================================
     五、指标数字滚动
     把形如 "98.6%" 的文本从 0 慢慢加到 98.6%，只替换数字部分，前后文字不动。
     缓动公式 1 - (1-p)^3（先快后慢），900 毫秒跑完；1.4 秒后兜底显示真实值。
     这个函数也挂到 window.shCountUp，v4.js 的数字滚动会直接复用它。
     ============================================================ */
  function animateNumber(el) {
    const textNode = el.firstChild;
    if (!textNode || textNode.nodeType !== 3) return;   // 只处理纯文本开头的情况
    const raw = textNode.nodeValue;
    const match = raw.match(/\d+(?:\.\d+)?/);
    if (!match) return;

    const target = parseFloat(match[0]);
    const decimals = (match[0].split('.')[1] || '').length;   // 保留原小数位数
    const startTime = performance.now();
    let finished = false;

    function finish() {
      if (finished) return;
      finished = true;
      textNode.nodeValue = raw;
    }
    function tick(now) {
      if (finished) return;
      const progress = Math.min(1, Math.max(0, (now - startTime) / 900));
      const value = target * (1 - Math.pow(1 - progress, 3));
      textNode.nodeValue = raw.replace(match[0], value.toFixed(decimals));
      if (progress < 1) requestAnimationFrame(tick); else finish();
    }
    requestAnimationFrame(tick);
    setTimeout(finish, 1400);
  }
  window.shCountUp = animateNumber;

  const statNums = document.querySelectorAll('.v3-stat b');
  if (statNums.length && 'IntersectionObserver' in window) {
    const numObserver = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (!en.isIntersecting) return;
        animateNumber(en.target);
        numObserver.unobserve(en.target);
      });
    }, { threshold: 0.5 });
    statNums.forEach(n => numObserver.observe(n));
  }

  /* ============================================================
     六、自定义下拉框
     原生 <select> 样式各浏览器不统一，这里统一换成"按钮 + 菜单"：
       - 在原 select 外面包一层 .v3-select，把 select 藏起来（CSS 隐藏）
       - 用户点菜单项时，改回原 select 的 value，并派发 change 事件
       - 页面原本监听 select change 的代码不用改
     多选 select、禁用 select 不处理。
     ============================================================ */
  function closeAllSelects() {
    document.querySelectorAll('.v3-select.open').forEach(w => w.classList.remove('open'));
  }

  function buildSelect(select) {
    if (select.dataset.v3 || select.multiple || select.disabled) return;
    select.dataset.v3 = '1';

    // 1) 包一层容器：<div class="v3-select"><select/><button/><div class="menu"/></div>
    const wrap = document.createElement('div');
    wrap.className = 'v3-select';
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(select);

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'v3-select-btn';
    trigger.innerHTML = '<span></span><i></i>';

    const menu = document.createElement('div');
    menu.className = 'v3-select-menu';
    wrap.append(trigger, menu);

    // 2) 按当前 select 的选项重画按钮文字和菜单
    function render() {
      const current = select.options[select.selectedIndex];
      trigger.firstChild.textContent = current ? current.text : '';
      menu.innerHTML = '';
      Array.from(select.options).forEach(opt => {
        const item = document.createElement('button');
        item.type = 'button';
        item.textContent = opt.text;
        if (opt.value === select.value) item.setAttribute('aria-selected', 'true');
        item.addEventListener('click', () => {
          select.value = opt.value;
          select.dispatchEvent(new Event('change', { bubbles: true }));
          wrap.classList.remove('open');
          render();
        });
        menu.appendChild(item);
      });
    }

    trigger.addEventListener('click', e => {
      e.stopPropagation();
      const willOpen = !wrap.classList.contains('open');
      closeAllSelects();
      wrap.classList.toggle('open', willOpen);
    });
    select.addEventListener('change', render);
    render();
  }

  document.querySelectorAll('select').forEach(buildSelect);
  document.addEventListener('click', () => closeAllSelects());
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeAllSelects(); });

  /* ============================================================
     七、轻提示 shToast(msg, kind)
     kind 可传 'ok' / 'bad' / 'warn'，不传就是默认配色；2.6 秒后自动消失。
     ============================================================ */
  const toastEl = document.getElementById('shToast');
  let toastTimer = null;

  window.shToast = function (msg, kind) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.className = 'sh-toast on' + (kind ? ' ' + kind : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.className = 'sh-toast'; }, 2600);
  };

  /* ============================================================
     八、顶部三个大分类的下拉菜单（检测工具 / 质量数据 / 档案与模型）
     统一参考 Apple Store 的展开/收起节奏：
       - 桌面鼠标悬停触发按钮即展开，同一时间只开一个面板
       - 鼠标在「按钮 + 面板」区域内移动不会关；真正离开后等约 0.36 秒才收起
       - 点触发按钮可手动开/关；点面板外、按 Esc、滚动页面立即收起
       - 展开时给 body 加 nav-mega-open，让毛玻璃遮罩淡入把下方页面模糊
     ============================================================ */
  const navGroups = Array.from(document.querySelectorAll('[data-nav-group]'));
  if (navGroups.length) {
    const canHover = window.matchMedia('(hover: hover) and (pointer: fine)');
    let activeGroup = null;   // 当前展开的那一组
    let closeTimer = null;    // 延迟收起的计时器
    let openTimer = null;     // 轻微延迟展开，避免鼠标扫过顶栏就弹开
    let pendingGroup = null;  // 正准备展开的那一组

    function clearTimers() {
      clearTimeout(closeTimer);
      clearTimeout(openTimer);
    }

    function closeGroup(group) {
      group.classList.remove('open');
      const trigger = group.querySelector('.v3-nav-trigger');
      if (trigger) trigger.setAttribute('aria-expanded', 'false');
    }

    function setActive(group) {
      clearTimers();
      navGroups.forEach(g => { if (g !== group) closeGroup(g); });
      if (group) {
        group.classList.add('open');
        const trigger = group.querySelector('.v3-nav-trigger');
        if (trigger) trigger.setAttribute('aria-expanded', 'true');
      }
      activeGroup = group;
      document.body.classList.toggle('nav-mega-open', !!group);
    }

    function closeLater(ms) {
      clearTimeout(closeTimer);
      closeTimer = setTimeout(() => {
        if (activeGroup) setActive(null);
      }, ms == null ? 360 : ms);
    }

    navGroups.forEach(group => {
      const trigger = group.querySelector('.v3-nav-trigger');
      const mega = group.querySelector('.v3-mega');

      // 点击触发按钮：直接进入该分类下的第一个子页面（不再只做开/关）
      if (trigger) {
        trigger.addEventListener('click', e => {
          e.stopPropagation();
          const firstItem = group.querySelector('.v3-mega-item');
          if (firstItem) {
            setActive(null);
            window.location.href = firstItem.href;
          }
        });
      }

      // 桌面鼠标：悬停展开，移出按钮+面板组合区域后延迟收起
      if (canHover.matches && window.innerWidth > 980) {
        group.addEventListener('pointerenter', e => {
          if (e.pointerType === 'touch') return;
          clearTimeout(closeTimer);
          if (activeGroup && activeGroup !== group) setActive(group);
          if (activeGroup !== group) {
            pendingGroup = group;
            openTimer = setTimeout(() => {
              if (pendingGroup === group) setActive(group);
            }, 45);
          }
        });
        group.addEventListener('pointerleave', e => {
          if (e.pointerType === 'touch') return;
          clearTimeout(openTimer);
          pendingGroup = null;
          if (activeGroup === group) closeLater(360);
        });
        if (mega) mega.addEventListener('pointerenter', () => clearTimeout(closeTimer));
      }

      // 键盘：焦点在菜单内部时保持展开，焦点移出后再收起
      group.addEventListener('focusin', () => { if (activeGroup === group) clearTimeout(closeTimer); });
      group.addEventListener('focusout', e => {
        if (activeGroup === group && !group.contains(e.relatedTarget)) closeLater(120);
      });
    });

    // 点菜单外面、按 Esc、滚动页面：立即收起
    document.addEventListener('click', e => {
      if (activeGroup && !activeGroup.contains(e.target)) setActive(null);
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && activeGroup) {
        const trigger = activeGroup.querySelector('.v3-nav-trigger');
        setActive(null);
        if (trigger) trigger.focus();
      }
    });
    window.addEventListener('scroll', () => {
      if (activeGroup) setActive(null);
    }, { passive: true });
  }
})();