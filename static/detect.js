/* 食安慧眼 · 检测结果渲染组件（detect.js）
   被"批次检测 / 单图检测 / 样张库"三个页面共用，避免每个页面各写一遍。
   对外暴露 window.SH：
     SH.foodCn(food)                  英文食材名 → 中文
     SH.stateCn(state)                fresh / rotten → 新鲜 / 变质
     SH.analyze(file)                 上传一张图片到 /api/try，返回识别结果
     SH.fileFromUrl(url, name)        把样张图片地址下载成 File 对象
     SH.renderResult(box, data, opts) 把识别结果渲染成一张完整的结果卡

   结果卡的结构（从上到下）：
     顶部：品类标签 + 置信度圆环
     标签页：概览 / 热力图 / [双色] / [特征] / [深挖]
       概览   = 三视图投票 + 鲜腐拔河条 + 12 类概率条
       热力图 = 原图/热力图拖动对比 + 换类别重算热力图
       双色   = 红色变质线索、绿色新鲜线索
       特征   = 最后一层特征通道画廊 + 相似样本
       深挖   = 遮挡测试 + 归因方法对比（点按钮才算） */
(function () {
  const SH = (window.SH = window.SH || {});
  const STATE_CN = { fresh: '新鲜', rotten: '变质' };

  /* ============================================================
     一、小工具函数
     ============================================================ */

  // 把 < > & " ' 转成 HTML 实体：任何要拼进 innerHTML 的文本都要先过这里
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    })[ch]);
  }

  // 英文食材名 → 中文（中英文映射表由页面模板注入到 window.SH_FOOD_CN）
  SH.foodCn = function (food) {
    return (window.SH_FOOD_CN || {})[food] || food;
  };

  // 英文状态 → 中文
  SH.stateCn = function (state) {
    return STATE_CN[state] || state;
  };

  // 类别名（如 tomato_rotten）→ 可读文字（如 "番茄 · 变质"）
  function clsLabel(cls) {
    cls = cls || '';
    const food = cls.split('_')[0];
    const state = cls.endsWith('rotten') ? '变质' : '新鲜';
    return SH.foodCn(food) + ' · ' + state;
  }

  // 生成"原图 / 热力图"左右拖动对比组件：
  // 外层 .cmp4 上的 --cut 变量控制上层图片露出多少，滑杆一动就改这个变量
  function compareHtml(baseUrl, topUrl, topAlt) {
    const alt = topAlt || '热力图';
    return `
      <div class="cmp4" style="--cut:50%">
        <img class="cmp4-base" src="${esc(baseUrl)}" alt="检测原图">
        <div class="cmp4-top"><img src="${esc(topUrl)}" alt="${esc(alt)}"></div>
        <i class="cmp4-line"></i>
        <span class="cmp4-tag left">原图</span><span class="cmp4-tag right">${esc(alt)}</span>
        <input type="range" min="0" max="100" value="50" aria-label="拖动对比原图与模型输出">
      </div>`;
  }

  /* ============================================================
     二、结果卡里每个区块的 HTML 生成函数
     （每个函数只管拼一段 HTML 字符串，互不依赖，方便单独看懂）
     ============================================================ */

  // 区块：三视图 TTA 投票（原图 / 水平翻转 / 放大裁切 各判一次，再取平均）
  function buildViewsSection(data, pRot) {
    if (!data.views || !data.views.length) return '';

    const cards = data.views.map(v => {
      const isRotten = v.state === 'rotten';
      const pct = Math.min(100, Math.max(0, (v.p_rot || 0) * 100)).toFixed(1);
      return `
        <div class="lab-view">
          <div class="lab-view-top"><span>${esc(v.name)}</span><em class="${isRotten ? 'bad' : 'ok'}">${isRotten ? '变质' : '新鲜'}</em></div>
          <div class="lab-view-state">${esc(clsLabel(v.label))}</div>
          <div class="lab-view-bar"><i style="width:${pct}%"></i></div>
          <div class="lab-view-p">变质概率 ${pct}%</div>
        </div>`;
    }).join('');

    return `
      <div class="lab-sec">
        <div class="lab-sec-head"><b>三视图 TTA 投票</b><span>原图 · 水平翻转 · 放大裁切</span></div>
        <div class="lab-views">${cards}</div>
        <div class="lab-views-sum"><span class="lab-arrow"></span><span>三视图取平均 → 最终变质概率 <b>${(pRot * 100).toFixed(1)}%</b></span></div>
      </div>`;
  }

  // 区块：鲜腐拔河条（左绿 = 新鲜组概率之和，右红 = 变质组概率之和，竖线是 0.40 判定线）
  function buildTugSection(pFresh, pRot) {
    const freshPct = (pFresh * 100).toFixed(2);
    const rotPct = (pRot * 100).toFixed(2);
    return `
      <div class="lab-tug-wrap">
        <div class="lab-tug" title="左绿=新鲜组概率，右红=变质组概率；中间是 p_rot=0.40 的判定线">
          <div class="lab-tug-fresh" style="width:${freshPct}%">${pFresh >= 0.18 ? '新鲜 ' + (pFresh * 100).toFixed(1) + '%' : ''}</div>
          <div class="lab-tug-rot" style="width:${rotPct}%">${pRot >= 0.18 ? (pRot * 100).toFixed(1) + '% 变质' : ''}</div>
          <i class="lab-tug-mark"></i>
        </div>
        <div class="lab-tug-legend"><span>新鲜组 <b>${(pFresh * 100).toFixed(1)}%</b></span><span>变质组 <b>${(pRot * 100).toFixed(1)}%</b></span></div>
      </div>`;
  }

  // 区块：12 类概率条（按概率从高到低排；没有完整概率时最多显示 6 条）
  function buildProbabilityBars(data) {
    const hasAll = !!(data.all_probs && data.all_probs.length);
    let list = (hasAll ? data.all_probs : (data.probs || [])).slice();
    list.sort((a, b) => b.p - a.p);
    if (!hasAll) list = list.slice(0, 6);

    const bars = list.map((it, i) => {
      const cls = it.class || '';
      const tone = cls.endsWith('rotten') ? 'bad' : 'ok';
      const isTop = cls === data.label ? ' is-pred' : '';   // 模型最终选中的类别高亮
      const hiddenByDefault = i >= 6 ? ' lab-more' : '';    // 第 7 条起默认折叠
      return `
        <div class="bar4 ${tone}${isTop}${hiddenByDefault}">
          <span>${esc(clsLabel(cls))}</span>
          <div class="track"><i style="width:${(it.p * 100).toFixed(2)}%"></i></div>
          <b>${(it.p * 100).toFixed(1)}%</b>
        </div>`;
    }).join('');

    const expandBtn = hasAll && list.length > 6
      ? '<button type="button" class="lab-expand" data-role="expand-bars">展开全部 12 类 ↓</button>'
      : '';

    return { bars, expandBtn };
  }

  // 区块：模型关注区域（Grad-CAM 原图对比 + "换一个类别看热力图"下拉框）
  function buildCamSection(data) {
    const compare = data.cam_url
      ? compareHtml(data.image_url, data.cam_url, '热力图') +
        '<p class="cmp4-hint">左右拖动滑杆，对比原图和模型关注的位置</p>'
      : `<div class="cmp4 single"><img src="${esc(data.image_url)}" alt="检测原图"></div>`;

    // 只有同时具备热力图和类别列表时，才提供"换类别重算"
    let tools = '';
    if (data.cam_url && data.classes && data.classes.length) {
      const currentIndex = data.cam_meta && typeof data.cam_meta.index === 'number'
        ? data.cam_meta.index
        : data.classes.indexOf(data.label);
      const options = data.classes.map((c, i) =>
        `<option value="${i}"${i === currentIndex ? ' selected' : ''}>${esc(clsLabel(c))}</option>`
      ).join('');
      tools = `
        <div class="lab-cam-tools"><span class="lab-cam-label">换一个类别看热力图</span>
          <select class="lab-select" data-role="cam-class" aria-label="换一个类别看热力图">${options}</select>
          <span data-role="cam-class-note"></span>
        </div>`;
    }

    return `<div class="res4-label"><b>模型关注区域</b><span>Grad-CAM</span></div>${compare}${tools}`;
  }

  // 区块：鲜腐双色证据图（红 = 变质线索，绿 = 新鲜线索）
  function buildDualSection(data) {
    if (!data.cam_dual || !data.cam_dual.url) return '';
    return `
      <div class="res4-label"><b>鲜腐双色证据图</b><span>红 = 变质线索 · 绿 = 新鲜线索</span></div>
      ${compareHtml(data.image_url, data.cam_dual.url, '双色热力图')}
      <div class="lab-dual-legend">
        <span><i class="lab-dot rot"></i>红 · 偏向「${esc(clsLabel(data.cam_dual.rot))}」</span>
        <span><i class="lab-dot fresh"></i>绿 · 偏向「${esc(clsLabel(data.cam_dual.fresh))}」</span>
      </div>
      <p class="cmp4-hint">越红越像变质，越绿越像新鲜；灰暗处说明两种倾向都不明显</p>`;
  }

  // 区块：特征通道画廊 + 相似样本
  function buildFeatureSection(data) {
    let html = '';

    // 1) 最后一层卷积的 16 个通道特征图拼成一张图
    const g = data.feature_gallery;
    if (g && g.url) {
      html += `
        <div class="res4-label"><b>最后一层特征图</b><span>576 个通道里的 ${(g.channels || []).length || 16} 个</span></div>
        <div class="lab-gallery-wrap">
          <img class="lab-gallery-img" src="${esc(g.url)}" alt="最后一层卷积特征通道画廊" loading="lazy">
          <div class="lab-gallery-copy">模型最后一层卷积输出 <b>${esc(g.total || 576)} × 7 × 7</b> 的特征图，每个小格是一个通道对画面的响应。这里按空间方差挑出激活最有纹理特征的 16 个通道：同一张图，不同通道各自“盯着”颜色、边缘、霉斑等不同线索。</div>
        </div>`;
    }

    // 2) 测试集里特征最像的几张图
    if (data.neighbors && data.neighbors.length) {
      const cards = data.neighbors.map(n => `
        <figure class="lab-neighbor">
          <img src="${esc(n.url)}" alt="相似样本" loading="lazy">
          <figcaption><b>相似度 ${((n.sim || 0) * 100).toFixed(1)}%</b>${esc(clsLabel(n.cls))}</figcaption>
        </figure>`).join('');
      html += `
        <div class="res4-label"><b>相似样本</b><span>测试集 446 张里特征最像的 ${data.neighbors.length} 张</span></div>
        <div class="lab-neighbors">${cards}</div>`;
    }

    return html;
  }

  // 区块：进一步验证（遮挡测试 + 归因方法对比），只有算过热力图才出现
  function buildToolsSection(data) {
    if (!data.cam_url) return '';
    return `
      <div class="lab-sec lab-deep">
        <div class="lab-sec-head"><b>进一步验证</b><span>按需计算 · 点按钮才开始</span></div>
        <p class="lab-deep-lead">热力图说明模型在看哪里。下面两步再确认：挡住关键区域，它还认不认？换一种归因方法，它盯的还是同一处吗？</p>
        <div class="lab-tools">
          <section class="lab-tool">
            <div class="lab-tool-top">
              <div class="lab-tool-title"><span class="lab-tool-tag">遮挡测试 · 7 × 7</span><h4>遮住一块，看模型还认不认</h4></div>
              <button type="button" class="lab-btn primary" data-act="occl">运行遮挡测试</button>
            </div>
            <p>把画面切成 7 × 7 网格，每次用灰色盖住一格再重新判断。遮住哪一格后置信度掉得最多，就说明模型最依赖那里的画面。</p>
            <div class="lab-out" data-role="occl-out"></div>
          </section>
          <section class="lab-tool">
            <div class="lab-tool-top">
              <div class="lab-tool-title"><span class="lab-tool-tag">归因对比</span><h4>换几种方法，看它在盯哪</h4></div>
              <button type="button" class="lab-btn line" data-act="cmp">对比归因方法</button>
            </div>
            <p>同一次判断，用不同归因方法各画一张热力图。几张图都指向同一块区域，说明模型确实在看食物本身；如果各有各的重点，就要留意背景或算法偏差。</p>
            <div class="lab-out" data-role="cmp-out"></div>
          </section>
        </div>
      </div>`;
  }

  /* ============================================================
     三、事件绑定：结果卡插入页面后，再给里面的按钮/滑杆接上交互
     ============================================================ */

  // 标签页切换：点击切换 + 键盘左右方向键也能切换
  function bindTabs(box) {
    const tabs = Array.from(box.querySelectorAll('.lab-tab'));

    tabs.forEach((btn, idx) => {
      btn.addEventListener('click', () => {
        const key = btn.getAttribute('data-tab');
        tabs.forEach(t => {
          const active = t === btn;
          t.classList.toggle('on', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        box.querySelectorAll('.lab-panel').forEach(pane => {
          pane.hidden = pane.getAttribute('data-pane') !== key;
        });
      });
      btn.addEventListener('keydown', e => {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        e.preventDefault();
        const offset = e.key === 'ArrowRight' ? 1 : -1;
        const next = tabs[(idx + offset + tabs.length) % tabs.length];
        next.focus();
        next.click();
      });
    });
  }

  // 置信度圆环：用 stroke-dashoffset 从满圈动画到对应百分比
  function animateRing(box, pct) {
    const ring = box.querySelector('.ring4 .r-fg');
    if (!ring) return;
    const circumference = 2 * Math.PI * 26;   // 半径 26 的圆周长 ≈ 163.36
    ring.style.strokeDasharray = circumference.toFixed(1);
    ring.style.strokeDashoffset = circumference.toFixed(1);
    requestAnimationFrame(() => requestAnimationFrame(() => {
      ring.style.transition = 'stroke-dashoffset 1.05s cubic-bezier(.16,1,.3,1)';
      ring.style.strokeDashoffset = (circumference * (1 - pct / 100)).toFixed(1);
    }));
  }

  // 所有"原图 / 热力图"对比滑杆：拖动时改 --cut 变量
  function bindCompareSliders(box) {
    box.querySelectorAll('.cmp4').forEach(cmp => {
      const input = cmp.querySelector('input');
      if (!input) return;
      const apply = () => cmp.style.setProperty('--cut', input.value + '%');
      input.addEventListener('input', apply);
      apply();
    });
  }

  // "展开全部 12 类"按钮
  function bindExpandButton(box) {
    const btn = box.querySelector('[data-role="expand-bars"]');
    if (!btn) return;
    const barWrap = box.querySelector('.lab-allbars');
    btn.addEventListener('click', () => {
      const expanded = barWrap.classList.toggle('expanded');
      btn.textContent = expanded ? '收起 12 类 ↑' : '展开全部 12 类 ↓';
    });
  }

  // "换一个类别看热力图"下拉框：选完发请求重算，把新图换上去
  function bindCamClassSwitch(box, data) {
    const select = box.querySelector('[data-role="cam-class"]');
    if (!select) return;

    select.addEventListener('change', async () => {
      const classIndex = parseInt(select.value, 10);
      const note = box.querySelector('[data-role="cam-class-note"]');
      const img = box.querySelector('.cmp4 .cmp4-top img');
      if (!img || isNaN(classIndex)) return;

      const chosenLabel = select.options[select.selectedIndex] ? select.options[select.selectedIndex].text : '';
      if (note) note.innerHTML = '<span class="lab-spin"></span> 正在按「' + esc(chosenLabel) + '」重算…';

      try {
        const res = await fetch('/api/cam', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url, class_index: classIndex })
        }).then(r => r.json());
        if (!res.ok) throw new Error(res.error || '热力图生成失败');

        img.src = res.url;
        img.style.opacity = 0.25;                            // 淡入动画
        requestAnimationFrame(() => { img.style.transition = 'opacity .35s'; img.style.opacity = 1; });
        if (note) note.textContent = '已切换为「' + clsLabel(res.class) + '」';
      } catch (err) {
        if (note) note.textContent = '失败：' + err.message;
      }
    });
  }

  // 深挖工具 1：遮挡测试（7×7 网格逐格遮灰再推理）
  function bindOcclusionTool(box, data) {
    const btn = box.querySelector('[data-act="occl"]');
    const out = box.querySelector('[data-role="occl-out"]');
    if (!btn || !out) return;

    btn.addEventListener('click', async () => {
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="lab-spin"></span> 正在遮挡 49 个位置…';

      try {
        const res = await fetch('/api/occlusion', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url })
        }).then(r => r.json());
        if (!res.ok) throw new Error(res.error || '计算失败');

        // 在 7×7 的下降幅度表里找最大值所在的行列
        const drops = res.drops || [];
        let maxRow = -1, maxCol = -1, maxVal = -Infinity;
        drops.forEach((row, ri) => (row || []).forEach((val, ci) => {
          if (val > maxVal) { maxVal = val; maxRow = ri; maxCol = ci; }
        }));

        const basePct = (res.base_conf || 0) * 100;
        const maxDropPct = Math.max(0, (res.max_drop || 0) * 100);
        const afterPct = Math.max(0, basePct - maxDropPct);
        const position = maxRow >= 0 ? '第 ' + (maxRow + 1) + ' 行 · 第 ' + (maxCol + 1) + ' 列' : '—';

        // 按下降幅度给出通俗结论
        let verdict;
        if (maxDropPct >= 4) verdict = '遮住这一格后置信度明显下降，模型对这块区域依赖较强。';
        else if (maxDropPct >= 1.5) verdict = '遮住这一格后置信度小幅下降，模型会参考这块区域，但不是唯一依据。';
        else verdict = '遮住任意一格的影响都很小，模型更像是综合整张图的线索判断。';

        out.innerHTML = `
          <div class="lab-out-head"><b>遮挡测试结果</b><span>7 × 7 网格 · 逐格遮灰再判断</span></div>
          <div class="lab-deep-grid">
            <figure class="lab-deep-fig">
              <img src="${esc(res.url)}" alt="遮挡敏感度热力图">
              <figcaption><span>影响低</span><i></i><span>影响高</span></figcaption>
            </figure>
            <div class="lab-deep-side">
              <div class="lab-kv"><span>遮挡前置信度</span><b>${basePct.toFixed(1)}%</b></div>
              <div class="lab-kv"><span>遮住最敏感格后</span><b>${afterPct.toFixed(1)}%</b></div>
              <div class="lab-kv"><span>最大下降</span><b class="lab-hot">↓ ${maxDropPct.toFixed(1)} 个百分点</b></div>
              <div class="lab-kv"><span>最敏感格子</span><b>${position}</b></div>
              <p class="lab-verdict">${verdict}</p>
            </div>
          </div>
          <p class="lab-out-foot">遮挡测试按单视角逐格评分，与顶部多视角平均置信度可能相差零点几。</p>`;
      } catch (err) {
        out.innerHTML = '<p class="lab-note">遮挡测试失败：' + esc(err.message) + '</p>';
      } finally {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    });
  }

  // 深挖工具 2：归因方法对比（Grad-CAM / Grad-CAM++ / EigenCAM / ScoreCAM）
  function bindCamCompareTool(box, data) {
    const btn = box.querySelector('[data-act="cmp"]');
    const out = box.querySelector('[data-role="cmp-out"]');
    if (!btn || !out) return;

    const METHOD_DESC = {
      gradcam: '梯度加权 · 最常用的类别热力图',
      gradcampp: '改进权重分配 · 多目标时更稳定',
      eigen: '无梯度主成分 · 抓最显著响应',
      scorecam: '遮挡打分加权 · 更细但更慢'
    };

    btn.addEventListener('click', async () => {
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="lab-spin"></span> 正在对比归因方法…';

      try {
        const res = await fetch('/api/cam_compare', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_url: data.image_url })
        }).then(r => r.json());
        if (!res.ok) throw new Error(res.error || '计算失败');

        const figures = (res.panels || []).map(p => {
          const caption = `<figcaption><b>${esc(p.name)}</b><span>${esc(METHOD_DESC[p.key] || '')}</span></figcaption>`;
          const body = p.url
            ? `<img src="${esc(p.url)}" alt="${esc(p.name)} 归因" loading="lazy">`
            : '<div class="lab-cmp-empty">该方法暂不可用</div>';
          return `<figure class="lab-cmpfig">${body}${caption}</figure>`;
        }).join('');

        const engineText = res.mode === 'torch' ? 'PyTorch 引擎 · 4 种方法' : 'ONNX 引擎 · 2 种方法';
        out.innerHTML = `
          <div class="lab-out-head"><b>归因方法对比</b><span>${engineText}</span></div>
          <div class="lab-cmpgrid">${figures}</div>
          ${res.note ? '<p class="lab-note lab-cmp-note">' + esc(res.note) + '</p>' : ''}`;
      } catch (err) {
        out.innerHTML = '<p class="lab-note">归因对比失败：' + esc(err.message) + '</p>';
      } finally {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    });
  }

  /* ============================================================
     四、对外主入口：SH.renderResult(box, data, opts)
         box  : 结果卡放进哪个容器
         data : /api/try 返回的 JSON
         opts : { meta 顶部小字说明, truth 人工标注(可选), note 底部提示(可选) }
     ============================================================ */
  SH.renderResult = function (box, data, opts) {
    opts = opts || {};

    /* ---- 1. 先整理基础数据 ---- */
    const pct = Math.max(0, Math.min(100, data.confidence * 100));      // 置信度 0~100
    const tone = data.status === '不合格' ? 'bad' : data.status === '待复核' ? 'warn' : 'ok';
    const pRot = typeof data.p_rot === 'number' ? data.p_rot : 0;       // 变质概率
    const pFresh = typeof data.p_fresh === 'number' ? data.p_fresh : Math.max(0, 1 - pRot);

    /* ---- 2. 顶部标题 + "和人工标注是否一致"提示 ---- */
    let truthHtml = '';
    if (opts.truth) {
      const same = opts.truth.cls === data.label;
      truthHtml = `
        <div class="truth-chip ${same ? 'ok' : 'bad'}">
          ${same ? '和人工标注一致' : '和人工标注不一致'}
          <span>标注：${esc(SH.foodCn(opts.truth.food) + ' · ' + SH.stateCn(opts.truth.state))}</span>
        </div>`;
    }

    /* ---- 3. 拼出各个标签页的内容 ---- */
    const bars = buildProbabilityBars(data);

    const overviewHtml =
      buildViewsSection(data, pRot) +
      `<div class="res4-label"><b>鲜腐拔河 · 类别概率</b><span>p_rot = ${pRot.toFixed(2)}</span></div>` +
      buildTugSection(pFresh, pRot) +
      `<div class="bars4 lab-allbars">${bars.bars}</div>` + bars.expandBtn;

    const camHtml = buildCamSection(data);
    const dualHtml = buildDualSection(data);
    const featureHtml = buildFeatureSection(data);
    const toolsHtml = buildToolsSection(data);

    // 标签页按内容有无动态增减：概览、热力图一定有，其余有数据才显示
    const panels = [
      { key: 'overview', name: '概览', html: overviewHtml },
      { key: 'cam', name: '热力图', html: camHtml }
    ];
    if (dualHtml) panels.push({ key: 'dual', name: '双色', html: dualHtml });
    if (featureHtml) panels.push({ key: 'feature', name: '特征', html: featureHtml });
    if (toolsHtml) panels.push({ key: 'deep', name: '深挖', html: toolsHtml });

    const tabButtons = panels.map((p, i) =>
      `<button type="button" role="tab" class="lab-tab${i === 0 ? ' on' : ''}" data-tab="${p.key}" aria-selected="${i === 0}">${esc(p.name)}</button>`
    ).join('');

    const tabPanes = panels.map((p, i) =>
      `<div class="lab-panel" role="tabpanel" data-pane="${p.key}"${i === 0 ? '' : ' hidden'}>${p.html}</div>`
    ).join('');

    /* ---- 4. 一次性写入容器 ---- */
    box.innerHTML = `
      <div class="res4">
        <div class="res4-head">
          <div class="res4-title">
            <span class="v3-badge ${tone}">${esc(SH.foodCn(data.food) + ' · ' + SH.stateCn(data.state))}</span>
            ${opts.meta ? '<p class="res4-sub">' + esc(opts.meta) + '</p>' : ''}
          </div>
          <div class="ring4 ${tone}">
            <svg viewBox="0 0 64 64" aria-hidden="true"><circle class="r-bg" cx="32" cy="32" r="26"/><circle class="r-fg" cx="32" cy="32" r="26"/></svg>
            <b>${pct.toFixed(1)}<small>%</small></b>
          </div>
        </div>
        ${truthHtml}
        <div class="lab-tabs" role="tablist" aria-label="检测结果分区">${tabButtons}</div>
        <div class="lab-panes">${tabPanes}</div>
        ${opts.note ? '<p class="res4-note">' + esc(opts.note) + '</p>' : ''}
      </div>`;

    /* ---- 5. 给刚写进去的 DOM 接上交互 ---- */
    bindTabs(box);
    animateRing(box, pct);
    bindCompareSliders(box);
    bindExpandButton(box);
    bindCamClassSwitch(box, data);
    bindOcclusionTool(box, data);
    bindCamCompareTool(box, data);
  };

  /* ============================================================
     五、两个小接口：上传检测、把图片地址变成 File
     ============================================================ */

  // 上传一张图片（File / Blob）到 /api/try，返回后端 JSON
  SH.analyze = function (file) {
    const form = new FormData();
    form.append('image', file);
    return fetch('/api/try', { method: 'POST', body: form }).then(r => r.json());
  };

  // 先下载图片地址得到 blob，再包成 File：这样"样张"也能走同一套上传检测流程
  SH.fileFromUrl = function (url, name) {
    return fetch(url, { cache: 'force-cache' })
      .then(r => {
        if (!r.ok) throw new Error('图片加载失败');
        return r.blob();
      })
      .then(blob => new File([blob], name || 'sample.jpg', { type: blob.type || 'image/jpeg' }));
  };
})();