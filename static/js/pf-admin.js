/* PurrFeeder 商家后台（Flask 版）——全部数据来自 /api/admin/*，写入 PostgreSQL 数据库 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
  const money = n => '$' + (Number(n) || 0).toFixed(2);
  const imgUrl = src => {
    if (!src) return '/static/images/product_1.png';
    if (/^(https?:)?\/\//.test(src) || src.indexOf('data:') === 0) return src;
    if (src.charAt(0) === '/') return src;
    return '/static/' + src.replace(/^\/+/, '');
  };

  let toastTimer = null;
  function showToast(msg) {
    const el = $('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  const MODULES = {
    dashboard: { title: '数据看板', sub: '实时经营指标 · 转化漏斗 · 近 7 日订单趋势' },
    products: { title: '商品管理', sub: '改价 · 库存 · 上下架，保存后前台立即生效' },
    orders: { title: '订单管理', sub: '按下单 → 发货 → 运输中 → 已签收逐级推进履约' },
    returns: { title: '售后审核', sub: '审核前台提交的退换 / 保修申请，结果同步到前台账户页' },
    coupons: { title: '优惠码', sub: '新建与启停优惠码，前台结算页实时校验并核销' },
    users: { title: '用户与订阅', sub: '注册买家账号与邮件订阅名单管理' },
    home: { title: '轮播与热销', sub: '管理首页轮播图、热门产品展示顺序，保存后前台首页立即生效' },
    reviews: { title: '评论管理', sub: '查看 / 搜索 / 隐藏 / 设为精选 / 删除商品评论，精选评论会在首页热门评论区展示' }
  };

  const ORDER_TABS = [
    { key: 'all', label: '全部', title: '全部订单' },
    { key: 'unpaid', label: '待付款', title: '买家已下单、尚未完成支付' },
    { key: '0', label: '待发货', title: '已付款、等待填写物流单号发货（订单状态显示为「已下单」）' },
    { key: '1', label: '已发货', title: '已填写物流单号，等待承运商揽收，可「转为运输中」' },
    { key: '2', label: '运输中', title: '承运商运输途中，可「确认签收」' },
    { key: '3', label: '已签收', title: '买家已签收，履约完成' },
    { key: 'aftersale', label: '售后 / 已退款', title: '售后是独立标记：可与履约状态重叠，不计入左侧各状态数量', aftersale: true }
  ];
  const RETURN_TABS = [
    { key: 'all', label: '全部' },
    { key: '待审核', label: '待审核' },
    { key: '已通过', label: '已通过（退款处理中）' },
    { key: '已退款', label: '已退款' },
    { key: '已驳回', label: '已驳回' }
  ];
  const CAT_NAMES = { main: '主机', parts: '配件', consumables: '耗材' };
  const CARRIERS = ['顺丰国际', 'DHL', 'FedEx', 'UPS', '菜鸟直邮'];
  /* 各物流公司的单号格式：用于发货弹窗自动生成单号、提示格式（后端同规则校验错配） */
  const CARRIER_FORMATS = {
    '顺丰国际': { hint: 'SF 开头 + 10~13 位数字，例如 SF7000003151', gen: () => 'SF7' + randDigits(9) },
    'DHL': { hint: '10 位数字，例如 4800001234', gen: () => '48' + randDigits(8) },
    'FedEx': { hint: '12~15 位数字，例如 740000123456', gen: () => '74' + randDigits(10) },
    'UPS': { hint: '1Z 开头 + 16 位字母数字，例如 1Z999AA10000012345', gen: () => '1Z999AA1' + randDigits(10) },
    '菜鸟直邮': { hint: 'LP 开头 + 10~16 位数字，例如 LP6000001234567', gen: () => 'LP6' + randDigits(12) }
  };
  function randDigits(n) {
    let s = '';
    for (let i = 0; i < n; i++) s += Math.floor(Math.random() * 10);
    return s;
  }
  function genTrackingNo(carrier) {
    const fmt = CARRIER_FORMATS[carrier];
    if (fmt) return fmt.gen();
    const d = new Date();
    const ymd = '' + d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0');
    return 'PF' + ymd + String(Math.floor(1000 + Math.random() * 9000));
  }
  function fmtClock(d) {
    return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0') + ':' + String(d.getSeconds()).padStart(2, '0');
  }
  function copyToClipboard(text, okMsg) {
    const done = () => showToast(okMsg || '已复制');
    const fallback = () => {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        done();
      } catch (e) { showToast('复制失败，请手动选择单号复制'); }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else {
      fallback();
    }
  }

  const state = { isAdmin: false, user: null, gateErr: '' };
  let currentModule = 'dashboard';
  let modalOpen = false;
  let pollTimer = null;
  const prodState = { cat: 'all', status: 'all', keyword: '', sort: 'id', page: 1, pageSize: 10, selected: new Set(), totalInCat: 0 };
  const orderState = { status: 'all', keyword: '', page: 1, pageSize: 10, totalPages: 1, updatedAt: null, selected: new Set() };
  const returnState = { status: 'all' };
  const reviewState = { productId: '', flag: 'all', keyword: '' };
  const store = {
    products: [], coupons: [], users: [], subscribers: [], categories: [], imageOptions: [],
    banners: [], hotProducts: [], hotAvailable: [], hotMax: 8,
    reviews: [], reviewProducts: [], reviewCounts: {}
  };

  /* ================= 接口封装 ================= */
  async function api(path, opts) {
    opts = opts || {};
    const init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    try {
      const res = await fetch('/api/admin' + path, init);
      let data = null;
      try { data = await res.json(); } catch (e) { data = null; }
      if (!data || typeof data !== 'object') data = { ok: false, error: '服务器返回异常（HTTP ' + res.status + '）' };
      data.status = res.status;
      if (res.status === 401 && path !== '/login') {
        state.isAdmin = false;
        state.user = null;
        applyAuthGate();
      }
      return data;
    } catch (err) {
      return { ok: false, status: 0, error: '网络异常，请确认服务已启动：' + ((err && err.message) || '') };
    }
  }

  /* ================= 模态框 ================= */
  function openModal(opts) {
    $('admModalTitle').textContent = opts.title || '';
    $('admModalBody').innerHTML = opts.bodyHtml || '';
    $('admModalFoot').innerHTML = opts.footHtml || '';
    const overlay = $('admOverlay');
    overlay.classList.add('show');
    overlay.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    modalOpen = true;
    if (typeof opts.onMount === 'function') opts.onMount();
  }
  function closeModal() {
    const overlay = $('admOverlay');
    if (!overlay) return;
    overlay.classList.remove('show');
    overlay.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    modalOpen = false;
    setTimeout(() => {
      if (modalOpen) return;
      $('admModalBody').innerHTML = '';
      $('admModalFoot').innerHTML = '';
    }, 230);
  }
  $('admModalClose').addEventListener('click', closeModal);
  $('admOverlay').addEventListener('click', e => { if (e.target === $('admOverlay')) closeModal(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && modalOpen) closeModal(); });

  function confirmModal(opts) {
    openModal({
      title: opts.title,
      bodyHtml: `<p class="adm-modal-text">${opts.message}</p>`,
      footHtml: `<button class="adm-btn" type="button" id="admConfirmCancel">取消</button>` +
        `<button class="adm-btn ${opts.danger ? 'danger' : 'primary'}" type="button" id="admConfirmOk">${esc(opts.okText || '确认')}</button>`,
      onMount() {
        $('admConfirmCancel').addEventListener('click', closeModal);
        $('admConfirmOk').addEventListener('click', () => {
          closeModal();
          if (typeof opts.onConfirm === 'function') opts.onConfirm();
        });
      }
    });
  }
  function showFormErr(el, msg) {
    if (!el) { showToast(msg); return; }
    el.hidden = false;
    el.textContent = msg;
  }

  /* ================= 权限门禁 ================= */
  function applyAuthGate() {
    if (state.isAdmin) {
      $('admGate').hidden = true;
      $('admShell').hidden = false;
      const name = (state.user && (state.user.name || state.user.username)) || '管理员';
      const idEl = document.querySelector('.adm-identity');
      if (idEl) idEl.innerHTML = `<span class="adm-avatar">${esc(name.charAt(0) || '管')}</span>${esc(name)}`;
      if (!location.hash || !MODULES[location.hash.replace('#', '')]) {
        try { history.replaceState(null, '', '#dashboard'); } catch (e) { /* ignore */ }
      }
      updateNavBadges();
      switchModule(getHashModule());
    } else {
      if (modalOpen) closeModal();
      $('admShell').hidden = true;
      $('admGate').hidden = false;
      $('admAccount').value = '';
      $('admPwd').value = '';
      const errEl = $('admLoginErr');
      if (state.gateErr) {
        errEl.hidden = false;
        errEl.textContent = state.gateErr;
      } else {
        errEl.hidden = true;
        errEl.textContent = '';
      }
    }
  }

  async function doAdminLogin(account, pwd) {
    const errEl = $('admLoginErr');
    const acc = String(account || '').trim();
    if (!acc || !pwd) {
      errEl.hidden = false;
      errEl.textContent = '请输入管理员账号和密码';
      return;
    }
    const btn = $('admLoginBtn');
    btn.disabled = true;
    const res = await api('/login', { method: 'POST', body: { account: acc, password: pwd } });
    btn.disabled = false;
    if (res.ok) {
      state.isAdmin = true;
      state.user = res.user;
      state.gateErr = '';
      errEl.hidden = true;
      errEl.textContent = '';
      showToast('管理员登录成功');
      applyAuthGate();
    } else {
      errEl.hidden = false;
      errEl.textContent = res.error || '管理员账号或密码错误（演示账号 admin / 123456）';
    }
  }
  $('admLoginForm').addEventListener('submit', e => {
    e.preventDefault();
    doAdminLogin($('admAccount').value, $('admPwd').value);
  });
  $('admQuickLogin').addEventListener('click', () => {
    $('admAccount').value = 'admin';
    $('admPwd').value = '123456';
    doAdminLogin('admin', '123456');
  });
  $('admLogout').addEventListener('click', async () => {
    await api('/logout', { method: 'POST' });
    state.isAdmin = false;
    state.user = null;
    state.gateErr = '';
    showToast('已退出后台');
    applyAuthGate();
  });

  /* ================= 路由 ================= */
  function getHashModule() {
    const h = (location.hash || '').replace('#', '');
    return MODULES[h] ? h : 'dashboard';
  }
  async function updateNavBadges() {
    if (!state.isAdmin) return;
    const [o, r] = await Promise.all([api('/orders?status=all'), api('/returns')]);
    if (!state.isAdmin) return;
    const pendingOrders = (o.ok && o.counts) ? (Number(o.counts['0']) || 0) : 0;
    const pendingReturns = (r.ok && r.counts) ? (Number(r.counts['待审核']) || 0) : 0;
    const bo = $('navBadgeOrders'), br = $('navBadgeReturns');
    if (bo) { bo.hidden = pendingOrders === 0; bo.textContent = pendingOrders > 0 ? String(pendingOrders) : ''; }
    if (br) { br.hidden = pendingReturns === 0; br.textContent = pendingReturns > 0 ? String(pendingReturns) : ''; }
  }
  function switchModule(mod) {
    if (!MODULES[mod]) mod = 'dashboard';
    currentModule = mod;
    document.querySelectorAll('#admNav a').forEach(a => a.classList.toggle('active', a.dataset.module === mod));
    document.querySelectorAll('.adm-panel').forEach(p => { p.hidden = p.dataset.panel !== mod; });
    $('admPageTitle').textContent = MODULES[mod].title;
    $('admPageSub').textContent = MODULES[mod].sub;
    renderModule(mod);
  }
  async function renderModule(mod) {
    if (!state.isAdmin) return;
    try {
      if (mod === 'dashboard') await renderDashboard();
      else if (mod === 'products') await renderProducts();
      else if (mod === 'orders') await renderOrdersAdmin();
      else if (mod === 'returns') await renderReturnsAdmin();
      else if (mod === 'coupons') await renderCoupons();
      else if (mod === 'users') await renderUsers();
      else if (mod === 'home') await renderHomeModule();
      else if (mod === 'reviews') await renderReviewsAdmin();
    } catch (err) {
      showToast('页面渲染失败：' + ((err && err.message) || err));
    }
  }
  window.addEventListener('hashchange', () => {
    if (!state.isAdmin) return;
    if (modalOpen) closeModal();
    switchModule(getHashModule());
  });

  /* ================= 通用徽标 ================= */
  function orderStatusBadge(o) {
    const idx = Math.max(0, Math.min(3, Number(o.statusIndex) || 0));
    if (o.cancelled) {
      return `<span class="adm-tag gray">${esc(o.status || '已取消')}</span>`;
    }
    if (o.unpaid) {
      return `<span class="adm-tag amber">${esc(o.status || '待付款')}</span>`;
    }
    // 不同履约阶段用不同色相：已下单=珊瑚、已发货=紫、运输中=蓝、已签收=绿、已退款=灰
    const cls = o.refunded ? 'gray' : ['coral', 'violet', 'blue', 'green'][idx];
    const name = o.status || ['已下单', '已发货', '运输中', '已签收'][idx] || '已下单';
    let html = `<span class="adm-tag ${cls}">${esc(name)}</span>`;
    if (o.afterSaleStatus && !(o.refunded && o.afterSaleStatus === '已退款')) {
      // 售后是独立维度：用虚线描边的浅色徽标与履约状态区分；待审核=珊瑚（待处理）、已通过=青、已退款=绿、驳回=灰
      const scls = o.afterSaleStatus === '待审核' ? 'coral'
        : (o.afterSaleStatus === '已通过' ? 'teal' : (o.afterSaleStatus === '已退款' ? 'green' : 'gray'));
      html += `<span class="adm-tag adm-tag-as ${scls}" title="售后标记（独立于订单履约状态）">售后：${esc(o.afterSaleStatus)}</span>`;
    }
    return html;
  }
  function returnStatusBadge(status) {
    const map = { '待审核': 'coral', '已通过': 'teal', '已退款': 'green', '已驳回': 'gray' };
    const label = status === '已通过' ? '已通过（退款处理中）' : status;
    return `<span class="adm-tag ${map[status] || 'gray'}">${esc(label || '—')}</span>`;
  }
  function fmtTime(v) {
    if (!v) return '—';
    const raw = String(v);
    const d = new Date(raw.replace(' ', 'T'));
    if (isNaN(d.getTime())) return raw;
    return d.toLocaleString('zh-CN', { hour12: false });
  }

  /* ================= 模块 1：数据看板 ================= */
  const TODO_ICONS = {
    ship: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 6.5h11v10h-11z"/><path d="M13.5 9.5h4l3 3v4h-7z"/><circle cx="6.5" cy="18.5" r="1.8"/><circle cx="17" cy="18.5" r="1.8"/></svg>',
    returns: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9h13a4 4 0 0 1 0 8H8"/><path d="m8 5-4 4 4 4"/></svg>',
    stock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7.5 12 3l9 4.5-9 4.5-9-4.5Z"/><path d="M3 7.5v9L12 21l9-4.5v-9"/><path d="M12 12v9"/></svg>',
    unpaid: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>'
  };
  async function renderDashboard() {
    const [res, ordersRes] = await Promise.all([
      api('/overview'),
      api('/orders?status=all'),
      fetchProducts().catch(() => false)
    ]);
    if (!res.ok || !res.stats) { if (res.status !== 401) showToast(res.error || '看板数据加载失败'); return; }
    const s = res.stats;

    /* 待办条：待发货 / 待审核售后 / 库存预警 / 待付款（点击卡片跳对应列表并带上筛选） */
    const orderCounts = (ordersRes && ordersRes.ok && ordersRes.counts) || {};
    const products = Array.isArray(store.products) ? store.products : [];
    const lowStock = products.filter(p => Number(p.stock) > 0 && Number(p.stock) < 30).length;
    const soldOut = products.filter(p => Number(p.stock) === 0).length;
    const todos = [
      { key: 'ship', label: '待发货订单', num: Number(s.pendingOrders) || 0, hint: '已付款，等待填写物流单号', color: '#2F6B63', icon: 'ship' },
      { key: 'returns', label: '待审核售后', num: Number(s.pendingReturns) || 0, hint: '退换 / 保修申请等待审核', color: '#E07A5F', icon: 'returns' },
      { key: 'low', label: '库存预警', num: lowStock, hint: soldOut > 0 ? '库存不足 30 件 · 另有 ' + soldOut + ' 件已售罄' : '库存不足 30 件的商品', color: '#C98A2B', icon: 'stock' },
      { key: 'unpaid', label: '待付款订单', num: Number(orderCounts.unpaid) || 0, hint: '买家下单后尚未完成支付', color: '#5B6770', icon: 'unpaid' }
    ];
    const todoTotal = todos.reduce((a, t) => a + t.num, 0);
    const todoSub = $('dashTodoSub');
    if (todoSub) todoSub.textContent = todoTotal > 0 ? '共 ' + todoTotal + ' 项待处理 · 点击卡片直达对应列表' : '当前没有待处理事项 · 点击卡片查看对应列表';
    $('dashTodo').innerHTML = todos.map(t => `
      <button type="button" class="adm-todo-item${t.num === 0 ? ' zero' : ''}" data-todo="${t.key}" aria-label="${esc(t.label)}：${t.num}">
        <span class="adm-todo-main">
          <span class="adm-todo-label">${esc(t.label)}</span>
          <span class="adm-todo-num">${t.num}</span>
          <span class="adm-todo-hint">${esc(t.hint)}</span>
        </span>
        <span class="adm-todo-icon" style="background:${t.color}" aria-hidden="true">${TODO_ICONS[t.icon] || ''}</span>
      </button>`).join('');

    const cards = [
      { label: '独立访客数（UV）', value: String(s.visitors), target: 'events 表按访客 vid 去重统计' },
      { label: '加购率', value: Number(s.addCartRate).toFixed(1) + '%', target: '目标 ≥8%（加购访客 ÷ 独立访客）' },
      { label: '支付转化率', value: Number(s.conversionRate).toFixed(2) + '%', target: '已支付访客数 ÷ 独立访客数' },
      { label: '弃购率', value: s.hasCheckout ? Number(s.cartAbandonRate).toFixed(1) + '%' : '—', target: '未支付放弃的结算访客占比（1 − 支付访客 ÷ 发起结算访客）' },
      { label: '累计订单 / 成交金额', value: s.orderCount + ' 笔 / ' + money(s.revenue), small: true, wide: true, target: '已支付且未退款的订单笔数与实付总额' },
      { label: '邮件订阅人数', value: String(s.subscriberCount), wide: true, target: 'subscriptions 中有效（active）去重邮箱' }
    ];
    $('dashStats').innerHTML = cards.map(c => `
      <div class="adm-stat${c.alert ? ' alert' : ''}${c.wide ? ' wide' : ''}">
        ${c.alert ? '<span class="adm-stat-dot" aria-hidden="true"></span>' : ''}
        <div class="adm-stat-label">${esc(c.label)}</div>
        <div class="adm-stat-value${c.small ? ' sm' : ''}">${esc(c.value)}</div>
        <div class="adm-stat-target">${esc(c.target)}</div>
      </div>`).join('');

    const funnel = s.funnel || [];
    const first = funnel[0] ? funnel[0].users : 0;
    const colors = ['#2F6B63', '#3D7E74', '#5B968D', '#E07A5F'];
    $('dashFunnel').innerHTML = funnel.map((f, i) => {
      const prev = i === 0 ? f.users : (funnel[i - 1] ? funnel[i - 1].users : 0);
      const widthPct = first > 0 ? Math.max(6, Math.round((f.users / first) * 100)) : 6;
      const conv = i === 0 ? '100%' : (prev > 0 ? ((f.users / prev) * 100).toFixed(1) + '%' : '0%');
      const extra = f.key === 'purchase' ? `（有效支付订单 ${s.purchaseOrders} 笔）` : '';
      const text = `${f.name}：${f.users} 人（占上层 ${conv}）${extra}`;
      return `<div class="adm-funnel-row">
        <div class="adm-funnel-name">${esc(f.name)}</div>
        <div class="adm-funnel-track">
          <div class="adm-funnel-bar" style="width:${widthPct}%;background:${colors[i] || colors[colors.length - 1]}"></div>
          <span class="adm-funnel-text" title="${esc(text)}">${esc(text)}</span>
        </div>
      </div>`;
    }).join('');
    /* 文字默认排在色条右侧（深色字、不压色条）；色条太宽右侧放不下、但条内放得下时，才改为条内白字 */
    $('dashFunnel').querySelectorAll('.adm-funnel-row').forEach(row => {
      const track = row.querySelector('.adm-funnel-track');
      const bar = row.querySelector('.adm-funnel-bar');
      const txt = row.querySelector('.adm-funnel-text');
      if (!track || !bar || !txt) return;
      const trackW = track.clientWidth;
      const barW = bar.getBoundingClientRect().width;
      const textW = txt.scrollWidth;
      if (barW + textW + 28 > trackW && barW >= textW + 28) txt.classList.add('inside');
    });

    const trend = s.trend7d || [];
    const maxTotal = Math.max.apply(null, trend.map(d => Number(d.total) || 0).concat([1]));
    $('dashTrend').innerHTML = trend.map(d => {
      const t = Number(d.total) || 0;
      const pct = t > 0 ? Math.max(6, Math.round((t / maxTotal) * 100)) : 0;
      return `<div class="adm-trend-col" title="${esc(d.date)}：${d.orders} 笔，合计 ${money(t)}">
        <div class="adm-trend-val">${t > 0 ? money(t) : '0'}</div>
        <div class="adm-trend-plot"><div class="adm-trend-bar${t > 0 ? '' : ' zero'}" style="height:${t > 0 ? pct : 2}%"></div></div>
        <div class="adm-trend-label">${esc(d.label)}</div>
      </div>`;
    }).join('');

    const latest = res.latestOrders || [];
    $('dashOrders').innerHTML = `
      <thead><tr><th>订单号</th><th>时间</th><th>买家邮箱</th><th>金额</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>${latest.length ? latest.map(o => {
        const idx = Math.max(0, Math.min(3, Number(o.statusIndex) || 0));
        const canShip = idx === 0 && !o.refunded && !o.unpaid;
        return `<tr>
          <td><b>${esc(o.id)}</b></td>
          <td>${esc(o.date || '—')}</td>
          <td>${esc(o.email || '—')}</td>
          <td>${money(o.total)}</td>
          <td>${orderStatusBadge(o)}</td>
          <td>${canShip
            ? `<button class="adm-btn primary sm" type="button" data-dash-ship="${esc(o.id)}">去发货</button>`
            : `<button class="adm-btn sm" type="button" data-dash-view="${esc(o.id)}">查看</button>`}</td>
        </tr>`;
      }).join('') : '<tr><td colspan="6" class="adm-empty-cell">暂无订单。点击右上角「生成演示数据」，或到前台商城真实下一单。</td></tr>'}</tbody>`;
  }
  $('dashTodo').addEventListener('click', e => {
    const btn = e.target.closest('[data-todo]');
    if (!btn) return;
    const key = btn.dataset.todo;
    if (key === 'ship' || key === 'unpaid') {
      orderState.status = key === 'ship' ? '0' : 'unpaid';
      orderState.keyword = '';
      orderState.page = 1;
      orderState.selected.clear();
      if (getHashModule() === 'orders') renderOrdersAdmin(); else location.hash = '#orders';
    } else if (key === 'returns') {
      returnState.status = '待审核';
      if (getHashModule() === 'returns') renderReturnsAdmin(); else location.hash = '#returns';
    } else if (key === 'low') {
      prodState.status = 'low';
      prodState.cat = 'all';
      prodState.keyword = '';
      prodState.page = 1;
      if (getHashModule() === 'products') renderProducts(); else location.hash = '#products';
    }
  });
  $('dashOrders').addEventListener('click', e => {
    const shipBtn = e.target.closest('[data-dash-ship]');
    if (shipBtn) { openShipModal(shipBtn.dataset.dashShip, false); return; }
    const viewBtn = e.target.closest('[data-dash-view]');
    if (viewBtn) {
      orderState.status = 'all';
      orderState.keyword = viewBtn.dataset.dashView;
      orderState.page = 1;
      orderState.selected.clear();
      if (getHashModule() === 'orders') renderOrdersAdmin();
      else location.hash = '#orders';
    }
  });

  /* ================= 模块 2：商品管理 ================= */
  const LOW_STOCK_LIMIT = 30;
  function prodSortList(list) {
    const s = prodState.sort;
    if (s === 'id') return list;
    const arr = list.slice();
    const byId = (a, b) => a.id - b.id;
    if (s === 'price-asc') arr.sort((a, b) => (Number(a.price) - Number(b.price)) || byId(a, b));
    else if (s === 'price-desc') arr.sort((a, b) => (Number(b.price) - Number(a.price)) || byId(a, b));
    else if (s === 'stock-asc') arr.sort((a, b) => (Number(a.stock) - Number(b.stock)) || byId(a, b));
    else if (s === 'stock-desc') arr.sort((a, b) => (Number(b.stock) - Number(a.stock)) || byId(a, b));
    else if (s === 'sales-desc') arr.sort((a, b) => (Number(b.sales || 0) - Number(a.sales || 0)) || byId(a, b));
    return arr;
  }
  function prodHasActiveFilter() {
    return prodState.cat !== 'all' || prodState.status !== 'all' || prodState.keyword.trim() !== '';
  }
  function getFilteredProducts() {
    const list = store.products;
    const kw = prodState.keyword.trim().toLowerCase();
    const filtered = list.filter(p => {
      if (prodState.cat !== 'all' && p.cat !== prodState.cat) return false;
      if (prodState.status === 'on' && p.onShelf === false) return false;
      if (prodState.status === 'off' && p.onShelf !== false) return false;
      if (prodState.status === 'low' && !(Number(p.stock) > 0 && Number(p.stock) < LOW_STOCK_LIMIT)) return false;
      if (prodState.status === 'soldout' && Number(p.stock) !== 0) return false;
      if (kw) {
        const okName = String(p.name).toLowerCase().indexOf(kw) !== -1;
        const okId = String(p.id) === kw || String(p.id).indexOf(kw) === 0;
        if (!okName && !okId) return false;
      }
      return true;
    });
    return prodSortList(filtered);
  }
  async function fetchProducts() {
    const res = await api('/products');
    if (res.ok && Array.isArray(res.list)) {
      store.products = res.list;
      if (Array.isArray(res.categories)) {
        store.categories = res.categories;
        renderProdCatOptions();
      }
      return true;
    }
    if (res.status !== 401) showToast(res.error || '商品列表加载失败');
    return false;
  }
  function catLabel(slug) {
    const c = store.categories.find(x => x.slug === slug);
    return c ? c.name : (CAT_NAMES[slug] || slug);
  }
  function renderProdCatOptions() {
    const sel = $('prodCat');
    if (!sel) return;
    const cur = prodState.cat;
    sel.innerHTML = '<option value="all">全部分类</option>' +
      store.categories.map(c => `<option value="${esc(c.slug)}">${esc(c.name)}</option>`).join('');
    const exists = cur === 'all' || store.categories.some(c => c.slug === cur);
    if (!exists) prodState.cat = 'all';
    sel.value = prodState.cat;
  }
  function renderProductsTable() {
    const list = getFilteredProducts();
    const totalAll = store.products.length;
    const validIds = {};
    list.forEach(p => { validIds[p.id] = true; });
    Array.from(prodState.selected).forEach(id => { if (!validIds[id]) prodState.selected.delete(id); });

    const totalPages = Math.max(1, Math.ceil(list.length / prodState.pageSize));
    if (prodState.page > totalPages) prodState.page = totalPages;
    if (prodState.page < 1) prodState.page = 1;
    const start = (prodState.page - 1) * prodState.pageSize;
    const rows = list.slice(start, start + prodState.pageSize);
    const selOnPage = rows.filter(p => prodState.selected.has(p.id)).length;
    const allOnPageSelected = rows.length > 0 && selOnPage === rows.length;

    $('prodTable').innerHTML = `
      <thead><tr>
        <th class="adm-col-check"><input type="checkbox" class="adm-check-box" id="prodCheckAll" ${allOnPageSelected ? 'checked' : ''} aria-label="选择本页全部商品" title="全选本页"></th>
        <th>商品</th><th>售价</th><th>库存</th><th>销量</th><th>上架状态</th><th>操作</th>
      </tr></thead>
      <tbody>${rows.length ? rows.map(p => {
        const stock = Number(p.stock) || 0;
        const low = stock > 0 && stock < LOW_STOCK_LIMIT;
        const stockHtml = stock === 0
          ? '<span class="adm-stock-zero">0 件</span><span class="adm-stock-hint" style="color:#B42318">已售罄</span>'
          : (low ? `<span class="adm-stock-low">${stock} 件</span><span class="adm-stock-hint">库存偏低</span>` : `<span class="adm-stock-num">${stock} 件</span>`);
        const on = p.onShelf !== false;
        const price = Number(p.price) || 0;
        const origin = Number(p.originPrice) || 0;
        const offPct = origin > price && price > 0 ? Math.round((origin - price) / origin * 100) : 0;
        const imgCount = Array.isArray(p.images) ? p.images.length : 0;
        const checked = prodState.selected.has(p.id);
        return `<tr data-product-id="${p.id}"${checked ? ' class="is-selected"' : ''}>
          <td class="adm-col-check"><input type="checkbox" class="adm-check-box" data-prod-check="${p.id}" ${checked ? 'checked' : ''} aria-label="选择 ${esc(p.name)}"></td>
          <td>
            <div class="adm-prod-cell">
              <img class="adm-thumb" src="${esc(imgUrl(p.img))}" alt="${esc(p.name)}" loading="lazy" onerror="this.onerror=null;this.src='/static/images/product_1.png'">
              <div class="adm-prod-main">
                <div class="adm-prod-name" title="${esc(p.name)}">${esc(p.name)}</div>
                <div class="adm-prod-meta">
                  <span class="adm-meta-id">#${p.id}</span><span class="sep">·</span>
                  <span class="adm-prod-cat">${esc(catLabel(p.cat))}</span>
                  ${imgCount > 1 ? `<span class="sep">·</span><span>共 ${imgCount} 张图</span>` : ''}
                </div>
              </div>
            </div>
          </td>
          <td>
            <div class="adm-price-now">${money(p.price)}</div>
            ${origin > price ? `<div class="adm-price-was"><span class="adm-origin">${money(p.originPrice)}</span>${offPct > 0 ? `<span class="adm-price-off">-${offPct}%</span>` : ''}</div>` : ''}
          </td>
          <td>${stockHtml}</td>
          <td><span class="adm-sales-num">${Number(p.sales) || 0}</span></td>
          <td><button class="adm-switch ${on ? 'on' : 'off'}" type="button" data-prod-toggle="${p.id}" aria-pressed="${on}"><span class="adm-dot"></span>${on ? '上架中' : '已下架'}</button></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-prod-edit="${p.id}">编辑</button>
            <button class="adm-btn sm ghost" type="button" data-prod-restock="${p.id}" title="一键补货 50 件">补货 +50</button>
            <button class="adm-btn sm ghost danger" type="button" data-prod-del="${p.id}" title="删除商品">删除</button>
          </div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="7" class="adm-empty-cell">没有符合条件的商品，换个筛选条件或关键词试试。<br><button class="adm-btn sm" type="button" data-prod-reset>清空筛选条件</button></td></tr>'}</tbody>`;

    const chkAll = $('prodCheckAll');
    if (chkAll) chkAll.indeterminate = selOnPage > 0 && !allOnPageSelected;

    let pager = `<button class="adm-btn sm" type="button" data-prod-page="prev" ${prodState.page === 1 ? 'disabled' : ''}>上一页</button>`;
    for (let i = 1; i <= totalPages; i++) {
      pager += `<button class="adm-btn sm${i === prodState.page ? ' active' : ''}" type="button" data-prod-page="${i}">${i}</button>`;
    }
    pager += `<button class="adm-btn sm" type="button" data-prod-page="next" ${prodState.page === totalPages ? 'disabled' : ''}>下一页</button>`;
    pager += `<span class="adm-pager-info">共 ${list.length} 件商品 · 第 ${prodState.page}/${totalPages} 页</span>`;
    $('prodPager').innerHTML = pager;

    const summaryEl = $('prodSummary');
    if (summaryEl) {
      summaryEl.innerHTML = prodHasActiveFilter()
        ? `筛选出 <b>${list.length}</b> 件商品（全部 ${totalAll} 件）`
        : `共 <b>${totalAll}</b> 件商品`;
    }
    const selCount = prodState.selected.size;
    const selEl = $('prodSelectedInfo');
    if (selEl) { selEl.hidden = selCount === 0; selEl.textContent = selCount ? '已选 ' + selCount + ' 件' : ''; }
    document.querySelectorAll('#prodBulkBar [data-prod-bulk]').forEach(b => { b.disabled = selCount === 0; });
  }
  async function renderProducts() {
    /* 从看板待办卡片跳进来时，筛选控件要跟 prodState 保持一致 */
    if ($('prodCat').value !== prodState.cat) $('prodCat').value = prodState.cat;
    if ($('prodStatus').value !== prodState.status) $('prodStatus').value = prodState.status;
    if ($('prodKeyword').value !== prodState.keyword) $('prodKeyword').value = prodState.keyword;
    if ($('prodSort') && $('prodSort').value !== prodState.sort) $('prodSort').value = prodState.sort;
    if (!(await fetchProducts())) return;
    renderProductsTable();
  }
  function resetProdFilters() {
    prodState.cat = 'all'; prodState.status = 'all'; prodState.keyword = ''; prodState.sort = 'id';
    prodState.page = 1; prodState.selected.clear();
    $('prodCat').value = 'all'; $('prodStatus').value = 'all'; $('prodKeyword').value = '';
    if ($('prodSort')) $('prodSort').value = 'id';
    renderProductsTable();
  }
  $('prodCat').addEventListener('change', e => { prodState.cat = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodStatus').addEventListener('change', e => { prodState.status = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodKeyword').addEventListener('input', e => { prodState.keyword = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodResetBtn').addEventListener('click', resetProdFilters);
  $('prodNewBtn').addEventListener('click', () => openProductModal(null));
  if ($('prodSort')) $('prodSort').addEventListener('change', e => { prodState.sort = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodPager').addEventListener('click', e => {
    const btn = e.target.closest('[data-prod-page]');
    if (!btn || btn.disabled) return;
    const total = Math.max(1, Math.ceil(getFilteredProducts().length / prodState.pageSize));
    const v = btn.dataset.prodPage;
    if (v === 'prev') prodState.page = Math.max(1, prodState.page - 1);
    else if (v === 'next') prodState.page = Math.min(total, prodState.page + 1);
    else prodState.page = Number(v) || 1;
    renderProductsTable();
  });
  $('prodTable').addEventListener('change', e => {
    const cb = e.target.closest('[data-prod-check]');
    if (cb) {
      const id = Number(cb.dataset.prodCheck);
      if (cb.checked) prodState.selected.add(id); else prodState.selected.delete(id);
      renderProductsTable();
      return;
    }
    if (e.target && e.target.id === 'prodCheckAll') {
      const list = getFilteredProducts();
      const start = (prodState.page - 1) * prodState.pageSize;
      const rows = list.slice(start, start + prodState.pageSize);
      rows.forEach(p => { if (e.target.checked) prodState.selected.add(p.id); else prodState.selected.delete(p.id); });
      renderProductsTable();
    }
  });
  $('prodTable').addEventListener('click', async e => {
    if (e.target.closest('[data-prod-reset]')) { resetProdFilters(); return; }
    const toggleBtn = e.target.closest('[data-prod-toggle]');
    if (toggleBtn) {
      const id = Number(toggleBtn.dataset.prodToggle);
      const p = store.products.find(x => x.id === id);
      toggleBtn.disabled = true;
      const res = await api('/products/' + id + '/toggle', { method: 'POST' });
      toggleBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      const on = res.product ? res.product.onShelf : !(p && p.onShelf !== false);
      showToast('「' + (p ? p.name : '商品') + '」已' + (on ? '上架，前台恢复可购买' : '下架，前台不再展示'));
      if (await fetchProducts()) renderProductsTable();
      return;
    }
    const editBtn = e.target.closest('[data-prod-edit]');
    if (editBtn) { openProductModal(Number(editBtn.dataset.prodEdit)); return; }
    const restockBtn = e.target.closest('[data-prod-restock]');
    if (restockBtn) {
      const id = Number(restockBtn.dataset.prodRestock);
      const p = store.products.find(x => x.id === id);
      restockBtn.disabled = true;
      const res = await api('/products/restock', { method: 'POST', body: { ids: [id], amount: 50 } });
      restockBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '补货失败'); return; }
      showToast('已为「' + (p ? p.name : '商品') + '」补货 50 件');
      if (await fetchProducts()) renderProductsTable();
      return;
    }
    const delBtn = e.target.closest('[data-prod-del]');
    if (delBtn) {
      const id = Number(delBtn.dataset.prodDel);
      const p = store.products.find(x => x.id === id);
      confirmModal({
        title: '删除商品 · #' + id,
        message: '确定删除「' + esc(p ? p.name : '商品') + '」吗？删除后前台立即不再展示且不可恢复；已有订单或购物车记录的商品会被服务端拒绝，可改用「下架」。',
        danger: true,
        okText: '确认删除',
        onConfirm: async () => {
          const res = await api('/products/' + id, { method: 'DELETE' });
          if (!res.ok) { showToast(res.error || '删除失败'); return; }
          prodState.selected.delete(id);
          showToast('已删除「' + (p ? p.name : '商品') + '」');
          if (await fetchProducts()) renderProductsTable();
        }
      });
    }
  });
  function openBulkRestockModal(ids) {
    openModal({
      title: '批量补货 · 已选 ' + ids.length + ' 件',
      bodyHtml: `
        <p class="adm-modal-text">为选中的 <b>${ids.length}</b> 件商品统一补货，数量累加到各自当前库存上。</p>
        <div class="adm-field" style="margin-top:12px">
          <label for="bulkRestockQty">每件补货数量 <em>*</em></label>
          <input class="adm-input" id="bulkRestockQty" type="number" min="1" max="99999" step="1" value="50">
          <span class="adm-hint">请输入 1~99999 的整数，默认 50 件。</span>
        </div>
        <div class="adm-form-err" id="bulkRestockErr" hidden></div>`,
      footHtml: `<button class="adm-btn" type="button" id="bulkRestockCancel">取消</button><button class="adm-btn primary" type="button" id="bulkRestockOk">确认补货</button>`,
      onMount() {
        $('bulkRestockCancel').addEventListener('click', closeModal);
        $('bulkRestockOk').addEventListener('click', async () => {
          const errEl = $('bulkRestockErr');
          const raw = $('bulkRestockQty').value.trim();
          const qty = Number(raw);
          if (raw === '' || !isFinite(qty) || Math.floor(qty) !== qty || qty < 1 || qty > 99999) {
            showFormErr(errEl, '补货数量需为 1~99999 的整数');
            return;
          }
          const btn = $('bulkRestockOk');
          btn.disabled = true;
          const res = await api('/products/restock', { method: 'POST', body: { ids: ids, amount: qty } });
          btn.disabled = false;
          if (!res.ok) { showFormErr(errEl, res.error || '补货失败'); return; }
          closeModal();
          showToast('已为 ' + ids.length + ' 件商品各补货 ' + qty + ' 件');
          prodState.selected.clear();
          if (await fetchProducts()) renderProductsTable();
        });
      }
    });
  }
  $('prodBulkBar').addEventListener('click', async e => {
    const btn = e.target.closest('[data-prod-bulk]');
    if (!btn || btn.disabled) return;
    const action = btn.dataset.prodBulk;
    const ids = Array.from(prodState.selected);
    if (!ids.length) { showToast('请先勾选要操作的商品'); return; }
    if (action === 'on' || action === 'off') {
      const on = action === 'on';
      btn.disabled = true;
      const res = await api('/products/batch-shelf', { method: 'POST', body: { ids: ids, onShelf: on } });
      btn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      const n = res.updated != null ? res.updated : ids.length;
      showToast(on ? ('已批量上架 ' + n + ' 件商品，前台恢复可购买') : ('已批量下架 ' + n + ' 件商品，前台不再展示'));
      prodState.selected.clear();
      if (await fetchProducts()) renderProductsTable();
      return;
    }
    if (action === 'restock') { openBulkRestockModal(ids); return; }
    if (action === 'delete') {
      confirmModal({
        title: '批量删除商品',
        message: '确定删除选中的 ' + ids.length + ' 件商品吗？删除后不可恢复；已被订单或购物车引用的商品会被跳过并在提示中说明，可改用「批量下架」。',
        danger: true,
        okText: '确认删除',
        onConfirm: async () => {
          let okN = 0;
          const fails = [];
          for (const id of ids) {
            const res = await api('/products/' + id, { method: 'DELETE' });
            if (res.ok) { okN += 1; prodState.selected.delete(id); } else { fails.push('#' + id); }
          }
          showToast(fails.length
            ? ('已删除 ' + okN + ' 件；' + fails.length + ' 件无法删除（存在订单 / 购物车引用）')
            : ('已删除 ' + okN + ' 件商品'));
          if (await fetchProducts()) renderProductsTable();
        }
      });
    }
  });
  $('prodRestockBtn').addEventListener('click', async () => {
    const ids = getFilteredProducts().map(p => p.id);
    if (!ids.length) { showToast('当前筛选条件下没有可补货的商品'); return; }
    const res = await api('/products/restock', { method: 'POST', body: { ids: ids, mode: 'default' } });
    if (!res.ok) { showToast(res.error || '补货失败'); return; }
    showToast('已将 ' + ids.length + ' 件商品恢复为默认库存');
    if (await fetchProducts()) renderProductsTable();
  });

  function normImgPath(v) {
    const s = String(v || '').trim();
    if (!s) return '';
    if (/^https?:\/\//.test(s) || s.charAt(0) === '/' || s.indexOf('images/') === 0) return s;
    return 'images/' + s.replace(/^\.?\/+/, '');
  }

  async function ensureImageOptions() {
    if (store.imageOptions.length) return;
    const res = await api('/banners');
    if (res.ok && Array.isArray(res.imageOptions)) store.imageOptions = res.imageOptions;
  }

  async function openProductModal(id) {
    const isNew = id == null;
    const p = isNew
      ? { id: null, name: '', price: '', originPrice: null, stock: 10, onShelf: true, isFeatured: false, tag: '', badge: '', description: '', cat: (store.categories[0] || {}).slug || 'main', images: [], imgRaw: '' }
      : store.products.find(x => x.id === id);
    if (!p) { showToast('未找到该商品'); return; }
    await ensureImageOptions();
    const cats = store.categories.length
      ? store.categories
      : Object.keys(CAT_NAMES).map(slug => ({ slug: slug, name: CAT_NAMES[slug] }));
    const catOptions = cats.map(c => `<option value="${esc(c.slug)}"${c.slug === p.cat ? ' selected' : ''}>${esc(c.name)}（${esc(c.slug)}）</option>`).join('');
    let editImages = (Array.isArray(p.images) ? p.images : []).map(im => (im && typeof im === 'object') ? (im.url || '') : String(im || '')).filter(Boolean);
    if (!editImages.length && p.imgRaw) editImages = [p.imgRaw];

    openModal({
      title: isNew ? '新增商品' : ('编辑商品 · #' + p.id),
      bodyHtml: `
        <div class="adm-field">
          <label for="pmName">商品名称 <em>*</em></label>
          <input class="adm-input" id="pmName" type="text" value="${esc(p.name)}">
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="pmPrice">售价（$） <em>*</em></label>
            <input class="adm-input" id="pmPrice" type="number" min="0.01" step="0.01" value="${p.price}">
          </div>
          <div class="adm-field">
            <label for="pmOrigin">划线原价（$，可留空）</label>
            <input class="adm-input" id="pmOrigin" type="number" min="0" step="0.01" value="${p.originPrice == null ? '' : p.originPrice}" placeholder="留空表示不显示划线价">
          </div>
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="pmStock">库存数量 <em>*</em></label>
            <input class="adm-input" id="pmStock" type="number" min="0" step="1" value="${p.stock}">
          </div>
          <div class="adm-field">
            <label for="pmCategory">所属品类 <em>*</em></label>
            <select class="adm-select" id="pmCategory">${catOptions}</select>
          </div>
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="pmTag">商品标签（可留空）</label>
            <input class="adm-input" id="pmTag" type="text" maxlength="60" value="${esc(p.tag || '')}" placeholder="如：新品 / 限时特惠">
          </div>
          <div class="adm-field">
            <label for="pmBadge">角标文案（可留空）</label>
            <input class="adm-input" id="pmBadge" type="text" maxlength="60" value="${esc(p.badge || '')}" placeholder="如：热卖 / 省 $20">
          </div>
        </div>
        <div class="adm-field">
          <label for="pmDesc">商品描述（最多 2000 字）</label>
          <textarea class="adm-textarea" id="pmDesc" maxlength="2000" style="min-height:70px">${esc(p.description || '')}</textarea>
        </div>
        <div class="adm-field">
          <label>商品图片（多图 · 第一张为主图） <em>*</em></label>
          <div class="adm-img-editor" id="pmImages"></div>
          <div class="adm-img-add">
            <input class="adm-input" id="pmImgAdd" type="text" list="pmImgList" placeholder="选择下方图片或输入路径，如 images/product_1.png">
            <button class="adm-btn" type="button" id="pmImgAddBtn">添加图片</button>
          </div>
          <datalist id="pmImgList">${store.imageOptions.map(f => `<option value="images/${esc(f)}"></option>`).join('')}</datalist>
          <span class="adm-hint">从下拉选择图片文件，或手动输入 images/ 下的路径 / 完整 URL；最多 12 张，至少保留 1 张。</span>
        </div>
        <div class="adm-field">
          <label class="adm-check"><input id="pmOnShelf" type="checkbox" ${p.onShelf !== false ? 'checked' : ''}> 上架销售（取消勾选即下架，前台不可购买）</label>
          <label class="adm-check"><input id="pmFeatured" type="checkbox" ${p.isFeatured ? 'checked' : ''}> 设为首页热门推荐（勾选后首页热销区会展示该商品，最多 8 个）</label>
        </div>
        <div class="adm-form-err" id="pmErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="pmCancel">取消</button><button class="adm-btn primary" type="button" id="pmSave">${isNew ? '创建商品' : '保存修改'}</button>`,
      onMount() {
        // 下架商品不参与首页热销：取消勾选「上架销售」时同步取消并禁用「首页热门推荐」，与后端保存逻辑一致
        const shelfEl = $('pmOnShelf');
        const featEl = $('pmFeatured');
        function syncFeatureState() {
          if (!shelfEl || !featEl) return;
          if (!shelfEl.checked) {
            featEl.checked = false;
            featEl.disabled = true;
            featEl.title = '已下架商品不会出现在首页热销区，重新上架后可再勾选';
          } else {
            featEl.disabled = false;
            featEl.removeAttribute('title');
          }
        }
        shelfEl.addEventListener('change', syncFeatureState);
        syncFeatureState();
        const box = $('pmImages');
        function paintImages() {
          if (!box) return;
          if (!editImages.length) {
            box.innerHTML = '<div class="adm-muted-inline">暂无图片，请至少添加一张商品主图。</div>';
            return;
          }
          box.innerHTML = editImages.map((url, i) => `
            <div class="adm-img-row" data-img-row="${i}">
              <div class="adm-img-prev">
                <img src="${esc(imgUrl(url))}" alt="图片 ${i + 1}" onerror="this.style.display='none';this.nextElementSibling.hidden=false" onload="this.style.display='block';this.nextElementSibling.hidden=true">
                <span class="adm-img-err" hidden>图片无法加载</span>
              </div>
              <input class="adm-input" data-img-input="${i}" type="text" list="pmImgList" value="${esc(url)}" placeholder="images/xxx.png">
              <div class="adm-img-tools">
                <button class="adm-btn sm" type="button" data-img-up="${i}" ${i === 0 ? 'disabled' : ''} title="上移">↑</button>
                <button class="adm-btn sm" type="button" data-img-down="${i}" ${i === editImages.length - 1 ? 'disabled' : ''} title="下移">↓</button>
                <button class="adm-btn sm danger" type="button" data-img-del="${i}">删除</button>
              </div>
            </div>`).join('') + '<div class="adm-muted-inline" style="margin-top:2px">第一张图片作为商品主图（列表 / 首页缩略图），其余图片在商品详情页以缩略图形式切换展示。</div>';
        }
        paintImages();
        box.addEventListener('input', e => {
          const inp = e.target.closest('[data-img-input]');
          if (!inp) return;
          const idx = Number(inp.dataset.imgInput);
          editImages[idx] = inp.value;
          const row = inp.closest('.adm-img-row');
          const img = row.querySelector('img');
          const err = row.querySelector('.adm-img-err');
          if (img) {
            img.style.display = 'block';
            if (err) err.hidden = true;
            img.src = imgUrl(normImgPath(inp.value));
          }
        });
        box.addEventListener('click', e => {
          const up = e.target.closest('[data-img-up]');
          if (up) {
            const i = Number(up.dataset.imgUp);
            if (i > 0) { const t = editImages[i - 1]; editImages[i - 1] = editImages[i]; editImages[i] = t; paintImages(); }
            return;
          }
          const down = e.target.closest('[data-img-down]');
          if (down) {
            const i = Number(down.dataset.imgDown);
            if (i < editImages.length - 1) { const t = editImages[i + 1]; editImages[i + 1] = editImages[i]; editImages[i] = t; paintImages(); }
            return;
          }
          const del = e.target.closest('[data-img-del]');
          if (del) {
            const i = Number(del.dataset.imgDel);
            editImages.splice(i, 1);
            paintImages();
          }
        });
        $('pmImgAddBtn').addEventListener('click', () => {
          const inp = $('pmImgAdd');
          const val = normImgPath(inp.value);
          if (!val) { showFormErr($('pmErr'), '请输入要添加的图片地址'); return; }
          if (editImages.indexOf(val) !== -1) { showToast('该图片已在列表中'); return; }
          if (editImages.length >= 12) { showFormErr($('pmErr'), '单个商品最多保存 12 张图片'); return; }
          editImages.push(val);
          inp.value = '';
          $('pmErr').hidden = true;
          paintImages();
        });
        $('pmImgAdd').addEventListener('keydown', e => {
          if (e.key === 'Enter') { e.preventDefault(); $('pmImgAddBtn').click(); }
        });
        $('pmCancel').addEventListener('click', closeModal);
        $('pmSave').addEventListener('click', async () => {
          const errEl = $('pmErr');
          const btn = $('pmSave');
          const name = $('pmName').value.trim();
          const priceRaw = $('pmPrice').value;
          const originRaw = $('pmOrigin').value.trim();
          const stockRaw = $('pmStock').value.trim();
          if (!name) return showFormErr(errEl, '商品名称不能为空');
          const priceNum = Number(priceRaw);
          if (priceRaw === '' || !isFinite(priceNum) || priceNum <= 0) return showFormErr(errEl, '售价必须为大于 0 的数字');
          const stockNum = Number(stockRaw);
          if (stockRaw === '' || !isFinite(stockNum) || stockNum < 0 || Math.floor(stockNum) !== stockNum) return showFormErr(errEl, '库存数量必须为不小于 0 的整数');
          let originVal = null;
          if (originRaw !== '') {
            originVal = Number(originRaw);
            if (!isFinite(originVal) || originVal <= 0) return showFormErr(errEl, '划线原价需为大于 0 的数字，或留空');
            if (originVal < priceNum) return showFormErr(errEl, '划线原价需大于或等于售价');
          }
          const images = editImages.map(normImgPath).filter(Boolean);
          if (!images.length) return showFormErr(errEl, '至少保留一张商品图片');
          if (images.length > 12) return showFormErr(errEl, '单个商品最多保存 12 张图片');
          const tag = $('pmTag').value.trim();
          const badge = $('pmBadge').value.trim();
          const desc = $('pmDesc').value.trim();
          if (tag.length > 60 || badge.length > 60) return showFormErr(errEl, '标签 / 角标不能超过 60 个字');
          if (desc.length > 2000) return showFormErr(errEl, '商品描述不能超过 2000 字');
          btn.disabled = true;
          const payload = {
            name: name, price: priceNum, originPrice: originVal, stock: stockNum,
            onShelf: $('pmOnShelf').checked, isFeatured: $('pmFeatured').checked,
            category: $('pmCategory').value, description: desc, tag: tag, badge: badge, images: images
          };
          const res = isNew
            ? await api('/products', { method: 'POST', body: payload })
            : await api('/products/' + p.id, { method: 'PUT', body: payload });
          btn.disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || (isNew ? '创建失败' : '保存失败'));
          closeModal();
          showToast(isNew ? '新商品已创建，前台已同步生效' : '商品已保存，前台已同步生效');
          if (await fetchProducts()) renderProductsTable();
        });
      }
    });
  }

  /* ---------- 品类管理 ---------- */
  async function openCategoryModal() {
    let errMsg = '';
    async function refresh() {
      const res = await api('/categories');
      if (!res.ok) { showToast(res.error || '品类加载失败'); return; }
      store.categories = res.list || [];
      renderProdCatOptions();
      paint();
    }
    function paint() {
      const rows = store.categories.map(c => `
        <tr data-cat-row="${esc(c.slug)}">
          <td><b>${esc(c.slug)}</b><div class="adm-cell-sub">${c.productCount} 件商品</div></td>
          <td><input class="adm-input" data-cat-name="${esc(c.slug)}" value="${esc(c.name)}" placeholder="中文名"></td>
          <td><input class="adm-input" data-cat-en="${esc(c.slug)}" value="${esc(c.nameEn)}" placeholder="英文名"></td>
          <td style="width:86px"><input class="adm-input" data-cat-sort="${esc(c.slug)}" type="number" step="1" value="${c.sortOrder}"></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm primary" type="button" data-cat-save="${esc(c.slug)}">保存</button>
            <button class="adm-btn sm danger" type="button" data-cat-del="${esc(c.slug)}" data-cat-count="${c.productCount}">删除</button>
          </div></td>
        </tr>`).join('');
      const body = $('admModalBody');
      if (!body) return;
      body.innerHTML = `
        <p class="adm-modal-text" style="margin-bottom:10px;font-size:12.5px;color:#5B6770">品类会同步到前台商品页筛选 Tab；分类下有商品时不能直接删除，需先把商品改到其他品类。</p>
        <div class="adm-table-wrap">
          <table class="adm-table" style="min-width:560px">
            <thead><tr><th>品类标识（slug）</th><th>中文名</th><th>英文名</th><th>排序</th><th>操作</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="5" class="adm-empty-cell">暂无品类</td></tr>'}</tbody>
          </table>
        </div>
        <h3 class="adm-modal-h3">新增品类</h3>
        <div class="adm-form-row">
          <div class="adm-field"><label for="catNewSlug">品类标识（可留空自动生成）</label><input class="adm-input" id="catNewSlug" type="text" placeholder="如 cat-dog-treats"></div>
          <div class="adm-field"><label for="catNewName">中文名 <em>*</em></label><input class="adm-input" id="catNewName" type="text" placeholder="如 宠物零食"></div>
        </div>
        <div class="adm-form-row">
          <div class="adm-field"><label for="catNewEn">英文名</label><input class="adm-input" id="catNewEn" type="text" placeholder="如 Dog Treats"></div>
          <div class="adm-field"><label for="catNewSort">排序号</label><input class="adm-input" id="catNewSort" type="number" step="1" placeholder="留空排最后"></div>
        </div>
        <div class="adm-form-err" id="catErr" ${errMsg ? '' : 'hidden'}>${esc(errMsg)}</div>
      `;
      const ferr = $('catErr');
      if (errMsg) ferr.hidden = false;
      body.querySelectorAll('[data-cat-save]').forEach(btn => {
        btn.addEventListener('click', async () => {
          const slug = btn.dataset.catSave;
          const name = body.querySelector(`[data-cat-name="${CSS.escape(slug)}"]`).value.trim();
          const nameEn = body.querySelector(`[data-cat-en="${CSS.escape(slug)}"]`).value.trim();
          const sortOrder = Number(body.querySelector(`[data-cat-sort="${CSS.escape(slug)}"]`).value) || 0;
          if (!name) { errMsg = '品类名称不能为空'; ferr.textContent = errMsg; ferr.hidden = false; return; }
          btn.disabled = true;
          const res = await api('/categories/' + encodeURIComponent(slug), { method: 'PUT', body: { name: name, nameEn: nameEn, sortOrder: sortOrder } });
          btn.disabled = false;
          if (!res.ok) { errMsg = res.error || '保存失败'; ferr.textContent = errMsg; ferr.hidden = false; showToast(errMsg); return; }
          errMsg = '';
          store.categories = res.list || store.categories;
          renderProdCatOptions();
          paint();
          showToast('品类已保存');
          if (currentModule === 'products' && !modalOpen) renderProducts();
        });
      });
      body.querySelectorAll('[data-cat-del]').forEach(btn => {
        btn.addEventListener('click', () => {
          const slug = btn.dataset.catDel;
          const count = Number(btn.dataset.catCount) || 0;
          confirmModal({
            title: '删除品类',
            message: `确定删除品类「${esc(slug)}」吗？` + (count > 0 ? `该品类下还有 ${count} 件商品，若直接删除会被服务端拦截。` : '删除后前台分类筛选将不再显示该品类。'),
            danger: true,
            okText: '确认删除',
            onConfirm: async () => {
              const res = await api('/categories/' + encodeURIComponent(slug), { method: 'DELETE' });
              if (!res.ok) {
                showToast(res.error || '删除失败');
                openCategoryModal();
                return;
              }
              store.categories = res.list || store.categories;
              renderProdCatOptions();
              showToast('品类已删除');
              openCategoryModal();
              if (currentModule === 'products') renderProducts();
            }
          });
        });
      });
    }
    $('admModalTitle').textContent = '品类管理';
    $('admModalBody').innerHTML = '<p class="adm-modal-text">加载中…</p>';
    $('admModalFoot').innerHTML = '<button class="adm-btn" type="button" id="catClose">关闭</button><button class="adm-btn primary" type="button" id="catAddBtn">新增品类</button>';
    const overlay = $('admOverlay');
    overlay.classList.add('show');
    overlay.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    modalOpen = true;
    $('catClose').addEventListener('click', closeModal);
    $('catAddBtn').addEventListener('click', async () => {
      const errEl = $('catErr');
      const slug = $('catNewSlug').value.trim().toLowerCase();
      const name = $('catNewName').value.trim();
      const nameEn = $('catNewEn').value.trim();
      const sortRaw = $('catNewSort').value.trim();
      if (!name) { errEl.textContent = '请填写品类中文名'; errEl.hidden = false; return; }
      const payload = { name: name, nameEn: nameEn };
      if (slug) payload.slug = slug;
      if (sortRaw !== '') payload.sortOrder = Number(sortRaw);
      $('catAddBtn').disabled = true;
      const res = await api('/categories', { method: 'POST', body: payload });
      $('catAddBtn').disabled = false;
      if (!res.ok) { errEl.textContent = res.error || '新增失败'; errEl.hidden = false; return; }
      store.categories = res.list || store.categories;
      renderProdCatOptions();
      showToast('品类「' + name + '」已新增');
      openCategoryModal();
      if (currentModule === 'products') renderProducts();
    });
    await refresh();
  }
  $('prodCatMgrBtn').addEventListener('click', openCategoryModal);

  /* ================= 模块 3：订单管理 ================= */
  function orderCanSign(o) {
    return !o.unpaid && !o.refunded && !o.cancelled && Number(o.statusIndex) === 2;
  }
  function orderActionsHtml(o) {
    const idx = Math.max(0, Math.min(3, Number(o.statusIndex) || 0));
    const detail = `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">查看详情</button>`;
    if (o.unpaid) {
      // 待付款：只提示原因 + 查看详情，不摆不可点的「发货」按钮
      return `<span class="adm-done-text adm-wait-pay">等待买家付款</span>${detail}`;
    }
    if (o.cancelled) return detail;
    if (o.refunded) return detail;
    if (idx === 0) {
      return `<button class="adm-btn primary sm" type="button" data-order-ship="${esc(o.id)}">发货</button>${detail}`;
    }
    if (idx === 1) {
      return `<button class="adm-btn sm" type="button" data-order-advance="${esc(o.id)}" data-target="2" title="已填单号，等待承运商揽收后可转为运输中">转为运输中</button>` +
        `<button class="adm-btn sm" type="button" data-order-ship-edit="${esc(o.id)}">修改单号</button>${detail}`;
    }
    if (idx === 2) {
      // 确认签收为不可回退操作：降级为普通按钮，点击后弹二次确认
      return `<button class="adm-btn sm" type="button" data-order-advance="${esc(o.id)}" data-target="3" title="确认签收前会二次确认">确认签收</button>${detail}`;
    }
    let after = '';
    if (o.afterSaleStatus === '待审核') {
      after = `<button class="adm-btn primary sm" type="button" data-order-returns="待审核" title="跳到售后审核列表处理待审核申请">处理售后</button>`;
    } else if (o.afterSaleStatus === '已通过') {
      after = `<button class="adm-btn primary sm" type="button" data-order-returns="已通过" title="跳到售后审核列表确认退款完成">去退款</button>`;
    }
    return after + detail;
  }
  function updateBatchSignBtn() {
    const btn = $('orderBatchSignBtn');
    if (!btn) return;
    const n = orderState.selected.size;
    btn.hidden = n === 0;
    btn.disabled = n === 0;
    btn.textContent = n ? `批量确认签收（${n}）` : '批量确认签收';
  }
  async function renderOrdersAdmin() {
    if ($('orderKeyword').value !== orderState.keyword) $('orderKeyword').value = orderState.keyword;
    const qs = '?status=' + encodeURIComponent(orderState.status) +
      '&keyword=' + encodeURIComponent(orderState.keyword || '') +
      '&page=' + encodeURIComponent(orderState.page) +
      '&pageSize=' + encodeURIComponent(orderState.pageSize);
    const res = await api('/orders' + qs);
    if (!res.ok) { if (res.status !== 401) showToast(res.error || '订单加载失败'); return; }
    const counts = res.counts || {};
    const list = res.list || [];
    const filteredTotal = Number(res.filteredTotal != null ? res.filteredTotal : list.length) || 0;
    const totalPages = Math.max(1, Number(res.totalPages) || 1);
    const page = Math.max(1, Math.min(totalPages, Number(res.page) || 1));
    orderState.page = page;
    orderState.totalPages = totalPages;
    orderState.updatedAt = new Date();

    // 只保留当前页仍可签收的勾选项，避免翻页 / 轮询后残留
    const eligibleIds = new Set(list.filter(orderCanSign).map(o => o.id));
    orderState.selected = new Set(Array.from(orderState.selected).filter(id => eligibleIds.has(id)));

    // 状态 Tab：售后是独立维度，用分隔线 + 虚线边框与履约状态分开，并在 title 里说明口径
    $('orderTabs').innerHTML = ORDER_TABS.map(t => {
      const cnt = Number(counts[t.key]) || 0;
      const active = orderState.status === t.key;
      const disabled = cnt === 0 && !active;
      const sep = t.aftersale ? '<span class="adm-tab-sep" role="separator" aria-hidden="true"></span>' : '';
      return sep + `<button class="adm-tab${active ? ' active' : ''}${t.aftersale ? ' adm-tab-aftersale' : ''}" type="button" data-order-tab="${t.key}" title="${esc(t.title || t.label)}"${disabled ? ' disabled aria-disabled="true"' : ''}>${esc(t.label)}<span class="adm-count">${cnt}</span></button>`;
    }).join('');

    const selectable = list.filter(orderCanSign);
    const allChecked = selectable.length > 0 && selectable.every(o => orderState.selected.has(o.id));
    const rowsHtml = list.length ? list.map(o => {
      const items = Array.isArray(o.items) ? o.items : [];
      const addr = o.address || {};
      const canSelect = orderCanSign(o);
      const checked = canSelect && orderState.selected.has(o.id);
      const checkCell = canSelect
        ? `<input class="adm-ord-check" type="checkbox" data-order-select="${esc(o.id)}"${checked ? ' checked' : ''} aria-label="选择订单 ${esc(o.id)} 以批量确认签收">`
        : '';
      const itemsHtml = items.length
        ? `<div class="adm-ord-items">${items.map(it => `<div class="adm-ord-item"><span class="adm-ord-name" title="${esc(it.name)}${it.variant ? esc(' · ' + it.variant) : ''}">${esc(it.name)}</span><span class="adm-ord-qty">× ${Number(it.qty) || 0}</span></div>`).join('')}</div>`
        : '<span class="adm-muted-inline">—</span>';
      const trackingHtml = o.trackingNo
        ? `<span class="adm-track-no">${esc(o.trackingNo)}</span>${o.shippingCarrier ? `<div class="adm-cell-sub adm-carrier">${esc(o.shippingCarrier)}</div>` : ''}`
        : '<span class="adm-muted-inline">—</span>';
      return `<tr data-order-row="${esc(o.id)}"${canSelect ? ' data-order-eligible="1"' : ''}>
        <td class="adm-col-check">${checkCell}</td>
        <td><b class="adm-nowrap">${esc(o.id)}</b><div class="adm-cell-sub">${esc(o.date || '—')}</div></td>
        <td><div class="adm-buyer-name" title="${esc(addr.fName || '')}">${esc(addr.fName || '—')}</div><div class="adm-cell-sub"><span class="adm-email" title="${esc(o.email || '')}">${esc(o.email || '')}</span></div></td>
        <td>${itemsHtml}</td>
        <td class="is-num"><div class="adm-amt">${money(o.total)}</div><div class="adm-cell-sub">${esc(o.payName || '在线支付')}</div></td>
        <td><div class="adm-badge-stack">${orderStatusBadge(o)}</div></td>
        <td>${trackingHtml}</td>
        <td><div class="adm-row-actions">${orderActionsHtml(o)}</div></td>
      </tr>`;
    }).join('') : '<tr><td colspan="8" class="adm-empty-cell">当前筛选条件下没有订单。可切换状态 Tab、清空搜索词，或到前台下一单试试。</td></tr>';

    $('orderTable').innerHTML = `
      <colgroup>
        <col class="adm-c-check"><col class="adm-c-order"><col class="adm-c-buyer"><col class="adm-c-items"><col class="adm-c-amount"><col class="adm-c-status"><col class="adm-c-logi"><col class="adm-c-act">
      </colgroup>
      <thead><tr>
        <th class="adm-col-check"><input class="adm-ord-check" id="orderSelectAll" type="checkbox" title="全选本页可签收（运输中）的订单" aria-label="全选本页可签收的订单"${allChecked ? ' checked' : ''}${selectable.length ? '' : ' disabled'}></th>
        <th>订单号 / 下单时间</th>
        <th title="显示收货人姓名与买家账号邮箱；完整收货地址见订单详情">收货人 / 买家邮箱</th>
        <th>商品明细</th>
        <th class="is-num">实付金额</th>
        <th>订单状态</th>
        <th>物流单号 / 物流公司</th>
        <th>操作</th>
      </tr></thead>
      <tbody>${rowsHtml}</tbody>`;

    // 表格底部：总数 / 当前筛选 / 更新时间 / 分页
    const from = filteredTotal === 0 ? 0 : (page - 1) * orderState.pageSize + 1;
    const to = Math.min(filteredTotal, from + list.length - 1);
    const sumEl = $('orderSummary');
    if (sumEl) {
      const hasFilter = orderState.status !== 'all' || Boolean((orderState.keyword || '').trim());
      const totalCnt = Number(counts.all) || 0;
      const parts = [`共 ${totalCnt} 笔订单`];
      if (hasFilter) {
        // 有筛选时才单独报「当前筛选」，未筛选时不重复报一次同样的总数
        parts.push(`当前筛选 ${filteredTotal} 笔${filteredTotal ? `（第 ${from}–${to} 条）` : ''}`);
      } else if (filteredTotal) {
        parts.push(`第 ${from}–${to} 条`);
      }
      const afterCnt = Number(counts.aftersale) || 0;
      if (afterCnt > 0) parts.push(`售后标记 ${afterCnt} 笔（独立维度：可与履约状态重叠，已退款订单只在此 Tab 统计）`);
      parts.push('更新于 ' + fmtClock(orderState.updatedAt));
      sumEl.textContent = parts.join(' · ');
    }
    const pagerEl = $('orderPager');
    if (pagerEl) {
      let html = `<label class="adm-page-size">每页 <select class="adm-select adm-select-sm" id="orderPageSize" aria-label="每页显示订单数">` +
        [10, 20, 50].map(n => `<option value="${n}"${orderState.pageSize === n ? ' selected' : ''}>${n} 条</option>`).join('') +
        '</select></label>';
      html += `<button class="adm-btn sm" type="button" data-order-page="prev"${page <= 1 ? ' disabled' : ''}>上一页</button>`;
      const pages = [];
      if (totalPages <= 7) {
        for (let i = 1; i <= totalPages; i++) pages.push(i);
      } else {
        pages.push(1);
        const s = Math.max(2, page - 1);
        const e = Math.min(totalPages - 1, page + 1);
        if (s > 2) pages.push('…');
        for (let i = s; i <= e; i++) pages.push(i);
        if (e < totalPages - 1) pages.push('…');
        pages.push(totalPages);
      }
      pages.forEach(p => {
        if (p === '…') html += '<span class="adm-page-ellipsis" aria-hidden="true">…</span>';
        else html += `<button class="adm-btn sm${p === page ? ' active' : ''}" type="button" data-order-page="${p}"${p === page ? ' aria-current="page"' : ''}>${p}</button>`;
      });
      html += `<button class="adm-btn sm" type="button" data-order-page="next"${page >= totalPages ? ' disabled' : ''}>下一页</button>`;
      html += `<span class="adm-pager-info">第 ${page} / ${totalPages} 页</span>`;
      pagerEl.innerHTML = html;
    }
    updateBatchSignBtn();
  }
  $('orderTabs').addEventListener('click', e => {
    const tab = e.target.closest('[data-order-tab]');
    if (!tab || tab.disabled) return;
    if (orderState.status === tab.dataset.orderTab) return;
    orderState.status = tab.dataset.orderTab;
    orderState.page = 1;
    orderState.selected.clear();
    renderOrdersAdmin();
  });
  let orderKwTimer = null;
  $('orderKeyword').addEventListener('input', e => {
    orderState.keyword = e.target.value;
    orderState.page = 1;
    orderState.selected.clear();
    clearTimeout(orderKwTimer);
    orderKwTimer = setTimeout(() => renderOrdersAdmin(), 220);
  });
  $('orderRefreshBtn').addEventListener('click', async () => {
    await renderOrdersAdmin();
    await updateNavBadges();
    showToast('订单数据已刷新');
  });
  $('orderExportBtn').addEventListener('click', exportOrdersCsv);
  $('orderPager').addEventListener('click', e => {
    const btn = e.target.closest('[data-order-page]');
    if (!btn || btn.disabled) return;
    const v = btn.dataset.orderPage;
    if (v === 'prev') orderState.page = Math.max(1, orderState.page - 1);
    else if (v === 'next') orderState.page = Math.min(orderState.totalPages || 1, orderState.page + 1);
    else orderState.page = Number(v) || 1;
    orderState.selected.clear();
    renderOrdersAdmin();
  });
  $('orderPager').addEventListener('change', e => {
    if (e.target && e.target.id === 'orderPageSize') {
      orderState.pageSize = Number(e.target.value) || 10;
      orderState.page = 1;
      orderState.selected.clear();
      renderOrdersAdmin();
    }
  });
  $('orderTable').addEventListener('change', e => {
    if (e.target && e.target.id === 'orderSelectAll') {
      const on = e.target.checked;
      $('orderTable').querySelectorAll('[data-order-select]').forEach(cb => {
        cb.checked = on;
        if (on) orderState.selected.add(cb.dataset.orderSelect);
        else orderState.selected.delete(cb.dataset.orderSelect);
      });
      updateBatchSignBtn();
      return;
    }
    const cb = e.target.closest ? e.target.closest('[data-order-select]') : null;
    if (cb) {
      if (cb.checked) orderState.selected.add(cb.dataset.orderSelect);
      else orderState.selected.delete(cb.dataset.orderSelect);
      const all = $('orderSelectAll');
      const boxes = Array.from($('orderTable').querySelectorAll('[data-order-select]'));
      if (all) all.checked = boxes.length > 0 && boxes.every(b => b.checked);
      updateBatchSignBtn();
    }
  });
  async function advanceOrderStatus(id, target) {
    const res = await api('/orders/' + encodeURIComponent(id) + '/status', { method: 'POST', body: { statusIndex: target } });
    if (!res.ok) { showToast(res.error || '状态更新失败'); return; }
    showToast('订单 ' + id + ' 已更新为「' + (target === 2 ? '运输中' : '已签收') + '」');
    renderOrdersAdmin();
    updateNavBadges();
  }
  const orderBatchSignBtnEl = $('orderBatchSignBtn');
  if (orderBatchSignBtnEl) {
    orderBatchSignBtnEl.addEventListener('click', () => {
      const ids = Array.from(orderState.selected);
      if (!ids.length) return;
      confirmModal({
        title: '批量确认签收',
        message: `确认将选中的 <b>${ids.length}</b> 笔「运输中」订单标记为「已签收」吗？<br>签收后订单履约完成，不可回退。`,
        okText: '批量签收',
        onConfirm: async () => {
          let okCount = 0;
          const errs = [];
          for (const id of ids) {
            const res = await api('/orders/' + encodeURIComponent(id) + '/status', { method: 'POST', body: { statusIndex: 3 } });
            if (res.ok) okCount++;
            else errs.push(res.error || '更新失败');
          }
          orderState.selected.clear();
          if (okCount > 0) showToast(`已签收 ${okCount} 笔订单` + (errs.length ? `，${errs.length} 笔失败：${errs[0]}` : ''));
          else showToast('批量签收失败：' + (errs[0] || '请稍后重试'));
          await renderOrdersAdmin();
          updateNavBadges();
        }
      });
    });
  }
  $('orderTable').addEventListener('click', e => {
    const shipBtn = e.target.closest('[data-order-ship]');
    if (shipBtn) { openShipModal(shipBtn.dataset.orderShip, false); return; }
    const editBtn = e.target.closest('[data-order-ship-edit]');
    if (editBtn) { openShipModal(editBtn.dataset.orderShipEdit, true); return; }
    const detailBtn = e.target.closest('[data-order-detail]');
    if (detailBtn) { openOrderDetailModal(detailBtn.dataset.orderDetail); return; }
    const retBtn = e.target.closest('[data-order-returns]');
    if (retBtn) {
      returnState.status = retBtn.dataset.orderReturns;
      if (getHashModule() === 'returns') renderReturnsAdmin(); else location.hash = '#returns';
      return;
    }
    const advBtn = e.target.closest('[data-order-advance]');
    if (advBtn) {
      const id = advBtn.dataset.orderAdvance;
      const target = Number(advBtn.dataset.target);
      if (target === 3) {
        confirmModal({
          title: '确认签收订单',
          message: `确认将订单 <b>${esc(id)}</b> 标记为「已签收」吗？<br>签收后订单履约完成，不可回退。`,
          okText: '确认签收',
          onConfirm: () => advanceOrderStatus(id, target)
        });
        return;
      }
      advBtn.disabled = true;
      advanceOrderStatus(id, target).finally(() => { if (advBtn.isConnected) advBtn.disabled = false; });
    }
  });

  async function openShipModal(orderId, isEdit) {
    const res = await api('/orders/' + encodeURIComponent(orderId));
    if (!res.ok || !res.order) { showToast(res.error || '未找到该订单'); return; }
    const o = res.order;
    const addr = o.address || {};
    const items = Array.isArray(o.items) ? o.items : [];
    const summary = items.map(it => `${esc(it.name)}${it.variant ? ' · ' + esc(it.variant) : ''} × ${it.qty}`).join('<br>') || '—';
    const originalNo = (o.trackingNo || '').trim();
    const carrier = o.shippingCarrier || CARRIERS[0];
    const carrierList = CARRIERS.indexOf(carrier) === -1 ? [carrier].concat(CARRIERS) : CARRIERS;
    const prefill = originalNo || genTrackingNo(carrier);
    openModal({
      title: (isEdit ? '修改物流单号 - ' : '订单发货 - ') + o.id,
      bodyHtml: `
        <div class="adm-info-box">
          <div><b>商品摘要：</b><br>${summary}</div>
          <div><b>收货信息：</b><br>${esc(addr.fName || '—')} · ${esc(addr.fPhone || '—')}<br>
            ${esc(addr.fCountry || '')} ${esc(addr.fState || '')} ${esc(addr.fCity || '')} ${esc(addr.fZip || '')}<br>
            ${esc(addr.fAddr || '')}<br>
            邮箱：${esc(o.email || addr.fEmail || '—')}</div>
          <div><b>实付金额：</b>${money(o.total)}</div>
        </div>
        <div class="adm-field">
          <label for="shipCarrier">物流公司</label>
          <select class="adm-select" id="shipCarrier">
            ${carrierList.map(c => `<option value="${esc(c)}"${c === carrier ? ' selected' : ''}>${esc(c)}</option>`).join('')}
          </select>
        </div>
        <div class="adm-field">
          <label for="shipNo">物流单号 <em>*</em></label>
          <input class="adm-input" id="shipNo" type="text" value="${esc(prefill)}" placeholder="填写或修改物流单号" autocomplete="off" spellcheck="false">
          <div class="adm-hint" id="shipNoHint"></div>
        </div>
        <div class="adm-hint">${isEdit
          ? '修改单号不会重复写入状态日志；保存后前台「账户」页实时同步新的物流公司与单号。'
          : '确认发货后订单状态变为「已发货」并写入状态时间线；未手动填写时，单号会按所选物流公司的格式自动生成。'}</div>
        <div class="adm-form-err" id="shipErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="shipCancel">取消</button><button class="adm-btn" type="button" id="shipRegen" title="按所选物流公司的格式重新生成一个示例单号">重新生成单号</button><button class="adm-btn primary" type="button" id="shipOk">${isEdit ? '保存单号' : '确认发货'}</button>`,
      onMount() {
        let autoNo = !originalNo;  // 新发货且未手填：切换物流公司时联动重生成对应格式的单号
        const syncHint = () => {
          const car = $('shipCarrier').value;
          const fmt = CARRIER_FORMATS[car];
          $('shipNoHint').textContent = fmt ? ('单号格式：' + fmt.hint) : '自定义物流公司：请填写对应承运商的真实单号';
        };
        syncHint();
        $('shipCarrier').addEventListener('change', () => {
          if (autoNo) $('shipNo').value = genTrackingNo($('shipCarrier').value);
          $('shipNoHint').textContent = CARRIER_FORMATS[$('shipCarrier').value]
            ? ('单号格式：' + CARRIER_FORMATS[$('shipCarrier').value].hint)
            : '自定义物流公司：请填写对应承运商的真实单号';
        });
        $('shipNo').addEventListener('input', () => { autoNo = false; const e2 = $('shipErr'); if (e2) e2.hidden = true; });
        $('shipRegen').addEventListener('click', () => {
          $('shipNo').value = genTrackingNo($('shipCarrier').value);
          autoNo = true;
          const e2 = $('shipErr'); if (e2) e2.hidden = true;
        });
        $('shipCancel').addEventListener('click', closeModal);
        $('shipOk').addEventListener('click', async () => {
          const no = $('shipNo').value.trim();
          const car = $('shipCarrier').value;
          const errEl = $('shipErr');
          if (!no) return showFormErr(errEl, '请填写物流单号');
          $('shipOk').disabled = true;
          const r = await api('/orders/' + encodeURIComponent(o.id) + '/ship', { method: 'POST', body: { trackingNo: no, carrier: car } });
          $('shipOk').disabled = false;
          if (!r.ok) return showFormErr(errEl, r.error || '操作失败');
          closeModal();
          const updated = r.message === '物流单号已更新' || isEdit;
          if (updated) {
            showToast('物流单号已更新');
          } else {
            let mailNote = '';
            const em = r.email;
            if (em) {
              if (em.sent && em.demo) mailNote = '（演示模式：未配置发件邮箱，发货通知邮件已打印在服务器控制台）';
              else if (em.sent) mailNote = '，发货通知邮件已发送至 ' + em.to;
              else mailNote = '，但发货通知邮件发送失败：' + (em.error || '未知原因');
            }
            showToast('订单已发货，物流单号 ' + no + mailNote);
          }
          if (currentModule === 'orders') renderOrdersAdmin();
          else renderModule(currentModule);
          updateNavBadges();
        });
      }
    });
  }
  // 物流地图（内联 SVG 示意路线：发货仓 → 分拨中心 → 收货地，按履约阶段推进，无外网依赖）
  const MAP_ROUTE_D = 'M 84 138 C 142 146 166 100 208 90 S 260 80 284 72 C 326 66 352 118 396 126 S 436 124 450 124';
  const MAP_STAGE_COLOR = { '已发货': '#5B3FB5', '运输中': '#1D5C96', '已签收': '#237044' };
  const clipText = (s, n) => { s = String(s == null ? '' : s); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  function mapChip(x, y, w, title, sub, accent) {
    return `<g>
      <rect x="${x}" y="${y}" width="${w}" height="38" rx="10" fill="#FFFFFF" stroke="#DCE5DE"/>
      <circle cx="${x + 13}" cy="${y + 12}" r="3.2" fill="${accent}"/>
      <text x="${x + 21}" y="${y + 15.5}" font-size="10.5" font-weight="700" fill="#1F3A4D">${esc(clipText(title, 12))}</text>
      <text x="${x + 11}" y="${y + 30}" font-size="9.5" fill="#5B6770">${esc(clipText(sub, 24))}</text>
    </g>`;
  }
  function renderTransitMap(rt) {
    const idx = Math.max(1, Math.min(3, Number(rt.statusIndex) || 1));
    const p = Math.max(0, Math.min(1, Number(rt.progress) || 0));
    const len = Math.round(p * 1000) / 10;   // pathLength=100：已走部分占 len
    const origin = rt.origin || {}, hub = rt.hub || {}, dest = rt.destination || {};
    const hubDone = idx >= 2, destDone = idx >= 3;
    const hubFill = hubDone ? '#1F5C4C' : '#FFFFFF', hubStroke = hubDone ? '#FFFFFF' : '#7FA093';
    const destFill = destDone ? '#C4533A' : '#FFFFFF';
    return `<svg class="adm-map-svg" viewBox="0 0 540 200" role="img" aria-label="物流路线示意地图：${esc(origin.name || '发货仓')} 经 ${esc(hub.name || '分拨中心')} 发往 ${esc(dest.city || '收货地')}">
      <defs><clipPath id="admMapClip"><rect width="540" height="200" rx="12"/></clipPath></defs>
      <rect width="540" height="200" rx="12" fill="#EEF3EC"/>
      <g clip-path="url(#admMapClip)">
        <path d="M 398 0 C 432 30 486 36 540 22 L 540 0 Z" fill="#D5E8F4"/>
        <rect x="42" y="40" width="64" height="32" rx="11" fill="#D6EAD2"/>
        <rect x="406" y="64" width="54" height="24" rx="9" fill="#D6EAD2"/>
        <rect x="152" y="152" width="72" height="32" rx="10" fill="#D9E9D5"/>
        <rect x="224" y="120" width="50" height="26" rx="9" fill="#E1EAE0"/>
        <rect x="318" y="36" width="56" height="26" rx="9" fill="#E1EAE0"/>
        <rect x="62" y="116" width="52" height="28" rx="9" fill="#E1EAE0"/>
        <g fill="none" stroke-linecap="round">
          <path d="M 22 0 C 40 64 34 138 52 200" stroke="#F7E6BF" stroke-width="12"/>
          <path d="M 22 0 C 40 64 34 138 52 200" stroke="#FBF1D7" stroke-width="1.6" stroke-dasharray="7 7"/>
          <path d="M 0 108 C 150 96 330 118 540 100" stroke="#FFFFFF" stroke-width="9"/>
          <path d="M 206 0 C 198 78 228 148 212 200" stroke="#FFFFFF" stroke-width="7"/>
          <path d="M 392 0 C 382 70 410 148 396 200" stroke="#FFFFFF" stroke-width="6"/>
          <path d="M 0 176 C 140 164 300 184 540 170" stroke="#FFFFFF" stroke-width="5"/>
          <path d="M 118 48 C 200 62 300 138 374 170" stroke="#FFFFFF" stroke-width="4.5"/>
        </g>
        <g font-size="8.5" fill="#93A99C">
          <text x="10" y="64" transform="rotate(-80 16 64)">I-880</text>
          <text x="70" y="102">E Santa Clara St</text>
          <text x="232" y="190" transform="rotate(4 232 190)">E William St</text>
          <text x="408" y="56">N 1st St</text>
        </g>
        <!-- 路线：底色 → 未到达虚线段 → 已走实线段 -->
        <path d="${MAP_ROUTE_D}" fill="none" stroke="#FFFFFF" stroke-width="9" stroke-linecap="round" opacity=".92"/>
        <path d="${MAP_ROUTE_D}" fill="none" stroke="#9FB6A8" stroke-width="3" stroke-linecap="round" stroke-dasharray="1.5 7"/>
        <path id="admMapRoute" d="${MAP_ROUTE_D}" pathLength="100" fill="none" stroke="#1F5C4C" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="${len} 100"/>
        <!-- 途经点：发货仓 / 分拨中心 / 收货地 -->
        <circle cx="84" cy="138" r="7.5" fill="#1F5C4C" stroke="#FFFFFF" stroke-width="2.5"/>
        <circle cx="84" cy="138" r="2.4" fill="#FFFFFF"/>
        <circle cx="284" cy="72" r="7.5" fill="${hubFill}" stroke="${hubStroke}" stroke-width="2.5"/>
        <rect x="281.2" y="69.2" width="5.6" height="5.6" rx="1" transform="rotate(45 284 72)" fill="${hubDone ? '#FFFFFF' : '#7FA093'}"/>
        <circle cx="450" cy="124" r="7.5" fill="${destFill}" stroke="${destDone ? '#FFFFFF' : '#C4533A'}" stroke-width="2.5"/>
        <circle cx="450" cy="124" r="2.4" fill="${destDone ? '#FFFFFF' : '#C4533A'}"/>
        ${mapChip(12, 150, 146, '发货仓', origin.name || '—', '#1F5C4C')}
        ${mapChip(208, 10, 154, '分拨中心', hub.name || '—', hubDone ? '#1F5C4C' : '#9DB3A5')}
        ${mapChip(372, 140, 158, '收货地', dest.city || '—', '#C4533A')}
      </g>
      <!-- 在途车辆：由 onMount 按路线进度定位 -->
      <g id="admMapTruck" class="adm-map-truck${destDone ? ' is-done' : ''}" data-progress="${p}" transform="translate(84 138)">
        <circle class="adm-map-pulse" r="12.5" fill="none" stroke="#1F5C4C" stroke-width="1.5"/>
        <ellipse cx="0" cy="11.5" rx="11" ry="3.2" fill="#1F3A4D" opacity=".16"/>
        <circle r="12.5" fill="#FFFFFF" stroke="#1F5C4C" stroke-width="2"/>
        <rect x="-8.5" y="-6.5" width="10.5" height="8.8" rx="1.8" fill="#1F5C4C"/>
        <path d="M2 -3.4 h4.2 l3.8 3.8 v3.9 h-8 z" fill="#2F7A66"/>
        <circle cx="-5.2" cy="3.4" r="2.1" fill="#1F3A4D" stroke="#FFFFFF" stroke-width="1.1"/>
        <circle cx="5.4" cy="3.4" r="2.1" fill="#1F3A4D" stroke="#FFFFFF" stroke-width="1.1"/>
      </g>
      <text x="532" y="194" text-anchor="end" font-size="8.5" fill="#8CA397">示意地图 · 非实时 GPS 定位</text>
    </svg>`;
  }
  function renderLogisticsHtml(o) {
    const rt = o.logisticsRoute;
    if (!o.trackingNo || !rt) {
      return '<div class="adm-info-box adm-logi-box"><span class="adm-muted-inline">尚未发货，暂无物流信息；发货后会生成物流单号、路线地图与物流轨迹。</span></div>';
    }
    const stage = rt.stage || o.fulfillmentStatus || o.status || '已发货';
    const stageColor = MAP_STAGE_COLOR[stage] || '#5B3FB5';
    const steps = Array.isArray(rt.steps) ? rt.steps : [];
    return `<div class="adm-logi-card" id="admLogiCard">
      <div class="adm-logi-head">
        <div class="adm-logi-id">
          <span class="adm-carrier-chip">${esc(rt.carrier || o.shippingCarrier || '未指定')}</span>
          <b class="adm-track-no adm-track-lg">${esc(rt.trackingNo || o.trackingNo)}</b>
          <button class="adm-btn sm" type="button" id="detailCopyTracking" data-copy-text="${esc(rt.trackingNo || o.trackingNo)}">复制单号</button>
        </div>
        <span class="adm-logi-stage" style="color:${stageColor};border-color:${stageColor}33;background:${stageColor}14">${esc(stage)}</span>
      </div>
      <figure class="adm-map">${renderTransitMap(rt)}</figure>
      <div class="adm-logi-meta">
        <span class="adm-logi-eta">${esc(rt.eta || '')}</span>
        <span>最近更新 ${esc(fmtTime(rt.updatedAt || ''))}</span>
      </div>
      ${steps.length ? `<ol class="adm-track-steps" aria-label="物流轨迹">${steps.map((s, i) => `<li class="adm-track-step${i === 0 ? ' is-latest' : ''}">
          <span class="adm-track-dot" aria-hidden="true"></span>
          <div class="adm-track-body">
            <div class="adm-track-desc"><b>${esc(s.status)}</b><span>${esc(s.desc || '')}</span></div>
            <div class="adm-track-time">${esc(fmtTime(s.time || ''))}${s.place ? ' · ' + esc(s.place) : ''}</div>
          </div>
        </li>`).join('')}</ol>` : ''}
      <div class="adm-hint">地图为演示示意路线（非实时定位）；真实物流轨迹以承运商官网查询结果为准。需要改单号可在列表操作列点「修改单号」。</div>
    </div>`;
  }
  function initTransitMap() {
    const routeEl = $('admMapRoute');
    const truck = $('admMapTruck');
    if (!routeEl || !truck || typeof routeEl.getTotalLength !== 'function') return;
    try {
      const total = routeEl.getTotalLength();
      const progress = Math.max(0, Math.min(1, Number(truck.dataset.progress) || 0));
      const pt = routeEl.getPointAtLength(total * progress);
      truck.setAttribute('transform', `translate(${pt.x.toFixed(1)} ${pt.y.toFixed(1)})`);
      truck.classList.add('is-live');
    } catch (e) { /* 定位失败时保留发货仓处的默认位置 */ }
  }
  async function openOrderDetailModal(orderId) {
    const res = await api('/orders/' + encodeURIComponent(orderId));
    if (!res.ok || !res.order) { showToast(res.error || '未找到该订单'); return; }
    const o = res.order;
    const addr = o.address || {};
    const items = Array.isArray(o.items) ? o.items : [];
    const logs = (Array.isArray(o.statusLogs) && o.statusLogs.length)
      ? o.statusLogs
      : [{ status: o.status || '已下单', time: o.createdAt || '' }];
    const returns = Array.isArray(o.returns) ? o.returns : [];
    const subtotal = (o.subtotal != null && !isNaN(Number(o.subtotal)))
      ? Number(o.subtotal)
      : items.reduce((a, b) => a + Number(b.price || 0) * Number(b.qty || 0), 0);
    const discount = Number(o.discount) || 0;
    openModal({
      title: '订单详情 - ' + o.id,
      bodyHtml: `
        <div class="adm-detail-grid">
          <div><span>订单号</span><b>${esc(o.id)}</b></div>
          <div><span>下单时间</span><b>${esc(o.date || '—')}</b></div>
          <div><span>支付方式</span><b>${esc(o.payName || '在线支付')}</b></div>
          <div><span>买家邮箱</span><b>${esc(o.email || '—')}</b></div>
          <div><span>当前状态</span><b>${orderStatusBadge(o)}</b></div>
          <div><span>支付状态</span><b>${esc(o.unpaid ? '待付款（未支付）' : (o.payStatus === 'refunded' ? '已退款' : (o.payStatus === 'paid' ? '已支付' : '—')))}${o.paidAt ? ' · ' + esc(fmtTime(o.paidAt)) : ''}</b></div>
          <div><span>预支付单号</span><b>${esc(o.prepayId || '—')}</b></div>
        </div>
        <h3 class="adm-modal-h3">收货人信息</h3>
        <div class="adm-info-box">
          ${esc(addr.fName || '—')} · ${esc(addr.fPhone || '—')}<br>
          ${esc(addr.fCountry || '')} ${esc(addr.fState || '')} ${esc(addr.fCity || '')} ${esc(addr.fZip || '')}<br>
          ${esc(addr.fAddr || '')}
        </div>
        <h3 class="adm-modal-h3">物流信息</h3>
        ${renderLogisticsHtml(o)}
        <h3 class="adm-modal-h3">全部商品清单</h3>
        <div class="adm-table-wrap">
          <table class="adm-table" style="min-width:460px">
            <thead><tr><th>商品</th><th>规格</th><th>单价</th><th>数量</th><th>小计</th></tr></thead>
            <tbody>${items.map(it => `<tr>
              <td><div style="display:flex;align-items:center;gap:8px;min-width:0"><img class="adm-thumb sm" src="${esc(imgUrl(it.img))}" alt="" onerror="this.onerror=null;this.src='/static/images/product_1.png'"><span>${esc(it.name)}</span></div></td>
              <td>${esc(it.variant || '—')}</td>
              <td>${money(it.price)}</td>
              <td>× ${it.qty}</td>
              <td>${money((Number(it.price) || 0) * (Number(it.qty) || 0))}</td>
            </tr>`).join('') || '<tr><td colspan="5" class="adm-empty-cell">无商品明细</td></tr>'}</tbody>
          </table>
        </div>
        <div class="adm-fee-lines">
          <div><span>商品小计</span><b>${money(subtotal)}</b></div>
          ${(o.coupon || discount > 0) ? `<div><span>优惠码 ${esc(o.coupon || '—')}</span><b>-${money(discount)}</b></div>` : ''}
          <div class="total"><span>实付总额</span><b>${money(o.total)}</b></div>
        </div>
        <h3 class="adm-modal-h3">当前状态时间线</h3>
        <div class="adm-timeline">${logs.map(l => `<div class="adm-tl-item"><span class="adm-tl-dot"></span><b>${esc(l.status)}</b><span>${esc(fmtTime(l.time))}</span></div>`).join('')}</div>
        <h3 class="adm-modal-h3">售后申请记录</h3>
        ${returns.length
          ? returns.map(r => `<div class="adm-info-box"><b>${esc(r.id)}</b> · ${esc(r.type)} · ${esc(r.status)}<br>原因：${esc(r.reason)}${r.reviewNote ? '<br>审核备注：' + esc(r.reviewNote) : ''}${r.refundedAt ? '<br>退款完成时间：' + esc(r.refundedAt) : ''}</div>`).join('')
          : '<p class="adm-muted-inline">暂无售后申请记录。</p>'}
      `,
      footHtml: `<button class="adm-btn primary" type="button" id="detailClose">关闭</button>`,
      onMount() {
        $('detailClose').addEventListener('click', closeModal);
        const cp = $('detailCopyTracking');
        if (cp) cp.addEventListener('click', () => copyToClipboard(cp.dataset.copyText || '', '已复制物流单号 ' + (cp.dataset.copyText || '')));
        initTransitMap();
      }
    });
  }
  async function exportOrdersCsv() {
    const qs = '?status=' + encodeURIComponent(orderState.status) + '&keyword=' + encodeURIComponent(orderState.keyword || '');
    const res = await api('/orders' + qs);
    if (!res.ok) { showToast(res.error || '导出失败'); return; }
    const list = res.list || [];
    if (!list.length) { showToast('当前没有可导出的订单'); return; }
    const escCsv = v => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"';
    const header = ['订单号', '下单时间', '买家邮箱', '收货人', '电话', '国家', '州/省', '城市', '邮编', '详细地址', '商品明细', '商品小计', '优惠码', '优惠金额', '实付金额', '支付方式', '订单状态', '物流单号', '物流公司', '售后状态'];
    const rows = list.map(o => {
      const addr = o.address || {};
      const items = (o.items || []).map(it => it.name + (it.variant ? '(' + it.variant + ')' : '') + '×' + it.qty).join('；');
      return [o.id, o.date, o.email, addr.fName, addr.fPhone, addr.fCountry, addr.fState, addr.fCity, addr.fZip, addr.fAddr,
        items, o.subtotal, o.coupon, o.discount, o.total, o.payName, o.status, o.trackingNo, o.shippingCarrier, o.afterSaleStatus]
        .map(escCsv).join(',');
    });
    const csv = '\uFEFF' + header.map(escCsv).join(',') + '\r\n' + rows.join('\r\n');
    try {
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'PurrFeeder_订单_' + new Date().toISOString().slice(0, 10) + '.csv';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      showToast('已导出 ' + list.length + ' 笔订单（CSV）');
    } catch (e) {
      showToast('当前环境不支持 CSV 下载');
    }
  }

  /* ================= 模块 4：售后审核 ================= */
  async function renderReturnsAdmin() {
    const qs = '?status=' + encodeURIComponent(returnState.status);
    const res = await api('/returns' + qs);
    if (!res.ok) { if (res.status !== 401) showToast(res.error || '售后列表加载失败'); return; }
    const counts = res.counts || {};
    $('returnTabs').innerHTML = RETURN_TABS.map(t => {
      const cnt = Number(counts[t.key]) || 0;
      return `<button class="adm-tab${returnState.status === t.key ? ' active' : ''}" type="button" data-return-tab="${t.key}">${esc(t.label)}<span class="adm-count">${cnt}</span></button>`;
    }).join('');

    const list = res.list || [];
    $('returnTable').innerHTML = `
      <thead><tr><th>申请单号</th><th>关联订单号</th><th>申请类型</th><th>申请原因</th><th>申请人邮箱</th><th>申请时间</th><th>当前状态</th><th>操作</th></tr></thead>
      <tbody>${list.length ? list.map(r => {
        const email = r.email || '—';
        let actions = '';
        if (r.status === '待审核') {
          actions = `<button class="adm-btn primary sm" type="button" data-return-approve="${esc(r.id)}">通过</button>` +
            `<button class="adm-btn sm" type="button" data-return-reject="${esc(r.id)}">驳回</button>`;
        } else if (r.status === '已通过') {
          actions = `<button class="adm-btn primary sm" type="button" data-return-refund="${esc(r.id)}">确认退款完成</button>` +
            `<button class="adm-btn sm" type="button" data-return-view="${esc(r.id)}">查看</button>`;
        } else {
          actions = `<button class="adm-btn sm" type="button" data-return-view="${esc(r.id)}">查看</button>`;
        }
        return `<tr data-return-row="${esc(r.id)}">
          <td><b>${esc(r.id || '—')}</b></td>
          <td>${esc(r.orderId || '—')}</td>
          <td>${esc(r.type || '—')}</td>
          <td><div class="adm-reason" title="${esc(r.reason || '')}">${esc(r.reason || '—')}</div></td>
          <td>${esc(email)}</td>
          <td>${esc(r.date || '—')}</td>
          <td>${returnStatusBadge(r.status)}</td>
          <td><div class="adm-row-actions">${actions}</div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="8" class="adm-empty-cell">当前没有符合条件的售后申请。</td></tr>'}</tbody>`;
  }
  $('returnTabs').addEventListener('click', e => {
    const tab = e.target.closest('[data-return-tab]');
    if (!tab) return;
    returnState.status = tab.dataset.returnTab;
    renderReturnsAdmin();
  });
  $('returnTable').addEventListener('click', e => {
    const approveBtn = e.target.closest('[data-return-approve]');
    if (approveBtn) { openReturnReviewModal(approveBtn.dataset.returnApprove, 'approve'); return; }
    const rejectBtn = e.target.closest('[data-return-reject]');
    if (rejectBtn) { openReturnReviewModal(rejectBtn.dataset.returnReject, 'reject'); return; }
    const viewBtn = e.target.closest('[data-return-view]');
    if (viewBtn) { openReturnReviewModal(viewBtn.dataset.returnView, 'view'); return; }
    const refundBtn = e.target.closest('[data-return-refund]');
    if (refundBtn) {
      const id = refundBtn.dataset.returnRefund;
      confirmModal({
        title: '确认退款完成',
        message: '确认已将售后退款退回买家原支付方式？确认后申请状态将变为「已退款」，关联订单也会同步标记为「已退款」。',
        okText: '确认退款完成',
        onConfirm: async () => {
          const res = await api('/returns/' + encodeURIComponent(id) + '/refund', { method: 'POST' });
          if (!res.ok) { showToast(res.error || '操作失败'); return; }
          showToast('已标记退款完成，关联订单同步为「已退款」');
          renderReturnsAdmin();
          updateNavBadges();
        }
      });
    }
  });
  async function openReturnReviewModal(returnId, mode) {
    const listRes = await api('/returns?status=all');
    if (!listRes.ok) { showToast(listRes.error || '售后数据加载失败'); return; }
    const r = (listRes.list || []).find(x => x && x.id === returnId);
    if (!r) { showToast('未找到该售后申请'); return; }
    let o = null;
    if (r.orderId) {
      const oRes = await api('/orders/' + encodeURIComponent(r.orderId));
      if (oRes.ok) o = oRes.order;
    }
    const isView = mode === 'view';
    let defaultNote = '';
    if (mode === 'approve') defaultNote = '审核通过，将在 5–7 个工作日内按原支付方式退回 ' + money(o ? o.total : 0) + '（演示）';
    if (isView) defaultNote = r.reviewNote || '（无审核备注）';
    openModal({
      title: (mode === 'approve' ? '通过售后申请 - ' : mode === 'reject' ? '驳回售后申请 - ' : '审核记录 - ') + r.id,
      bodyHtml: `
        <div class="adm-info-box">
          <div><b>申请类型：</b>${esc(r.type)}　<b>当前状态：</b>${returnStatusBadge(r.status)}</div>
          <div><b>申请原因：</b>${esc(r.reason)}</div>
          <div><b>申请人：</b>${esc(r.email || '—')}　<b>申请时间：</b>${esc(r.date || '—')}</div>
          <div><b>关联订单：</b>${o
            ? esc(o.id) + ' · 实付 ' + money(o.total) + ' · 买家 ' + esc(o.email || '—')
            : '未找到关联订单，仅更新申请单状态'}</div>
        </div>
        <div class="adm-field">
          <label for="returnNote">审核备注${mode === 'reject' ? ' <em>*</em>（驳回时必填）' : ''}</label>
          <textarea class="adm-textarea" id="returnNote" ${isView ? 'readonly' : ''}>${esc(defaultNote)}</textarea>
          ${mode === 'reject' ? '<span class="adm-hint">驳回时请填写驳回原因（至少 2 个字），将同步显示在前台账户页</span>' : ''}
          ${isView ? '' : `<span class="adm-hint">确认后将自动把审核结果发邮件给买家：${esc(r.email || '—')}${mode === 'approve' ? '（通过邮件附带寄回地址与寄回步骤）' : ''}</span>`}
        </div>
        <div class="adm-form-err" id="returnErr" hidden></div>
      `,
      footHtml: isView
        ? `<button class="adm-btn primary" type="button" id="returnCancel">关闭</button>`
        : `<button class="adm-btn" type="button" id="returnCancel">取消</button>` +
          `<button class="adm-btn ${mode === 'reject' ? 'danger' : 'primary'}" type="button" id="returnConfirm">${mode === 'approve' ? '确认通过' : '确认驳回'}</button>`,
      onMount() {
        $('returnCancel').addEventListener('click', closeModal);
        if (isView) return;
        $('returnConfirm').addEventListener('click', async () => {
          const note = $('returnNote').value.trim();
          const errEl = $('returnErr');
          if (mode === 'reject' && note.length < 2) {
            return showFormErr(errEl, '驳回时请填写驳回原因');
          }
          $('returnConfirm').disabled = true;
          const res = await api('/returns/' + encodeURIComponent(r.id) + '/review', {
            method: 'POST', body: { approved: mode === 'approve', note: note }
          });
          $('returnConfirm').disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || '操作失败');
          closeModal();
          let mailNote = '';
          const em = res.email;
          if (em) {
            if (em.sent && em.demo) mailNote = '（演示模式：未配置发件邮箱，审核结果邮件已打印在服务器控制台）';
            else if (em.sent) mailNote = '（审核结果邮件已发送至 ' + em.to + '）';
            else mailNote = '（审核结果邮件发送失败：' + (em.error || '未知原因') + '）';
          }
          showToast((mode === 'approve' ? '已通过售后申请，关联订单状态已同步' : '已驳回售后申请，关联订单状态已同步') + mailNote);
          renderReturnsAdmin();
          if (currentModule === 'orders' || currentModule === 'dashboard') renderModule(currentModule);
          updateNavBadges();
        });
      }
    });
  }

  /* ================= 模块 5：优惠码 ================= */
  function couponZhe(value) {
    const zhe = (100 - (Number(value) || 0)) / 10;
    return (Math.round(zhe * 10) / 10) + ' 折';
  }
  function couponValueHtml(c) {
    if (c.type === 'percent') return '打 ' + couponZhe(c.value) + '（优惠 ' + c.value + '%）';
    return '立减 ' + money(c.value);
  }
  function couponIsExpired(c) {
    if (!c || !c.expiresAt) return false;
    const d = new Date();
    const ymd = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    return String(c.expiresAt).slice(0, 10) < ymd;
  }
  async function fetchCoupons() {
    const res = await api('/coupons');
    if (res.ok && Array.isArray(res.list)) {
      store.coupons = res.list;
      return true;
    }
    if (res.status !== 401) showToast(res.error || '优惠码加载失败');
    return false;
  }
  function renderCouponsTable() {
    const list = store.coupons;
    $('couponTable').innerHTML = `
      <thead><tr><th>优惠码</th><th>优惠内容</th><th>最低消费门槛</th><th>使用次数</th><th>有效期</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>${list.length ? list.map(c => {
        const on = c.enabled !== false;
        const expired = couponIsExpired(c);
        const used = Number(c.usedCount) || 0;
        const max = Number(c.maxUses) || 0;
        return `<tr data-coupon-code="${esc(c.code)}">
          <td><b>${esc(String(c.code).toUpperCase())}</b></td>
          <td>${esc(couponValueHtml(c))}</td>
          <td>${Number(c.minSubtotal) > 0 ? '满 ' + money(c.minSubtotal) + ' 可用' : '无门槛'}</td>
          <td>${used} / ${max > 0 ? max : '不限'}</td>
          <td>${esc(c.expiresAt || '长期有效')}${expired ? ' <span class="adm-tag gray">已过期</span>' : ''}</td>
          <td><button class="adm-switch ${on ? 'on' : 'off'}" type="button" data-coupon-toggle="${esc(c.code)}" aria-pressed="${on}"><span class="adm-dot"></span>${on ? '启用中' : '已停用'}</button></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-coupon-edit="${esc(c.code)}">编辑</button>
            <button class="adm-btn sm danger" type="button" data-coupon-delete="${esc(c.code)}">删除</button>
          </div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="7" class="adm-empty-cell">暂无优惠码，点击右上角「新建优惠码」创建。</td></tr>'}</tbody>`;
  }
  async function renderCoupons() {
    if (!(await fetchCoupons())) return;
    renderCouponsTable();
  }
  $('couponNewBtn').addEventListener('click', () => openCouponModal(null));
  $('couponTable').addEventListener('click', async e => {
    const toggleBtn = e.target.closest('[data-coupon-toggle]');
    if (toggleBtn) {
      const code = toggleBtn.dataset.couponToggle;
      toggleBtn.disabled = true;
      const res = await api('/coupons/' + encodeURIComponent(code) + '/toggle', { method: 'POST' });
      toggleBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      const enabled = res.coupon ? res.coupon.enabled : false;
      showToast('优惠码「' + code + '」已' + (enabled ? '启用，前台可正常使用' : '停用，前台输入时将提示已停用'));
      if (await fetchCoupons()) renderCouponsTable();
      return;
    }
    const editBtn = e.target.closest('[data-coupon-edit]');
    if (editBtn) { openCouponModal(editBtn.dataset.couponEdit); return; }
    const delBtn = e.target.closest('[data-coupon-delete]');
    if (delBtn) confirmDeleteCoupon(delBtn.dataset.couponDelete);
  });
  async function confirmDeleteCoupon(code) {
    if (!store.coupons.length) await fetchCoupons();
    const c = store.coupons.find(x => String(x.code).toUpperCase() === String(code).toUpperCase());
    const used = c ? Number(c.usedCount) || 0 : 0;
    confirmModal({
      title: '删除优惠码「' + code + '」',
      message: '删除后前台结算页将无法再使用该优惠码' +
        (used > 0 ? '（该券已使用 ' + used + ' 次，历史订单中的优惠记录不受影响）' : '') +
        '。确定删除吗？',
      danger: true,
      okText: '确认删除',
      onConfirm: async () => {
        const res = await api('/coupons/' + encodeURIComponent(code), { method: 'DELETE' });
        if (!res.ok) { showToast(res.error || '删除失败'); return; }
        showToast('优惠码「' + code + '」已删除');
        if (await fetchCoupons()) renderCouponsTable();
      }
    });
  }
  async function openCouponModal(code) {
    const isNew = !code;
    if (!isNew && !store.coupons.length) await fetchCoupons();
    const c = isNew ? null : store.coupons.find(x => String(x.code).toUpperCase() === String(code).toUpperCase());
    if (!isNew && !c) { showToast('未找到该优惠码'); return; }
    const data = c || { code: '', type: 'percent', value: 10, minSubtotal: 0, maxUses: 0, enabled: true, expiresAt: '' };
    openModal({
      title: isNew ? '新建优惠码' : '编辑优惠码 - ' + data.code,
      bodyHtml: `
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="cmCode">优惠码编码 <em>*</em></label>
            <input class="adm-input" id="cmCode" type="text" maxlength="20" placeholder="仅字母和数字，3–20 位，如 VIP50" value="${esc(data.code)}">
            <span class="adm-hint">自动转大写、去空格；新建时不能与现有券码重复</span>
          </div>
          <div class="adm-field">
            <label>类型 <em>*</em></label>
            <div class="adm-radio-group">
              <label><input type="radio" name="cmType" value="percent" ${data.type === 'percent' ? 'checked' : ''}> 折扣（percent）</label>
              <label><input type="radio" name="cmType" value="fixed" ${data.type === 'fixed' ? 'checked' : ''}> 立减金额（fixed）</label>
            </div>
          </div>
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="cmValue" id="cmValueLabel">数值 <em>*</em></label>
            <input class="adm-input" id="cmValue" type="number" min="0.01" step="0.01" value="${data.value}">
            <span class="adm-hint" id="cmValueHint"></span>
          </div>
          <div class="adm-field">
            <label for="cmMin">最低消费门槛（$）</label>
            <input class="adm-input" id="cmMin" type="number" min="0" step="0.01" value="${data.minSubtotal}">
            <span class="adm-hint">填 0 表示无门槛</span>
          </div>
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="cmMax">最大使用次数</label>
            <input class="adm-input" id="cmMax" type="number" min="0" step="1" value="${data.maxUses}">
            <span class="adm-hint">填 0 表示不限使用次数${isNew ? '' : '；已用 ' + (Number(data.usedCount) || 0) + ' 次（编辑保留已用次数）'}</span>
          </div>
          <div class="adm-field">
            <label for="cmExpire">有效期截止</label>
            <input class="adm-input" id="cmExpire" type="date" value="${esc(data.expiresAt || '')}">
            <span class="adm-hint">留空表示长期有效</span>
          </div>
        </div>
        <label class="adm-check"><input id="cmEnabled" type="checkbox" ${data.enabled !== false ? 'checked' : ''}> 启用该优惠码（取消勾选即停用）</label>
        <div class="adm-form-err" id="cmErr" hidden style="margin-top:10px"></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="cmCancel">取消</button><button class="adm-btn primary" type="button" id="cmSave">${isNew ? '创建优惠码' : '保存修改'}</button>`,
      onMount() {
        const syncHint = () => {
          const checked = document.querySelector('input[name="cmType"]:checked');
          const type = checked ? checked.value : 'percent';
          $('cmValueLabel').innerHTML = type === 'percent' ? '优惠百分比（%） <em>*</em>' : '立减金额（$） <em>*</em>';
          $('cmValueHint').textContent = type === 'percent'
            ? '填 10 表示 9 折 / 优惠 10%（取值 1–99）'
            : '直接减免的美元金额，如 20 表示立减 $20';
        };
        document.querySelectorAll('input[name="cmType"]').forEach(r => r.addEventListener('change', syncHint));
        syncHint();
        $('cmCancel').addEventListener('click', closeModal);
        $('cmSave').addEventListener('click', async () => {
          const errEl = $('cmErr');
          const codeVal = $('cmCode').value.trim().toUpperCase().replace(/\s+/g, '');
          const checked = document.querySelector('input[name="cmType"]:checked');
          const type = checked ? checked.value : 'percent';
          const value = Number($('cmValue').value);
          const min = $('cmMin').value === '' ? 0 : Number($('cmMin').value);
          const maxUses = $('cmMax').value === '' ? 0 : Number($('cmMax').value);
          const expiresAt = $('cmExpire').value.trim();
          const enabled = $('cmEnabled').checked;
          if (!/^[A-Z0-9]{3,20}$/.test(codeVal)) return showFormErr(errEl, '优惠码编码仅允许 3–20 位字母或数字');
          if ($('cmValue').value === '' || !isFinite(value) || value <= 0) return showFormErr(errEl, '优惠数值必须大于 0');
          if (type === 'percent' && (value < 1 || value > 99)) return showFormErr(errEl, '折扣百分比需在 1–99 之间（填 10 表示 9 折 / 优惠 10%）');
          if (!isFinite(min) || min < 0) return showFormErr(errEl, '最低消费门槛不能为负数');
          if (!isFinite(maxUses) || maxUses < 0 || Math.floor(maxUses) !== maxUses) return showFormErr(errEl, '最大使用次数需为不小于 0 的整数');
          const payload = { code: codeVal, type: type, value: value, minSubtotal: min, maxUses: maxUses, expiresAt: expiresAt, enabled: enabled };
          $('cmSave').disabled = true;
          const res = isNew
            ? await api('/coupons', { method: 'POST', body: payload })
            : await api('/coupons/' + encodeURIComponent(data.code), { method: 'PUT', body: payload });
          $('cmSave').disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || '保存失败');
          closeModal();
          showToast(isNew ? '优惠码「' + codeVal + '」已创建，前台立即可用' : '优惠码「' + codeVal + '」已保存');
          if (await fetchCoupons()) renderCouponsTable();
        });
      }
    });
  }

  /* ================= 模块 6：用户与订阅 ================= */
  async function fetchUsers() {
    const res = await api('/users');
    if (res.ok && Array.isArray(res.list)) {
      store.users = res.list;
      store.subscribers = res.subscribers || [];
      return true;
    }
    if (res.status !== 401) showToast(res.error || '用户数据加载失败');
    return false;
  }
  function renderUsersTable() {
    const users = store.users;
    $('userTable').innerHTML = `
      <thead><tr><th>昵称</th><th>邮箱</th><th>注册时间</th><th>累计订单数</th><th>累计实付金额</th><th>账号状态</th><th>操作</th></tr></thead>
      <tbody>${users.length ? users.map(u => {
        const disabled = u.status === 'disabled';
        return `<tr data-user-email="${esc(u.email)}" data-user-status="${disabled ? 'disabled' : 'active'}">
          <td><b>${esc(u.name || '—')}</b></td>
          <td>${esc(u.email || '—')}</td>
          <td>${u.createdAt ? esc(fmtTime(u.createdAt)) : '—'}</td>
          <td>${Number(u.orderCount) || 0}</td>
          <td>${money(u.totalSpent)}</td>
          <td><span class="adm-tag ${disabled ? 'gray' : 'green'}">${disabled ? '已禁用' : '正常'}</span></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-user-toggle="${esc(u.email)}" data-next-status="${disabled ? 'active' : 'disabled'}">${disabled ? '启用账号' : '禁用账号'}</button>
            <button class="adm-btn sm" type="button" data-user-reset="${esc(u.email)}">重置密码</button>
            <button class="adm-btn sm danger" type="button" data-user-delete="${esc(u.email)}">删除账号</button>
          </div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="7" class="adm-empty-cell">暂无注册买家账号。可到前台注册页注册一个账号（或使用 admin / 123456 演示账号）。</td></tr>'}</tbody>`;

    const subs = store.subscribers;
    $('subTable').innerHTML = `
      <thead><tr><th>订阅邮箱</th><th>订阅时间</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>${subs.length ? subs.map(s => {
        const active = s.active === true;
        return `<tr data-sub-email="${esc(s.email)}">
          <td>${esc(s.email || '—')}</td>
          <td>${s.ts ? esc(fmtTime(s.ts)) : '—'}</td>
          <td><span class="adm-tag ${active ? 'green' : 'gray'}">${active ? '订阅中' : '已退订'}</span></td>
          <td>${active
            ? `<div class="adm-row-actions"><button class="adm-btn sm" type="button" data-sub-remove="${esc(s.email)}">移除订阅</button></div>`
            : '<span class="adm-muted-inline">—</span>'}</td>
        </tr>`;
      }).join('') : '<tr><td colspan="4" class="adm-empty-cell">暂无邮件订阅名单。可到前台首页邮件订阅框提交邮箱，或在上方手动添加。</td></tr>'}</tbody>`;
  }
  async function renderUsers() {
    if (!(await fetchUsers())) return;
    renderUsersTable();
  }
  $('userTable').addEventListener('click', e => {
    const resetBtn = e.target.closest('[data-user-reset]');
    if (resetBtn) { openResetPwdModal(resetBtn.dataset.userReset); return; }
    const toggleBtn = e.target.closest('[data-user-toggle]');
    if (toggleBtn) { confirmToggleUser(toggleBtn.dataset.userToggle, toggleBtn.dataset.nextStatus); return; }
    const delBtn = e.target.closest('[data-user-delete]');
    if (delBtn) confirmDeleteUser(delBtn.dataset.userDelete);
  });
  function confirmToggleUser(email, nextStatus) {
    const dis = nextStatus === 'disabled';
    confirmModal({
      title: dis ? '禁用账号' : '启用账号',
      message: dis
        ? '确定禁用注册账号「' + esc(email) + '」吗？禁用后该账号无法登录，历史订单保留，可随时重新启用。'
        : '确定重新启用账号「' + esc(email) + '」吗？启用后该账号可以正常登录。',
      danger: dis,
      okText: dis ? '确认禁用' : '确认启用',
      onConfirm: async () => {
        const res = await api('/users/status', { method: 'POST', body: { email: email, status: nextStatus } });
        if (!res.ok) { showToast(res.error || '操作失败'); return; }
        showToast(dis ? '账号已禁用，该用户将无法登录' : '账号已启用，可正常登录');
        if (await fetchUsers()) renderUsersTable();
      }
    });
  }
  function openResetPwdModal(email) {
    openModal({
      title: '重置密码 - ' + email,
      bodyHtml: `
        <div class="adm-field">
          <label for="rpNew">新密码 <em>*</em></label>
          <input class="adm-input" id="rpNew" type="password" placeholder="至少 6 位" autocomplete="new-password">
        </div>
        <div class="adm-field">
          <label for="rpNew2">确认新密码 <em>*</em></label>
          <input class="adm-input" id="rpNew2" type="password" placeholder="再次输入新密码" autocomplete="new-password">
        </div>
        <div class="adm-form-err" id="rpErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="rpCancel">取消</button><button class="adm-btn primary" type="button" id="rpSave">确认重置</button>`,
      onMount() {
        $('rpCancel').addEventListener('click', closeModal);
        $('rpSave').addEventListener('click', async () => {
          const p1 = $('rpNew').value;
          const p2 = $('rpNew2').value;
          const errEl = $('rpErr');
          if (p1.length < 6) return showFormErr(errEl, '新密码至少 6 位');
          if (p1 !== p2) return showFormErr(errEl, '两次输入的密码不一致');
          $('rpSave').disabled = true;
          const res = await api('/users/password', { method: 'POST', body: { email: email, password: p1 } });
          $('rpSave').disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || '重置失败');
          closeModal();
          showToast('密码已重置');
          if (await fetchUsers()) renderUsersTable();
        });
      }
    });
  }
  function confirmDeleteUser(email) {
    confirmModal({
      title: '删除账号',
      message: '确定删除注册账号「' + esc(email) + '」吗？删除后该账号无法登录，但历史订单会保留（不删除已产生的订单）。',
      danger: true,
      okText: '确认删除',
      onConfirm: async () => {
        const res = await api('/users/' + encodeURIComponent(email), { method: 'DELETE' });
        if (!res.ok) { showToast(res.error || '删除失败'); return; }
        showToast('账号已删除（历史订单保留）');
        if (await fetchUsers()) renderUsersTable();
      }
    });
  }
  $('subAddBtn').addEventListener('click', async () => {
    const input = $('subEmailInput');
    const email = input.value.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { showToast('请输入有效的邮箱地址'); input.focus(); return; }
    $('subAddBtn').disabled = true;
    const res = await api('/subscribers', { method: 'POST', body: { email: email } });
    $('subAddBtn').disabled = false;
    if (!res.ok) { showToast(res.error || '添加失败'); return; }
    input.value = '';
    showToast('已添加订阅邮箱：' + email.toLowerCase());
    if (await fetchUsers()) renderUsersTable();
  });
  $('subEmailInput').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('subAddBtn').click(); } });
  $('subTable').addEventListener('click', async e => {
    const btn = e.target.closest('[data-sub-remove]');
    if (!btn) return;
    const email = btn.dataset.subRemove;
    btn.disabled = true;
    const res = await api('/subscribers/' + encodeURIComponent(email), { method: 'DELETE' });
    if (!res.ok) { btn.disabled = false; showToast(res.error || '操作失败'); return; }
    showToast('已将该邮箱标记为退订');
    if (await fetchUsers()) renderUsersTable();
  });
  $('subCopyBtn').addEventListener('click', async () => {
    if (!store.subscribers.length) await fetchUsers();
    const emails = [];
    store.subscribers.forEach(s => {
      if (s && s.active === true && s.email) {
        const e = String(s.email);
        if (emails.map(x => x.toLowerCase()).indexOf(e.toLowerCase()) === -1) emails.push(e);
      }
    });
    if (!emails.length) { showToast('当前没有有效订阅邮箱'); return; }
    const text = emails.join(', ');
    const fallback = msg => {
      openModal({
        title: '复制有效邮箱列表',
        bodyHtml: `<p class="adm-modal-text" style="margin-bottom:10px">${esc(msg)}</p><textarea class="adm-textarea" id="copyFallback" readonly>${esc(text)}</textarea>`,
        footHtml: `<button class="adm-btn primary" type="button" id="copyClose">关闭</button>`,
        onMount() {
          $('copyClose').addEventListener('click', closeModal);
          const ta = $('copyFallback');
          if (ta) { ta.focus(); ta.select(); }
        }
      });
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        () => showToast('已复制 ' + emails.length + ' 个有效邮箱'),
        () => fallback('当前环境无法直接访问剪贴板，请在下框手动全选复制：')
      );
    } else {
      fallback('当前环境无法直接访问剪贴板，请在下框手动全选复制：');
    }
  });

  /* 订阅群发：向所有「订阅中」的有效邮箱逐封发送品牌通知邮件 */
  function activeSubscriberEmails() {
    const out = [];
    store.subscribers.forEach(s => {
      if (s && s.active === true && s.email) {
        const e = String(s.email).trim().toLowerCase();
        if (e && out.indexOf(e) === -1) out.push(e);
      }
    });
    return out;
  }
  $('subBroadcastBtn').addEventListener('click', async () => {
    if (!store.subscribers.length) await fetchUsers();
    const emails = activeSubscriberEmails();
    if (!emails.length) { showToast('当前没有有效的订阅邮箱，请先添加订阅'); return; }
    openModal({
      title: '群发通知邮件',
      bodyHtml: `
        <div class="adm-info-box">
          <div><b>收件人：</b>${emails.length} 个「订阅中」的有效邮箱</div>
          <div>每个收件人单独一封，To 只写本人邮箱，互不可见；已退订的邮箱不会收到。</div>
        </div>
        <div class="adm-field">
          <label for="bcSubject">邮件主题 <em>*</em></label>
          <input class="adm-input" id="bcSubject" type="text" maxlength="80" placeholder="例如：新品上市 · PurrFeeder 双碗款开启预售" autocomplete="off">
        </div>
        <div class="adm-field">
          <label for="bcBody">邮件正文 <em>*</em></label>
          <textarea class="adm-textarea" id="bcBody" maxlength="2000" rows="7" placeholder="直接写正文，段落之间空一行；会自动套用 PurrFeeder 品牌邮件样式并附退订提示。"></textarea>
        </div>
        <div class="adm-form-err" id="bcErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="bcCancel">取消</button><button class="adm-btn primary" type="button" id="bcSend">发送群发给 ${emails.length} 位订阅者</button>`,
      onMount() {
        $('bcCancel').addEventListener('click', closeModal);
        $('bcSend').addEventListener('click', async () => {
          const subject = $('bcSubject').value.trim();
          const body = $('bcBody').value.trim();
          const errEl = $('bcErr');
          if (subject.length < 2) return showFormErr(errEl, '请填写邮件主题（至少 2 个字）');
          if (body.length < 4) return showFormErr(errEl, '请填写邮件正文（至少 4 个字）');
          const btn = $('bcSend');
          btn.disabled = true;
          btn.textContent = '正在逐封发送…';
          const res = await api('/subscribers/broadcast', { method: 'POST', body: { subject: subject, body: body } });
          btn.disabled = false;
          btn.textContent = '发送群发给 ' + emails.length + ' 位订阅者';
          if (!res.ok) return showFormErr(errEl, res.error || '群发失败');
          const fails = Array.isArray(res.failures) ? res.failures : [];
          openModal({
            title: '群发结果',
            bodyHtml: `<p class="adm-modal-text">${esc(res.message || '群发完成')}</p>` +
              (fails.length ? `<div class="adm-info-box"><div><b>失败明细（最多显示前 10 条）：</b></div>${fails.map(f => `<div>${esc(f.email)}：${esc(f.error || '发送失败')}</div>`).join('')}</div>` : ''),
            footHtml: '<button class="adm-btn primary" type="button" id="bcResultClose">知道了</button>',
            onMount() { $('bcResultClose').addEventListener('click', closeModal); }
          });
        });
      }
    });
  });

  /* ================= 模块 7：轮播与热销 ================= */
  function renderBannerTable() {
    const list = store.banners;
    $('bannerTable').innerHTML = `
      <thead><tr><th>排序</th><th>预览图</th><th>标题 / 副标题</th><th>跳转链接</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>${list.length ? list.map((b, i) => `
        <tr data-banner-id="${b.id}">
          <td>#${b.sortOrder || (i + 1)}</td>
          <td><img class="adm-banner-thumb" src="${esc(imgUrl(normImgPath(b.image)))}" alt="${esc(b.title || '轮播图')}" loading="lazy" onerror="this.onerror=null;this.style.opacity=.25"></td>
          <td>
            <div class="adm-banner-title">${esc(b.title || '（无标题）')}</div>
            <div class="adm-cell-sub">${esc(b.subtitle || '')}</div>
          </td>
          <td><span class="adm-track-no">${esc(b.linkUrl || '/products')}</span></td>
          <td><button class="adm-switch ${b.enabled ? 'on' : 'off'}" type="button" data-banner-toggle="${b.id}" aria-pressed="${b.enabled ? 'true' : 'false'}"><span class="adm-dot"></span>${b.enabled ? '启用中' : '已停用'}</button></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-banner-edit="${b.id}">编辑</button>
            <button class="adm-btn sm" type="button" data-banner-up="${b.id}" ${i === 0 ? 'disabled' : ''}>上移</button>
            <button class="adm-btn sm" type="button" data-banner-down="${b.id}" ${i === list.length - 1 ? 'disabled' : ''}>下移</button>
            <button class="adm-btn sm danger" type="button" data-banner-delete="${b.id}">删除</button>
          </div></td>
        </tr>`).join('') : '<tr><td colspan="6" class="adm-empty-cell">暂无轮播图配置。点击右上角「新增轮播图」添加；仅启用 1 条时首页保持静态单图首屏。</td></tr>'}</tbody>`;
  }

  function renderHotTable() {
    const list = store.hotProducts;
    const max = store.hotMax || 8;
    $('hotTable').innerHTML = `
      <thead><tr><th>顺序</th><th>商品图</th><th>商品名称</th><th>售价</th><th>库存</th><th>前台状态</th><th>操作</th></tr></thead>
      <tbody>${list.length ? list.map((p, i) => {
        const on = p.onShelf !== false;
        return `<tr data-hot-id="${p.id}">
          <td><b>#${i + 1}</b></td>
          <td><img class="adm-thumb sm" src="${esc(imgUrl(p.img))}" alt="${esc(p.name)}" loading="lazy" onerror="this.onerror=null;this.src='/static/images/product_1.png'"></td>
          <td><div class="adm-prod-name" title="${esc(p.name)}">${esc(p.name)}</div><span class="adm-prod-cat">${esc(catLabel(p.cat))}</span></td>
          <td><b>${money(p.price)}</b></td>
          <td>${Number(p.stock) || 0}</td>
          <td><span class="adm-tag ${on ? 'green' : 'gray'}">${on ? '上架展示' : '已下架（首页不显示）'}</span></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-hot-up="${p.id}" ${i === 0 ? 'disabled' : ''}>上移</button>
            <button class="adm-btn sm" type="button" data-hot-down="${p.id}" ${i === list.length - 1 ? 'disabled' : ''}>下移</button>
            <button class="adm-btn sm danger" type="button" data-hot-remove="${p.id}">移出热门</button>
          </div></td>
        </tr>`;
      }).join('') : `<tr><td colspan="7" class="adm-empty-cell">当前没有热门展示商品（0 / ${max}）。可在右上角选择商品加入，前台首页「热销专区」将立即展示。</td></tr>`}
      ${list.length ? `<tr><td colspan="7" class="adm-muted-inline" style="padding:8px 12px">当前共展示 ${list.length} / ${max} 个热门商品；排序即首页展示顺序，最多 8 个。</td></tr>` : ''}</tbody>`;
    const sel = $('hotAddSelect');
    const avail = store.hotAvailable || [];
    if (!sel) return;
    sel.innerHTML = avail.length
      ? '<option value="">选择要加入热销的商品…</option>' + avail.map(p => `<option value="${p.id}">#${p.id} ${esc(p.name)}（${money(p.price)}）</option>`).join('')
      : '<option value="">暂无可添加商品（均已展示或已下架）</option>';
  }

  async function renderHomeModule() {
    const [bRes, hRes] = await Promise.all([api('/banners'), api('/hot-products')]);
    if (bRes.ok) {
      store.banners = bRes.list || [];
      if (Array.isArray(bRes.imageOptions)) store.imageOptions = bRes.imageOptions;
    } else if (bRes.status !== 401) showToast(bRes.error || '轮播图加载失败');
    if (hRes.ok) {
      store.hotProducts = hRes.list || [];
      store.hotAvailable = hRes.available || [];
      store.hotMax = Number(hRes.max) || 8;
    } else if (hRes.status !== 401) showToast(hRes.error || '热门商品加载失败');
    renderBannerTable();
    renderHotTable();
  }

  function openBannerModal(banner) {
    const isNew = !banner;
    const data = banner || { title: '', subtitle: '', image: 'images/home-hero.jpg', linkUrl: '/products', sortOrder: '', enabled: true };
    const opts = store.imageOptions || [];
    const curImg = data.image || '';
    const optValues = opts.map(f => 'images/' + f);
    if (curImg && optValues.indexOf(curImg) === -1) optValues.unshift(curImg);
    const selHtml = `<option value="">— 选择静态图片（自动填入路径） —</option>` +
      optValues.map(v => `<option value="${esc(v)}"${v === curImg ? ' selected' : ''}>${esc(v.replace(/^images\//, ''))}</option>`).join('');
    openModal({
      title: isNew ? '新增轮播图' : '编辑轮播图 #' + data.id,
      bodyHtml: `
        <div class="adm-field">
          <label for="bmImagePick">从静态图片选择</label>
          <select class="adm-select" id="bmImagePick">${selHtml}</select>
        </div>
        <div class="adm-field">
          <label for="bmImage">图片路径 <em>*</em></label>
          <input class="adm-input" id="bmImage" type="text" value="${esc(curImg)}" placeholder="如 images/home-hero.jpg，或 /static/images/xxx.jpg">
          <img class="adm-banner-preview" id="bmPreview" alt="轮播图实时预览">
          <div class="adm-img-err-line" id="bmImgErr" hidden>图片无法加载，请检查路径是否正确（如 images/home-hero.jpg）</div>
        </div>
        <div class="adm-field">
          <label for="bmTitle">主标题（换行会分成两行展示）</label>
          <textarea class="adm-textarea" id="bmTitle" rows="2" style="min-height:64px" placeholder="例如：多宠家庭，\n终于知道每只吃了多少">${esc(data.title)}</textarea>
        </div>
        <div class="adm-field">
          <label for="bmSubtitle">副标题（换行会分成两行展示）</label>
          <textarea class="adm-textarea" id="bmSubtitle" rows="2" style="min-height:64px" placeholder="例如：AI 识别每只宠物，\n远程记录进食量">${esc(data.subtitle)}</textarea>
        </div>
        <div class="adm-form-row">
          <div class="adm-field">
            <label for="bmLink">点击跳转链接 <em>*</em></label>
            <input class="adm-input" id="bmLink" type="text" value="${esc(data.linkUrl || '/products')}" placeholder="站内路径如 /products/1 或 https://…">
          </div>
          <div class="adm-field">
            <label for="bmSort">排序号（越小越靠前）</label>
            <input class="adm-input" id="bmSort" type="number" step="1" value="${data.sortOrder === '' || data.sortOrder == null ? '' : data.sortOrder}" placeholder="留空自动排最后">
          </div>
        </div>
        <label class="adm-check"><input id="bmEnabled" type="checkbox" ${data.enabled !== false ? 'checked' : ''}> 启用该轮播（启用 ≥2 条时首页自动开启轮播箭头与圆点）</label>
        <div class="adm-form-err" id="bmErr" hidden style="margin-top:10px"></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="bmCancel">取消</button><button class="adm-btn primary" type="button" id="bmSave">${isNew ? '新增轮播图' : '保存修改'}</button>`,
      onMount() {
        const imgInput = $('bmImage');
        const preview = $('bmPreview');
        const errLine = $('bmImgErr');
        function syncPreview() {
          const val = normImgPath(imgInput.value);
          if (!val) {
            preview.style.display = 'none';
            errLine.hidden = true;
            return;
          }
          preview.style.display = 'block';
          errLine.hidden = true;
          preview.src = imgUrl(val);
        }
        preview.onload = () => { errLine.hidden = true; };
        preview.onerror = () => { if (imgInput.value.trim()) errLine.hidden = false; };
        $('bmImagePick').addEventListener('change', e => {
          if (e.target.value) { imgInput.value = e.target.value; syncPreview(); }
        });
        imgInput.addEventListener('input', syncPreview);
        syncPreview();
        $('bmCancel').addEventListener('click', closeModal);
        $('bmSave').addEventListener('click', async () => {
          const errEl = $('bmErr');
          const image = normImgPath(imgInput.value);
          const linkUrl = $('bmLink').value.trim();
          const rawSort = $('bmSort').value.trim();
          if (!image) return showFormErr(errEl, '请填写或选择轮播图图片');
          if (linkUrl && !(linkUrl.charAt(0) === '/' && linkUrl.charAt(1) !== '/') && !/^https?:\/\//.test(linkUrl)) {
            return showFormErr(errEl, '跳转链接仅支持站内路径（以 / 开头）或 http(s) 链接');
          }
          const payload = {
            title: $('bmTitle').value.trim(),
            subtitle: $('bmSubtitle').value.trim(),
            image: image,
            linkUrl: linkUrl || '/products',
            enabled: $('bmEnabled').checked,
          };
          if (rawSort !== '') payload.sortOrder = Number(rawSort);
          $('bmSave').disabled = true;
          const res = isNew
            ? await api('/banners', { method: 'POST', body: payload })
            : await api('/banners/' + data.id, { method: 'PUT', body: payload });
          $('bmSave').disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || '保存失败');
          closeModal();
          showToast(isNew ? '轮播图已新增' : '轮播图已保存');
          await renderHomeModule();
        });
      }
    });
  }

  $('bannerNewBtn').addEventListener('click', async () => {
    await ensureImageOptions();
    openBannerModal(null);
  });
  $('bannerTable').addEventListener('click', async e => {
    const editBtn = e.target.closest('[data-banner-edit]');
    if (editBtn) {
      const b = store.banners.find(x => x.id === Number(editBtn.dataset.bannerEdit));
      if (b) openBannerModal(b);
      return;
    }
    const toggleBtn = e.target.closest('[data-banner-toggle]');
    if (toggleBtn) {
      const id = Number(toggleBtn.dataset.bannerToggle);
      const b = store.banners.find(x => x.id === id);
      if (!b) return;
      toggleBtn.disabled = true;
      const res = await api('/banners/' + id, { method: 'PUT', body: { enabled: !b.enabled } });
      toggleBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      showToast('轮播图 #' + id + (b.enabled ? ' 已停用' : ' 已启用') + '，首页已同步');
      await renderHomeModule();
      return;
    }
    const upBtn = e.target.closest('[data-banner-up]');
    const downBtn = e.target.closest('[data-banner-down]');
    if (upBtn || downBtn) {
      const id = Number((upBtn || downBtn).dataset.bannerUp || (upBtn || downBtn).dataset.bannerDown);
      const ids = store.banners.map(x => x.id);
      const i = ids.indexOf(id);
      const j = i + (upBtn ? -1 : 1);
      if (i < 0 || j < 0 || j >= ids.length) return;
      const t = ids[i]; ids[i] = ids[j]; ids[j] = t;
      const res = await api('/banners/reorder', { method: 'POST', body: { ids: ids } });
      if (!res.ok) { showToast(res.error || '排序失败'); return; }
      store.banners = res.list || [];
      renderBannerTable();
      showToast('轮播顺序已更新');
      return;
    }
    const delBtn = e.target.closest('[data-banner-delete]');
    if (delBtn) {
      const id = Number(delBtn.dataset.bannerDelete);
      confirmModal({
        title: '删除轮播图',
        message: '确定删除轮播图 #' + id + ' 吗？删除后首页将不再展示该轮播（若删除后没有启用的轮播，首页会回退到内置默认首屏）。',
        danger: true,
        okText: '确认删除',
        onConfirm: async () => {
          const res = await api('/banners/' + id, { method: 'DELETE' });
          if (!res.ok) { showToast(res.error || '删除失败'); return; }
          showToast('轮播图已删除');
          await renderHomeModule();
        }
      });
    }
  });

  $('hotAddBtn').addEventListener('click', async () => {
    const sel = $('hotAddSelect');
    const id = Number(sel.value);
    if (!id) { showToast('请先选择要加入热销的商品'); return; }
    $('hotAddBtn').disabled = true;
    const res = await api('/products/' + id + '/feature', { method: 'POST', body: { featured: true } });
    $('hotAddBtn').disabled = false;
    if (!res.ok) { showToast(res.error || '加入失败'); return; }
    showToast('已加入首页热门商品');
    await renderHomeModule();
  });
  $('hotTable').addEventListener('click', async e => {
    const upBtn = e.target.closest('[data-hot-up]');
    const downBtn = e.target.closest('[data-hot-down]');
    if (upBtn || downBtn) {
      const id = Number((upBtn || downBtn).dataset.hotUp || (upBtn || downBtn).dataset.hotDown);
      const res = await api('/products/' + id + '/hot-sort', { method: 'POST', body: { move: upBtn ? 'up' : 'down' } });
      if (!res.ok) { showToast(res.error || '排序失败'); return; }
      store.hotProducts = res.list || [];
      renderHotTable();
      showToast('热门商品顺序已更新');
      return;
    }
    const rmBtn = e.target.closest('[data-hot-remove]');
    if (rmBtn) {
      const id = Number(rmBtn.dataset.hotRemove);
      const p = store.hotProducts.find(x => x.id === id);
      confirmModal({
        title: '移出热门商品',
        message: `确定将「${esc(p ? p.name : '#' + id)}」移出首页热销专区吗？移出后可通过右上角下拉重新加入。`,
        danger: true,
        okText: '确认移出',
        onConfirm: async () => {
          const res = await api('/products/' + id + '/feature', { method: 'POST', body: { featured: false } });
          if (!res.ok) { showToast(res.error || '操作失败'); return; }
          showToast('已移出首页热门商品');
          await renderHomeModule();
        }
      });
    }
  });

  /* ================= 模块 8：评论管理 ================= */
  async function renderReviewsAdmin() {
    const qs = '?product_id=' + encodeURIComponent(reviewState.productId || '') +
      '&flag=' + encodeURIComponent(reviewState.flag || 'all') +
      '&keyword=' + encodeURIComponent(reviewState.keyword || '');
    const res = await api('/reviews' + qs);
    if (!res.ok) { if (res.status !== 401) showToast(res.error || '评论加载失败'); return; }
    store.reviews = res.list || [];
    store.reviewProducts = res.products || [];
    store.reviewCounts = res.counts || {};

    const prodSel = $('revProduct');
    if (prodSel) {
      prodSel.innerHTML = '<option value="">全部商品</option>' +
        store.reviewProducts.map(p => `<option value="${p.id}">#${p.id} ${esc(p.name)}</option>`).join('');
      prodSel.value = reviewState.productId || '';
    }
    const flagSel = $('revFlag');
    if (flagSel) flagSel.value = reviewState.flag || 'all';
    const counts = store.reviewCounts;
    $('revSummary').textContent = `当前筛选 ${store.reviews.length} 条 · 全部 ${counts.total || 0} 条 · 精选 ${counts.featured || 0} 条 · 已隐藏 ${counts.hidden || 0} 条`;

    $('reviewTable').innerHTML = `
      <thead><tr><th>评论内容</th><th>所属商品</th><th>作者 / 地区</th><th>评分</th><th>状态</th><th>操作</th></tr></thead>
      <tbody>${store.reviews.length ? store.reviews.map(r => {
        const hidden = r.status === 'hidden';
        return `<tr data-review-row="${r.id}">
          <td><div class="adm-reason" style="max-width:320px" title="${esc(r.text)}">${esc(r.text)}</div>
            <div class="adm-cell-sub">${r.createdAt ? esc(fmtTime(r.createdAt)) : ''}${r.variantLabel ? ' · ' + esc(r.variantLabel) : ''}</div></td>
          <td><div style="display:flex;align-items:center;gap:8px;min-width:0">
            <img class="adm-thumb sm" src="${esc(imgUrl(r.productImg))}" alt="" loading="lazy" onerror="this.onerror=null;this.src='/static/images/product_1.png'">
            <span class="adm-prod-name" style="max-width:150px">${esc(r.productName || ('#' + r.productId))}</span>
          </div></td>
          <td><b>${esc(r.author || '—')}</b><div class="adm-cell-sub">${esc(r.location || '')}</div></td>
          <td><b>${Number(r.rating || 0).toFixed(1)} / 5</b></td>
          <td>
            <span class="adm-tag ${hidden ? 'gray' : 'green'}">${hidden ? '已隐藏' : '可见'}</span>
            ${r.isFeatured ? '<span class="adm-tag coral">精选</span>' : ''}
          </td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-review-feature="${r.id}" data-featured="${r.isFeatured ? '1' : '0'}">${r.isFeatured ? '取消精选' : '设为精选'}</button>
            <button class="adm-btn sm" type="button" data-review-status="${r.id}" data-status="${esc(r.status || 'visible')}">${hidden ? '恢复显示' : '隐藏'}</button>
            <button class="adm-btn sm danger" type="button" data-review-delete="${r.id}">删除</button>
          </div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="6" class="adm-empty-cell">当前筛选条件下没有评论。可切换商品 / 状态或清空关键词；前台买家在商品详情页发表评价后会实时出现在这里。</td></tr>'}</tbody>`;
  }

  $('revProduct').addEventListener('change', e => { reviewState.productId = e.target.value; renderReviewsAdmin(); });
  $('revFlag').addEventListener('change', e => { reviewState.flag = e.target.value; renderReviewsAdmin(); });
  let revKwTimer = null;
  $('revKeyword').addEventListener('input', e => {
    reviewState.keyword = e.target.value;
    clearTimeout(revKwTimer);
    revKwTimer = setTimeout(() => renderReviewsAdmin(), 240);
  });
  $('revRefreshBtn').addEventListener('click', async () => { await renderReviewsAdmin(); showToast('评论数据已刷新'); });
  $('reviewTable').addEventListener('click', async e => {
    const featBtn = e.target.closest('[data-review-feature]');
    if (featBtn) {
      const id = Number(featBtn.dataset.reviewFeature);
      const want = featBtn.dataset.featured !== '1';
      featBtn.disabled = true;
      const res = await api('/reviews/' + id + '/feature', { method: 'POST', body: { featured: want } });
      featBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      showToast(want ? '已设为精选评论，将在首页热门评论区展示' : '已取消精选');
      await renderReviewsAdmin();
      return;
    }
    const stBtn = e.target.closest('[data-review-status]');
    if (stBtn) {
      const id = Number(stBtn.dataset.reviewStatus);
      const cur = stBtn.dataset.status === 'hidden' ? 'hidden' : 'visible';
      const next = cur === 'hidden' ? 'visible' : 'hidden';
      stBtn.disabled = true;
      const res = await api('/reviews/' + id + '/status', { method: 'POST', body: { status: next } });
      stBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '操作失败'); return; }
      showToast(next === 'hidden' ? '评论已隐藏，前台详情页不再展示' : '评论已恢复显示');
      await renderReviewsAdmin();
      return;
    }
    const delBtn = e.target.closest('[data-review-delete]');
    if (delBtn) {
      const id = Number(delBtn.dataset.reviewDelete);
      confirmModal({
        title: '删除评论',
        message: '确定删除这条评论吗？删除后前台商品详情页与首页热门评论区都将不再展示，且不可恢复。',
        danger: true,
        okText: '确认删除',
        onConfirm: async () => {
          const res = await api('/reviews/' + id, { method: 'DELETE' });
          if (!res.ok) { showToast(res.error || '删除失败'); return; }
          showToast('评论已删除');
          await renderReviewsAdmin();
        }
      });
    }
  });

  /* ================= 顶栏工具 ================= */
  $('admRefresh').addEventListener('click', async () => {
    if (!state.isAdmin) return;
    await renderModule(currentModule);
    await updateNavBadges();
    showToast('数据已刷新');
  });
  $('admSeedBtn').addEventListener('click', () => {
    confirmModal({
      title: '生成演示数据',
      message: '将向数据库追加一批模拟访客行为、演示订单（覆盖各物流状态）并生成几条示例售后申请，不会清除现有数据。继续吗？',
      okText: '生成演示数据',
      onConfirm: async () => {
        const res = await api('/demo/seed', { method: 'POST' });
        if (!res.ok) { showToast(res.error || '生成失败'); return; }
        showToast('已生成演示数据：' + res.orders + ' 笔订单、' + res.returns + ' 条售后、模拟漏斗已填充');
        renderModule(currentModule);
        updateNavBadges();
      }
    });
  });
  /* 演示工具下拉：点击菜单项或页面其他位置 / 按 Esc 时收起 */
  const admDemoMore = $('admDemoMore');
  if (admDemoMore) {
    $('admResetBtn').addEventListener('click', () => { admDemoMore.open = false; });
    document.addEventListener('click', e => { if (admDemoMore.open && !admDemoMore.contains(e.target)) admDemoMore.open = false; });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && admDemoMore.open) admDemoMore.open = false; });
  }
  $('admResetBtn').addEventListener('click', () => {
    confirmModal({
      title: '重置业务数据',
      message: '将清空数据库中的全部订单、售后申请、购物车与行为统计事件，恢复商品默认价格、库存与上下架状态，并恢复默认优惠码（PURR10、WELCOME）。<b>保留注册用户账号、订阅名单与当前管理员登录状态。</b>',
      danger: true,
      okText: '确认重置',
      onConfirm: async () => {
        const res = await api('/demo/reset', { method: 'POST' });
        if (!res.ok) { showToast(res.error || '重置失败'); return; }
        store.products = []; store.coupons = []; store.users = []; store.subscribers = [];
        showToast('业务数据已重置为初始状态');
        updateNavBadges();
        if (location.hash === '#dashboard' || !location.hash) switchModule('dashboard');
        else location.hash = '#dashboard';
      }
    });
  });

  /* ================= 前台变化自动同步（每 8 秒 + 窗口聚焦） ================= */
  function refreshFromExternal() {
    if (!state.isAdmin) return;
    updateNavBadges();
    if (modalOpen) return;
    if (document.visibilityState === 'hidden') return;
    renderModule(currentModule);
  }
  window.addEventListener('focus', refreshFromExternal);
  function startPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(refreshFromExternal, 8000);
  }

  /* ================= 启动 ================= */
  async function boot() {
    const res = await api('/me');
    if (res.ok) {
      state.isAdmin = true;
      state.user = res.user;
      state.gateErr = '';
    } else {
      state.isAdmin = false;
      state.user = null;
      state.gateErr = (res.status === 403) ? (res.error || '') : '';
    }
    applyAuthGate();
    startPolling();
  }
  boot();
})();