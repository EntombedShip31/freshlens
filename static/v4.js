/* 食安慧眼 · 页面动效脚本（v4.js）
   每个页面底部都会加载，负责这些"让页面活起来"的效果：
   1. 顶部阅读进度条
   2. 卡片 3D 倾斜（跟随鼠标）
   3. 首页 3D 食材转盘（可拖动）
   4. 首页"四步检测旅程"滚动叙事
   5. 登录页水果掉落小物理场景（可拖拽、可甩出）
   6. 首页大数字滚动
   7. 给 <body> 加 v4-ready 类，触发入场过渡
   如果系统开启了"减少动态效果"，会跳过所有动画只保留静态画面。 */
(function () {
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;

  /* ============================================================
     一、顶部阅读进度条（#v4Progress）
     进度 = 已滚动距离 ÷ 可滚动总距离，把 0~1 写进 transform: scaleX()。
     scroll 事件很频繁，用 requestAnimationFrame 合并成每帧最多算一次。
     ============================================================ */
  const progressBar = document.getElementById('v4Progress');
  if (progressBar) {
    let ticking = false;

    function paintProgress() {
      const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
      const percent = maxScroll > 0 ? Math.min(1, Math.max(0, window.scrollY / maxScroll)) : 0;
      progressBar.style.transform = 'scaleX(' + percent.toFixed(4) + ')';
      ticking = false;
    }

    window.addEventListener('scroll', () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(paintProgress);
    }, { passive: true });
    paintProgress();
  }

  /* ============================================================
     二、卡片 3D 倾斜
     鼠标在卡片内的位置换算成 -0.5 ~ 0.5，再映射成 --rx / --ry 两个角度
     （--mx / --my 是跟着鼠标走的反光位置），真正旋转和反光由 CSS 完成。
     只在有精确鼠标的设备上启用，触屏和"减少动态效果"时跳过。
     ============================================================ */
  function bindTilt(el) {
    if (!finePointer || reduceMotion || !el || el.dataset.tiltBound) return;
    el.dataset.tiltBound = '1';
    const maxDeg = parseFloat(el.dataset.tilt) || 7;

    el.addEventListener('pointermove', e => {
      const rect = el.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width - 0.5;
      const py = (e.clientY - rect.top) / rect.height - 0.5;
      el.style.setProperty('--rx', (-py * maxDeg).toFixed(2) + 'deg');
      el.style.setProperty('--ry', (px * maxDeg).toFixed(2) + 'deg');
      el.style.setProperty('--mx', ((px + 0.5) * 100).toFixed(1) + '%');
      el.style.setProperty('--my', ((py + 0.5) * 100).toFixed(1) + '%');
      el.classList.add('tilting');
    });

    el.addEventListener('pointerleave', () => {
      el.style.setProperty('--rx', '0deg');
      el.style.setProperty('--ry', '0deg');
      el.classList.remove('tilting');
    });
  }
  window.v4BindTilt = bindTilt;
  document.querySelectorAll('[data-tilt]').forEach(bindTilt);

  /* ============================================================
     三、首页 3D 食材转盘（#stall）
     一圈水果按固定角度间隔摆好，整体转角 angle 写到 --ry 交给 CSS 旋转。
     每个水果正对观众时最清楚，转到背面就变淡（用 cos 算"正对程度"）。
     交互：按住左右拖动 → 松手保留惯性慢慢停 → 停 1.5 秒后自动缓慢转。
     ============================================================ */
  const stall = document.getElementById('stall');
  if (stall) {
    const ring = stall.querySelector('.stall-ring');
    const items = Array.from(ring.children);
    const count = items.length || 1;
    const stepAngle = 360 / count;

    let angle = -18;       // 当前整体转角（度）
    let spin = 0;          // 拖动留下的惯性角速度
    let dragging = false;
    let lastX = 0;
    let idleTime = 0;      // 松手后静止了多久（毫秒）
    let visible = true;    // 转盘是否在视口里
    let rafId = null;
    let lastTime = 0;

    function drawRing() {
      ring.style.setProperty('--ry', angle.toFixed(2) + 'deg');
      items.forEach((item, i) => {
        const rad = ((angle + i * stepAngle) * Math.PI) / 180;
        const facing = Math.max(0, Math.cos(rad));   // 1 表示正对，0 表示背对
        item.style.opacity = (0.32 + 0.68 * facing).toFixed(3);
      });
    }

    function animate(now) {
      if (!visible) { rafId = null; return; }
      const dt = Math.min(40, (now - lastTime) || 16);
      lastTime = now;

      if (!dragging) {
        if (Math.abs(spin) > 0.004) {
          // 惯性阶段：继续转，速度按 0.93 每帧衰减
          angle += spin * (dt / 16.7);
          spin *= Math.pow(0.93, dt / 16.7);
          idleTime = 0;
        } else {
          // 静止阶段：停够 1.5 秒就开始自动慢慢转
          spin = 0;
          idleTime += dt;
          if (idleTime > 1500) angle -= 0.16 * (dt / 16.7);
        }
      }
      drawRing();
      rafId = requestAnimationFrame(animate);
    }

    stall.addEventListener('pointerdown', e => {
      dragging = true;
      lastX = e.clientX;
      spin = 0;
      idleTime = 0;
      stall.classList.add('grabbing');
      try { stall.setPointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    });
    stall.addEventListener('pointermove', e => {
      if (!dragging) return;
      const dx = e.clientX - lastX;
      lastX = e.clientX;
      angle += dx * 0.4;
      spin = dx * 0.4 * 0.55;   // 记录最近一次移动速度，松手后变成惯性
      idleTime = 0;
    });
    function endRingDrag() {
      if (!dragging) return;
      dragging = false;
      idleTime = 0;
      stall.classList.remove('grabbing');
    }
    stall.addEventListener('pointerup', endRingDrag);
    stall.addEventListener('pointercancel', endRingDrag);

    drawRing();

    if (!reduceMotion) {
      if ('IntersectionObserver' in window) {
        // 转盘不在屏幕里就暂停动画，省性能
        new IntersectionObserver(entries => {
          entries.forEach(en => {
            visible = en.isIntersecting;
            if (visible && !rafId) {
              lastTime = performance.now();
              rafId = requestAnimationFrame(animate);
            }
          });
        }, { threshold: 0.02 }).observe(stall);
      } else {
        rafId = requestAnimationFrame(animate);
      }
    }
  }

  /* ============================================================
     四、首页"四步检测旅程"滚动叙事（#journey）
     这是一个"滚动驱动"的区块：整个区块高度很大，里面是 sticky 的左右两栏。
     滚动进度 0~1 被平均分成 4 段，落在哪一段就激活对应的步骤和右侧面板。
     点左侧某一步的按钮，则直接滚到那一段的中间位置。
     ============================================================ */
  const journey = document.getElementById('journey');
  if (journey) {
    const steps = Array.from(journey.querySelectorAll('.jstep'));
    const panels = Array.from(journey.querySelectorAll('.jpanel'));
    let currentStep = -1;

    function setStep(k) {
      if (k === currentStep) return;
      currentStep = k;
      steps.forEach((step, i) => {
        const active = i === k;
        step.classList.toggle('is-active', active);
        step.classList.toggle('is-done', i < k);
        const btn = step.querySelector('.jstep-btn');
        if (btn) btn.setAttribute('aria-expanded', active ? 'true' : 'false');
      });
      panels.forEach((panel, i) => {
        panel.classList.toggle('is-active', i === k);
        panel.classList.toggle('is-before', i < k);
        panel.setAttribute('aria-hidden', i === k ? 'false' : 'true');
      });
    }

    function isDesktop() { return window.innerWidth > 900; }

    // 量一下当前应该显示第几步
    function progressStep() {
      if (!isDesktop()) return 0;
      const headH = (document.querySelector('.v3-top') || {}).offsetHeight || 64;
      const rect = journey.getBoundingClientRect();
      const travel = Math.max(1, rect.height - window.innerHeight + headH);
      const progress = Math.min(0.999999, Math.max(0, (headH - rect.top) / travel));
      return Math.min(steps.length - 1, Math.floor(progress * steps.length));
    }

    // 点步骤按钮：滚到对应那一段的中间
    steps.forEach((step, i) => {
      const btn = step.querySelector('.jstep-btn');
      if (!btn) return;
      btn.addEventListener('click', () => {
        if (!isDesktop()) return;
        const headH = (document.querySelector('.v3-top') || {}).offsetHeight || 64;
        const rect = journey.getBoundingClientRect();
        const travel = Math.max(1, rect.height - window.innerHeight + headH);
        const targetY = window.scrollY + rect.top - headH + travel * ((i + 0.5) / steps.length);
        window.scrollTo({ top: Math.max(0, targetY), behavior: reduceMotion ? 'auto' : 'smooth' });
      });
    });

    let journeyTick = false;
    function onJourneyScroll() {
      if (journeyTick) return;
      journeyTick = true;
      requestAnimationFrame(() => {
        journeyTick = false;
        setStep(progressStep());
      });
    }
    window.addEventListener('scroll', onJourneyScroll, { passive: true });
    window.addEventListener('resize', onJourneyScroll);
    setStep(progressStep());
  }

  /* ============================================================
     五、登录页：水果掉落小物理场景（#fruitStage）
     每张水果图片当成一个小球：
       位置 (x, y)、速度 (vx, vy)、旋转角度 (ang)、角速度 (va)、半径 r、质量 mass
     每一帧做 4 件事：
       1) 受重力加速，更新位置和角度
       2) 碰到左右墙 / 地面就反弹并摩擦减速
       3) 两两检查水果是否重叠，重叠就互相推开并交换一点速度（两轮迭代让堆叠更稳）
       4) 把位置和旋转写进 style.transform
     另外支持拖拽：拖的时候水果跟着鼠标走，松手时按最后的移动速度甩出去。
     ============================================================ */
  const stage = document.getElementById('fruitStage');
  if (stage) {
    const fruitEls = Array.from(stage.querySelectorAll('img[data-fruit]'));

    if (fruitEls.length) {
      /* ---- 物理参数（单位：像素、秒） ---- */
      const GRAVITY = 1950;          // 重力加速度 px/s²
      const FLOOR_BOUNCE = 0.48;     // 落地反弹保留的速度比例
      const WALL_BOUNCE = 0.58;      // 撞左右墙反弹比例
      const BODY_BOUNCE = 0.38;      // 水果互相碰撞的反弹比例
      const FLOOR_FRICTION = 0.86;   // 地面摩擦（每步保留的速度比例）

      const bodies = [];             // 所有水果的物理数据
      let stageW = 0, stageH = 0, floorY = 0;
      let rafId = null, lastFrameTime = 0, running = true;

      /* ---- 读写水果的位置 ---- */
      function drawBody(b) {
        b.el.style.transform =
          'translate3d(' + (b.x - b.w / 2).toFixed(2) + 'px,' +
          (b.y - b.h / 2).toFixed(2) + 'px,0) rotate(' + b.ang.toFixed(2) + 'deg)';
      }

      /* ---- 窗口大小变化后，重新量舞台尺寸并修正越界的水果 ---- */
      function measure() {
        stageW = stage.clientWidth;
        stageH = stage.clientHeight;
        floorY = stageH - (stageW < 560 ? 18 : 24);
        bodies.forEach(b => {
          b.w = b.el.offsetWidth || 90;
          b.h = b.el.offsetHeight || 90;
          // 用一个等效圆来做碰撞：比外接矩形小一点，长条水果不会弹得太开
          b.r = Math.min(b.w, b.h) * 0.46 + Math.max(b.w, b.h) * 0.20;
          b.mass = b.w * b.h;
          b.x = Math.min(Math.max(b.x, b.r + 4), Math.max(b.r + 4, stageW - b.r - 4));
          if (b.y > floorY - b.r) b.y = floorY - b.r;
        });
      }

      /* ---- 初始摆放：水果从舞台上方往下落 ---- */
      function seedBodies() {
        stageW = stage.clientWidth || 560;
        stageH = stage.clientHeight || 270;
        floorY = stageH - (stageW < 560 ? 18 : 24);

        fruitEls.forEach((el, i) => {
          const w = el.offsetWidth || 90;
          const h = el.offsetHeight || 90;
          const r = Math.min(w, h) * 0.46 + Math.max(w, h) * 0.20;
          const frac = (i + 0.5) / fruitEls.length;   // 横向均匀分布
          bodies.push({
            el: el,
            x: stageW * (0.12 + frac * 0.76) + (Math.random() - 0.5) * stageW * 0.06,
            y: -h - 16 - i * Math.min(52, Math.max(26, stageH * 0.09)) - Math.random() * 20,
            vx: (Math.random() - 0.5) * 90,
            vy: 80 + Math.random() * 120,
            ang: (Math.random() - 0.5) * 60,
            va: (Math.random() - 0.5) * 120,
            w: w, h: h, r: r, mass: w * h,
            dragging: false, samples: []
          });
          el.style.opacity = '0';   // 第一帧真正开始运动时再显示，避免堆在左上角闪一下
        });
        measure();
      }

      /* ---- 用户要求减少动效：不跑物理，直接沿底部摆一排 ---- */
      function layoutStatic() {
        const gap = 4;
        const totalWidth = bodies.reduce((sum, b) => sum + b.w * 0.72, 0) + gap * (bodies.length - 1);
        let x = Math.max(8, (stageW - totalWidth) / 2);
        bodies.forEach(b => {
          b.x = x + b.w * 0.36;
          b.y = floorY - b.r * 0.82;
          b.ang = (Math.random() - 0.5) * 16;
          b.vx = b.vy = b.va = 0;
          b.dragging = false;
          drawBody(b);
          b.el.style.opacity = '1';
          x += b.w * 0.72 + gap;
        });
        measure();
      }

      /* ---- 物理推进一步，dt 是这一小步的时长（秒） ---- */
      function step(dt) {
        /* 1) 逐个水果：重力 → 更新位置 → 撞墙/落地处理 */
        bodies.forEach(b => {
          if (b.el.style.opacity === '0') b.el.style.opacity = '1';
          if (b.dragging) return;               // 正在被拖的水果不受物理控制

          b.vy += GRAVITY * dt;
          b.va *= Math.max(0, 1 - 2.2 * dt);    // 空气阻尼，避免一直打转
          b.x += b.vx * dt;
          b.y += b.vy * dt;
          b.ang += b.va * dt;

          // 撞左墙 / 右墙
          if (b.x - b.r < 4) { b.x = 4 + b.r; if (b.vx < 0) { b.vx = -b.vx * WALL_BOUNCE; b.va *= 0.8; } }
          if (b.x + b.r > stageW - 4) { b.x = stageW - 4 - b.r; if (b.vx > 0) { b.vx = -b.vx * WALL_BOUNCE; b.va *= 0.8; } }

          // 落地：反弹 + 摩擦 + 滚动
          if (b.y + b.r > floorY) {
            b.y = floorY - b.r;
            if (b.vy > 60) b.vy = -b.vy * FLOOR_BOUNCE;
            else b.vy = 0;
            b.vx *= FLOOR_FRICTION;
            b.va *= 0.78;
            if (Math.abs(b.vx) > 6) b.ang += (b.vx / Math.max(24, b.r)) * dt * 57.3 * 0.85; // 滚动
            if (Math.abs(b.vx) < 2 && Math.abs(b.vy) < 2) { b.vx = 0; b.va = 0; }
          }

          // 速度很小时直接停住，避免永远微微抖动
          if (Math.abs(b.vx) < 1.5 && b.vy === 0) b.vx = 0;
          if (Math.abs(b.vx) < 0.8 && Math.abs(b.va) < 1.2) { b.vx = 0; b.va = 0; }
        });

        /* 2) 两两碰撞检测（重复两轮，让叠在一起的水果更稳定） */
        for (let round = 0; round < 2; round++) {
          for (let i = 0; i < bodies.length; i++) {
            for (let j = i + 1; j < bodies.length; j++) {
              const a = bodies[i], c = bodies[j];
              if (a.dragging && c.dragging) continue;

              const dx = c.x - a.x, dy = c.y - a.y;
              const minDist = a.r + c.r;
              const dist2 = dx * dx + dy * dy;
              if (dist2 >= minDist * minDist || dist2 === 0) continue;   // 没碰上

              const dist = Math.sqrt(dist2);
              const nx = dx / dist, ny = dy / dist;        // 碰撞方向（从 a 指向 c）
              const overlap = (minDist - dist) * 0.5;      // 需要推开的重叠量

              // 其中一个正被拖动：只推另一个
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

              // 两个都自由：按质量倒数分配推开距离（越重越难被推动）
              const invA = 1 / a.mass, invC = 1 / c.mass, invSum = invA + invC;
              a.x -= nx * overlap * 2 * (invA / invSum);
              a.y -= ny * overlap * 2 * (invA / invSum);
              c.x += nx * overlap * 2 * (invC / invSum);
              c.y += ny * overlap * 2 * (invC / invSum);

              // 速度交换：沿碰撞方向有"靠近"趋势时才反弹
              const rvx = c.vx - a.vx, rvy = c.vy - a.vy;
              const vn = rvx * nx + rvy * ny;
              if (vn < 0) {
                const bounce = vn < -90 ? BODY_BOUNCE : 0;   // 轻轻贴着时不反弹，避免堆叠抖动
                const impulse = -(1 + bounce) * vn / invSum;
                a.vx -= impulse * invA * nx; a.vy -= impulse * invA * ny;
                c.vx += impulse * invC * nx; c.vy += impulse * invC * ny;
                const tangential = rvx * (-ny) + rvy * nx;   // 切向速度带一点旋转
                a.va -= tangential * 0.004; c.va += tangential * 0.004;
              }
            }
          }
        }
      }

      /* ---- 主动画循环：按真实时间差拆成若干 60Hz 小步，掉帧也不会变慢 ---- */
      function frame(now) {
        if (!running) { rafId = null; return; }
        const elapsed = Math.min(0.2, Math.max(0.001, (now - lastFrameTime) / 1000));
        lastFrameTime = now;
        const subSteps = Math.min(8, Math.ceil(elapsed / 0.0167));
        const subDt = elapsed / subSteps;
        for (let s = 0; s < subSteps; s++) step(subDt);
        bodies.forEach(drawBody);
        rafId = requestAnimationFrame(frame);
      }

      function startLoop() {
        if (reduceMotion || rafId) return;
        lastFrameTime = performance.now();
        rafId = requestAnimationFrame(frame);
      }
      function stopLoop() {
        running = false;
        if (rafId) { cancelAnimationFrame(rafId); rafId = null; }
      }

      /* ---- 初始化场景 ---- */
      seedBodies();
      if (reduceMotion) {
        layoutStatic();
      } else {
        startLoop();
      }

      /* ---- 拖拽与甩出 ---- */
      bodies.forEach(b => {
        const el = b.el;
        let pointerId = null, offsetX = 0, offsetY = 0;

        function toStagePoint(e) {
          const rect = stage.getBoundingClientRect();
          return { x: e.clientX - rect.left, y: e.clientY - rect.top };
        }

        el.addEventListener('pointerdown', e => {
          if (e.button != null && e.button !== 0) return;   // 只响应鼠标左键 / 触摸
          e.preventDefault();
          pointerId = e.pointerId;
          try { el.setPointerCapture(pointerId); } catch (err) { /* 忽略 */ }

          const p = toStagePoint(e);
          b.dragging = true;
          b.vx = b.vy = b.va = 0;
          offsetX = b.x - p.x;
          offsetY = b.y - p.y;
          b.samples = [{ t: performance.now(), x: p.x, y: p.y }];   // 记录运动轨迹用来算甩出速度
          el.classList.add('dragging');
          if (!reduceMotion && !rafId) { running = true; startLoop(); }
        });

        el.addEventListener('pointermove', e => {
          if (pointerId !== e.pointerId || !b.dragging) return;
          e.preventDefault();
          const p = toStagePoint(e);
          b.x = Math.min(Math.max(p.x + offsetX, b.r * 0.7), Math.max(b.r * 0.7, stageW - b.r * 0.7));
          b.y = Math.min(Math.max(p.y + offsetY, b.h * 0.34), floorY - b.r * 0.6);
          const now = performance.now();
          b.samples.push({ t: now, x: p.x, y: p.y });
          while (b.samples.length > 6 && now - b.samples[0].t > 120) b.samples.shift();
          drawBody(b);
        });

        function endDrag(e) {
          if (pointerId !== e.pointerId || !b.dragging) return;
          const now = performance.now();
          b.samples.push({ t: now, x: b.x - offsetX, y: b.y - offsetY });
          const first = b.samples[0], last = b.samples[b.samples.length - 1];
          const dt = Math.max(0.016, (last.t - first.t) / 1000);

          if (now - last.t > 90) {
            b.vx = 0; b.vy = 0;                 // 停住再松手，不算甩出
          } else {
            b.vx = Math.max(-1500, Math.min(1500, (last.x - first.x) / dt));
            b.vy = Math.max(-1500, Math.min(1500, (last.y - first.y) / dt));
          }
          b.va = b.vx * 0.18;                   // 按水平速度带一点旋转
          b.dragging = false;
          b.samples = [];
          pointerId = null;
          el.classList.remove('dragging');
        }
        el.addEventListener('pointerup', endDrag);
        el.addEventListener('pointercancel', endDrag);
      });

      /* ---- 窗口变化时重新量尺寸 ---- */
      let resizeTimer = null;
      window.addEventListener('resize', () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
          measure();
          if (reduceMotion) layoutStatic();
          bodies.forEach(drawBody);
        }, 120);
      });

      /* ---- 切到别的标签页时暂停物理循环，回来再继续 ---- */
      document.addEventListener('visibilitychange', () => {
        if (reduceMotion) return;
        if (document.hidden) stopLoop();
        else if (!rafId) { running = true; startLoop(); }
      });
    }
  }

  /* ============================================================
     六、首页大数字滚动（.stat4-item b）
     复用 base.js 暴露的 window.shCountUp，元素露出一半时开始滚动一次。
     ============================================================ */
  const statItems = document.querySelectorAll('.stat4-item b');
  if (statItems.length && !reduceMotion && 'IntersectionObserver' in window && window.shCountUp) {
    const io = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (!en.isIntersecting) return;
        io.unobserve(en.target);
        window.shCountUp(en.target);
      });
    }, { threshold: 0.4 });
    statItems.forEach(el => io.observe(el));
  }

  /* ============================================================
     七、入场标记：所有脚本就绪后给 body 加 v4-ready，CSS 据此播放登场过渡
     ============================================================ */
  document.body.classList.add('v4-ready');
})();