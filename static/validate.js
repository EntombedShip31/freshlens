/* 食安慧眼 · 表单前端校验公共助手（全站所有页面底部加载，挂到 window.SHForm）
   约定：每个 .v3-field 里放一个 <p class="field-err" hidden></p> 作为红字错误位。
   提供三个方法：
     SHForm.setError(input, msg)  给单个输入框显示 / 清除字段级红字
     SHForm.clearOnInput(form)    用户重新输入或切换选项时自动清掉该字段的错误
     SHForm.validate(rules)       按规则列表逐项校验；rules = [{ el, check(value) -> 错误文字或 '' }]
                                  全部通过返回 true；否则聚焦第一处出错输入框并返回 false */
(function () {
  'use strict';

  // 找到输入框所在字段容器里的红字提示位
  function setError(input, msg) {
    if (!input) return;
    var field = input.closest('.v3-field') || input.parentElement;
    var tip = field ? field.querySelector('.field-err') : null;
    if (tip) {
      tip.textContent = msg || '';
      tip.hidden = !msg;
    }
    if (msg) {
      input.setAttribute('aria-invalid', 'true');
      input.classList.add('is-invalid');
    } else {
      input.removeAttribute('aria-invalid');
      input.classList.remove('is-invalid');
    }
  }

  // 重新输入时自动清除该输入框的红色错误提示
  function clearOnInput(form) {
    if (!form) return;
    function clear(e) {
      var t = e.target;
      if (t && t.classList && t.classList.contains('is-invalid')) setError(t, '');
    }
    form.addEventListener('input', clear);
    form.addEventListener('change', clear);
  }

  // 统一执行一组校验规则，返回是否全部通过
  function validate(rules) {
    var first = null;
    rules.forEach(function (rule) {
      var el = rule.el;
      if (!el) return;
      var msg = '';
      try { msg = rule.check(el.value, el) || ''; } catch (err) { msg = ''; }
      setError(el, msg);
      if (msg && !first) first = el;
    });
    if (first) {
      try { first.focus(); } catch (err) { /* 忽略 */ }
      if (window.shToast) shToast('请检查标红的输入项', 'bad');
      return false;
    }
    return true;
  }

  // 批次新建表单校验：页面（批次检测首页 / 到货批次页）共用同一套规则，
  // 与后端 new_batch 的 BATCH_CODE_RE、长度限制保持一致
  var BATCH_CODE_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$/;
  function validateBatchForm(form) {
    if (!form) return false;
    var code = form.querySelector('[name="code"]');
    var supplier = form.querySelector('[name="supplier"]');
    var food = form.querySelector('[name="food"]');
    var arrival = form.querySelector('[name="arrival_date"]');
    return validate([
      { el: code, check: function (v) {
        v = (v || '').trim();
        if (!v) return '请填写批次编码';
        if (!BATCH_CODE_RE.test(v)) return '批次编码需为 2-32 位字母、数字、点、横线或下划线，例如 BT20261221-01';
        return '';
      } },
      { el: supplier, check: function (v) {
        v = (v || '').trim();
        if (!v) return '请填写供应商名称';
        if (v.length > 64) return '供应商名称最多 64 个字';
        return '';
      } },
      { el: food, check: function (v) {
        return v ? '' : '请选择食材品类';
      } },
      { el: arrival, check: function (v) {
        v = (v || '').trim();
        if (!v) return '请选择到货日期';
        if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return '到货日期格式应为 YYYY-MM-DD';
        var d = new Date(v + 'T00:00:00');
        if (isNaN(d.getTime())) return '到货日期不是有效日期';
        return '';
      } }
    ]);
  }

  window.SHForm = { setError: setError, clearOnInput: clearOnInput, validate: validate,
                    validateBatchForm: validateBatchForm };
})();