/* 食安慧眼 · 质检档案页脚本（manage/static/manage.js）
   供应商 / 食材分类 / 系统账号三个页面共用：
   1. 读取页面内嵌 JSON，用 JS 生成表格行 / 分类卡片 / 分页条（不再由 Jinja 直接渲染列表）
   2. 弹窗交互：新增/编辑供应商、分类，新增账号、重置密码、删除确认
   3. 表单前端校验：字段级红字提示、提交前拦截、两次密码一致性实时提示 */
(function () {
  'use strict';

  function el(id) { return document.getElementById(id); }
  function open(id) { var m = el(id); if (m) m.classList.add('on'); }
  function fill(map) {
    Object.keys(map).forEach(function (key) {
      var input = el(key);
      if (input) input.value = map[key] || '';
    });
  }
  // HTML 转义：把数据拼进模板字符串前先转义，防止内容里的特殊字符破坏页面
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function readJson(id) {
    var node = el(id);
    if (!node) return null;
    try { return JSON.parse(node.textContent || 'null'); } catch (err) { return null; }
  }
  // 带关键词的分页链接
  function pageHref(baseUrl, page, keyword) {
    return baseUrl + '?page=' + page + (keyword ? '&keyword=' + encodeURIComponent(keyword) : '');
  }
  // 与后端 Flask-SQLAlchemy iter_pages(left_edge=1, left_current=1, right_current=2, right_edge=1) 对齐
  function pagerNumbers(page, pages) {
    if (pages <= 7) {
      var all = [];
      for (var i = 1; i <= pages; i++) all.push(i);
      return all;
    }
    var nums = { 1: 1, 2: 1 };
    nums[pages] = 1;
    for (var p = Math.max(1, page - 1); p <= Math.min(pages, page + 2); p++) nums[p] = 1;
    var out = [];
    var prev = null;
    Object.keys(nums).map(Number).sort(function (a, b) { return a - b; }).forEach(function (n) {
      if (prev !== null && n - prev > 1) out.push(null);
      out.push(n);
      prev = n;
    });
    return out;
  }
  function setText(id, text) { var node = el(id); if (node) node.textContent = text; }

  /* ============================================================
     一、供应商表格（#suppliersData → #suppliersBody / #supplierPager）
     ============================================================ */
  var suppliersData = readJson('suppliersData');
  if (suppliersData && el('suppliersBody')) {
    var sBody = el('suppliersBody');
    var sItems = suppliersData.items || [];
    var sPager = suppliersData.pager || { page: 1, pages: 1, total: 0 };
    var sKeyword = suppliersData.keyword || '';
    setText('supplierCount', '共 ' + sPager.total + ' 条');
    setText('supplierPageInfo', '第 ' + sPager.page + ' / ' + sPager.pages + ' 页');

    if (sItems.length) {
      sBody.innerHTML = sItems.map(function (s) {
        return '<tr>' +
          '<td><span class="arc-id">#' + esc(s.id) + '</span></td>' +
          '<td class="arc-main-cell"><b>' + esc(s.name) + '</b></td>' +
          '<td>' + esc(s.contact || '—') + '</td>' +
          '<td>' + esc(s.phone || '—') + '</td>' +
          '<td>' + esc(s.address || '—') + '</td>' +
          '<td><span class="arc-time">' + esc(s.created_at || '—') + '</span></td>' +
          '<td><div class="arc-actions">' +
            '<button class="arc-btn" type="button" data-supplier-edit' +
              ' data-id="' + esc(s.id) + '" data-name="' + esc(s.name) + '"' +
              ' data-contact="' + esc(s.contact) + '" data-phone="' + esc(s.phone) + '"' +
              ' data-address="' + esc(s.address) + '">编辑</button>' +
            '<button class="arc-btn danger" type="button" data-delete' +
              ' data-action="' + esc(s.delete_url) + '" data-name="' + esc(s.name) + '">删除</button>' +
          '</div></td>' +
        '</tr>';
      }).join('');
    } else {
      sBody.innerHTML = '<tr><td colspan="7"><div class="arc-empty"><span>⌕</span>' +
        '<b>' + (sKeyword ? '没有找到匹配的供应商' : '还没有供应商档案') + '</b>' +
        '<small>' + (sKeyword ? '换个关键词再试试，或点击「清除条件」查看全部。' : '点击右上角「新增供应商」建立第一条记录。') + '</small>' +
        '</div></td></tr>';
    }

    var sPagerEl = el('supplierPager');
    if (sPagerEl) {
      var sHtml = '';
      if (sPager.has_prev) sHtml += '<a class="arc-btn" href="' + esc(pageHref(suppliersData.page_url, sPager.prev_num, sKeyword)) + '">← 上一页</a>';
      if (sPager.has_next) sHtml += '<a class="arc-btn" href="' + esc(pageHref(suppliersData.page_url, sPager.next_num, sKeyword)) + '">下一页 →</a>';
      sPagerEl.innerHTML = sHtml;
    }
  }

  /* ============================================================
     二、食材分类卡片墙（#categoriesData → #categoryGrid）
     ============================================================ */
  var categoriesData = readJson('categoriesData');
  if (categoriesData && el('categoryGrid')) {
    var cGrid = el('categoryGrid');
    var cItems = categoriesData.items || [];
    setText('categoryCount', '共 ' + (categoriesData.total != null ? categoriesData.total : cItems.length) + ' 个分类');
    if (cItems.length) {
      cGrid.innerHTML = cItems.map(function (c) {
        return '<article class="arc-cat">' +
          '<div class="arc-cat-top">' +
            '<span class="arc-id">#' + esc(c.id) + '</span>' +
            '<button class="arc-btn" type="button" data-category-edit' +
              ' data-id="' + esc(c.id) + '" data-name="' + esc(c.name) +
              '" data-remark="' + esc(c.note) + '">编辑</button>' +
          '</div>' +
          '<h3>' + esc(c.name) + '</h3>' +
          '<p>' + esc(c.note || '暂无备注说明') + '</p>' +
        '</article>';
      }).join('');
    } else {
      cGrid.innerHTML = '<div class="arc-empty arc-cat-empty"><span>⌕</span>' +
        '<b>还没有食材分类</b><small>点击右上角「新增分类」建立品类字典。</small></div>';
    }
  }

  /* ============================================================
     三、系统账号表格（#accountsData → #accountsBody / #accountPager）
     ============================================================ */
  var accountsData = readJson('accountsData');
  if (accountsData && el('accountsBody')) {
    var aBody = el('accountsBody');
    var aUsers = accountsData.users || [];
    var aPager = accountsData.pager || { page: 1, pages: 1, total: 0 };
    var aKeyword = accountsData.keyword || '';
    setText('accountCount', '共 ' + aPager.total + ' 个账号');
    setText('accountPageInfo', '共 ' + aPager.total + ' 条 · 第 ' + aPager.page + ' / ' + aPager.pages + ' 页');

    if (aUsers.length) {
      aBody.innerHTML = aUsers.map(function (u) {
        var ops = '<button class="arc-btn" type="button" data-account-password' +
          ' data-action="' + esc(u.password_url) + '" data-name="' + esc(u.username) + '">重置密码</button>';
        if (u.is_self) {
          ops += '<span class="arc-self">当前登录</span>';
        } else {
          ops += '<button class="arc-btn danger" type="button" data-delete' +
            ' data-action="' + esc(u.delete_url) + '" data-name="' + esc(u.username) + '">删除</button>';
        }
        return '<tr>' +
          '<td><span class="arc-id">#' + esc(u.id) + '</span></td>' +
          '<td><div class="arc-user"><span class="arc-avatar" aria-hidden="true">' + esc(u.initial) +
            '</span><b>' + esc(u.username) + '</b></div></td>' +
          '<td><span class="arc-role' + (u.is_admin ? ' admin' : '') + '">' + esc(u.role) + '</span></td>' +
          '<td><span class="arc-way">' + (u.is_email ? '主站邮箱账号' : '本地账号 · 密码登录') + '</span></td>' +
          '<td><div class="arc-actions">' + ops + '</div></td>' +
        '</tr>';
      }).join('');
    } else {
      aBody.innerHTML = '<tr><td colspan="5"><div class="arc-empty"><span>⌕</span>' +
        '<b>' + (aKeyword ? '没有找到匹配的账号' : '还没有系统账号') + '</b>' +
        '<small>' + (aKeyword ? '换个关键词再试试，或点击「清除条件」查看全部。' : '点击右上角「新增账号」创建第一个账号。') + '</small>' +
        '</div></td></tr>';
    }

    var aPagerEl = el('accountPager');
    if (aPagerEl && aPager.pages > 1) {
      var aHtml = '';
      if (aPager.has_prev) aHtml += '<a class="arc-btn" href="' + esc(pageHref(accountsData.page_url, aPager.prev_num, aKeyword)) + '">← 上一页</a>';
      pagerNumbers(aPager.page, aPager.pages).forEach(function (n) {
        if (n === null) aHtml += '<span class="arc-gap">…</span>';
        else if (n === aPager.page) aHtml += '<span class="arc-btn on" aria-current="page">' + n + '</span>';
        else aHtml += '<a class="arc-btn" href="' + esc(pageHref(accountsData.page_url, n, aKeyword)) + '">' + n + '</a>';
      });
      if (aPager.has_next) aHtml += '<a class="arc-btn" href="' + esc(pageHref(accountsData.page_url, aPager.next_num, aKeyword)) + '">下一页 →</a>';
      aPagerEl.innerHTML = aHtml;
    }
  }

  /* ============================================================
     四、弹窗交互（新增/编辑、重置密码、删除确认）
     ============================================================ */
  document.addEventListener('click', function (e) {
    var t = e.target;
    var mask = t.closest ? t.closest('.v3-mask') : null;
    if (t.closest('[data-close]') || (t.classList && t.classList.contains('v3-mask'))) {
      if (mask) mask.classList.remove('on');
      return;
    }

    var edit;
    if (t.closest('[data-supplier-add]')) {
      fill({ supId: '', supName: '', supContact: '', supPhone: '', supAddress: '' });
      clearFormErrors(el('supplierForm'));
      el('supplierDlgTitle').textContent = '新增供应商';
      open('supplierDlg');
    } else if (edit = t.closest('[data-supplier-edit]')) {
      var d = edit.dataset;
      fill({ supId: d.id, supName: d.name, supContact: d.contact, supPhone: d.phone, supAddress: d.address });
      clearFormErrors(el('supplierForm'));
      el('supplierDlgTitle').textContent = '编辑供应商';
      open('supplierDlg');
    } else if (t.closest('[data-category-add]')) {
      fill({ catId: '', catName: '', catRemark: '' });
      clearFormErrors(el('categoryForm'));
      el('categoryDlgTitle').textContent = '新增分类';
      open('categoryDlg');
    } else if (edit = t.closest('[data-category-edit]')) {
      var c = edit.dataset;
      fill({ catId: c.id, catName: c.name, catRemark: c.remark });
      clearFormErrors(el('categoryForm'));
      el('categoryDlgTitle').textContent = '编辑分类';
      open('categoryDlg');
    } else if (t.closest('[data-account-add]')) {
      fill({ accName: '', accRole: '检验员', accPwd: '', accPwd2: '' });
      clearFormErrors(el('accountForm'));
      updateMatchHint(el('accPwd'), el('accPwd2'), el('accPwdHint'));
      open('accountDlg');
    } else if (edit = t.closest('[data-account-password]')) {
      var form = el('passwordForm');
      if (form && edit.dataset.action) form.action = edit.dataset.action;
      var text = el('passwordDlgText');
      if (text) text.textContent = '为账号「' + (edit.dataset.name || '') + '」设置新密码，保存后立即生效。';
      fill({ pwdNew: '', pwdConfirm: '' });
      clearFormErrors(form);
      updateMatchHint(el('pwdNew'), el('pwdConfirm'), el('pwdHint'));
      open('passwordDlg');
    } else if (edit = t.closest('[data-delete]')) {
      el('deleteForm').action = edit.dataset.action;
      el('deleteText').textContent = '确定删除「' + (edit.dataset.name || '') + '」？删除后不可恢复。';
      open('deleteDlg');
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      document.querySelectorAll('.v3-mask.on').forEach(function (m) { m.classList.remove('on'); });
    }
  });

  /* ============================================================
     五、表单前端校验（字段级红字 + 阻断提交 + 两次密码实时一致性）
     ============================================================ */
  function clearFormErrors(form) {
    if (!form || !window.SHForm) return;
    Array.prototype.forEach.call(form.querySelectorAll('.field-err'), function (tip) {
      tip.textContent = '';
      tip.hidden = true;
    });
    Array.prototype.forEach.call(form.querySelectorAll('.is-invalid'), function (input) {
      input.classList.remove('is-invalid');
      input.removeAttribute('aria-invalid');
    });
  }

  // 两次密码一致性实时提示：一致显示绿色，不一致显示红色
  function updateMatchHint(pw1, pw2, hint) {
    if (!pw1 || !pw2) return true;
    var a = pw1.value || '', b = pw2.value || '';
    if (!hint) return a === b;
    if (!b) { hint.textContent = '两次输入需一致'; hint.className = 'field-hint'; }
    else if (a === b) { hint.textContent = '两次输入一致'; hint.className = 'field-hint ok'; }
    else { hint.textContent = '两次输入不一致'; hint.className = 'field-hint err'; }
    return a === b;
  }

  function pwCheck(v) {
    if (!v) return '请填写密码';
    if (v.length < 6 || v.length > 128) return '密码长度需要在 6 到 128 位之间';
    return '';
  }

  /* ---------- 5.1 供应商表单 ---------- */
  var supplierForm = el('supplierForm');
  if (supplierForm && window.SHForm) {
    SHForm.clearOnInput(supplierForm);
    supplierForm.addEventListener('submit', function (e) {
      var ok = SHForm.validate([
        { el: el('supName'), check: function (v) {
          v = (v || '').trim();
          if (!v) return '请填写供应商名称';
          if (v.length > 64) return '供应商名称最多 64 个字';
          return '';
        } },
        { el: el('supContact'), check: function (v) {
          return (v || '').trim().length > 32 ? '联系人最多 32 个字' : '';
        } },
        { el: el('supPhone'), check: function (v) {
          v = (v || '').trim();
          if (!v) return '';
          if (!/^[0-9+\-\s()]{5,32}$/.test(v)) return '联系电话只能含数字、空格与 + - ( )，长度 5-32 位';
          return '';
        } },
        { el: el('supAddress'), check: function (v) {
          return (v || '').trim().length > 128 ? '地址最多 128 个字' : '';
        } }
      ]);
      if (!ok) e.preventDefault();
    });
  }

  /* ---------- 5.2 分类表单 ---------- */
  var categoryForm = el('categoryForm');
  if (categoryForm && window.SHForm) {
    SHForm.clearOnInput(categoryForm);
    categoryForm.addEventListener('submit', function (e) {
      var ok = SHForm.validate([
        { el: el('catName'), check: function (v) {
          v = (v || '').trim();
          if (!v) return '请填写分类名称';
          if (v.length > 32) return '分类名称最多 32 个字';
          return '';
        } },
        { el: el('catRemark'), check: function (v) {
          return (v || '').trim().length > 128 ? '备注说明最多 128 个字' : '';
        } }
      ]);
      if (!ok) e.preventDefault();
    });
  }

  /* ---------- 5.3 新增账号表单 ---------- */
  var accountForm = el('accountForm');
  if (accountForm && window.SHForm) {
    SHForm.clearOnInput(accountForm);
    var accPwd = el('accPwd'), accPwd2 = el('accPwd2'), accPwdHint = el('accPwdHint');
    function onAccPwdInput() { updateMatchHint(accPwd, accPwd2, accPwdHint); }
    if (accPwd) accPwd.addEventListener('input', onAccPwdInput);
    if (accPwd2) accPwd2.addEventListener('input', onAccPwdInput);
    accountForm.addEventListener('submit', function (e) {
      var ok = SHForm.validate([
        { el: el('accName'), check: function (v) {
          v = (v || '').trim();
          if (!v) return '请填写账号';
          if (v.length > 64) return '账号最多 64 个字';
          if (v.indexOf('@') !== -1) return '本地账号不要包含 @（邮箱账号由回问主站统一管理）';
          return '';
        } },
        { el: el('accRole'), check: function (v) {
          return (v === '管理员' || v === '检验员') ? '' : '请选择账号角色';
        } },
        { el: accPwd, check: pwCheck },
        { el: accPwd2, check: function (v) {
          if (!v) return '请再次输入密码';
          return v === accPwd.value ? '' : '两次输入的密码不一致';
        } }
      ]);
      if (!ok) e.preventDefault();
    });
  }

  /* ---------- 5.4 重置密码表单 ---------- */
  var passwordForm = el('passwordForm');
  if (passwordForm && window.SHForm) {
    SHForm.clearOnInput(passwordForm);
    var pwdNew = el('pwdNew'), pwdConfirm = el('pwdConfirm'), pwdHint = el('pwdHint');
    function onPwdInput() { updateMatchHint(pwdNew, pwdConfirm, pwdHint); }
    if (pwdNew) pwdNew.addEventListener('input', onPwdInput);
    if (pwdConfirm) pwdConfirm.addEventListener('input', onPwdInput);
    passwordForm.addEventListener('submit', function (e) {
      var ok = SHForm.validate([
        { el: pwdNew, check: pwCheck },
        { el: pwdConfirm, check: function (v) {
          if (!v) return '请再次输入新密码';
          return v === pwdNew.value ? '' : '两次输入的新密码不一致';
        } }
      ]);
      if (!ok) e.preventDefault();
    });
  }
})();