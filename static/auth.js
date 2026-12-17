(function () {
  'use strict';

  /* ---------- 密码显示 / 隐藏 ---------- */
  document.querySelectorAll('[data-eye]').forEach(function (btn) {
    var input = document.getElementById(btn.dataset.eye);
    if (!input) return;
    btn.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.classList.toggle('on', show);
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
      btn.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
      input.focus();
    });
  });

  /* ---------- 登录表单：提交时的加载态 ---------- */
  var loginForm = document.getElementById('loginForm');
  if (loginForm) {
    loginForm.addEventListener('submit', function () {
      if (loginForm.checkValidity && !loginForm.checkValidity()) return;
      var btn = loginForm.querySelector('.auth-submit');
      if (!btn) return;
      btn.classList.add('loading');
      btn.disabled = true;
      var txt = btn.querySelector('.auth-submit-text');
      if (txt) txt.textContent = '正在登录…';
    });
  }

  /* ---------- 注册：分步提示 / 验证码发送 / 6 格验证码 / 密码强度 ---------- */
  var regForm = document.getElementById('registerForm');
  if (!regForm) return;

  var emailEl = document.getElementById('regEmail');
  var codeHidden = document.getElementById('code');
  var boxes = Array.prototype.slice.call(regForm.querySelectorAll('.code-boxes input'));
  var pwEl = document.getElementById('regPassword');
  var pw2El = document.getElementById('regPassword2');
  var sendBtn = document.getElementById('sendCode');
  var notice = document.getElementById('authNotice');
  var steps = Array.prototype.slice.call(regForm.parentNode.querySelectorAll('.auth-steps li'));
  var EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
  var timer = null, left = 0;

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
  function fieldError(name, msg) {
    var p = regForm.querySelector('[data-err="' + name + '"]');
    if (!p) return;
    p.textContent = msg || '';
    p.hidden = !msg;
    var input = name === 'email' ? emailEl : (name === 'password' ? pwEl : (name === 'password2' ? pw2El : null));
    if (input) {
      if (msg) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    }
  }
  function emailOk() { return EMAIL_RE.test((emailEl.value || '').trim()); }
  function pwValid(v) { return v.length >= 12 && /[A-Za-z]/.test(v) && /\d/.test(v); }
  function pwScore(v) {
    if (!v) return 0;
    if (!pwValid(v)) return 1;
    var s = 1;
    if (/[a-z]/.test(v) && /[A-Z]/.test(v)) s++;
    if (/[^A-Za-z0-9]/.test(v)) s++;
    if (v.length >= 16) s++;
    return Math.min(4, s);
  }
  function updateSteps() {
    var conds = [emailOk(), (codeHidden.value || '').length === 6, pwValid(pwEl.value) && pw2El.value === pwEl.value && !!pw2El.value];
    var prefix = 0;
    while (prefix < conds.length && conds[prefix]) prefix++;
    steps.forEach(function (li, i) {
      li.classList.toggle('is-done', i < prefix);
      li.classList.toggle('is-active', i === prefix && prefix < steps.length);
    });
  }
  function syncCode() {
    var v = boxes.map(function (b) { return b.value; }).join('');
    codeHidden.value = v;
    boxes.forEach(function (b) { b.classList.toggle('filled', !!b.value); });
    updateSteps();
    return v;
  }
  function refreshPw(clearErr) {
    var v = pwEl.value;
    var sc = pwScore(v);
    var meter = document.getElementById('pwMeter');
    if (meter) {
      meter.className = 'pw-meter' + (v ? ' s' + sc : '');
      Array.prototype.forEach.call(meter.children, function (bar, i) { bar.className = i < sc ? 'on' : ''; });
    }
    var txt = document.getElementById('pwStrength');
    if (txt) {
      var labels = ['', '偏弱', '一般', '良好', '很强'];
      if (!v) { txt.textContent = '至少 12 位，同时包含字母和数字'; txt.className = 'auth-hint'; }
      else if (!pwValid(v)) { txt.textContent = '密码至少 12 位，同时包含字母和数字'; txt.className = 'auth-hint err'; }
      else { txt.textContent = '密码强度：' + labels[sc]; txt.className = 'auth-hint ok'; }
    }
    if (clearErr) {
      if (v && !pwValid(v)) fieldError('password', '密码至少 12 位，并同时包含字母和数字');
      else fieldError('password', '');
    }
    var hint2 = document.getElementById('pw2Hint');
    if (hint2) {
      if (!pw2El.value) { hint2.textContent = '用于防止输入错误'; hint2.className = 'auth-hint'; }
      else if (pw2El.value === v) { hint2.textContent = '两次输入一致'; hint2.className = 'auth-hint ok'; }
      else { hint2.textContent = '两次输入不一致'; hint2.className = 'auth-hint err'; }
    }
    if (clearErr) {
      if (pw2El.value && pw2El.value !== v) fieldError('password2', '两次输入的密码不一致');
      else fieldError('password2', '');
    }
    updateSteps();
  }

  /* 6 格验证码 */
  boxes.forEach(function (box, i) {
    box.addEventListener('input', function () {
      var raw = (box.value || '').replace(/\D/g, '');
      if (raw.length > 1) {
        for (var k = 0; k < raw.length && i + k < boxes.length; k++) boxes[i + k].value = raw.charAt(k);
        var next = boxes[Math.min(boxes.length - 1, i + raw.length)];
        if (next) next.focus();
      } else {
        box.value = raw;
        if (raw && i < boxes.length - 1) boxes[i + 1].focus();
      }
      fieldError('code', '');
      syncCode();
    });
    box.addEventListener('keydown', function (e) {
      if (e.key === 'Backspace' && !box.value && i > 0) {
        boxes[i - 1].value = '';
        boxes[i - 1].focus();
        fieldError('code', '');
        syncCode();
        e.preventDefault();
      } else if (e.key === 'ArrowLeft' && i > 0) {
        boxes[i - 1].focus(); e.preventDefault();
      } else if (e.key === 'ArrowRight' && i < boxes.length - 1) {
        boxes[i + 1].focus(); e.preventDefault();
      }
    });
    box.addEventListener('paste', function (e) {
      var t = '';
      try { t = (e.clipboardData || window.clipboardData).getData('text') || ''; } catch (err) {}
      var d = t.replace(/\D/g, '').slice(0, boxes.length);
      if (!d) return;
      e.preventDefault();
      boxes.forEach(function (b, k) { b.value = d.charAt(k) || ''; });
      var last = Math.min(d.length, boxes.length - 1);
      boxes[last].focus();
      fieldError('code', '');
      syncCode();
    });
    box.addEventListener('focus', function () { try { box.select(); } catch (err) {} });
  });

  /* 邮箱 */
  if (emailEl) {
    emailEl.addEventListener('input', function () {
      fieldError('email', '');
      updateSteps();
    });
    emailEl.addEventListener('blur', function () {
      var v = emailEl.value.trim();
      if (v && !EMAIL_RE.test(v)) fieldError('email', '请输入有效的邮箱地址');
      updateSteps();
    });
  }

  /* 发送验证码 */
  function startCountdown(sec) {
    left = sec;
    if (sendBtn) { sendBtn.disabled = true; sendBtn.textContent = '重发 ' + left + 's'; }
    if (timer) clearInterval(timer);
    timer = setInterval(function () {
      left -= 1;
      if (left <= 0) {
        clearInterval(timer); timer = null;
        if (sendBtn) { sendBtn.disabled = false; sendBtn.textContent = '重新发送'; }
      } else if (sendBtn) {
        sendBtn.textContent = '重发 ' + left + 's';
      }
    }, 1000);
  }
  if (sendBtn) {
    sendBtn.addEventListener('click', function () {
      clearNotice();
      fieldError('email', '');
      var email = (emailEl.value || '').trim();
      if (!EMAIL_RE.test(email)) {
        fieldError('email', '请先填写有效的邮箱地址');
        emailEl.focus();
        return;
      }
      sendBtn.disabled = true;
      sendBtn.textContent = '发送中…';
      fetch('/api/auth/email-code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email })
      }).then(function (r) {
        return r.json().catch(function () { return { ok: false, error: '验证码发送失败，请稍后再试' }; })
          .then(function (j) { return { status: r.status, j: j || {} }; });
      }).then(function (res) {
        if (res.j.ok) {
          var msg = res.j.message || '验证码已发送，请检查邮箱（包括垃圾箱）。';
          if (res.j.devCode) msg += ' 测试验证码：' + res.j.devCode;
          showNotice(msg + ' 10 分钟内有效。', true);
          startCountdown(60);
          if (boxes[0]) boxes[0].focus();
        } else {
          var m = res.j.error || '验证码发送失败，请稍后再试';
          showNotice(m, false);
          sendBtn.disabled = false;
          sendBtn.textContent = '发送验证码';
          if (/邮箱/.test(m) && !/已注册|已经注册/.test(m)) fieldError('email', m);
        }
      }).catch(function () {
        showNotice('网络不稳定，验证码没有发出去，请稍后再试。', false);
        sendBtn.disabled = false;
        sendBtn.textContent = '发送验证码';
      });
    });
  }

  /* 密码输入 */
  if (pwEl) {
    pwEl.addEventListener('input', function () { refreshPw(true); });
    pwEl.addEventListener('blur', function () {
      if (pwEl.value && !pwValid(pwEl.value)) fieldError('password', '密码至少 12 位，并同时包含字母和数字');
      refreshPw(false);
    });
  }
  if (pw2El) {
    pw2El.addEventListener('input', function () { refreshPw(true); });
  }

  /* 提交校验 */
  regForm.addEventListener('submit', function (e) {
    clearNotice();
    var ok = true;
    if (!emailOk()) { fieldError('email', '请输入有效的邮箱地址'); ok = false; }
    if (syncCode().length !== 6) { fieldError('code', '请输入 6 位邮箱验证码'); ok = false; }
    if (!pwValid(pwEl.value)) { fieldError('password', '密码至少 12 位，并同时包含字母和数字'); ok = false; }
    if (pwEl.value !== pw2El.value) { fieldError('password2', '两次输入的密码不一致'); ok = false; }
    if (!ok) {
      e.preventDefault();
      var firstErr = regForm.querySelector('.auth-hint.err:not([hidden])');
      if (firstErr && firstErr.dataset.err) {
        var target = firstErr.dataset.err === 'code'
          ? boxes[0]
          : regForm.querySelector('[name="' + firstErr.dataset.err + '"]');
        if (target) target.focus();
      }
      return;
    }
    var btn = regForm.querySelector('.auth-submit');
    if (btn) {
      btn.classList.add('loading');
      btn.disabled = true;
      var txt = btn.querySelector('.auth-submit-text');
      if (txt) txt.textContent = '正在创建…';
    }
  });

  /* 初始化（回填服务端留下的验证码、状态） */
  var initCode = (codeHidden.value || '').replace(/\D/g, '');
  if (initCode) boxes.forEach(function (b, i) { b.value = initCode.charAt(i) || ''; });
  syncCode();
  refreshPw(false);

  /* 浏览器后退恢复页面时，取消按钮的加载态 */
  window.addEventListener('pageshow', function (ev) {
    if (!ev.persisted) return;
    document.querySelectorAll('.auth-submit.loading').forEach(function (b) {
      b.classList.remove('loading');
      b.disabled = false;
    });
    document.querySelectorAll('.auth-submit-text').forEach(function (t) {
      if (t.closest('#loginForm')) t.textContent = '登录';
      else if (t.closest('#registerForm')) t.textContent = '创建账户并进入';
    });
  });
})();