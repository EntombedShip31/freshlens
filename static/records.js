/* 食安慧眼 · 检测台账页脚本（static/records.js）
   数据来源：页面内嵌的 JSON 数据块 #recordsData（由后端 records_page 序列化）
   负责：1) 填充四个统计卡   2) 用 DOM 模板生成台账表格行（含人工复核表单）
         3) 生成分页条与表尾统计文字。
   所有来自数据的文本都先经过 esc() 转义，避免特殊字符破坏页面结构。 */
(function () {
  'use strict';

  var dataEl = document.getElementById('recordsData');
  var tbody = document.getElementById('recordsBody');
  if (!dataEl || !tbody) return;

  var D = JSON.parse(dataEl.textContent || '{}');
  var csrfMeta = document.querySelector('meta[name="csrf-token"]');
  var csrf = csrfMeta ? csrfMeta.content : '';

  // HTML 转义：& < > " ' 五个字符
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function setText(id, value) {
    var el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  /* ---------- 1. 顶部四个统计卡 + 表尾文字 ---------- */
  setText('recTotal', D.counts.total);
  setText('recFail', D.counts.fail);
  setText('recPending', D.counts.pending);
  setText('recPageCount', D.rows.length);
  setText('recPageNote', '共 ' + D.counts.total + ' 条 · 每页 ' + D.per_page + ' 条');
  setText('recFootTotal', '共 ' + D.counts.total + ' 条筛选记录 · 每页 ' + D.per_page + ' 条');

  /* ---------- 2. 表格行生成 ---------- */
  function badgeClass(status) {
    return status === '不合格' ? 'bad' : (status === '待复核' ? 'warn' : 'ok');
  }
  function confClass(status) {
    return status === '不合格' ? 'is-bad' : (status === '待复核' ? 'is-warn' : '');
  }

  // 人工复核列：已复核 → 结论 + 撤销按钮；未复核 → 判新鲜 / 判变质两个提交按钮
  function reviewCell(r) {
    if (r.reviewed_label_cn) {
      return '<div class="review-done">' +
        '<span class="reviewed-label">' + esc(r.reviewed_label_cn) + '</span>' +
        '<small>' + esc(r.reviewer) + ' · 已确认</small>' +
        '<form method="post" action="' + esc(r.review_url) + '" class="inline">' +
          '<input type="hidden" name="_csrf" value="' + esc(csrf) + '">' +
          '<input type="hidden" name="action" value="undo">' +
          '<button class="review-undo-btn" type="submit" title="撤销人工复核，恢复模型原始判定">撤销复核</button>' +
        '</form></div>';
    }
    return '<form method="post" action="' + esc(r.review_url) + '" class="inline review-form">' +
      '<input type="hidden" name="_csrf" value="' + esc(csrf) + '">' +
      '<button class="mini" name="reviewed_label" value="' + esc(r.fresh_label) + '" type="submit">判新鲜</button>' +
      '<button class="mini" name="reviewed_label" value="' + esc(r.rotten_label) + '" type="submit">判变质</button>' +
    '</form>';
  }

  function rowHtml(r) {
    return '<tr>' +
      '<td data-label="记录"><span class="record-number">#' + esc(r.id) + '</span>' +
        '<small class="table-time">' + esc(r.created) + '</small></td>' +
      '<td data-label="食材图像"><a class="thumb-link" href="' + esc(r.image_url) + '" target="_blank" rel="noopener">' +
        '<img class="thumb" src="' + esc(r.image_url) + '" alt="' + esc(r.food_cn) + '检测照片" loading="lazy" decoding="async"></a></td>' +
      '<td data-label="批次与供应商"><b>' + esc(r.batch_code) + '</b><small>' + esc(r.supplier) + '</small></td>' +
      '<td data-label="食材"><span class="food-pill">' + esc(r.food_cn) + '</span></td>' +
      '<td data-label="模型判定">' + esc(r.label_cn) + '</td>' +
      '<td data-label="置信度">' +
        '<div class="conf-cell ' + confClass(r.status) + '">' +
          '<span class="conf-track"><i style="width:' + esc(r.confidence_width) + '%"></i></span>' +
          '<b>' + esc(r.confidence_pct) + '<small>%</small></b>' +
        '</div></td>' +
      '<td data-label="状态"><span class="badge ' + badgeClass(r.status) + '">' + esc(r.status) + '</span></td>' +
      '<td data-label="人工复核" class="review-cell">' + reviewCell(r) + '</td>' +
      '<td data-label="时间与经手人"><b>' + esc(r.operator) + '</b><small>' + esc(r.time_short) + '</small></td>' +
    '</tr>';
  }

  if (D.rows && D.rows.length) {
    tbody.innerHTML = D.rows.map(rowHtml).join('');
  } else {
    tbody.innerHTML =
      '<tr><td colspan="9" class="table-empty"><span>⌕</span>' +
      '<b>没有找到符合条件的记录</b>' +
      '<small>试试调整筛选条件，或回到检测页创建一条新记录。</small>' +
      '<a href="/">开始批次检测 →</a></td></tr>';
  }

  /* ---------- 3. 分页条生成 ---------- */
  var pagerEl = document.getElementById('recordsPager');
  if (pagerEl && D.pages > 1) {
    var qs = D.filter_qs ? '&' + D.filter_qs : '';
    function pageHref(n) { return D.page_url + '?page=' + n + qs; }   // 保留当前筛选条件

    var html = '<span class="pager-info">第 ' + D.page + ' / ' + D.pages + ' 页</span><div class="pager-nav">';
    html += D.page > 1
      ? '<a class="pager-btn" href="' + esc(pageHref(D.page - 1)) + '">← 上一页</a>'
      : '<span class="pager-btn is-off">← 上一页</span>';
    (D.pager || []).forEach(function (n) {
      if (n === null || n === undefined) html += '<span class="pager-dots">…</span>';
      else if (n === D.page) html += '<span class="pager-num is-on" aria-current="page">' + n + '</span>';
      else html += '<a class="pager-num" href="' + esc(pageHref(n)) + '">' + n + '</a>';
    });
    html += D.page < D.pages
      ? '<a class="pager-btn" href="' + esc(pageHref(D.page + 1)) + '">下一页 →</a>'
      : '<span class="pager-btn is-off">下一页 →</span>';
    html += '</div>';
    pagerEl.innerHTML = html;
    pagerEl.hidden = false;
  }
})();