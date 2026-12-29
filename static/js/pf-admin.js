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
    users: { title: '用户与订阅', sub: '注册买家账号与邮件订阅名单管理' }
  };

  const ORDER_TABS = [
    { key: 'all', label: '全部' },
    { key: '0', label: '待发货（已下单）' },
    { key: '1', label: '已发货' },
    { key: '2', label: '运输中' },
    { key: '3', label: '已签收' },
    { key: 'aftersale', label: '售后中/已退款' }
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

  const state = { isAdmin: false, user: null, gateErr: '' };
  let currentModule = 'dashboard';
  let modalOpen = false;
  let pollTimer = null;
  const prodState = { cat: 'all', status: 'all', keyword: '', page: 1, pageSize: 10 };
  const orderState = { status: 'all', keyword: '' };
  const returnState = { status: 'all' };
  const store = { products: [], coupons: [], users: [], subscribers: [] };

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
    const cls = o.refunded ? 'gray' : (idx === 0 ? 'coral' : (idx === 3 ? 'green' : 'teal'));
    const name = o.status || ['已下单', '已发货', '运输中', '已签收'][idx] || '已下单';
    let html = `<span class="adm-tag ${cls}">${esc(name)}</span>`;
    if (o.afterSaleStatus) {
      const scls = o.afterSaleStatus === '已退款' ? 'green' : (o.afterSaleStatus === '售后已驳回' ? 'gray' : 'amber');
      html += `<span class="adm-tag ${scls}">售后：${esc(o.afterSaleStatus)}</span>`;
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
  async function renderDashboard() {
    const res = await api('/overview');
    if (!res.ok || !res.stats) { if (res.status !== 401) showToast(res.error || '看板数据加载失败'); return; }
    const s = res.stats;
    const cards = [
      { label: '独立访客数（UV）', value: String(s.visitors), target: 'events 表按访客 vid 去重统计' },
      { label: '加购率', value: Number(s.addCartRate).toFixed(1) + '%', target: '目标 ≥8%（加购访客 ÷ 独立访客）' },
      { label: '支付转化率', value: Number(s.conversionRate).toFixed(2) + '%', target: '目标 ≥1.5%（下单次数 ÷ 独立访客）' },
      { label: '弃购率', value: s.hasCheckout ? Number(s.cartAbandonRate).toFixed(1) + '%' : '—', target: '目标 ≤65%（1 − 下单 ÷ 发起结算）' },
      { label: '累计订单 / 成交金额', value: s.orderCount + ' 笔 / ' + money(s.revenue), small: true, target: '有效订单实付总额（排除已退款）' },
      { label: '待发货订单', value: String(s.pendingOrders), target: '等待商家发货的订单数', alert: s.pendingOrders > 0 },
      { label: '待审核售后', value: String(s.pendingReturns), target: '等待审核的退换 / 保修申请', alert: s.pendingReturns > 0 },
      { label: '邮件订阅人数', value: String(s.subscriberCount), target: 'subscriptions 中有效（active）去重邮箱' }
    ];
    $('dashStats').innerHTML = cards.map(c => `
      <div class="adm-stat${c.alert ? ' alert' : ''}">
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
      const extra = f.key === 'purchase' ? `（下单人数 ${f.users} / 订单 ${s.purchaseOrders} 笔）` : '';
      const text = `${f.name}：${f.users} 人（占上层 ${conv}）${extra}`;
      const onBar = widthPct >= 55;
      return `<div class="adm-funnel-row">
        <div class="adm-funnel-name">${esc(f.name)}</div>
        <div class="adm-funnel-track">
          <div class="adm-funnel-bar" style="width:${widthPct}%;background:${colors[i]}"></div>
          <span class="adm-funnel-text" style="color:${onBar ? '#FFFFFF' : '#1F3A4D'}" title="${esc(text)}">${esc(text)}</span>
        </div>
      </div>`;
    }).join('');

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
        const canShip = idx === 0 && !o.refunded;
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
  $('dashOrders').addEventListener('click', e => {
    const shipBtn = e.target.closest('[data-dash-ship]');
    if (shipBtn) { openShipModal(shipBtn.dataset.dashShip, false); return; }
    const viewBtn = e.target.closest('[data-dash-view]');
    if (viewBtn) {
      orderState.status = 'all';
      orderState.keyword = viewBtn.dataset.dashView;
      if (getHashModule() === 'orders') renderOrdersAdmin();
      else location.hash = '#orders';
    }
  });

  /* ================= 模块 2：商品管理 ================= */
  function getFilteredProducts() {
    const list = store.products;
    const kw = prodState.keyword.trim().toLowerCase();
    return list.filter(p => {
      if (prodState.cat !== 'all' && p.cat !== prodState.cat) return false;
      if (prodState.status === 'on' && p.onShelf === false) return false;
      if (prodState.status === 'off' && p.onShelf !== false) return false;
      if (prodState.status === 'low' && !(Number(p.stock) > 0 && Number(p.stock) < 30)) return false;
      if (prodState.status === 'soldout' && Number(p.stock) !== 0) return false;
      if (kw) {
        const okName = String(p.name).toLowerCase().indexOf(kw) !== -1;
        const okId = String(p.id) === kw || String(p.id).indexOf(kw) === 0;
        if (!okName && !okId) return false;
      }
      return true;
    });
  }
  async function fetchProducts() {
    const res = await api('/products');
    if (res.ok && Array.isArray(res.list)) {
      store.products = res.list;
      return true;
    }
    if (res.status !== 401) showToast(res.error || '商品列表加载失败');
    return false;
  }
  function renderProductsTable() {
    const list = getFilteredProducts();
    const totalPages = Math.max(1, Math.ceil(list.length / prodState.pageSize));
    if (prodState.page > totalPages) prodState.page = totalPages;
    if (prodState.page < 1) prodState.page = 1;
    const start = (prodState.page - 1) * prodState.pageSize;
    const rows = list.slice(start, start + prodState.pageSize);

    $('prodTable').innerHTML = `
      <thead><tr><th>ID</th><th>商品图</th><th>商品名称</th><th>当前售价</th><th>库存</th><th>上架状态</th><th>操作</th></tr></thead>
      <tbody>${rows.length ? rows.map(p => {
        const stock = Number(p.stock) || 0;
        const low = stock > 0 && stock < 30;
        const soldOut = stock === 0;
        const stockHtml = soldOut
          ? '<span style="color:#B42318;font-weight:700">0（售罄）</span>'
          : (low ? `<span style="color:#B56B1F;font-weight:700">${stock}</span>` : String(stock));
        const on = p.onShelf !== false;
        return `<tr data-product-id="${p.id}">
          <td>#${p.id}</td>
          <td><img class="adm-thumb" src="${esc(imgUrl(p.img))}" alt="${esc(p.name)}" loading="lazy" onerror="this.onerror=null;this.src='/static/images/product_1.png'"></td>
          <td><div class="adm-prod-name" title="${esc(p.name)}">${esc(p.name)}</div><span class="adm-prod-cat">${esc(CAT_NAMES[p.cat] || p.cat)}</span></td>
          <td><b>${money(p.price)}</b>${p.originPrice ? `<div class="adm-origin">${money(p.originPrice)}</div>` : ''}</td>
          <td>${stockHtml}</td>
          <td><button class="adm-switch ${on ? 'on' : 'off'}" type="button" data-prod-toggle="${p.id}" aria-pressed="${on}"><span class="adm-dot"></span>${on ? '上架中' : '已下架'}</button></td>
          <td><div class="adm-row-actions">
            <button class="adm-btn sm" type="button" data-prod-edit="${p.id}">编辑</button>
            <button class="adm-btn sm" type="button" data-prod-restock="${p.id}">快速补货 +50</button>
          </div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="7" class="adm-empty-cell">没有符合条件的商品，换个筛选条件或关键词试试。</td></tr>'}</tbody>`;

    let pager = `<button class="adm-btn sm" type="button" data-prod-page="prev" ${prodState.page === 1 ? 'disabled' : ''}>上一页</button>`;
    for (let i = 1; i <= totalPages; i++) {
      pager += `<button class="adm-btn sm${i === prodState.page ? ' active' : ''}" type="button" data-prod-page="${i}">${i}</button>`;
    }
    pager += `<button class="adm-btn sm" type="button" data-prod-page="next" ${prodState.page === totalPages ? 'disabled' : ''}>下一页</button>`;
    pager += `<span class="adm-pager-info">共 ${list.length} 件商品 · 第 ${prodState.page}/${totalPages} 页</span>`;
    $('prodPager').innerHTML = pager;
  }
  async function renderProducts() {
    if (!(await fetchProducts())) return;
    renderProductsTable();
  }
  $('prodCat').addEventListener('change', e => { prodState.cat = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodStatus').addEventListener('change', e => { prodState.status = e.target.value; prodState.page = 1; renderProductsTable(); });
  $('prodKeyword').addEventListener('input', e => { prodState.keyword = e.target.value; prodState.page = 1; renderProductsTable(); });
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
  $('prodTable').addEventListener('click', async e => {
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
    }
  });
  $('prodRestockBtn').addEventListener('click', async () => {
    const ids = getFilteredProducts().map(p => p.id);
    if (!ids.length) { showToast('当前筛选条件下没有可补货的商品'); return; }
    const res = await api('/products/restock', { method: 'POST', body: { ids: ids, mode: 'default' } });
    if (!res.ok) { showToast(res.error || '补货失败'); return; }
    showToast('已将 ' + ids.length + ' 件商品补货至默认库存（主机 120，其余 100）');
    if (await fetchProducts()) renderProductsTable();
  });

  function openProductModal(id) {
    const p = store.products.find(x => x.id === id);
    if (!p) { showToast('未找到该商品'); return; }
    openModal({
      title: '编辑商品 · #' + p.id,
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
            <label>上架状态</label>
            <label class="adm-check" style="min-height:36px"><input id="pmOnShelf" type="checkbox" ${p.onShelf !== false ? 'checked' : ''}> 上架销售（取消勾选即下架，前台不可购买）</label>
          </div>
        </div>
        <div class="adm-field">
          <label class="adm-check"><input id="pmFeatured" type="checkbox" ${p.isFeatured ? 'checked' : ''}> 设为首页热门推荐（勾选后首页热销区会展示该商品）</label>
        </div>
        <div class="adm-form-err" id="pmErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="pmCancel">取消</button><button class="adm-btn primary" type="button" id="pmSave">保存修改</button>`,
      onMount() {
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
          btn.disabled = true;
          const res = await api('/products/' + p.id, {
            method: 'PUT',
            body: { name: name, price: priceNum, originPrice: originVal, stock: stockNum, onShelf: $('pmOnShelf').checked, isFeatured: $('pmFeatured').checked }
          });
          btn.disabled = false;
          if (!res.ok) return showFormErr(errEl, res.error || '保存失败');
          closeModal();
          showToast('商品已保存，前台已同步生效');
          if (await fetchProducts()) renderProductsTable();
        });
      }
    });
  }

  /* ================= 模块 3：订单管理 ================= */
  async function renderOrdersAdmin() {
    if ($('orderKeyword').value !== orderState.keyword) $('orderKeyword').value = orderState.keyword;
    const qs = '?status=' + encodeURIComponent(orderState.status) + '&keyword=' + encodeURIComponent(orderState.keyword || '');
    const res = await api('/orders' + qs);
    if (!res.ok) { if (res.status !== 401) showToast(res.error || '订单加载失败'); return; }
    const counts = res.counts || {};
    $('orderTabs').innerHTML = ORDER_TABS.map(t => {
      const cnt = Number(counts[t.key]) || 0;
      return `<button class="adm-tab${orderState.status === t.key ? ' active' : ''}" type="button" data-order-tab="${t.key}">${esc(t.label)}<span class="adm-count">${cnt}</span></button>`;
    }).join('');

    const list = res.list || [];
    $('orderTable').innerHTML = `
      <thead><tr><th>订单号 / 下单时间</th><th>买家 / 收货人</th><th>商品明细</th><th>实付金额</th><th>订单状态</th><th>物流单号</th><th>操作</th></tr></thead>
      <tbody>${list.length ? list.map(o => {
        const idx = Math.max(0, Math.min(3, Number(o.statusIndex) || 0));
        const items = Array.isArray(o.items) ? o.items : [];
        const addr = o.address || {};
        const fullItems = items.map(it => it.name + ' × ' + it.qty).join('、');
        const names = items.slice(0, 2).map(it => `${esc(it.name)} × ${it.qty}`).join('、');
        const more = items.length > 2 ? ` 等 ${items.length} 件商品` : '';
        const refunded = !!o.refunded;
        let actions = '';
        if (refunded) {
          actions = `<span class="adm-done-text">已退款</span>` +
            `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">查看详情</button>`;
        } else if (idx === 0) {
          actions = `<button class="adm-btn primary sm" type="button" data-order-ship="${esc(o.id)}">发货</button>` +
            `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">查看详情</button>`;
        } else if (idx === 1) {
          actions = `<button class="adm-btn primary sm" type="button" data-order-advance="${esc(o.id)}" data-target="2">转为运输中</button>` +
            `<button class="adm-btn sm" type="button" data-order-ship-edit="${esc(o.id)}">修改单号</button>` +
            `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">详情</button>`;
        } else if (idx === 2) {
          actions = `<button class="adm-btn primary sm" type="button" data-order-advance="${esc(o.id)}" data-target="3">确认签收</button>` +
            `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">详情</button>`;
        } else {
          actions = `<span class="adm-done-text">已完成</span>` +
            `<button class="adm-btn sm" type="button" data-order-detail="${esc(o.id)}">查看详情</button>`;
        }
        return `<tr data-order-row="${esc(o.id)}">
          <td><b>${esc(o.id)}</b><div class="adm-cell-sub">${esc(o.date || '—')}</div></td>
          <td><div>${esc(addr.fName || '—')}</div><div class="adm-cell-sub">${esc(o.email || '')}</div></td>
          <td><div class="adm-cell-clip" title="${esc(fullItems)}">${names || '—'}${more}</div></td>
          <td><b>${money(o.total)}</b><div class="adm-cell-sub">${esc(o.payName || '在线支付')}</div></td>
          <td>${orderStatusBadge(o)}</td>
          <td>${o.trackingNo ? `<span class="adm-track-no">${esc(o.trackingNo)}</span>${o.shippingCarrier ? `<div class="adm-cell-sub">${esc(o.shippingCarrier)}</div>` : ''}` : '—'}</td>
          <td><div class="adm-row-actions">${actions}</div></td>
        </tr>`;
      }).join('') : '<tr><td colspan="7" class="adm-empty-cell">当前筛选条件下没有订单。可切换状态 Tab、清空搜索词，或到前台下一单试试。</td></tr>'}</tbody>`;
  }
  $('orderTabs').addEventListener('click', e => {
    const tab = e.target.closest('[data-order-tab]');
    if (!tab) return;
    orderState.status = tab.dataset.orderTab;
    renderOrdersAdmin();
  });
  let orderKwTimer = null;
  $('orderKeyword').addEventListener('input', e => {
    orderState.keyword = e.target.value;
    clearTimeout(orderKwTimer);
    orderKwTimer = setTimeout(() => renderOrdersAdmin(), 220);
  });
  $('orderRefreshBtn').addEventListener('click', async () => {
    await renderOrdersAdmin();
    await updateNavBadges();
    showToast('订单数据已刷新');
  });
  $('orderExportBtn').addEventListener('click', exportOrdersCsv);
  $('orderTable').addEventListener('click', async e => {
    const shipBtn = e.target.closest('[data-order-ship]');
    if (shipBtn) { openShipModal(shipBtn.dataset.orderShip, false); return; }
    const editBtn = e.target.closest('[data-order-ship-edit]');
    if (editBtn) { openShipModal(editBtn.dataset.orderShipEdit, true); return; }
    const detailBtn = e.target.closest('[data-order-detail]');
    if (detailBtn) { openOrderDetailModal(detailBtn.dataset.orderDetail); return; }
    const advBtn = e.target.closest('[data-order-advance]');
    if (advBtn) {
      const id = advBtn.dataset.orderAdvance;
      const target = Number(advBtn.dataset.target);
      advBtn.disabled = true;
      const res = await api('/orders/' + encodeURIComponent(id) + '/status', { method: 'POST', body: { statusIndex: target } });
      advBtn.disabled = false;
      if (!res.ok) { showToast(res.error || '状态更新失败'); return; }
      showToast('订单 ' + id + ' 已更新为「' + (target === 2 ? '运输中' : '已签收') + '」');
      renderOrdersAdmin();
      updateNavBadges();
    }
  });

  function genTrackingNo() {
    const d = new Date();
    const ymd = '' + d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0');
    const rnd = String(Math.floor(1000 + Math.random() * 9000));
    return 'PF' + ymd + rnd;
  }
  async function openShipModal(orderId, isEdit) {
    const res = await api('/orders/' + encodeURIComponent(orderId));
    if (!res.ok || !res.order) { showToast(res.error || '未找到该订单'); return; }
    const o = res.order;
    const addr = o.address || {};
    const items = Array.isArray(o.items) ? o.items : [];
    const summary = items.map(it => `${esc(it.name)}${it.variant ? ' · ' + esc(it.variant) : ''} × ${it.qty}`).join('<br>') || '—';
    const prefill = o.trackingNo || genTrackingNo();
    const carrier = o.shippingCarrier || CARRIERS[0];
    const carrierList = CARRIERS.indexOf(carrier) === -1 ? [carrier].concat(CARRIERS) : CARRIERS;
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
          <label for="shipNo">物流单号 <em>*</em></label>
          <input class="adm-input" id="shipNo" type="text" value="${esc(prefill)}" placeholder="填写或修改物流单号">
        </div>
        <div class="adm-field">
          <label for="shipCarrier">物流公司</label>
          <select class="adm-select" id="shipCarrier">
            ${carrierList.map(c => `<option value="${esc(c)}"${c === carrier ? ' selected' : ''}>${esc(c)}</option>`).join('')}
          </select>
        </div>
        <div class="adm-form-err" id="shipErr" hidden></div>
      `,
      footHtml: `<button class="adm-btn" type="button" id="shipCancel">取消</button><button class="adm-btn primary" type="button" id="shipOk">${isEdit ? '保存单号' : '确认发货'}</button>`,
      onMount() {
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
          showToast(updated ? '物流单号已更新' : '订单已发货，物流单号 ' + no);
          if (currentModule === 'orders') renderOrdersAdmin();
          else renderModule(currentModule);
          updateNavBadges();
        });
      }
    });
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
          <div><span>物流单号</span><b>${o.trackingNo ? esc(o.trackingNo) + (o.shippingCarrier ? ' · ' + esc(o.shippingCarrier) : '') : '—'}</b></div>
        </div>
        <h3 class="adm-modal-h3">收货人信息</h3>
        <div class="adm-info-box">
          ${esc(addr.fName || '—')} · ${esc(addr.fPhone || '—')}<br>
          ${esc(addr.fCountry || '')} ${esc(addr.fState || '')} ${esc(addr.fCity || '')} ${esc(addr.fZip || '')}<br>
          ${esc(addr.fAddr || '')}<br>
          邮箱：${esc(addr.fEmail || o.email || '—')}
        </div>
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
      onMount() { $('detailClose').addEventListener('click', closeModal); }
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
          showToast(mode === 'approve' ? '已通过售后申请，关联订单状态已同步' : '已驳回售后申请，关联订单状态已同步');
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