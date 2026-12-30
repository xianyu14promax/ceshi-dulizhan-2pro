/*!
 * pf-json.js —— 前台通用 AJAX / JSON 动态加载器
 *
 * 所有页面需要“内容会变动”的数据块都通过这里向 Flask JSON 接口取数：
 *   - 统一超时（8 秒）、same-origin 携带 Cookie、Accept: application/json
 *   - 统一校验 HTTP 状态与业务字段 ok === true
 *   - 成功：清理旧错误条 → 调用页面的 render(data, el) 重绘数据块
 *   - 失败：在数据块旁插入 .pf-ajax-error 提示条（含「重试」按钮），点一下重新加载
 *   - 每个数据块会写入 data-ajax-state="ok|error" 方便自动化验收与排查
 */
(function () {
  'use strict';

  var TIMEOUT = 8000;

  function t(key, fallback) {
    if (window.PF && typeof window.PF.t === 'function') return window.PF.t(key, fallback);
    var d = (window.PF_BOOTSTRAP && window.PF_BOOTSTRAP.i18n) || {};
    return (typeof d[key] === 'string' && d[key]) ? d[key] : (fallback || key);
  }

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /* 满分 5 星：单颗星按 fill 百分比填充（与模板里的 .star-part 结构一致） */
  function starParts(rating) {
    var r = Number(rating) || 0;
    var svg = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1L12 2z"/></svg>';
    var html = '';
    for (var i = 1; i <= 5; i++) {
      var frac = Math.max(0, Math.min(1, r - (i - 1)));
      html += '<span class="star-part" style="--fill: ' + (frac * 100).toFixed(1) + '%">' + svg +
        '<span class="star-part-on" aria-hidden="true">' + svg + '</span></span>';
    }
    return html;
  }

  /* 整颗星：评分 >= i 时点亮（与模板里的 svg.on 结构一致） */
  function starIcons(rating) {
    var r = Number(rating) || 0;
    var out = '';
    for (var i = 1; i <= 5; i++) {
      out += '<svg class="' + (r >= i ? 'on' : '') + '" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1L12 2z"/></svg>';
    }
    return out;
  }

  function getJSON(url) {
    var ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    var timer = null;
    if (ctrl) timer = setTimeout(function () { ctrl.abort(); }, TIMEOUT);
    var opts = {
      method: 'GET',
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
    };
    if (ctrl) opts.signal = ctrl.signal;
    return fetch(url, opts).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok || !data || data.ok === false) {
          var err = new Error((data && data.error) || ('HTTP ' + res.status));
          err.status = res.status;
          throw err;
        }
        return data;
      });
    }).finally(function () { if (timer) clearTimeout(timer); });
  }

  function clearError(anchor) {
    if (!anchor) return;
    var old = anchor.__pfErrorEl;
    if (old && old.parentNode) old.parentNode.removeChild(old);
    anchor.__pfErrorEl = null;
  }

  /* 在 anchor 后面（或 container 内部末尾）显示一条加载失败提示 + 重试按钮 */
  function showError(anchor, onRetry, opts) {
    if (!anchor) return;
    opts = opts || {};
    clearError(anchor);
    var bar = document.createElement('div');
    bar.className = 'pf-ajax-error';
    bar.setAttribute('role', 'alert');
    bar.setAttribute('data-ajax-error-for', opts.name || 'block');
    var msg = document.createElement('span');
    msg.className = 'pf-ajax-error-text';
    msg.textContent = opts.message || t('ajax_error', '数据加载失败，请检查网络后重试');
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'pf-ajax-retry';
    btn.textContent = t('ajax_retry', '重试');
    btn.addEventListener('click', function () {
      clearError(anchor);
      if (typeof onRetry === 'function') onRetry();
    });
    bar.appendChild(msg);
    bar.appendChild(btn);
    if (opts.container) opts.container.appendChild(bar);
    else if (anchor.parentNode) anchor.parentNode.insertBefore(bar, anchor.nextSibling);
    anchor.__pfErrorEl = bar;
  }

  /* 加载一个数据块：成功重绘，失败显示错误条并提供重试 */
  function loadBlock(el, opts) {
    if (!el) return Promise.resolve(null);
    var anchor = opts.errorAnchor || el;
    el.setAttribute('data-ajax-state', 'loading');
    el.setAttribute('aria-busy', 'true');
    return getJSON(opts.url).then(function (data) {
      clearError(anchor);
      opts.render(data, el);
      el.setAttribute('data-ajax-state', 'ok');
      el.removeAttribute('aria-busy');
      return data;
    }).catch(function (err) {
      el.setAttribute('data-ajax-state', 'error');
      el.removeAttribute('aria-busy');
      showError(anchor, function () { loadBlock(el, opts); }, {
        message: opts.error,
        container: opts.errorContainer,
        name: opts.name || (opts.url || '').split('?')[0],
      });
      if (typeof opts.onError === 'function') opts.onError(err);
      return null;
    });
  }

  window.PFAjax = {
    TIMEOUT: TIMEOUT,
    t: t,
    esc: esc,
    starParts: starParts,
    starIcons: starIcons,
    getJSON: getJSON,
    showError: showError,
    clearError: clearError,
    loadBlock: loadBlock,
  };
})();