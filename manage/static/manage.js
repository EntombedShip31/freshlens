/* 质检档案页面的弹窗交互：新增/编辑供应商、分类，新增账号、重置密码、删除确认。 */
(function () {
  function el(id) { return document.getElementById(id); }
  function open(id) { var m = el(id); if (m) m.classList.add('on'); }
  function fill(map) {
    Object.keys(map).forEach(function (key) {
      var input = el(key);
      if (input) input.value = map[key] || '';
    });
  }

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
      el('supplierDlgTitle').textContent = '新增供应商';
      open('supplierDlg');
    } else if (edit = t.closest('[data-supplier-edit]')) {
      var d = edit.dataset;
      fill({ supId: d.id, supName: d.name, supContact: d.contact, supPhone: d.phone, supAddress: d.address });
      el('supplierDlgTitle').textContent = '编辑供应商';
      open('supplierDlg');
    } else if (t.closest('[data-category-add]')) {
      fill({ catId: '', catName: '', catRemark: '' });
      el('categoryDlgTitle').textContent = '新增分类';
      open('categoryDlg');
    } else if (edit = t.closest('[data-category-edit]')) {
      var c = edit.dataset;
      fill({ catId: c.id, catName: c.name, catRemark: c.remark });
      el('categoryDlgTitle').textContent = '编辑分类';
      open('categoryDlg');
    } else if (t.closest('[data-account-add]')) {
      fill({ accName: '', accRole: '检验员', accPwd: '', accPwd2: '' });
      open('accountDlg');
    } else if (edit = t.closest('[data-account-password]')) {
      var form = el('passwordForm');
      if (form && edit.dataset.action) form.action = edit.dataset.action;
      var text = el('passwordDlgText');
      if (text) text.textContent = '为账号「' + (edit.dataset.name || '') + '」设置新密码，保存后立即生效。';
      fill({ pwdNew: '', pwdConfirm: '' });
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
})();