/* 食安慧眼 · 模型页实验室图表：混淆矩阵 / 训练回放 / 特征地图（ECharts） */
(function () {
  if (!window.echarts) return;
  var root = document.getElementById('model-lab');
  if (!root) return;

  var FOOD_CN = { apple: '苹果', banana: '香蕉', tomato: '番茄', potato: '土豆', cucumber: '黄瓜', orange: '橙子' };
  var COLORS = {
    apple_fresh: '#8FD14F', apple_rotten: '#B3392E',
    banana_fresh: '#F4D03F', banana_rotten: '#9A7D0A',
    cucumber_fresh: '#2ECC71', cucumber_rotten: '#1E6B3A',
    orange_fresh: '#FFB347', orange_rotten: '#D35400',
    potato_fresh: '#D2B48C', potato_rotten: '#7A5230',
    tomato_fresh: '#FF6B6B', tomato_rotten: '#8E1B1B'
  };
  var INK = '#86868B', LINE = 'rgba(127,127,127,.22)';

  function label(cls) {
    cls = cls || '';
    var food = cls.split('_')[0];
    var st = cls.slice(-6) === 'rotten' ? '变质' : '新鲜';
    return (FOOD_CN[food] || food) + '·' + st;
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  Promise.all([
    fetch('/static/data/eval.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }),
    fetch('/static/data/atlas.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })
  ]).then(function (res) { init(res[0], res[1]); }).catch(function (err) {
    root.insertAdjacentHTML('beforeend', '<p class="lab-note">图表数据加载失败：' + esc(err.message) + '</p>');
  });

  function init(ev, atlas) {
    var charts = [];

    /* ---------------- 1. 混淆矩阵 ---------------- */
    var cmEl = document.getElementById('labCm');
    if (cmEl && ev.matrix) {
      var classes = ev.classes;
      var cn = classes.map(label);
      var flat = [];
      var maxv = 0;
      ev.matrix.forEach(function (row, r) {
        row.forEach(function (v, c) {
          flat.push([c, r, v]);
          if (v > maxv) maxv = v;
        });
      });
      var meta = document.getElementById('labCmMeta');
      if (meta) {
        meta.innerHTML = '<span>测试集 <b>' + ev.total + '</b> 张</span>' +
          '<span>准确率 <b>' + (ev.accuracy * 100).toFixed(2) + '%</b></span>' +
          '<span>宏平均 F1 <b>' + ev.macro_f1.toFixed(4) + '</b></span>' +
          '<span>错例 <b>' + ev.error_count + '</b> 张</span>';
      }
      var cm = echarts.init(cmEl);
      cm.setOption({
        animationDuration: 700,
        tooltip: {
          formatter: function (p) {
            return '真实：' + cn[p.value[1]] + '<br>预测：' + cn[p.value[0]] + '<br>数量：<b>' + p.value[2] + '</b> 张';
          }
        },
        grid: { left: 104, right: 74, top: 14, bottom: 92 },
        xAxis: {
          type: 'category', data: cn, name: '模型预测', nameLocation: 'middle', nameGap: 64,
          nameTextStyle: { color: INK, fontSize: 12 },
          axisLabel: { rotate: 42, fontSize: 11, color: INK },
          axisTick: { show: false }, axisLine: { lineStyle: { color: LINE } }
        },
        yAxis: {
          type: 'category', data: cn, name: '真实标注', nameGap: 76,
          nameTextStyle: { color: INK, fontSize: 12 },
          axisLabel: { fontSize: 11, color: INK },
          axisTick: { show: false }, axisLine: { lineStyle: { color: LINE } }
        },
        visualMap: {
          min: 0, max: maxv, calculable: false, orient: 'vertical', right: 8, top: 'middle',
          itemWidth: 10, itemHeight: 130,
          inRange: { color: ['#F0F6F2', '#A8DBBF', '#2FA36B', '#0B7A43'] },
          textStyle: { color: INK, fontSize: 11 }
        },
        series: [{
          type: 'heatmap', data: flat,
          label: { show: true, fontSize: 10, color: '#26352D', formatter: function (p) { return p.value[2] ? p.value[2] : ''; } },
          itemStyle: { borderColor: 'rgba(127,127,127,.20)', borderWidth: 1 },
          emphasis: { itemStyle: { borderColor: '#111', borderWidth: 1.2 } }
        }]
      });
      charts.push(cm);
    }

    /* ---------------- 2. 训练回放 ---------------- */
    var histEl = document.getElementById('labHist');
    if (histEl && ev.history && ev.history.pretrained && ev.history.pretrained.epochs.length) {
      var p1 = ev.history.pretrained.epochs, p2 = ev.history.scratch.epochs;
      var xs = p1.map(function (r) { return '第 ' + r.epoch + ' 轮'; });
      var y1 = p1.map(function (r) { return +(r.val_acc * 100).toFixed(2); });
      var y2 = p2.map(function (r) { return +(r.val_acc * 100).toFixed(2); });
      var hist = echarts.init(histEl);
      var baseOption = {
        color: ['#0B7A43', '#B4530E'],
        tooltip: { trigger: 'axis', valueFormatter: function (v) { return v == null ? '—' : v + '%'; } },
        legend: { bottom: 4, data: ['加载预训练', '从零训练'], textStyle: { color: INK }, itemWidth: 18, itemHeight: 8 },
        grid: { left: 58, right: 54, top: 26, bottom: 46 },
        xAxis: { type: 'category', boundaryGap: false, data: xs, axisLabel: { color: INK }, axisLine: { lineStyle: { color: LINE } }, axisTick: { show: false } },
        yAxis: {
          type: 'value', min: 0, max: 100,
          axisLabel: { color: INK, formatter: '{value}%' }, splitLine: { lineStyle: { color: 'rgba(127,127,127,.14)' } }
        },
        series: [
          {
            name: '加载预训练', type: 'line', smooth: true, symbolSize: 8, data: y1,
            lineStyle: { width: 3 }, itemStyle: { color: '#0B7A43' },
            areaStyle: { color: 'rgba(11,122,67,.10)' }, label: { show: true, position: 'top', fontSize: 11, color: '#0B7A43', formatter: '{c}%' }
          },
          {
            name: '从零训练', type: 'line', smooth: true, symbolSize: 8, data: y2,
            lineStyle: { width: 3 }, itemStyle: { color: '#B4530E' },
            areaStyle: { color: 'rgba(180,83,14,.08)' }, label: { show: true, position: 'bottom', fontSize: 11, color: '#B4530E', formatter: '{c}%' }
          }
        ]
      };
      hist.setOption(baseOption);
      charts.push(hist);

      var cap = document.getElementById('labHistCap');
      var playBtn = document.getElementById('labHistPlay');
      var timer = null, step = 0;
      function draw(k) {
        hist.setOption({
          series: [
            { data: y1.slice(0, k) },
            { data: y2.slice(0, k) }
          ]
        });
        if (cap && k > 0) {
          cap.innerHTML = '第 <b>' + p1[k - 1].epoch + '</b> 轮 · 加载预训练 <b>' + y1[k - 1].toFixed(2) + '%</b> · 从零训练 <b>' + y2[k - 1].toFixed(2) + '%</b>';
        }
      }
      function play() {
        if (timer) return;
        step = 0;
        draw(0);
        if (cap) cap.textContent = '准备开始…';
        if (playBtn) { playBtn.disabled = true; playBtn.textContent = '回放中…'; }
        timer = setInterval(function () {
          step += 1;
          draw(step);
          if (step >= p1.length) {
            clearInterval(timer); timer = null;
            if (playBtn) { playBtn.disabled = false; playBtn.textContent = '▶ 再放一次'; }
          }
        }, 850);
      }
      if (playBtn) playBtn.addEventListener('click', play);
    }

    /* ---------------- 3. 特征地图 ---------------- */
    var atlasEl = document.getElementById('labAtlas');
    if (atlasEl && atlas && atlas.points) {
      var points = atlas.points;
      var side = document.getElementById('labAtlasSide');
      var chart = echarts.init(atlasEl);
      charts.push(chart);
      function toData(pt) { return { value: [pt.x, pt.y], point: pt }; }
      function tip(p) {
        var pt = p.data && p.data.point;
        if (!pt) return '';
        return '<div style="font:12px/1.55 sans-serif;max-width:240px">' +
          '<img src="/static/' + esc(pt.rel) + '" style="width:58px;height:58px;object-fit:cover;border-radius:8px;float:left;margin:0 8px 4px 0">' +
          '<b>' + esc(label(pt.cls)) + '</b><br>预测：' + esc(label(pt.pred)) + '（' + (pt.conf * 100).toFixed(1) + '%）<br>' +
          (pt.ok ? '<span style="color:#0B7A43">✓ 预测正确</span>' : '<span style="color:#D93025">✗ 预测错误</span>') +
          '</div><div style="clear:both"></div>';
      }
      var base = {
        tooltip: { trigger: 'item', formatter: tip, confine: true },
        grid: { left: 20, right: 20, top: 16, bottom: 70 },
        xAxis: { type: 'value', show: false },
        yAxis: { type: 'value', show: false },
        legend: { show: true, type: 'scroll', bottom: 0, textStyle: { color: INK, fontSize: 11 }, pageTextStyle: { color: INK }, pageIconColor: '#0B7A43', pageIconInactiveColor: '#bbb' }
      };
      chart.setOption(base);
      function renderAtlas(mode) {
        var series;
        if (mode === 'true') {
          var classes = atlas.meta.classes;
          series = classes.map(function (c) {
            return {
              name: label(c), type: 'scatter', symbolSize: 8,
              itemStyle: { color: COLORS[c] || '#888', opacity: 0.85 },
              emphasis: { scale: 1.8 }, data: points.filter(function (p) { return p.cls === c; }).map(toData)
            };
          });
        } else {
          series = [
            {
              name: '预测正确', type: 'scatter', symbolSize: 8,
              itemStyle: { color: '#18A058', opacity: 0.72 }, emphasis: { scale: 1.8 },
              data: points.filter(function (p) { return p.ok; }).map(toData)
            },
            {
              name: '预测错误', type: 'scatter', symbolSize: 15, z: 5,
              itemStyle: { color: '#E5484D', borderColor: '#fff', borderWidth: 1 },
              emphasis: { scale: 1.5 },
              data: points.filter(function (p) { return !p.ok; }).map(toData)
            }
          ];
        }
        chart.setOption({ legend: { data: series.map(function (s) { return s.name; }) }, series: series }, { replaceMerge: ['series'] });
      }
      renderAtlas('true');
      Array.prototype.forEach.call(document.querySelectorAll('[data-atlas-mode]'), function (btn) {
        btn.addEventListener('click', function () {
          Array.prototype.forEach.call(document.querySelectorAll('[data-atlas-mode]'), function (b) { b.classList.remove('on'); });
          btn.classList.add('on');
          renderAtlas(btn.dataset.atlasMode);
        });
      });
      chart.on('click', function (params) {
        var pt = params.data && params.data.point;
        if (!pt || !side) return;
        side.innerHTML = '<div class="lab-atlas-card"><img src="/static/' + esc(pt.rel) + '" alt="测试图">' +
          '<div><b>真实：' + esc(label(pt.cls)) + '</b>' +
          '<span>预测：' + esc(label(pt.pred)) + '（置信度 ' + (pt.conf * 100).toFixed(1) + '%）</span>' +
          '<span>' + (pt.ok ? '✓ 分类正确' : '✗ 分类错误，被认成了「' + esc(label(pt.pred)) + '」') + '</span></div></div>';
      });
    }

    window.addEventListener('resize', function () { charts.forEach(function (c) { c.resize(); }); });
  }
})();