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

  function clsLabel(cls) {
    cls = cls || '';
    var food = cls.split('_')[0];
    var st = cls.slice(-6) === 'rotten' ? '变质' : '新鲜';
    return SH.foodCn(food) + ' · ' + st;
  }

  function cmpHtml(baseUrl, topUrl, alt) {
    return '<div class="cmp4" style="--cut:50%">' +
      '<img class="cmp4-base" src="' + esc(baseUrl) + '" alt="检测原图">' +
      '<div class="cmp4-top"><img src="' + esc(topUrl) + '" alt="' + esc(alt || '热力图') + '"></div>' +
      '<i class="cmp4-line"></i>' +
      '<span class="cmp4-tag left">原图</span><span class="cmp4-tag right">' + esc(alt || '热力图') + '</span>' +
      '<input type="range" min="0" max="100" value="50" aria-label="拖动对比原图与模型输出">' +
      '</div>';
  }

  /* 把 /api/try 的返回渲染成一张结果卡 */
  SH.renderResult = function (box, data, opts) {
    opts = opts || {};
    var food = SH.foodCn(data.food);
    var st = SH.stateCn(data.state);
    var pct = Math.max(0, Math.min(100, data.confidence * 100));
    var tone = data.status === '不合格' ? 'bad' : data.status === '待复核' ? 'warn' : 'ok';
    var pRot = typeof data.p_rot === 'number' ? data.p_rot : 0;
    var pFresh = typeof data.p_fresh === 'number' ? data.p_fresh : Math.max(0, 1 - pRot);

    /* ---------------- 概率条：有 all_probs 展示全部 12 类 */
    var all = data.all_probs && data.all_probs.length ? data.all_probs.slice() : (data.probs || []).slice();
    all.sort(function (a, b) { return b.p - a.p; });
    if (!data.all_probs) all = all.slice(0, 6);
    var bars = all.map(function (it, i) {
      var cls = it.class || '';
      var t = cls.slice(-6) === 'rotten' ? 'bad' : 'ok';
      var pred = cls === data.label ? ' is-pred' : '';
      var more = i >= 6 ? ' lab-more' : '';
      return '<div class="bar4 ' + t + pred + more + '"><span>' + esc(clsLabel(cls)) + '</span>' +
        '<div class="track"><i style="width:' + (it.p * 100).toFixed(2) + '%"></i></div>' +
        '<b>' + (it.p * 100).toFixed(1) + '%</b></div>';
    }).join('');
    var probHead = data.all_probs && data.all_probs.length > 6
      ? '<button type="button" class="lab-expand" data-role="expand-bars">展开全部 12 类 ↓</button>' : '';

    /* ---------------- 三视图 TTA 投票 */
    var viewsHtml = '';
    if (data.views && data.views.length) {
      var cards = data.views.map(function (v) {
        var bad = v.state === 'rotten';
        var vp = Math.max(0, Math.min(100, (v.p_rot || 0) * 100));
        return '<div class="lab-view">' +
          '<div class="lab-view-top"><span>' + esc(v.name) + '</span><em class="' + (bad ? 'bad' : 'ok') + '">' + (bad ? '变质' : '新鲜') + '</em></div>' +
          '<div class="lab-view-state">' + esc(clsLabel(v.label)) + '</div>' +
          '<div class="lab-view-bar"><i style="width:' + vp.toFixed(1) + '%"></i></div>' +
          '<div class="lab-view-p">变质概率 ' + vp.toFixed(1) + '%</div>' +
          '</div>';
      }).join('');
      viewsHtml = '<div class="lab-sec">' +
        '<div class="lab-sec-head"><b>三视图 TTA 投票</b><span>原图 · 水平翻转 · 放大裁切</span></div>' +
        '<div class="lab-views">' + cards + '</div>' +
        '<div class="lab-views-sum"><span class="lab-arrow"></span><span>三视图取平均 → 最终变质概率 <b>' + (pRot * 100).toFixed(1) + '%</b></span></div>' +
        '</div>';
    }

    /* ---------------- 鲜腐拔河条 */
    var tugHtml = '<div class="lab-tug-wrap">' +
      '<div class="lab-tug" title="左绿=新鲜组概率，右红=变质组概率；中间是 p_rot=0.40 的判定线">' +
        '<div class="lab-tug-fresh" style="width:' + (pFresh * 100).toFixed(2) + '%">' + (pFresh >= 0.18 ? '新鲜 ' + (pFresh * 100).toFixed(1) + '%' : '') + '</div>' +
        '<div class="lab-tug-rot" style="width:' + (pRot * 100).toFixed(2) + '%">' + (pRot >= 0.18 ? (pRot * 100).toFixed(1) + '% 变质' : '') + '</div>' +
        '<i class="lab-tug-mark"></i>' +
      '</div>' +
      '<div class="lab-tug-legend"><span>新鲜组 <b>' + (pFresh * 100).toFixed(1) + '%</b></span><span>变质组 <b>' + (pRot * 100).toFixed(1) + '%</b></span></div>' +
      '</div>';

    var truth = '';
    if (opts.truth) {
      var same = opts.truth.cls === data.label;
      truth = '<div class="truth-chip ' + (same ? 'ok' : 'bad') + '">' +
        (same ? '和人工标注一致' : '和人工标注不一致') +
        '<span>标注：' + esc(SH.foodCn(opts.truth.food) + ' · ' + SH.stateCn(opts.truth.state)) + '</span></div>';
    }

    var cam = data.cam_url
      ? cmpHtml(data.image_url, data.cam_url, '热力图') +
        '<p class="cmp4-hint">左右拖动滑杆，对比原图和模型关注的位置</p>'
      : '<div class="cmp4 single"><img src="' + esc(data.image_url) + '" alt="检测原图"></div>';

    /* ---------------- 换类别看热力图 */
    var camTools = '';
    if (data.cam_url && data.classes && data.classes.length) {
      var cur = data.cam_meta && typeof data.cam_meta.index === 'number' ? data.cam_meta.index : data.classes.indexOf(data.label);
      var optsHtml = data.classes.map(function (c, i) {
        return '<option value="' + i + '"' + (i === cur ? ' selected' : '') + '>' + esc(clsLabel(c)) + '</option>';
      }).join('');
      camTools = '<div class="lab-cam-tools"><span class="lab-cam-label">换一个类别看热力图</span>' +
        '<select class="lab-select" data-role="cam-class" aria-label="换一个类别看热力图">' + optsHtml + '</select>' +
        '<span data-role="cam-class-note"></span></div>';
    }

    /* ---------------- 双色证据图 */
    var dualHtml = '';
    if (data.cam_dual && data.cam_dual.url) {
      dualHtml = '<div class="res4-label"><b>鲜腐双色证据图</b><span>红 = 变质线索 · 绿 = 新鲜线索</span></div>' +
        cmpHtml(data.image_url, data.cam_dual.url, '双色热力图') +
        '<div class="lab-dual-legend">' +
          '<span><i class="lab-dot rot"></i>红 · 偏向「' + esc(clsLabel(data.cam_dual.rot)) + '」</span>' +
          '<span><i class="lab-dot fresh"></i>绿 · 偏向「' + esc(clsLabel(data.cam_dual.fresh)) + '」</span>' +
        '</div>' +
        '<p class="cmp4-hint">越红越像变质，越绿越像新鲜；灰暗处说明两种倾向都不明显</p>';
    }

    /* ---------------- 特征通道画廊 */
    var galleryHtml = '';
    if (data.feature_gallery && data.feature_gallery.url) {
      var g = data.feature_gallery;
      galleryHtml = '<div class="res4-label"><b>最后一层特征图</b><span>576 个通道里的 ' + ((g.channels || []).length || 16) + ' 个</span></div>' +
        '<div class="lab-gallery-wrap">' +
          '<img class="lab-gallery-img" src="' + esc(g.url) + '" alt="最后一层卷积特征通道画廊" loading="lazy">' +
          '<div class="lab-gallery-copy">模型最后一层卷积输出 <b>' + esc(g.total || 576) + ' × 7 × 7</b> 的特征图，每个小格是一个通道对画面的响应。这里按空间方差挑出激活最有纹理特征的 16 个通道：同一张图，不同通道各自“盯着”颜色、边缘、霉斑等不同线索。</div>' +
        '</div>';
    }

    /* ---------------- 相似样本 */
    var nearHtml = '';
    if (data.neighbors && data.neighbors.length) {
      var cards2 = data.neighbors.map(function (n) {
        return '<figure class="lab-neighbor">' +
          '<img src="' + esc(n.url) + '" alt="相似样本" loading="lazy">' +
          '<figcaption><b>相似度 ' + ((n.sim || 0) * 100).toFixed(1) + '%</b>' + esc(clsLabel(n.cls)) + '</figcaption>' +
          '</figure>';
      }).join('');
      nearHtml = '<div class="res4-label"><b>相似样本</b><span>测试集 446 张里特征最像的 ' + data.neighbors.length + ' 张</span></div>' +
        '<div class="lab-neighbors">' + cards2 + '</div>';
    }

    /* ---------------- 深挖工具：遮挡测试 / 归因对比 */
    var toolsHtml = '';
    if (data.cam_url) {
      toolsHtml = '<div class="lab-sec lab-deep">' +
        '<div class="lab-sec-head"><b>进一步验证</b><span>按需计算 · 点按钮才开始</span></div>' +
        '<p class="lab-deep-lead">热力图说明模型在看哪里。下面两步再确认：挡住关键区域，它还认不认？换一种归因方法，它盯的还是同一处吗？</p>' +
        '<div class="lab-tools">' +
          '<section class="lab-tool">' +
            '<div class="lab-tool-top">' +
              '<div class="lab-tool-title"><span class="lab-tool-tag">遮挡测试 · 7 × 7</span><h4>遮住一块，看模型还认不认</h4></div>' +
              '<button type="button" class="lab-btn primary" data-act="occl">运行遮挡测试</button>' +
            '</div>' +
            '<p>把画面切成 7 × 7 网格，每次用灰色盖住一格再重新判断。遮住哪一格后置信度掉得最多，就说明模型最依赖那里的画面。</p>' +
            '<div class="lab-out" data-role="occl-out"></div>' +
          '</section>' +
          '<section class="lab-tool">' +
            '<div class="lab-tool-top">' +
              '<div class="lab-tool-title"><span class="lab-tool-tag">归因对比</span><h4>换几种方法，看它在盯哪</h4></div>' +
              '<button type="button" class="lab-btn line" data-act="cmp">对比归因方法</button>' +
            '</div>' +
            '<p>同一次判断，用不同归因方法各画一张热力图。几张图都指向同一块区域，说明模型确实在看食物本身；如果各有各的重点，就要留意背景或算法偏差。</p>' +
            '<div class="lab-out" data-role="cmp-out"></div>' +
          '</section>' +
        '</div>' +
        '</div>';
    }

    /* ---------------- 标签页：结果拆成 概览 / 热力图 / 特征 / 深挖 */
    var overviewHtml = viewsHtml +
      '<div class="res4-label"><b>鲜腐拔河 · 类别概率</b><span>p_rot = ' + pRot.toFixed(2) + '</span></div>' +
      tugHtml +
      '<div class="bars4 lab-allbars">' + bars + '</div>' + probHead;

    var camPanelHtml = '<div class="res4-label"><b>模型关注区域</b><span>Grad-CAM</span></div>' +
      cam + camTools;

    var featurePanelHtml = galleryHtml + nearHtml;

    var panels = [
      { key: 'overview', name: '概览', html: overviewHtml },
      { key: 'cam', name: '热力图', html: camPanelHtml }
    ];
    if (dualHtml) panels.push({ key: 'dual', name: '双色', html: dualHtml });
    if (galleryHtml || nearHtml) panels.push({ key: 'feature', name: '特征', html: featurePanelHtml });
    if (toolsHtml) panels.push({ key: 'deep', name: '深挖', html: toolsHtml });

    var tabBtns = panels.map(function (p, i) {
      return '<button type="button" role="tab" class="lab-tab' + (i === 0 ? ' on' : '') + '" data-tab="' + p.key + '"' +
        ' aria-selected="' + (i === 0 ? 'true' : 'false') + '">' + esc(p.name) + '</button>';
    }).join('');
    var tabPanes = panels.map(function (p, i) {
      return '<div class="lab-panel" role="tabpanel" data-pane="' + p.key + '"' + (i === 0 ? '' : ' hidden') + '>' + p.html + '</div>';
    }).join('');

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
        '<div class="lab-tabs" role="tablist" aria-label="检测结果分区">' + tabBtns + '</div>' +
        '<div class="lab-panes">' + tabPanes + '</div>' +
        (opts.note ? '<p class="res4-note">' + esc(opts.note) + '</p>' : '') +
      '</div>';

    /* ---------------- 标签页切换 */
    var tabEls = box.querySelectorAll('.lab-tab');
    Array.prototype.forEach.call(tabEls, function (btn, idx) {
      btn.addEventListener('click', function () {
        var key = btn.getAttribute('data-tab');
        Array.prototype.forEach.call(tabEls, function (b) {
          var on = b === btn;
          b.classList.toggle('on', on);
          b.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        Array.prototype.forEach.call(box.querySelectorAll('.lab-panel'), function (pane) {
          pane.hidden = pane.getAttribute('data-pane') !== key;
        });
      });
      btn.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        e.preventDefault();
        var next = tabEls[(idx + (e.key === 'ArrowRight' ? 1 : -1) + tabEls.length) % tabEls.length];
        next.focus();
        next.click();
      });
    });

    /* ---------------- 置信度圆环动画 */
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

    /* ---------------- 原图 / 热力图对比滑杆 */
    Array.prototype.forEach.call(box.querySelectorAll('.cmp4'), function (cmp) {
      var inp = cmp.querySelector('input');
      if (!inp) return;
      var set = function () { cmp.style.setProperty('--cut', inp.value + '%'); };
      inp.addEventListener('input', set);
      set();
    });

    /* ---------------- 展开全部 12 类 */
    var exp = box.querySelector('[data-role="expand-bars"]');
    if (exp) {
      var wrapBars = box.querySelector('.lab-allbars');
      exp.addEventListener('click', function () {
        var on = wrapBars.classList.toggle('expanded');
        exp.textContent = on ? '收起 12 类 ↑' : '展开全部 12 类 ↓';
      });
    }

    /* ---------------- 换类别热力图 */
    var sel = box.querySelector('[data-role="cam-class"]');
    if (sel) {
      sel.addEventListener('change', function () {
        var idx = parseInt(sel.value, 10);
        var note = box.querySelector('[data-role="cam-class-note"]');
        var img = box.querySelector('.cmp4 .cmp4-top img');
        if (!img || isNaN(idx)) return;
        var oldLabel = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : '';
        if (note) note.innerHTML = '<span class="lab-spin"></span> 正在按「' + esc(oldLabel) + '」重算…';
        fetch('/api/cam', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url, class_index: idx })
        }).then(function (r) { return r.json(); }).then(function (res) {
          if (!res.ok) throw new Error(res.error || '热力图生成失败');
          img.src = res.url;
          // 换图动画：淡入一下
          img.style.opacity = 0.25;
          requestAnimationFrame(function () { img.style.transition = 'opacity .35s'; img.style.opacity = 1; });
          if (note) note.textContent = '已切换为「' + clsLabel(res.class) + '」';
        }).catch(function (err) {
          if (note) note.textContent = '失败：' + err.message;
        });
      });
    }

    /* ---------------- 遮挡敏感度 */
    function bindOccl(btn) {
      var out = box.querySelector('[data-role="occl-out"]');
      if (!btn || !out) return;
      btn.addEventListener('click', function () {
        var old = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<span class="lab-spin"></span> 正在遮挡 49 个位置…';
        fetch('/api/occlusion', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url })
        }).then(function (r) { return r.json(); }).then(function (res) {
          if (!res.ok) throw new Error(res.error || '计算失败');
          var drops = res.drops || [];
          var base = (res.base_conf || 0) * 100;
          var md = Math.max(0, (res.max_drop || 0) * 100);
          var after = Math.max(0, base - md);
          var mr = -1, mc = -1, mv = -Infinity;
          drops.forEach(function (row, ri) {
            (row || []).forEach(function (v, ci) {
              if (v > mv) { mv = v; mr = ri; mc = ci; }
            });
          });
          var pos = mr >= 0 ? '第 ' + (mr + 1) + ' 行 · 第 ' + (mc + 1) + ' 列' : '—';
          var verdict = md >= 4
            ? '遮住这一格后置信度明显下降，模型对这块区域依赖较强。'
            : md >= 1.5
              ? '遮住这一格后置信度小幅下降，模型会参考这块区域，但不是唯一依据。'
              : '遮住任意一格的影响都很小，模型更像是综合整张图的线索判断。';
          out.innerHTML = '<div class="lab-out-head"><b>遮挡测试结果</b><span>7 × 7 网格 · 逐格遮灰再判断</span></div>' +
            '<div class="lab-deep-grid">' +
              '<figure class="lab-deep-fig">' +
                '<img src="' + esc(res.url) + '" alt="遮挡敏感度热力图">' +
                '<figcaption><span>影响低</span><i></i><span>影响高</span></figcaption>' +
              '</figure>' +
              '<div class="lab-deep-side">' +
                '<div class="lab-kv"><span>遮挡前置信度</span><b>' + base.toFixed(1) + '%</b></div>' +
                '<div class="lab-kv"><span>遮住最敏感格后</span><b>' + after.toFixed(1) + '%</b></div>' +
                '<div class="lab-kv"><span>最大下降</span><b class="lab-hot">↓ ' + md.toFixed(1) + ' 个百分点</b></div>' +
                '<div class="lab-kv"><span>最敏感格子</span><b>' + pos + '</b></div>' +
                '<p class="lab-verdict">' + verdict + '</p>' +
              '</div>' +
            '</div>' +
            '<p class="lab-out-foot">遮挡测试按单视角逐格评分，与顶部多视角平均置信度可能相差零点几。</p>';
        }).catch(function (err) {
          out.innerHTML = '<p class="lab-note">遮挡测试失败：' + esc(err.message) + '</p>';
        }).finally(function () { btn.disabled = false; btn.innerHTML = old; });
      });
    }

    /* ---------------- 归因方法对比 */
    function bindCmp(btn) {
      var out = box.querySelector('[data-role="cmp-out"]');
      if (!btn || !out) return;
      btn.addEventListener('click', function () {
        var old = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<span class="lab-spin"></span> 正在对比归因方法…';
        fetch('/api/cam_compare', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url })
        }).then(function (r) { return r.json(); }).then(function (res) {
          if (!res.ok) throw new Error(res.error || '计算失败');
          var DESC = {
            gradcam: '梯度加权 · 最常用的类别热力图',
            gradcampp: '改进权重分配 · 多目标时更稳定',
            eigen: '无梯度主成分 · 抓最显著响应',
            scorecam: '遮挡打分加权 · 更细但更慢'
          };
          var figs = (res.panels || []).map(function (p) {
            var cap = '<figcaption><b>' + esc(p.name) + '</b><span>' + esc(DESC[p.key] || '') + '</span></figcaption>';
            if (!p.url) return '<figure class="lab-cmpfig"><div class="lab-cmp-empty">该方法暂不可用</div>' + cap + '</figure>';
            return '<figure class="lab-cmpfig"><img src="' + esc(p.url) + '" alt="' + esc(p.name) + ' 归因" loading="lazy">' + cap + '</figure>';
          }).join('');
          var modeText = res.mode === 'torch' ? 'PyTorch 引擎 · 4 种方法' : 'ONNX 引擎 · 2 种方法';
          out.innerHTML = '<div class="lab-out-head"><b>归因方法对比</b><span>' + modeText + '</span></div>' +
            '<div class="lab-cmpgrid">' + figs + '</div>' +
            (res.note ? '<p class="lab-note lab-cmp-note">' + esc(res.note) + '</p>' : '');
        }).catch(function (err) {
          out.innerHTML = '<p class="lab-note">归因对比失败：' + esc(err.message) + '</p>';
        }).finally(function () { btn.disabled = false; btn.innerHTML = old; });
      });
    }

    bindOccl(box.querySelector('[data-act="occl"]'));
    bindCmp(box.querySelector('[data-act="cmp"]'));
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