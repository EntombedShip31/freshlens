/* 食安慧眼 · 到货批次页脚本（static/batches.js）
   1. 读取页面内嵌 JSON #batchesData，用 JS 生成全部批次表格行和批次总数
   2. 接管新建批次表单：提交前做字段级校验（批次编码格式、供应商、品类、到货日期），
      不通过时在字段下方显示红字并阻止提交 */
(function () {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /* ---------- 1. 批次表格由 JSON 数据生成 ---------- */
  var dataEl = document.getElementById('batchesData');
  var tbody = document.getElementById('batchesBody');
  if (dataEl && tbody) {
    var D = JSON.parse(dataEl.textContent || '{}');
    var rows = D.rows || [];
    var countEl = document.getElementById('batchesCount');
    if (countEl) countEl.textContent = '共 ' + (D.total != null ? D.total : rows.length) + ' 个批次';

    if (rows.length) {
      tbody.innerHTML = rows.map(function (b) {
        return '<tr>' +
          '<td data-label="批次编码"><b>' + esc(b.code) + '</b></td>' +
          '<td data-label="供应商">' + esc(b.supplier) + '</td>' +
          '<td data-label="品类"><span class="food-pill">' + esc(b.food_cn) + '</span></td>' +
          '<td data-label="到货日期">' + esc(b.arrival_date) + '</td>' +
          '<td data-label="检测记录">' + esc(b.records) + ' 条</td>' +
          '<td data-label="状态分布">' +
            '<span class="badge ok">' + esc(b.ok) + ' 合格</span> ' +
            '<span class="badge bad">' + esc(b.fail) + ' 不合格</span> ' +
            '<span class="badge warn">' + esc(b.pending) + ' 待复核</span>' +
          '</td>' +
          '<td data-label="操作"><a class="mini" href="' + esc(b.use_url) + '">用此批次检测 →</a></td>' +
        '</tr>';
      }).join('');
    } else {
      tbody.innerHTML =
        '<tr><td colspan="7" class="table-empty"><b>还没有到货批次</b>' +
        '<small>在下面创建第一个批次后，就可以上传食材照片了。</small></td></tr>';
    }
  }

  /* ---------- 2. 新建批次表单：前端校验 ---------- */
  var batchForm = document.getElementById('batchForm');
  if (batchForm && window.SHForm) {
    SHForm.clearOnInput(batchForm);
    batchForm.addEventListener('submit', function (e) {
      if (!SHForm.validateBatchForm(batchForm)) e.preventDefault();
    });
  }
})();