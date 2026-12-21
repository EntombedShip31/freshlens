/* 食安慧眼 · 登录 / 注册页交互（auth.js）
   登录页和注册页共用这一个文件，页面里没有对应元素就自动跳过。

   包含这些功能：
   1. 提交按钮的"转圈加载"状态，以及浏览器后退/切走再回来时把它复位
   2. 密码输入框右边的小眼睛，切换显示/隐藏密码
   3. 登录表单：提交后进入加载态，25 秒还没结果就提示超时
   4. 注册表单：
        4.1 顶部三步进度条（填邮箱 → 填验证码 → 设密码）
        4.2 6 格邮箱验证码输入框（自动跳格、退格回删、整段粘贴）
        4.3 拼图滑块人机验证（拖动小拼图对准缺口）
        4.4 发送邮箱验证码（带 60 秒倒计时，后端限流时按它给的时间等）
        4.5 密码长度与"两次是否一致"的实时提示
        4.6 提交前统一校验，不通过就拦住不提交 */
(function () {
  'use strict';

  /* ============================================================
     一、公共小工具 + 提交按钮加载态复位
     ============================================================ */
  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;   // 简单的邮箱格式：xx@xx.xx
  const SUBMIT_TEXT = { loginForm: '登录', registerForm: '创建账户并进入' };

  // 把某个表单的提交按钮从"加载中"恢复成正常可点状态
  function clearLoading(form) {
    if (!form) return;
    const btn = form.querySelector('.auth-submit');
    if (!btn || !btn.classList.contains('loading')) return;
    btn.classList.remove('loading');
    btn.disabled = false;
    const textEl = btn.querySelector('.auth-submit-text');
    if (textEl && SUBMIT_TEXT[form.id]) textEl.textContent = SUBMIT_TEXT[form.id];
  }
  function resetAllLoading() {
    clearLoading(document.getElementById('loginForm'));
    clearLoading(document.getElementById('registerForm'));
  }
  // 浏览器前进后退（bfcache 恢复页面）、切标签页回来时，按钮别卡在"登录中…"
  window.addEventListener('pageshow', resetAllLoading);
  window.addEventListener('pagehide', resetAllLoading);
  window.addEventListener('popstate', resetAllLoading);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) resetAllLoading(); });

  /* ============================================================
     二、密码显示 / 隐藏
     每个带 data-eye="输入框id" 的按钮控制对应密码框的 type
     ============================================================ */
  document.querySelectorAll('[data-eye]').forEach(btn => {
    const input = document.getElementById(btn.dataset.eye);
    if (!input) return;
    btn.addEventListener('click', () => {
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.classList.toggle('on', show);
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
      btn.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
      input.focus();
    });
  });

  /* ============================================================
     三、登录表单：前端字段级校验（角色 / 账号 / 密码）→ 通过后按钮转圈
     任何一项为空都在对应输入框下方显示红色提示，并阻止提交。
     ============================================================ */
  const loginForm = document.getElementById('loginForm');
  if (loginForm) {
    const roleInputs = Array.from(loginForm.querySelectorAll('input[name="role"]'));
    const usernameEl = document.getElementById('username');
    const passwordEl = document.getElementById('password');
    let loginTimer = null;

    // 显示/清除登录表单的字段级红字提示
    function loginFieldError(name, msg) {
      const tip = loginForm.querySelector('.auth-hint[data-err="' + name + '"]');
      if (!tip) return;
      tip.textContent = msg || '';
      tip.hidden = !msg;
      const input = name === 'username' ? usernameEl : name === 'password' ? passwordEl : null;
      if (input) {
        if (msg) input.setAttribute('aria-invalid', 'true');
        else input.removeAttribute('aria-invalid');
      }
    }

    // 输入或切换角色时立刻清掉对应错误提示
    usernameEl.addEventListener('input', () => loginFieldError('username', ''));
    passwordEl.addEventListener('input', () => loginFieldError('password', ''));
    roleInputs.forEach(r => r.addEventListener('change', () => loginFieldError('role', '')));

    loginForm.addEventListener('submit', e => {
      const role = (loginForm.querySelector('input[name="role"]:checked') || {}).value || '';
      const username = (usernameEl.value || '').trim();
      const password = passwordEl.value || '';
      let firstInvalid = null;

      if (role !== '管理员' && role !== '检验员') {
        loginFieldError('role', '请选择登录角色');
        firstInvalid = roleInputs[0] || firstInvalid;
      } else loginFieldError('role', '');
      if (!username) {
        loginFieldError('username', '请输入邮箱或本地账号');
        firstInvalid = firstInvalid || usernameEl;
      } else loginFieldError('username', '');
      if (!password) {
        loginFieldError('password', '请输入密码');
        firstInvalid = firstInvalid || passwordEl;
      } else loginFieldError('password', '');

      if (firstInvalid) {
        e.preventDefault();
        try { firstInvalid.focus(); } catch (err) { /* 忽略 */ }
        return;
      }

      const btn = loginForm.querySelector('.auth-submit');
      if (!btn) return;
      btn.classList.add('loading');
      btn.disabled = true;
      const textEl = btn.querySelector('.auth-submit-text');
      if (textEl) textEl.textContent = '正在登录…';

      clearTimeout(loginTimer);
      loginTimer = setTimeout(() => {
        if (!btn.classList.contains('loading')) return;   // 已经跳走了就不用管
        clearLoading(loginForm);

        const card = loginForm.parentNode;
        let note = card.querySelector('.auth-note.error');
        if (!note) {
          note = document.createElement('div');
          note.className = 'auth-note error';
          note.setAttribute('role', 'alert');
          card.insertBefore(note, loginForm);
        }
        note.textContent = '登录超时了，请检查网络后再试一次。';
        note.hidden = false;
      }, 25000);
    });

    window.addEventListener('pagehide', () => {
      if (loginTimer) { clearTimeout(loginTimer); loginTimer = null; }
    });
  }

  /* ============================================================
     四、注册表单（不是注册页就到此结束）
     ============================================================ */
  const regForm = document.getElementById('registerForm');
  if (!regForm) return;

  /* ---------- 4.0 先把要用到的元素找齐 ---------- */
  const emailEl = document.getElementById('regEmail');
  const codeHidden = document.getElementById('code');                      // 真正提交给后端的 6 位验证码
  const codeBoxes = Array.from(regForm.querySelectorAll('.code-boxes input')); // 6 个单格输入框
  const pwEl = document.getElementById('regPassword');
  const pw2El = document.getElementById('regPassword2');
  const sendBtn = document.getElementById('sendCode');
  const notice = document.getElementById('authNotice');
  const steps = Array.from(regForm.parentNode.querySelectorAll('.auth-steps li'));
  let countdownTimer = null;
  let countdownLeft = 0;

  /* ---------- 4.1 顶部提示条 & 单个字段的错误提示 ---------- */
  function showNotice(msg, ok) {
    if (!notice) return;
    notice.textContent = msg;
    notice.className = 'auth-note ' + (ok ? 'ok' : 'error');
    notice.hidden = false;
  }
  function clearNotice() {
    if (!notice) return;
    notice.hidden = true;
    notice.textContent = '';
  }

  // 在字段下方显示/清除红色错误文字，并同步 aria-invalid 给读屏器
  function fieldError(name, msg) {
    const tip = regForm.querySelector('[data-err="' + name + '"]');
    if (!tip) return;
    tip.textContent = msg || '';
    tip.hidden = !msg;

    const input = name === 'email' ? emailEl : name === 'password' ? pwEl : name === 'password2' ? pw2El : null;
    if (!input) return;
    if (msg) input.setAttribute('aria-invalid', 'true');
    else input.removeAttribute('aria-invalid');
  }

  function emailOk() { return EMAIL_RE.test((emailEl.value || '').trim()); }
  function pwValid(v) { return v.length >= 6 && v.length <= 128; }

  /* ---------- 4.2 顶部三步进度条 ----------
     三步依次是：邮箱格式对 → 验证码满 6 位 → 密码合法且两次一致。
     已完成的前缀步骤高亮为"完成"，下一步高亮为"当前"。 */
  function updateSteps() {
    const done = [
      emailOk(),
      (codeHidden.value || '').length === 6,
      pwValid(pwEl.value) && pw2El.value === pwEl.value && !!pw2El.value
    ];
    let finishedCount = 0;
    while (finishedCount < done.length && done[finishedCount]) finishedCount++;

    steps.forEach((li, i) => {
      li.classList.toggle('is-done', i < finishedCount);
      li.classList.toggle('is-active', i === finishedCount && finishedCount < steps.length);
    });
  }

  /* ---------- 4.3 6 格验证码 ----------
     用户只跟 6 个小格子打交道，真正的值同步写进隐藏域 #code。 */
  function syncCode() {
    const code = codeBoxes.map(b => b.value).join('');
    codeHidden.value = code;
    codeBoxes.forEach(b => b.classList.toggle('filled', !!b.value));
    updateSteps();
    return code;
  }

  codeBoxes.forEach((box, i) => {
    // 输入：只留数字；一次输入/粘贴多个数字会自动铺到后面的格子并聚焦下一个
    box.addEventListener('input', () => {
      const digits = (box.value || '').replace(/\D/g, '');
      if (digits.length > 1) {
        for (let k = 0; k < digits.length && i + k < codeBoxes.length; k++) {
          codeBoxes[i + k].value = digits.charAt(k);
        }
        const nextBox = codeBoxes[Math.min(codeBoxes.length - 1, i + digits.length)];
        if (nextBox) nextBox.focus();
      } else {
        box.value = digits;
        if (digits && i < codeBoxes.length - 1) codeBoxes[i + 1].focus();
      }
      fieldError('code', '');
      syncCode();
    });

    // 键盘：空格的退格键跳回上一格并清空；左右方向键移动焦点
    box.addEventListener('keydown', e => {
      if (e.key === 'Backspace' && !box.value && i > 0) {
        codeBoxes[i - 1].value = '';
        codeBoxes[i - 1].focus();
        fieldError('code', '');
        syncCode();
        e.preventDefault();
      } else if (e.key === 'ArrowLeft' && i > 0) {
        codeBoxes[i - 1].focus();
        e.preventDefault();
      } else if (e.key === 'ArrowRight' && i < codeBoxes.length - 1) {
        codeBoxes[i + 1].focus();
        e.preventDefault();
      }
    });

    // 粘贴：从剪贴板取数字填满 6 格
    box.addEventListener('paste', e => {
      let text = '';
      try { text = (e.clipboardData || window.clipboardData).getData('text') || ''; } catch (err) { /* 忽略 */ }
      const digits = text.replace(/\D/g, '').slice(0, codeBoxes.length);
      if (!digits) return;
      e.preventDefault();
      codeBoxes.forEach((b, k) => { b.value = digits.charAt(k) || ''; });
      codeBoxes[Math.min(digits.length, codeBoxes.length - 1)].focus();
      fieldError('code', '');
      syncCode();
    });

    box.addEventListener('focus', () => { try { box.select(); } catch (err) { /* 忽略 */ } });
  });

  /* ---------- 4.4 邮箱输入校验 ---------- */
  if (emailEl) {
    emailEl.addEventListener('input', () => {
      fieldError('email', '');
      updateSteps();
    });
    emailEl.addEventListener('blur', () => {
      const v = emailEl.value.trim();
      if (v && !EMAIL_RE.test(v)) fieldError('email', '请输入有效的邮箱地址');
      updateSteps();
    });
  }

  /* ============================================================
     4.5 拼图滑块人机验证
     流程：打开验证框 → 后端给一张带缺口的底图 + 一块拼图 → 用户拖滑块把拼图对准缺口
          → 把拖到的位置 x（按原图像素换算）发给后端校验 → 通过后拿到一次性令牌 captchaToken
          → 拿着令牌去请求发送邮箱验证码。
     校验失败会自动换一张图让用户重试。
     ============================================================ */
  const captchaBox = document.getElementById('captchaBox');
  const captchaBg = document.getElementById('captchaBg');
  const captchaPiece = document.getElementById('captchaPiece');
  const captchaSlider = document.getElementById('captchaSlider');
  const captchaFill = document.getElementById('captchaFill');
  const captchaThumb = document.getElementById('captchaThumb');
  const captchaSliderText = document.getElementById('captchaSliderText');
  const captchaMsg = document.getElementById('captchaMsg');
  const captchaRefresh = document.getElementById('captchaRefresh');
  const captchaCancel = document.getElementById('captchaCancel');

  let captchaToken = '';        // 验证通过后后端发的令牌
  let captchaData = null;       // { id, bg, piece, w, h, box, y }
  let captchaPct = 0;           // 当前拖动进度 0~100
  let captchaBusy = false;      // 是否正在加载 / 校验
  let captchaSolved = false;    // 是否已经通过
  let captchaDrag = null;       // 拖动中的记录 { id, x, pct, track }
  let captchaSeq = 0;           // 请求序号：只认最后一次请求的结果，防止旧响应覆盖新图

  // 滑块可拖动的总距离（滑块轨道宽度 - 滑块把手宽度 - 边距）
  function captchaTrack() {
    const thumbW = (captchaThumb && captchaThumb.offsetWidth) || 40;
    return Math.max(1, (captchaSlider ? captchaSlider.clientWidth : 0) - thumbW - 8);
  }

  // 按百分比同时移动：拼图小块、滑块把手、已填充进度条
  function positionCaptcha(pct) {
    if (!captchaData || !captchaBg || !captchaPiece) return;
    captchaPct = Math.max(0, Math.min(100, pct));

    const bgW = captchaBg.clientWidth || 320;
    const pieceW = bgW * captchaData.box / captchaData.w;     // 拼图小块在页面上的宽度
    const travel = Math.max(0, bgW - pieceW);                 // 拼图能走的最大水平距离
    captchaPiece.style.left = (captchaPct / 100 * travel) + 'px';

    const track = captchaTrack();
    const thumbW = (captchaThumb && captchaThumb.offsetWidth) || 40;
    if (captchaThumb) captchaThumb.style.transform = 'translateX(' + (captchaPct / 100 * track) + 'px)';
    if (captchaFill) captchaFill.style.width = (4 + captchaPct / 100 * track + thumbW / 2) + 'px';
    if (captchaSlider) captchaSlider.setAttribute('aria-valuenow', String(Math.round(captchaPct)));
  }

  // 向后端要一张新验证图
  async function loadCaptcha() {
    if (!captchaBox) return;
    captchaBusy = true;
    captchaSolved = false;
    captchaData = null;
    captchaPct = 0;
    captchaDrag = null;
    const seq = ++captchaSeq;

    captchaPiece.style.visibility = 'hidden';
    captchaSlider.classList.remove('dragging');

    try {
      const d = await fetch('/api/auth/captcha', { cache: 'no-store' }).then(r => r.json());
      if (seq !== captchaSeq) return;                 // 中途又点了"换一张"，丢弃旧结果
      if (!d || !d.ok) throw new Error((d && d.error) || '验证加载失败');

      captchaData = d;
      captchaBg.src = d.bg;
      captchaPiece.src = d.piece;
      captchaPiece.style.width = (d.box / d.w * 100) + '%';   // 用百分比，窗口缩放自适应
      captchaPiece.style.top = (d.y / d.h * 100) + '%';
      captchaPiece.style.visibility = 'visible';
      captchaBusy = false;
      positionCaptcha(0);
    } catch (err) {
      if (seq !== captchaSeq) return;
      captchaBusy = false;
      captchaMsg.textContent = '验证图片没加载出来，点“换一张”重试';
      captchaMsg.hidden = false;
    }
  }

  // 第一次点"发送验证码"时打开验证框
  function openCaptcha() {
    if (!captchaBox || !sendBtn) return;
    captchaBox.hidden = false;
    captchaBox.classList.remove('ok', 'shake');
    captchaMsg.hidden = true;
    captchaSliderText.textContent = '按住滑块向右拖动';
    captchaToken = '';
    sendBtn.disabled = true;
    sendBtn.textContent = '完成验证后发送';
    loadCaptcha();
    try { captchaBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (err) { /* 忽略 */ }
  }

  // 如果当前没有在倒计时，就把"发送验证码"按钮恢复成可点
  function resetSendBtn() {
    if (!sendBtn || countdownTimer) return;
    sendBtn.disabled = false;
    sendBtn.textContent = '发送验证码';
  }

  // 关闭验证框；keepToken 为 true 表示保留刚才拿到的令牌（验证通过后自动关框时会用）
  function closeCaptcha(keepToken) {
    if (!captchaBox) return;
    captchaBox.hidden = true;
    captchaBox.classList.remove('ok', 'shake');
    captchaSeq++;                 // 让还没回来的请求作废
    captchaBusy = false;
    captchaSolved = false;
    captchaData = null;
    captchaDrag = null;
    captchaSlider.classList.remove('dragging');
    if (!keepToken) captchaToken = '';
    resetSendBtn();
  }

  // 校验失败：抖一下、提示原因，0.42 秒后自动换一张
  function failCaptcha(msg) {
    captchaBox.classList.remove('shake');
    void captchaBox.offsetWidth;                 // 强制重排，让抖动动画能重新播放
    captchaBox.classList.add('shake');
    captchaMsg.textContent = msg + '，已为你换一张';
    captchaMsg.hidden = false;
    positionCaptcha(0);
    captchaSolved = false;
    captchaData = null;
    captchaBusy = true;
    setTimeout(() => {
      if (!captchaBox.hidden && !captchaSolved) loadCaptcha();
    }, 420);
  }

  // 把当前拖动位置交给后端校验
  async function verifyCaptcha() {
    if (!captchaData || captchaBusy || captchaSolved) return;
    captchaBusy = true;
    const d = captchaData;
    const x = Math.round(captchaPct / 100 * (d.w - d.box));   // 百分比换算成原图像素坐标

    try {
      const res = await fetch('/api/auth/captcha/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: d.id, x: x })
      }).then(r => r.json().catch(() => ({ ok: false, error: '验证服务开小差了' })));

      if (res && res.ok && res.token) {
        // 通过：打勾 → 0.3 秒后收起验证框，并自动继续发送验证码
        captchaSolved = true;
        captchaBusy = false;
        captchaToken = res.token;
        captchaBox.classList.add('ok');
        captchaMsg.hidden = true;
        captchaSliderText.textContent = '验证通过';
        captchaSlider.removeAttribute('aria-valuenow');
        setTimeout(() => {
          captchaSliderText.textContent = '按住滑块向右拖动';
          if (captchaBox.hidden) return;
          closeCaptcha(true);
          requestSendCode();
        }, 300);
      } else {
        captchaBusy = false;
        failCaptcha((res && res.error) || '没对准，再试一次');
      }
    } catch (err) {
      captchaBusy = false;
      failCaptcha('网络不稳定，验证没通过');
    }
  }

  if (captchaBox) {
    // 按住滑块开始拖（Pointer Events 同时支持鼠标和触摸）
    captchaSlider.addEventListener('pointerdown', e => {
      if (captchaBusy || captchaSolved || !captchaData) return;
      if (typeof e.button === 'number' && e.button !== 0) return;
      captchaDrag = { id: e.pointerId, x: e.clientX, pct: captchaPct, track: captchaTrack() };
      captchaSlider.classList.add('dragging');
      if (captchaMsg) captchaMsg.hidden = true;
      try { captchaSlider.setPointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
      e.preventDefault();
    });
    // 拖动中：按手指/鼠标横向移动了多少像素换算成百分比
    captchaSlider.addEventListener('pointermove', e => {
      if (!captchaDrag || e.pointerId !== captchaDrag.id) return;
      positionCaptcha(captchaDrag.pct + (e.clientX - captchaDrag.x) / captchaDrag.track * 100);
    });
    // 松手：交给后端校验
    captchaSlider.addEventListener('pointerup', e => {
      if (!captchaDrag || e.pointerId !== captchaDrag.id) return;
      captchaDrag = null;
      captchaSlider.classList.remove('dragging');
      verifyCaptcha();
    });
    // 拖动被系统打断：回到起点
    captchaSlider.addEventListener('pointercancel', e => {
      if (!captchaDrag || e.pointerId !== captchaDrag.id) return;
      captchaDrag = null;
      captchaSlider.classList.remove('dragging');
      positionCaptcha(0);
    });
    // 键盘也能操作：左右键每次挪 3%，回车/空格提交
    captchaSlider.addEventListener('keydown', e => {
      if (captchaBusy || captchaSolved || !captchaData) return;
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        positionCaptcha(captchaPct + (e.key === 'ArrowRight' ? 3 : -3));
        e.preventDefault();
      } else if (e.key === 'Enter' || e.key === ' ') {
        verifyCaptcha();
        e.preventDefault();
      }
    });
    // 窗口大小变了，拼图和滑块的位置要按新宽度重新摆
    window.addEventListener('resize', () => {
      if (!captchaBox.hidden && captchaData) positionCaptcha(captchaPct);
    });
    if (captchaRefresh) {
      captchaRefresh.addEventListener('click', () => {
        if (captchaBusy) return;
        captchaMsg.hidden = true;
        captchaBox.classList.remove('ok', 'shake');
        captchaSolved = false;
        captchaData = null;
        captchaPct = 0;
        loadCaptcha();
      });
    }
    if (captchaCancel) {
      captchaCancel.addEventListener('click', () => closeCaptcha(false));
    }
  }

  /* ============================================================
     4.6 发送邮箱验证码
     先过人机验证拿令牌 → 带令牌请求后端发邮件 → 成功后 60 秒倒计时
     ============================================================ */
  // 倒计时文字：60 以下显示"xx s"，超过 2 分钟换算成"x 分钟"
  function formatWait(sec) {
    return sec >= 120 ? Math.ceil(sec / 60) + ' 分钟' : sec + 's';
  }

  function startCountdown(sec) {
    countdownLeft = Math.max(1, Math.round(sec));
    if (sendBtn) {
      sendBtn.disabled = true;
      sendBtn.textContent = '重发 ' + formatWait(countdownLeft);
    }
    if (countdownTimer) clearInterval(countdownTimer);
    countdownTimer = setInterval(() => {
      countdownLeft -= 1;
      if (countdownLeft <= 0) {
        clearInterval(countdownTimer);
        countdownTimer = null;
        if (sendBtn) { sendBtn.disabled = false; sendBtn.textContent = '重新发送'; }
      } else if (sendBtn) {
        sendBtn.textContent = '重发 ' + formatWait(countdownLeft);
      }
    }, 1000);
  }

  async function requestSendCode() {
    clearNotice();
    fieldError('email', '');

    const email = (emailEl.value || '').trim();
    if (!EMAIL_RE.test(email)) {
      fieldError('email', '请先填写有效的邮箱地址');
      emailEl.focus();
      resetSendBtn();
      return;
    }
    if (!captchaToken) { openCaptcha(); return; }                       // 还没过验证 → 先弹验证框
    if (sendBtn.disabled && sendBtn.textContent === '发送中…') return;   // 防止连点

    sendBtn.disabled = true;
    sendBtn.textContent = '发送中…';
    const token = captchaToken;
    captchaToken = '';                                                   // 令牌一次性使用

    try {
      const resp = await fetch('/api/auth/email-code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email, captchaToken: token })
      });
      const j = await resp.json().catch(() => ({ ok: false, error: '验证码发送失败，请稍后再试' }));

      if (j.ok) {
        let msg = j.message || '验证码已发送，请检查邮箱（包括垃圾箱）。';
        if (j.devCode) msg += ' 测试验证码：' + j.devCode;     // 开发模式会直接回显验证码
        showNotice(msg + ' 10 分钟内有效。', true);
        startCountdown(60);
        if (codeBoxes[0]) codeBoxes[0].focus();
      } else {
        const m = j.error || '验证码发送失败，请稍后再试';
        showNotice(m, false);
        sendBtn.textContent = '发送验证码';
        if (resp.status === 429 && j.retry_after) {
          startCountdown(Math.min(900, j.retry_after));      // 被限流：按后端要求的时间等待
        } else {
          sendBtn.disabled = false;
        }
        if (j.captcha) closeCaptcha(false);                  // 后端要求重新人机验证
        if (/邮箱/.test(m) && !/已注册|已经注册|刚发过/.test(m)) fieldError('email', m);
      }
    } catch (err) {
      showNotice('网络不稳定，验证码没有发出去，请稍后再试。', false);
      resetSendBtn();
    }
  }

  if (sendBtn) {
    sendBtn.addEventListener('click', () => {
      if (sendBtn.disabled) return;
      clearNotice();
      fieldError('email', '');
      const email = (emailEl.value || '').trim();
      if (!EMAIL_RE.test(email)) {
        fieldError('email', '请先填写有效的邮箱地址');
        emailEl.focus();
        return;
      }
      if (!captchaToken) openCaptcha();
      else requestSendCode();
    });
  }

  /* ============================================================
     4.7 密码强度与两次输入一致性
     ============================================================ */
  function refreshPassword(clearErrors) {
    const v = pwEl.value;

    // 密码长度提示
    const strengthText = document.getElementById('pwStrength');
    if (strengthText) {
      if (v && !pwValid(v)) {
        strengthText.textContent = '密码需为 6 - 128 位';
        strengthText.className = 'auth-hint err';
      } else {
        strengthText.textContent = '至少 6 位，6 位数字即可';
        strengthText.className = 'auth-hint';
      }
    }
    if (clearErrors) {
      fieldError('password', v && !pwValid(v) ? '密码需为 6 - 128 位' : '');
    }

    // 确认密码提示
    const secondHint = document.getElementById('pw2Hint');
    if (secondHint) {
      if (!pw2El.value) { secondHint.textContent = '用于防止输入错误'; secondHint.className = 'auth-hint'; }
      else if (pw2El.value === v) { secondHint.textContent = '两次输入一致'; secondHint.className = 'auth-hint ok'; }
      else { secondHint.textContent = '两次输入不一致'; secondHint.className = 'auth-hint err'; }
    }
    if (clearErrors) {
      fieldError('password2', pw2El.value && pw2El.value !== v ? '两次输入的密码不一致' : '');
    }
    updateSteps();
  }

  if (pwEl) {
    pwEl.addEventListener('input', () => refreshPassword(true));
    pwEl.addEventListener('blur', () => {
      if (pwEl.value && !pwValid(pwEl.value)) fieldError('password', '密码需为 6 - 128 位');
      refreshPassword(false);
    });
  }
  if (pw2El) pw2El.addEventListener('input', () => refreshPassword(true));

  /* ============================================================
     4.8 提交前统一校验
     有任何一项不通过就阻止提交，并把光标定位到第一处出错的输入框。
     ============================================================ */
  regForm.addEventListener('submit', e => {
    clearNotice();
    let allOk = true;

    if (!emailOk()) { fieldError('email', '请输入有效的邮箱地址'); allOk = false; }
    if (syncCode().length !== 6) { fieldError('code', '请输入 6 位邮箱验证码'); allOk = false; }
    if (!pwValid(pwEl.value)) { fieldError('password', '密码需为 6 - 128 位'); allOk = false; }
    if (pwEl.value !== pw2El.value) { fieldError('password2', '两次输入的密码不一致'); allOk = false; }

    if (!allOk) {
      e.preventDefault();
      const firstErr = regForm.querySelector('.auth-hint.err:not([hidden])');
      if (firstErr && firstErr.dataset.err) {
        const target = firstErr.dataset.err === 'code'
          ? codeBoxes[0]
          : regForm.querySelector('[name="' + firstErr.dataset.err + '"]');
        if (target) target.focus();
      }
      return;
    }

    // 校验通过：按钮进入"正在创建…"状态，等待后端处理完跳转
    const btn = regForm.querySelector('.auth-submit');
    if (btn) {
      btn.classList.add('loading');
      btn.disabled = true;
      const textEl = btn.querySelector('.auth-submit-text');
      if (textEl) textEl.textContent = '正在创建…';
    }
  });

  /* ============================================================
     4.9 页面初始化：如果后端因为校验失败把验证码带回来了，就回填到格子里
     ============================================================ */
  const initialCode = (codeHidden.value || '').replace(/\D/g, '');
  if (initialCode) codeBoxes.forEach((b, i) => { b.value = initialCode.charAt(i) || ''; });
  syncCode();
  refreshPassword(false);
})();