/* 食安慧眼 · 单图检测结果渲染：统一给 批次检测 / 单图检测 / 样张库 三个页面用 */
(function () {
  var SH = window.SH = window.SH || {};
  var STATE = { fresh: '新鲜', rotten: '变质' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  SH.foodCn = function (food) {
    var map = window.SH_FOOD_CN || {};
    return map[food] || food;
  };

  SH.stateCn = function (state) {
    return STATE[state] || state;
  };

  /* 把 /api/try 的返回渲染成一张结果卡 */
  SH.renderResult = function (box, data, opts) {
    opts = opts || {};
    var food = SH.foodCn(data.food);
    var st = SH.stateCn(data.state);
    var pct = Math.max(0, Math.min(100, data.confidence * 100));
    var tone = data.status === '不合格' ? 'bad' : data.status === '待复核' ? 'warn' : 'ok';

    var probs = (data.probs || []).slice().sort(function (a, b) { return b.p - a.p; }).slice(0, 6);
    var bars = probs.map(function (it) {
      var cls = it.class || '';
      var f = SH.foodCn(cls.split('_')[0]);
      var s = cls.slice(-6) === 'rotten' ? '变质' : '新鲜';
      var t = cls.slice(-6) === 'rotten' ? 'bad' : 'ok';
      return '<div class="bar4 ' + t + '"><span>' + esc(f + ' · ' + s) + '</span>' +
        '<div class="track"><i style="width:' + (it.p * 100).toFixed(1) + '%"></i></div>' +
        '<b>' + (it.p * 100).toFixed(1) + '%</b></div>';
    }).join('');

    var truth = '';
    if (opts.truth) {
      var same = opts.truth.cls === data.label;
      truth = '<div class="truth-chip ' + (same ? 'ok' : 'bad') + '">' +
        (same ? '和人工标注一致' : '和人工标注不一致') +
        '<span>标注：' + esc(SH.foodCn(opts.truth.food) + ' · ' + SH.stateCn(opts.truth.state)) + '</span></div>';
    }

    var cam = data.cam_url
      ? '<div class="cmp4" style="--cut:50%">' +
          '<img class="cmp4-base" src="' + esc(data.image_url) + '" alt="检测原图">' +
          '<div class="cmp4-top"><img src="' + esc(data.cam_url) + '" alt="Grad-CAM 热力图"></div>' +
          '<i class="cmp4-line"></i>' +
          '<span class="cmp4-tag left">原图</span><span class="cmp4-tag right">热力图</span>' +
          '<input type="range" min="0" max="100" value="50" aria-label="拖动对比原图与热力图">' +
        '</div>' +
        '<p class="cmp4-hint">左右拖动滑杆，对比原图和模型关注的位置</p>'
      : '<div class="cmp4 single"><img src="' + esc(data.image_url) + '" alt="检测原图"></div>';

    box.innerHTML =
      '<div class="res4">' +
        '<div class="res4-head">' +
          '<div class="res4-title"><span class="v3-badge ' + tone + '">' + esc(food + ' · ' + st) + '</span>' +
            (opts.meta ? '<p class="res4-sub">' + esc(opts.meta) + '</p>' : '') + '</div>' +
          '<div class="ring4 ' + tone + '">' +
            '<svg viewBox="0 0 64 64" aria-hidden="true"><circle class="r-bg" cx="32" cy="32" r="26"/><circle class="r-fg" cx="32" cy="32" r="26"/></svg>' +
            '<b>' + pct.toFixed(1) + '<small>%</small></b>' +
          '</div>' +
        '</div>' +
        truth +
        '<div class="res4-label"><b>类别概率</b><span>前 6 项</span></div>' +
        '<div class="bars4">' + bars + '</div>' +
        '<div class="res4-label"><b>模型关注区域</b><span>Grad-CAM</span></div>' +
        cam +
        (opts.note ? '<p class="res4-note">' + esc(opts.note) + '</p>' : '') +
      '</div>';

    // 置信度圆环：从 0 扫到目标值
    var fg = box.querySelector('.ring4 .r-fg');
    if (fg) {
      var L = 2 * Math.PI * 26; // 163.36
      fg.style.strokeDasharray = L.toFixed(1);
      fg.style.strokeDashoffset = L.toFixed(1);
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          fg.style.transition = 'stroke-dashoffset 1.05s cubic-bezier(.16,1,.3,1)';
          fg.style.strokeDashoffset = (L * (1 - pct / 100)).toFixed(1);
        });
      });
    }

    // 原图 / 热力图对比滑杆
    var cmp = box.querySelector('.cmp4');
    if (cmp && cmp.querySelector('input')) {
      var inp = cmp.querySelector('input');
      var set = function () { cmp.style.setProperty('--cut', inp.value + '%'); };
      inp.addEventListener('input', set);
      set();
    }
  };

  /* 发送一张 File / Blob 去 /api/try */
  SH.analyze = function (file) {
    var fd = new FormData();
    fd.append('image', file);
    return fetch('/api/try', { method: 'POST', body: fd }).then(function (r) { return r.json(); });
  };

  /* 从 URL 取图，变成 File 交给 /api/try */
  SH.fileFromUrl = function (url, name) {
    return fetch(url, { cache: 'force-cache' }).then(function (r) {
      if (!r.ok) throw new Error('图片加载失败');
      return r.blob();
    }).then(function (b) {
      return new File([b], name || 'sample.jpg', { type: b.type || 'image/jpeg' });
    });
  };
})();