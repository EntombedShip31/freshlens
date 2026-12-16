/* 食安慧眼 · v4 全站交互：
   顶部滚动进度、卡片 3D 倾斜、首页 3D 食材转盘、滚动叙事、登录页视差 */
(function () {
  var reduce = false;
  try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
  var fine = false;
  try { fine = window.matchMedia('(pointer: fine)').matches; } catch (e) {}

  /* ---------- 顶部阅读进度 ---------- */
  var bar = document.getElementById('v4Progress');
  if (bar) {
    var ticking = false;
    function paintProgress() {
      var h = document.documentElement.scrollHeight - window.innerHeight;
      var p = h > 0 ? Math.min(1, Math.max(0, window.scrollY / h)) : 0;
      bar.style.transform = 'scaleX(' + p.toFixed(4) + ')';
      ticking = false;
    }
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; requestAnimationFrame(paintProgress); }
    }, { passive: true });
    paintProgress();
  }

  /* ---------- 卡片 3D 倾斜 ---------- */
  if (fine && !reduce) {
    document.querySelectorAll('[data-tilt]').forEach(function (el) {
      var max = parseFloat(el.dataset.tilt) || 7;
      el.addEventListener('pointermove', function (e) {
        var r = el.getBoundingClientRect();
        var px = (e.clientX - r.left) / r.width - 0.5;
        var py = (e.clientY - r.top) / r.height - 0.5;
        el.style.setProperty('--rx', (-py * max).toFixed(2) + 'deg');
        el.style.setProperty('--ry', (px * max).toFixed(2) + 'deg');
        el.style.setProperty('--mx', ((px + 0.5) * 100).toFixed(1) + '%');
        el.style.setProperty('--my', ((py + 0.5) * 100).toFixed(1) + '%');
        el.classList.add('tilting');
      });
      el.addEventListener('pointerleave', function () {
        el.style.setProperty('--rx', '0deg');
        el.style.setProperty('--ry', '0deg');
        el.classList.remove('tilting');
      });
    });
  }

  /* ---------- 首页 3D 食材转盘 ---------- */
  var stall = document.getElementById('stall');
  if (stall) {
    var ring = stall.querySelector('.stall-ring');
    var items = Array.prototype.slice.call(ring.children);
    var n = items.length || 1;
    var step = 360 / n;
    var ry = -18, vel = 0, dragging = false, lastX = 0, idle = 0, active = true, raf = null, lastT = 0;

    function draw() {
      ring.style.setProperty('--ry', ry.toFixed(2) + 'deg');
      for (var i = 0; i < n; i++) {
        var a = (ry + i * step) * Math.PI / 180;
        var c = Math.cos(a);
        items[i].style.opacity = (0.32 + 0.68 * Math.max(0, c)).toFixed(3);
      }
    }
    function frame(t) {
      if (!active) { raf = null; return; }
      var dt = Math.min(40, t - lastT || 16); lastT = t;
      if (!dragging) {
        if (Math.abs(vel) > 0.004) {
          ry += vel * (dt / 16.7);
          vel *= Math.pow(0.93, dt / 16.7);
        } else {
          vel = 0;
          idle += dt;
          if (idle > 1500) ry -= 0.16 * (dt / 16.7);   // 静置后缓慢自转
        }
      }
      draw();
      raf = requestAnimationFrame(frame);
    }
    stall.addEventListener('pointerdown', function (e) {
      dragging = true; lastX = e.clientX; vel = 0; idle = 0;
      stall.classList.add('grabbing');
      try { stall.setPointerCapture(e.pointerId); } catch (err) {}
    });
    stall.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      var dx = e.clientX - lastX; lastX = e.clientX;
      ry += dx * 0.4;
      vel = dx * 0.4 * 0.55;
      idle = 0;
    });
    function release() {
      if (!dragging) return;
      dragging = false; idle = 0;
      stall.classList.remove('grabbing');
    }
    stall.addEventListener('pointerup', release);
    stall.addEventListener('pointercancel', release);

    draw();
    if (!reduce) {
      if ('IntersectionObserver' in window) {
        new IntersectionObserver(function (es) {
          es.forEach(function (en) {
            active = en.isIntersecting;
            if (active && !raf) { lastT = performance.now(); raf = requestAnimationFrame(frame); }
          });
        }, { threshold: 0.02 }).observe(stall);
      } else {
        raf = requestAnimationFrame(frame);
      }
    }
  }

  /* ---------- 首页滚动叙事：四步检测旅程 ---------- */
  var journey = document.getElementById('journey');
  if (journey) {
    var steps = Array.prototype.slice.call(journey.querySelectorAll('.jstep'));
    var panels = Array.prototype.slice.call(journey.querySelectorAll('.jpanel'));
    function setStep(k) {
      steps.forEach(function (s, i) { s.classList.toggle('is-active', i === k); });
      panels.forEach(function (p, i) { p.classList.toggle('is-active', i === k); });
    }
    var jTick = false;
    function onJScroll() {
      if (jTick) return;
      jTick = true;
      requestAnimationFrame(function () {
        jTick = false;
        if (window.innerWidth < 900) return;
        var mid = window.innerHeight * 0.48;
        var best = 0, bestD = 1e9;
        steps.forEach(function (s, i) {
          var r = s.getBoundingClientRect();
          var c = r.top + r.height / 2;
          var d = Math.abs(c - mid);
          if (d < bestD) { bestD = d; best = i; }
        });
        setStep(best);
      });
    }
    window.addEventListener('scroll', onJScroll, { passive: true });
    onJScroll();
  }

  /* ---------- 登录页：鼠标视差 ---------- */
  var scenes = document.querySelectorAll('[data-parallax-scene]');
  if (scenes.length && fine && !reduce) {
    scenes.forEach(function (scene) {
      var layers = scene.querySelectorAll('[data-depth]');
      scene.addEventListener('pointermove', function (e) {
        var r = scene.getBoundingClientRect();
        var px = (e.clientX - r.left) / r.width - 0.5;
        var py = (e.clientY - r.top) / r.height - 0.5;
        layers.forEach(function (l) {
          var d = parseFloat(l.dataset.depth) || 10;
          l.style.transform = 'translate3d(' + (-px * d).toFixed(1) + 'px,' + (-py * d).toFixed(1) + 'px,0)';
        });
      });
      scene.addEventListener('pointerleave', function () {
        layers.forEach(function (l) { l.style.transform = ''; });
      });
    });
  }

  /* ---------- 指标数字滚动（首页 stat4） ---------- */
  var s4 = document.querySelectorAll('.stat4-item b');
  if ('IntersectionObserver' in window && s4.length && !reduce) {
    var io4 = new IntersectionObserver(function (es) {
      es.forEach(function (en) {
        if (!en.isIntersecting) return;
        io4.unobserve(en.target);
        var el = en.target, node = el.firstChild;
        if (!node || node.nodeType !== 3) return;
        var raw = node.nodeValue;
        var m = raw.match(/\d+(?:\.\d+)?/);
        if (!m) return;
        var target = parseFloat(m[0]), dec = (m[0].split('.')[1] || '').length;
        var t0 = performance.now(), done = false;
        function settle() { if (!done) { done = true; node.nodeValue = raw; } }
        function tick(now) {
          if (done) return;
          var p = Math.min(1, Math.max(0, (now - t0) / 900));
          var v = target * (1 - Math.pow(1 - p, 3));
          node.nodeValue = raw.replace(m[0], v.toFixed(dec));
          if (p < 1) requestAnimationFrame(tick); else settle();
        }
        requestAnimationFrame(tick);
        setTimeout(settle, 1500);
      });
    }, { threshold: 0.4 });
    s4.forEach(function (el) { io4.observe(el); });
  }

  /* ---------- 页面入场 ---------- */
  document.body.classList.add('v4-ready');
})();