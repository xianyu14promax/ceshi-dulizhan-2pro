(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var i18n = (window.PF_BOOTSTRAP && PF_BOOTSTRAP.i18n) || {};
  function t(key, fallback) {
    if (window.PF && typeof PF.t === 'function') return PF.t(key, fallback);
    return i18n[key] || fallback;
  }
  function escHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /* ---------- FAQ：按分类通过 AJAX 从 /api/faqs?cat=... 动态加载（faqs 表） ---------- */
  var form = $('supportSearchForm');
  var input = $('supportSearch');
  var filters = Array.prototype.slice.call(document.querySelectorAll('.support-filter'));
  var listEl = $('supportFaqList');
  var empty = $('supportFaqEmpty');
  var SUPPORT_CATS = filters.map(function (btn) { return btn.dataset.filter; }).filter(Boolean);
  // 支持带参数入口 /support?cat=returns 等：首屏就按 URL 里的分类加载 FAQ
  function initialCat() {
    try {
      var c = new URLSearchParams(window.location.search).get('cat') || 'all';
      return SUPPORT_CATS.indexOf(c) !== -1 ? c : 'all';
    } catch (e) { return 'all'; }
  }
  var activeCat = initialCat();
  var items = [];
  var faqSeq = 0;

  function norm(s) {
    return String(s || '').toLowerCase().replace(/\s+/g, '');
  }

  function setOpen(item, open) {
    if (!item) return;
    item.classList.toggle('is-open', open);
    var btn = item.querySelector('.support-faq-q');
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function applyFilter() {
    var query = norm(input ? input.value : '');
    // 严格子串匹配；中文常把词拆开说（如「清洗喂食器」vs「喂食器怎么清洗」），
    // 当严格匹配 0 条时退回「查询里的字/字母全部出现」的宽松匹配。
    function hit(item, loose) {
      var catOk = activeCat === 'all' || item.dataset.cat === activeCat;
      if (!catOk) return false;
      if (!query) return true;
      var hay = norm(item.textContent);
      if (hay.indexOf(query) !== -1) return true;
      if (!loose) return false;
      for (var i = 0; i < query.length; i++) {
        if (hay.indexOf(query.charAt(i)) === -1) return false;
      }
      return true;
    }
    var visible = 0;
    items.forEach(function (item) {
      var show = hit(item, false);
      item.hidden = !show;
      if (show) visible++;
    });
    if (visible === 0 && query.length >= 2) {
      items.forEach(function (item) {
        var show = hit(item, true);
        item.hidden = !show;
        if (show) visible++;
      });
    }
    if (empty) empty.hidden = visible !== 0;
    if (visible) {
      var openVisible = items.some(function (item) {
        return !item.hidden && item.classList.contains('is-open');
      });
      if (!openVisible) {
        setOpen(items.find(function (item) { return !item.hidden; }), true);
      }
    }
  }

  function bindFaqItems() {
    items = listEl ? Array.prototype.slice.call(listEl.querySelectorAll('.support-faq-item')) : [];
    items.forEach(function (item) {
      var btn = item.querySelector('.support-faq-q');
      if (!btn) return;
      btn.addEventListener('click', function () {
        var willOpen = !item.classList.contains('is-open');
        items.forEach(function (other) { if (other !== item) setOpen(other, false); });
        setOpen(item, willOpen);
        resetExpandAll();
      });
    });
  }

  /* ---------- 展开全部 / 收起全部 ---------- */
  var expandBtn = $('supportExpandAll');
  function resetExpandAll() {
    if (!expandBtn) return;
    expandBtn.setAttribute('aria-expanded', 'false');
    expandBtn.textContent = expandBtn.dataset.expand || '';
  }
  if (expandBtn) {
    expandBtn.addEventListener('click', function () {
      var open = expandBtn.getAttribute('aria-expanded') !== 'true';
      items.forEach(function (item) { if (!item.hidden) setOpen(item, open); });
      expandBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      expandBtn.textContent = open ? (expandBtn.dataset.collapse || '') : (expandBtn.dataset.expand || '');
    });
  }

  function faqPreview(s) {
    s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    return s.length > 46 ? s.slice(0, 46) + '…' : s;
  }

  function faqHtml(f, idx) {
    var n = ('0' + (idx + 1)).slice(-2);
    var open = idx === 0;
    return '<article class="support-faq-item' + (open ? ' is-open' : '') + '" data-cat="' + escHtml(f.category) + '" data-faq-id="' + escHtml(f.id) + '">' +
      '<button class="support-faq-q" type="button" id="supportFaqQ' + (idx + 1) + '" aria-expanded="' + (open ? 'true' : 'false') + '" aria-controls="supportFaqA' + (idx + 1) + '">' +
        '<span class="support-faq-num" aria-hidden="true">' + n + '</span>' +
        '<span class="support-faq-q-text">' + escHtml(f.display_question) + '<span class="support-faq-preview">' + escHtml(faqPreview(f.display_answer)) + '</span></span>' +
        '<span class="support-faq-plus" aria-hidden="true"></span>' +
      '</button>' +
      '<div class="support-faq-a" id="supportFaqA' + (idx + 1) + '" role="region" aria-labelledby="supportFaqQ' + (idx + 1) + '">' +
        '<div class="support-faq-a-inner"><p>' + escHtml(f.display_answer) + '</p></div>' +
      '</div>' +
    '</article>';
  }

  function renderFaqs(list) {
    if (!listEl) return;
    listEl.innerHTML = (list || []).map(faqHtml).join('');
    bindFaqItems();
    resetExpandAll();
    applyFilter();
  }

  function loadFaqs(cat) {
    if (!listEl || !window.PFAjax) { applyFilter(); return; }
    var seq = ++faqSeq;
    listEl.setAttribute('data-ajax-state', 'loading');
    PFAjax.getJSON('/api/faqs?cat=' + encodeURIComponent(cat || 'all')).then(function (data) {
      if (seq !== faqSeq) return;
      PFAjax.clearError(listEl);
      listEl.setAttribute('data-ajax-state', 'ok');
      renderFaqs(data.items || []);
    }).catch(function () {
      if (seq !== faqSeq) return;
      listEl.setAttribute('data-ajax-state', 'error');
      PFAjax.showError(listEl, function () { loadFaqs(activeCat); }, {
        name: 'support-faqs',
        container: listEl.parentNode,
      });
      applyFilter();
    });
  }

  function syncFilterButtons(cat) {
    filters.forEach(function (btn) {
      var on = btn.dataset.filter === cat;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function syncCatInUrl(cat) {
    try {
      var url = new URL(window.location.href);
      if (cat && cat !== 'all') url.searchParams.set('cat', cat);
      else url.searchParams.delete('cat');
      window.history.replaceState(null, '', url.toString());
    } catch (e) { /* 低版本浏览器忽略地址同步 */ }
  }

  function setCategory(cat) {
    activeCat = cat || 'all';
    syncFilterButtons(activeCat);
    syncCatInUrl(activeCat);
    // 切换分类时带参数重新请求 JSON：/api/faqs?cat=orders / shipping / returns / product
    loadFaqs(activeCat);
  }

  function goFaq() {
    var faq = $('faq');
    if (faq) faq.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  filters.forEach(function (btn) {
    btn.addEventListener('click', function () {
      setCategory(btn.dataset.filter);
    });
  });

  if (input) {
    var timer = null;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(applyFilter, 120);
    });
    input.addEventListener('search', applyFilter);
  }

  if (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!input) return;
      // A fresh hero search should look across every topic, not only the selected category.
      if (activeCat !== 'all') setCategory('all');
      else applyFilter();
      goFaq();
    });
  }

  Array.prototype.slice.call(document.querySelectorAll('.support-chip')).forEach(function (chip) {
    chip.addEventListener('click', function () {
      if (!input) return;
      input.value = chip.dataset.q || chip.textContent.trim();
      setCategory('all');
      goFaq();
    });
  });

  // 先用后端渲染的 9 条 FAQ 绑定交互（无 JS 兜底），再按当前分类（URL 参数或 all）用 AJAX 拉最新数据重绘
  bindFaqItems();
  syncFilterButtons(activeCat);
  loadFaqs(activeCat);

  /* ---------- Copy support email ---------- */
  var copyBtn = $('supportCopyMail');
  var SUPPORT_EMAIL = 'support@purrfeeder.com';

  function legacyCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function flashCopy(label, copied) {
    if (window.PF && typeof PF.showToast === 'function') PF.showToast(label);
    if (!copyBtn) return;
    var span = copyBtn.querySelector('span');
    if (!span) return;
    var original = copyBtn.dataset.originalLabel || span.textContent;
    copyBtn.dataset.originalLabel = original;
    span.textContent = copied ? copyBtn.dataset.copied || original : original;
    window.clearTimeout(copyBtn._timer);
    copyBtn._timer = window.setTimeout(function () {
      span.textContent = original;
    }, 1800);
  }

  if (copyBtn) {
    copyBtn.addEventListener('click', function () {
      var done = function (ok) {
        flashCopy(ok ? (copyBtn.dataset.copied || t('support_contact_copied', 'Email copied')) : (copyBtn.dataset.failed || t('support_contact_copy_fail', 'Copy failed')), ok);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(SUPPORT_EMAIL).then(function () { done(true); }, function () { done(legacyCopy(SUPPORT_EMAIL)); });
      } else {
        done(legacyCopy(SUPPORT_EMAIL));
      }
    });
  }

  /* ---------- Mailto composer ---------- */
  var mailBtn = $('supportMailBtn');
  var topic = $('supportTopic');
  var order = $('supportOrder');

  function buildMailto() {
    var typeText = topic && topic.options[topic.selectedIndex] ? topic.options[topic.selectedIndex].text : '';
    var orderNo = order ? order.value.trim() : '';
    var subject = t('support_mail_subject_prefix', 'PurrFeeder Support | ') + typeText + (orderNo ? ' · ' + orderNo : '');
    var orderValue = orderNo || t('support_mail_body_order_na', 'Not provided');
    var lines = [
      t('support_mail_body_intro', 'Hello PurrFeeder Support,'),
      '',
      t('support_mail_body_type', 'Question type: ') + typeText,
      t('support_mail_body_order', 'Order number: ') + orderValue,
      '',
      t('support_mail_body_desc', 'What happened:'),
      ''
    ];
    return 'mailto:' + SUPPORT_EMAIL + '?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(lines.join('\n'));
  }

  if (mailBtn) {
    mailBtn.addEventListener('click', function () {
      window.location.href = buildMailto();
    });
  }
})();