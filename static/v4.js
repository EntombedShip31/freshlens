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
  function bindTilt(el) {
    if (!fine || reduce || !el || el.dataset.tiltBound) return;
    el.dataset.tiltBound = '1';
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
  }
  window.v4BindTilt = bindTilt;
  document.querySelectorAll('[data-tilt]').forEach(bindTilt);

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
    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var currentStep = -1;

    function setStep(k) {
      if (k === currentStep) return;
      currentStep = k;
      steps.forEach(function (s, i) {
        s.classList.toggle('is-active', i === k);
        s.classList.toggle('is-done', i < k);
        var btn = s.querySelector('.jstep-btn');
        if (btn) btn.setAttribute('aria-expanded', i === k ? 'true' : 'false');
      });
      panels.forEach(function (p, i) {
        p.classList.toggle('is-active', i === k);
        p.classList.toggle('is-before', i < k);
        p.setAttribute('aria-hidden', i === k ? 'false' : 'true');
      });
    }

    function isDesktop() { return window.innerWidth > 900; }
    function headHeight() {
      var top = document.querySelector('.v3-top');
      return top ? top.offsetHeight : 64;
    }
    function trackInfo() {
      var head = headHeight();
      var rect = journey.getBoundingClientRect();
      var travel = Math.max(1, rect.height - window.innerHeight + head);
      return { head: head, top: rect.top, travel: travel };
    }
    function progressStep() {
      if (!isDesktop()) return 0;
      var t = trackInfo();
      var prog = Math.min(0.999999, Math.max(0, (t.head - t.top) / t.travel));
      return Math.min(steps.length - 1, Math.floor(prog * steps.length));
    }

    steps.forEach(function (s, i) {
      var btn = s.querySelector('.jstep-btn');
      if (!btn) return;
      btn.addEventListener('click', function () {
        if (!isDesktop()) return;
        var t = trackInfo();
        var y = window.scrollY + t.top - t.head + t.travel * ((i + 0.5) / steps.length);
        window.scrollTo({ top: Math.max(0, y), behavior: reduceMotion ? 'auto' : 'smooth' });
      });
    });

    var jTick = false;
    function onJScroll() {
      if (jTick) return;
      jTick = true;
      requestAnimationFrame(function () {
        jTick = false;
        setStep(progressStep());
      });
    }
    window.addEventListener('scroll', onJScroll, { passive: true });
    window.addEventListener('resize', onJScroll);
    setStep(progressStep());
  }

  /* ---------- 登录页：水果重力物理 ---------- */
  var stage = document.getElementById('fruitStage');
  if (stage) {
    var fruitEls = Array.prototype.slice.call(stage.querySelectorAll('img[data-fruit]'));
    var hintEl = stage.querySelector('.login-stage-hint');
    if (fruitEls.length) {
      var G = 1950;             // 重力加速度 px/s²
      var REST = 0.48;          // 落地弹性
      var WALL_REST = 0.58;     // 撞墙弹性
      var BODY_REST = 0.38;     // 水果之间碰撞弹性
      var FLOOR_FRICTION = 0.86;
      var bodies = [];
      var SW = 0, SH = 0, floorY = 0;
      var rafG = null, lastT = 0, running = true;

      function measure() {
        SW = stage.clientWidth;
        SH = stage.clientHeight;
        floorY = SH - (SW < 560 ? 18 : 24);
        bodies.forEach(function (b) {
          b.w = b.el.offsetWidth || 90;
          b.h = b.el.offsetHeight || 90;
          // 用等效圆做碰撞：略小于外接框，圆润水果更好看，长条水果不互相弹开太远
          var mn = Math.min(b.w, b.h), mx = Math.max(b.w, b.h);
          b.r = (mn * 0.46 + mx * 0.20);
          b.mass = b.w * b.h;
          b.x = Math.min(Math.max(b.x, b.r + 4), Math.max(b.r + 4, SW - b.r - 4));
          if (b.y > floorY - b.r) b.y = floorY - b.r;
        });
      }

      function drawBody(b) {
        b.el.style.transform = 'translate3d(' + (b.x - b.w / 2).toFixed(2) + 'px,' +
          (b.y - b.h / 2).toFixed(2) + 'px,0) rotate(' + b.ang.toFixed(2) + 'deg)';
      }

      function layoutStatic() {
        // 静态排布：贴近底部一排，避免动画
        var gap = 4;
        var total = bodies.reduce(function (s, b) { return s + b.w * 0.72; }, 0) + gap * (bodies.length - 1);
        var x = Math.max(8, (SW - total) / 2);
        bodies.forEach(function (b) {
          var wv = b.w * 0.72;
          b.x = x + wv / 2;
          b.y = floorY - b.r * 0.82;
          b.ang = (Math.random() - 0.5) * 16;
          b.vx = 0; b.vy = 0; b.va = 0; b.dragging = false;
          x += wv + gap;
          drawBody(b);
        });
      }

      function seedBodies() {
        SW = stage.clientWidth || 560;
        SH = stage.clientHeight || 270;
        floorY = SH - (SW < 560 ? 18 : 24);
        var n = fruitEls.length;
        fruitEls.forEach(function (el, i) {
          var w = el.offsetWidth || 90, h = el.offsetHeight || 90;
          var r = Math.min(w, h) * 0.46 + Math.max(w, h) * 0.20;
          var frac = (i + 0.5) / n;
          var b = {
            el: el,
            x: SW * (0.12 + frac * 0.76) + (Math.random() - 0.5) * SW * 0.06,
            y: -h - 16 - i * Math.min(52, Math.max(26, SH * 0.09)) - Math.random() * 20,
            vx: (Math.random() - 0.5) * 90,
            vy: 80 + Math.random() * 120,
            ang: (Math.random() - 0.5) * 60,
            va: (Math.random() - 0.5) * 120,
            w: w, h: h, r: r, mass: w * h, dragging: false, samples: []
          };
          el.style.opacity = '0';
          bodies.push(b);
        });
        measure();
      }

      function step(dt) {
        var i, j, b;
        // 积分
        for (i = 0; i < bodies.length; i++) {
          b = bodies[i];
          if (b.el.style.opacity === '0') b.el.style.opacity = '1';
          if (b.dragging) continue;
          b.vy += G * dt;
          b.va *= Math.max(0, 1 - 2.2 * dt);       // 空气阻尼，避免一直打转
          b.x += b.vx * dt;
          b.y += b.vy * dt;
          b.ang += b.va * dt;
          // 边界
          if (b.x - b.r < 4) { b.x = 4 + b.r; if (b.vx < 0) { b.vx = -b.vx * WALL_REST; b.va *= 0.8; } }
          if (b.x + b.r > SW - 4) { b.x = SW - 4 - b.r; if (b.vx > 0) { b.vx = -b.vx * WALL_REST; b.va *= 0.8; } }
          var grounded = false;
          if (b.y + b.r > floorY) {
            b.y = floorY - b.r;
            grounded = true;
            if (b.vy > 60) { b.vy = -b.vy * REST; }
            else { b.vy = 0; }
            b.vx *= FLOOR_FRICTION;
            b.va *= 0.78;
            if (Math.abs(b.vx) > 6) b.ang += (b.vx / Math.max(24, b.r)) * dt * 57.3 * 0.85;
            if (Math.abs(b.vx) < 2 && Math.abs(b.vy) < 2) { b.vx = 0; b.va = 0; }
          }
          // 顶部允许自由下落，不设天花板
          if (Math.abs(b.vx) < 1.5 && b.vy === 0) b.vx = 0;
          if (Math.abs(b.vx) < 0.8 && Math.abs(b.va) < 1.2) { b.vx = 0; b.va = 0; }
        }
        // 水果之间碰撞（两轮迭代让堆叠更稳）
        for (var iter = 0; iter < 2; iter++) {
          for (i = 0; i < bodies.length; i++) {
            for (j = i + 1; j < bodies.length; j++) {
              var a = bodies[i], c = bodies[j];
              if (a.dragging && c.dragging) continue;
              var dx = c.x - a.x, dy = c.y - a.y;
              var minD = a.r + c.r;
              var d2 = dx * dx + dy * dy;
              if (d2 >= minD * minD || d2 === 0) continue;
              var d = Math.sqrt(d2);
              var nx = dx / d, ny = dy / d;
              var overlap = (minD - d) * 0.5;
              if (a.dragging) {
                c.x += nx * overlap * 2; c.y += ny * overlap * 2;
                c.vx = Math.max(c.vx, a.vx * 0.6); c.vy += 40;
                continue;
              }
              if (c.dragging) {
                a.x -= nx * overlap * 2; a.y -= ny * overlap * 2;
                a.vx = Math.min(a.vx, c.vx * 0.6); a.vy += 40;
                continue;
              }
              var ima = 1 / a.mass, imc = 1 / c.mass, sumI = ima + imc;
              a.x -= nx * overlap * 2 * (ima / sumI);
              a.y -= ny * overlap * 2 * (ima / sumI);
              c.x += nx * overlap * 2 * (imc / sumI);
              c.y += ny * overlap * 2 * (imc / sumI);
              var rvx = c.vx - a.vx, rvy = c.vy - a.vy;
              var vn = rvx * nx + rvy * ny;
              if (vn < 0) {
                var e = vn < -90 ? BODY_REST : 0;   // 轻贴时不再反弹，避免堆叠抖动
                var jimp = -(1 + e) * vn / sumI;
                a.vx -= jimp * ima * nx; a.vy -= jimp * ima * ny;
                c.vx += jimp * imc * nx; c.vy += jimp * imc * ny;
                var vt = rvx * (-ny) + rvy * nx;
                a.va -= vt * 0.004; c.va += vt * 0.004;
              }
            }
          }
        }
      }

      function frameG(t) {
        if (!running) { rafG = null; return; }
        // 用真实时间推进，并按 60Hz 拆成小步：掉帧时物理也不会变慢
        var elapsed = Math.min(0.2, Math.max(0.001, (t - lastT) / 1000));
        lastT = t;
        var steps = Math.min(8, Math.ceil(elapsed / 0.0167));
        var sub = elapsed / steps;
        for (var s = 0; s < steps; s++) step(sub);
        for (var i = 0; i < bodies.length; i++) drawBody(bodies[i]);
        rafG = requestAnimationFrame(frameG);
      }
      function startLoop() {
        if (reduce || rafG) return;
        lastT = performance.now();
        rafG = requestAnimationFrame(frameG);
      }
      function stopLoop() {
        running = false;
        if (rafG) { cancelAnimationFrame(rafG); rafG = null; }
      }

      seedBodies();
      if (reduce) {
        layoutStatic();
        bodies.forEach(function (b) { b.el.style.opacity = '1'; });
        measure();
      } else {
        measure();
        startLoop();
      }

      // 拖拽与投掷
      bodies.forEach(function (b) {
        var el = b.el;
        var pointerId = null, offX = 0, offY = 0;
        function stagePoint(e) {
          var r = stage.getBoundingClientRect();
          return { x: e.clientX - r.left, y: e.clientY - r.top };
        }
        el.addEventListener('pointerdown', function (e) {
          if (e.button != null && e.button !== 0) return;
          e.preventDefault();
          pointerId = e.pointerId;
          try { el.setPointerCapture(pointerId); } catch (err) {}
          var p = stagePoint(e);
          b.dragging = true;
          b.vx = 0; b.vy = 0; b.va = 0;
          offX = b.x - p.x; offY = b.y - p.y;
          b.samples = [{ t: performance.now(), x: p.x, y: p.y }];
          el.classList.add('dragging');
          if (hintEl) hintEl.style.opacity = '0';
          if (!reduce && !rafG) { running = true; startLoop(); }
        });
        el.addEventListener('pointermove', function (e) {
          if (pointerId !== e.pointerId || !b.dragging) return;
          e.preventDefault();
          var p = stagePoint(e);
          b.x = Math.min(Math.max(p.x + offX, b.r * 0.7), Math.max(b.r * 0.7, SW - b.r * 0.7));
          b.y = Math.min(Math.max(p.y + offY, b.h * 0.34), floorY - b.r * 0.6);
          var now = performance.now();
          b.samples.push({ t: now, x: p.x, y: p.y });
          while (b.samples.length > 6 && now - b.samples[0].t > 120) b.samples.shift();
          drawBody(b);
        });
        function endDrag(e) {
          if (pointerId !== e.pointerId || !b.dragging) return;
          var now = performance.now();
          b.samples.push({ t: now, x: b.x - offX, y: b.y - offY });
          var s0 = b.samples[0], s1 = b.samples[b.samples.length - 1];
          var dts = Math.max(0.016, (s1.t - s0.t) / 1000);
          if (now - s1.t > 90) { b.vx = 0; b.vy = 0; }
          else {
            b.vx = Math.max(-1500, Math.min(1500, (s1.x - s0.x) / dts));
            b.vy = Math.max(-1500, Math.min(1500, (s1.y - s0.y) / dts));
          }
          b.va = b.vx * 0.18;
          b.dragging = false;
          b.samples = [];
          pointerId = null;
          el.classList.remove('dragging');
        }
        el.addEventListener('pointerup', endDrag);
        el.addEventListener('pointercancel', endDrag);
      });

      var rzT = null;
      window.addEventListener('resize', function () {
        clearTimeout(rzT);
        rzT = setTimeout(function () {
          measure();
          if (reduce) layoutStatic();
          bodies.forEach(drawBody);
        }, 120);
      });
      document.addEventListener('visibilitychange', function () {
        if (reduce) return;
        if (document.hidden) { stopLoop(); }
        else if (!rafG) { running = true; startLoop(); }
      });
    }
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