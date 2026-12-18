/* 食安慧眼 · 模型页"可解释性实验室"图表（lab.js）
   只在模型页（model.html）加载，依赖同一页先引入的 echarts.min.js。
   数据来自两个静态 JSON（后端离线算好，前端直接读，不占推理服务）：
     /static/data/eval.json   测试集评估结果：混淆矩阵、各类准确率、训练历史
     /static/data/atlas.json  446 张测试图在特征空间里的二维坐标
   画三张图：
   1. 混淆矩阵热力图（#labCm）   真实类别 × 模型预测，看它把谁认成了谁
   2. 训练回放折线图（#labHist） 点按钮逐轮播放"加载预训练 vs 从零训练"的验证准确率
   3. 特征地图散点图（#labAtlas）每张测试图一个点，可切换着色方式，点击看具体样本 */
(function () {
  if (!window.echarts) return;
  const root = document.getElementById('model-lab');
  if (!root) return;

  /* ---------- 常量：中文名、12 类的固定配色 ---------- */
  const FOOD_CN = { apple: '苹果', banana: '香蕉', tomato: '番茄', potato: '土豆', cucumber: '黄瓜', orange: '橙子' };
  const CLASS_COLORS = {
    apple_fresh: '#8FD14F', apple_rotten: '#B3392E',
    banana_fresh: '#F4D03F', banana_rotten: '#9A7D0A',
    cucumber_fresh: '#2ECC71', cucumber_rotten: '#1E6B3A',
    orange_fresh: '#FFB347', orange_rotten: '#D35400',
    potato_fresh: '#D2B48C', potato_rotten: '#7A5230',
    tomato_fresh: '#FF6B6B', tomato_rotten: '#8E1B1B'
  };
  const INK = '#86868B';                    // 坐标轴文字灰
  const LINE = 'rgba(127,127,127,.22)';     // 坐标轴线

  /* ---------- 小工具 ---------- */

  // 类别英文名（如 apple_fresh）→ "苹果·新鲜"
  function label(cls) {
    cls = cls || '';
    const food = cls.split('_')[0];
    const state = cls.endsWith('rotten') ? '变质' : '新鲜';
    return (FOOD_CN[food] || food) + '·' + state;
  }

  // HTML 转义
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    })[ch]);
  }

  /* ---------- 启动：两个 JSON 并行请求，都到齐后开始画图 ---------- */
  Promise.all([
    fetch('/static/data/eval.json', { cache: 'no-cache' }).then(r => r.json()),
    fetch('/static/data/atlas.json', { cache: 'no-cache' }).then(r => r.json())
  ]).then(([evalData, atlasData]) => init(evalData, atlasData)).catch(err => {
    root.insertAdjacentHTML('beforeend', '<p class="lab-note">图表数据加载失败：' + esc(err.message) + '</p>');
  });

  /* ============================================================
     主初始化：依次画三张图，所有图表实例存进 charts，窗口变化时统一 resize
     ============================================================ */
  function init(ev, atlas) {
    const charts = [];

    drawConfusionMatrix(ev, charts);
    drawTrainingReplay(ev, charts);
    drawFeatureAtlas(atlas, charts);

    window.addEventListener('resize', () => charts.forEach(chart => chart.resize()));
  }

  /* ============================================================
     图 1：混淆矩阵 #labCm
     eval.json 里 matrix[真实行][预测列] = 数量。
     ECharts 的 heatmap 要求数据是 [x(列=预测), y(行=真实), 值]，所以要转一下。
     ============================================================ */
  function drawConfusionMatrix(ev, charts) {
    const el = document.getElementById('labCm');
    if (!el || !ev.matrix) return;

    const classNameCn = ev.classes.map(label);

    // 1) 把二维矩阵拍平成一维坐标点，顺便找最大值给颜色范围用
    const points = [];
    let maxCount = 0;
    ev.matrix.forEach((row, r) => {
      row.forEach((count, c) => {
        points.push([c, r, count]);
        if (count > maxCount) maxCount = count;
      });
    });

    // 2) 图上方的一行小指标
    const metaEl = document.getElementById('labCmMeta');
    if (metaEl) {
      metaEl.innerHTML =
        '<span>测试集 <b>' + ev.total + '</b> 张</span>' +
        '<span>准确率 <b>' + (ev.accuracy * 100).toFixed(2) + '%</b></span>' +
        '<span>宏平均 F1 <b>' + ev.macro_f1.toFixed(4) + '</b></span>' +
        '<span>错例 <b>' + ev.error_count + '</b> 张</span>';
    }

    // 3) 画热力图
    const chart = echarts.init(el);
    chart.setOption({
      animationDuration: 700,
      tooltip: {
        formatter: p => '真实：' + classNameCn[p.value[1]] + '<br>预测：' + classNameCn[p.value[0]] + '<br>数量：<b>' + p.value[2] + '</b> 张'
      },
      grid: { left: 104, right: 74, top: 14, bottom: 92 },
      xAxis: {
        type: 'category', data: classNameCn, name: '模型预测', nameLocation: 'middle', nameGap: 64,
        nameTextStyle: { color: INK, fontSize: 12 },
        axisLabel: { rotate: 42, fontSize: 11, color: INK },
        axisTick: { show: false }, axisLine: { lineStyle: { color: LINE } }
      },
      yAxis: {
        type: 'category', data: classNameCn, name: '真实标注', nameGap: 76,
        nameTextStyle: { color: INK, fontSize: 12 },
        axisLabel: { fontSize: 11, color: INK },
        axisTick: { show: false }, axisLine: { lineStyle: { color: LINE } }
      },
      visualMap: {
        min: 0, max: maxCount, calculable: false, orient: 'vertical', right: 8, top: 'middle',
        itemWidth: 10, itemHeight: 130,
        inRange: { color: ['#F0F6F2', '#A8DBBF', '#2FA36B', '#0B7A43'] },   // 数量越多颜色越深绿
        textStyle: { color: INK, fontSize: 11 }
      },
      series: [{
        type: 'heatmap', data: points,
        label: { show: true, fontSize: 10, color: '#26352D', formatter: p => p.value[2] ? p.value[2] : '' },
        itemStyle: { borderColor: 'rgba(127,127,127,.20)', borderWidth: 1 },
        emphasis: { itemStyle: { borderColor: '#111', borderWidth: 1.2 } }
      }]
    });
    charts.push(chart);
  }

  /* ============================================================
     图 2：训练回放 #labHist
     ev.history.pretrained / ev.history.scratch 各有一串每一轮的 val_acc。
     先算出两条完整曲线；点"回放"后每 0.85 秒多露出一个点，模拟训练过程。
     ============================================================ */
  function drawTrainingReplay(ev, charts) {
    const el = document.getElementById('labHist');
    if (!el || !ev.history || !ev.history.pretrained || !ev.history.pretrained.epochs.length) return;

    const pretrained = ev.history.pretrained.epochs;
    const scratch = ev.history.scratch.epochs;
    const xLabels = pretrained.map(r => '第 ' + r.epoch + ' 轮');
    const pretrainedAcc = pretrained.map(r => +(r.val_acc * 100).toFixed(2));   // 转成百分数
    const scratchAcc = scratch.map(r => +(r.val_acc * 100).toFixed(2));

    const chart = echarts.init(el);
    chart.setOption({
      color: ['#0B7A43', '#B4530E'],
      tooltip: { trigger: 'axis', valueFormatter: v => v == null ? '—' : v + '%' },
      legend: { bottom: 4, data: ['加载预训练', '从零训练'], textStyle: { color: INK }, itemWidth: 18, itemHeight: 8 },
      grid: { left: 58, right: 54, top: 26, bottom: 46 },
      xAxis: {
        type: 'category', boundaryGap: false, data: xLabels,
        axisLabel: { color: INK }, axisLine: { lineStyle: { color: LINE } }, axisTick: { show: false }
      },
      yAxis: {
        type: 'value', min: 0, max: 100,
        axisLabel: { color: INK, formatter: '{value}%' },
        splitLine: { lineStyle: { color: 'rgba(127,127,127,.14)' } }
      },
      series: [
        {
          name: '加载预训练', type: 'line', smooth: true, symbolSize: 8, data: pretrainedAcc,
          lineStyle: { width: 3 }, itemStyle: { color: '#0B7A43' },
          areaStyle: { color: 'rgba(11,122,67,.10)' },
          label: { show: true, position: 'top', fontSize: 11, color: '#0B7A43', formatter: '{c}%' }
        },
        {
          name: '从零训练', type: 'line', smooth: true, symbolSize: 8, data: scratchAcc,
          lineStyle: { width: 3 }, itemStyle: { color: '#B4530E' },
          areaStyle: { color: 'rgba(180,83,14,.08)' },
          label: { show: true, position: 'bottom', fontSize: 11, color: '#B4530E', formatter: '{c}%' }
        }
      ]
    });
    charts.push(chart);

    /* ---- 回放控制 ---- */
    const caption = document.getElementById('labHistCap');
    const playBtn = document.getElementById('labHistPlay');
    let timer = null;
    let step = 0;

    // 只画前 k 轮的数据
    function drawUpTo(k) {
      chart.setOption({
        series: [{ data: pretrainedAcc.slice(0, k) }, { data: scratchAcc.slice(0, k) }]
      });
      if (caption && k > 0) {
        caption.innerHTML = '第 <b>' + pretrained[k - 1].epoch + '</b> 轮 · 加载预训练 <b>' + pretrainedAcc[k - 1].toFixed(2) +
          '%</b> · 从零训练 <b>' + scratchAcc[k - 1].toFixed(2) + '%</b>';
      }
    }

    function play() {
      if (timer) return;                     // 正在回放就别重复点
      step = 0;
      drawUpTo(0);
      if (caption) caption.textContent = '准备开始…';
      if (playBtn) { playBtn.disabled = true; playBtn.textContent = '回放中…'; }

      timer = setInterval(() => {
        step += 1;
        drawUpTo(step);
        if (step >= pretrained.length) {
          clearInterval(timer);
          timer = null;
          if (playBtn) { playBtn.disabled = false; playBtn.textContent = '▶ 再放一次'; }
        }
      }, 850);
    }

    if (playBtn) playBtn.addEventListener('click', play);
  }

  /* ============================================================
     图 3：特征地图 #labAtlas
     atlas.points 里每个点：{ x, y, rel(图片相对路径), cls(真实类别), pred(预测类别), conf, ok }
     两种着色方式：
       "按真实类别" → 每个类别一个颜色（12 个系列）
       "按对错"     → 预测正确绿色小点、预测错误红色大点
     点击任意一个点，右下侧栏 #labAtlasSide 显示那张图的缩略图和详情。
     ============================================================ */
  function drawFeatureAtlas(atlas, charts) {
    const el = document.getElementById('labAtlas');
    if (!el || !atlas || !atlas.points) return;

    const points = atlas.points;
    const sidePanel = document.getElementById('labAtlasSide');
    const chart = echarts.init(el);
    charts.push(chart);

    // 把原始点包装成 ECharts 认识的格式：value 给坐标，point 带着原始数据方便提示框使用
    const toData = pt => ({ value: [pt.x, pt.y], point: pt });

    // 鼠标悬停时的提示框（缩略图 + 真实/预测/置信度/对错）
    function tooltipHtml(p) {
      const pt = p.data && p.data.point;
      if (!pt) return '';
      return '<div style="font:12px/1.55 sans-serif;max-width:240px">' +
        '<img src="/static/' + esc(pt.rel) + '" style="width:58px;height:58px;object-fit:cover;border-radius:8px;float:left;margin:0 8px 4px 0">' +
        '<b>' + esc(label(pt.cls)) + '</b><br>预测：' + esc(label(pt.pred)) + '（' + (pt.conf * 100).toFixed(1) + '%）<br>' +
        (pt.ok ? '<span style="color:#0B7A43">✓ 预测正确</span>' : '<span style="color:#D93025">✗ 预测错误</span>') +
        '</div><div style="clear:both"></div>';
    }

    // 基础配置：坐标轴只是摆设，不显示刻度
    chart.setOption({
      tooltip: { trigger: 'item', formatter: tooltipHtml, confine: true },
      grid: { left: 20, right: 20, top: 16, bottom: 70 },
      xAxis: { type: 'value', show: false },
      yAxis: { type: 'value', show: false },
      legend: {
        show: true, type: 'scroll', bottom: 0, textStyle: { color: INK, fontSize: 11 },
        pageTextStyle: { color: INK }, pageIconColor: '#0B7A43', pageIconInactiveColor: '#bbb'
      }
    });

    // 按指定方式重新生成系列（用 replaceMerge 整体替换掉旧的 series）
    function renderByMode(mode) {
      let series;
      if (mode === 'true') {
        // 方式一：每个真实类别一个系列，颜色固定
        series = atlas.meta.classes.map(cls => ({
          name: label(cls), type: 'scatter', symbolSize: 8,
          itemStyle: { color: CLASS_COLORS[cls] || '#888', opacity: 0.85 },
          emphasis: { scale: 1.8 },
          data: points.filter(p => p.cls === cls).map(toData)
        }));
      } else {
        // 方式二：只分"预测正确"和"预测错误"两组，错的那种画大一点、醒目一点
        series = [
          {
            name: '预测正确', type: 'scatter', symbolSize: 8,
            itemStyle: { color: '#18A058', opacity: 0.72 }, emphasis: { scale: 1.8 },
            data: points.filter(p => p.ok).map(toData)
          },
          {
            name: '预测错误', type: 'scatter', symbolSize: 15, z: 5,
            itemStyle: { color: '#E5484D', borderColor: '#fff', borderWidth: 1 },
            emphasis: { scale: 1.5 },
            data: points.filter(p => !p.ok).map(toData)
          }
        ];
      }
      chart.setOption({ legend: { data: series.map(s => s.name) }, series: series }, { replaceMerge: ['series'] });
    }

    renderByMode('true');

    // 右上角的切换按钮：[data-atlas-mode="true|error"]
    document.querySelectorAll('[data-atlas-mode]').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-atlas-mode]').forEach(b => b.classList.remove('on'));
        btn.classList.add('on');
        renderByMode(btn.dataset.atlasMode);
      });
    });

    // 点击某个点 → 右侧栏展示这张图片的详情
    chart.on('click', params => {
      const pt = params.data && params.data.point;
      if (!pt || !sidePanel) return;
      sidePanel.innerHTML =
        '<div class="lab-atlas-card"><img src="/static/' + esc(pt.rel) + '" alt="测试图">' +
        '<div><b>真实：' + esc(label(pt.cls)) + '</b>' +
        '<span>预测：' + esc(label(pt.pred)) + '（置信度 ' + (pt.conf * 100).toFixed(1) + '%）</span>' +
        '<span>' + (pt.ok ? '✓ 分类正确' : '✗ 分类错误，被认成了「' + esc(label(pt.pred)) + '」') + '</span></div></div>';
    });
  }
})();