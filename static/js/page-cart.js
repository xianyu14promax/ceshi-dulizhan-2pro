(function () {
  'use strict';

  const $ = function (id) { return document.getElementById(id); };
  const cartList = $('cartList');
  const page = $('cartPage');
  if (!cartList || !page) return;

  let cart = (window.PF_BOOTSTRAP && PF_BOOTSTRAP.cart) || { items: [], count: 0, subtotal: 0, discount: 0, total: 0, coupon: null, coupon_code: '' };
  const bootPref = (window.PF_BOOTSTRAP && PF_BOOTSTRAP.prefs && PF_BOOTSTRAP.prefs.pay_pref) || '';
  let selectedPay = ['wechat', 'alipay', 'paypal'].indexOf(bootPref) >= 0 ? bootPref : 'wechat';
  const money = function (n) { return PF.money(n); };
  const esc = function (s) { return PF.esc(s); };

  function itemsHtml() {
    if (!cart.items.length) {
      return '<div class="cart-empty pf-reveal"><b>' + esc(PF.t('js_cart_empty_title', '购物车还是空的')) + '</b>' +
        '<p>' + esc(PF.t('js_cart_empty_desc', '把喜欢的喂食器或配件加入购物车，再回来结算。')) + '</p>' +
        '<a class="btn-primary" href="/products">' + esc(PF.t('js_cart_shop', '去逛逛产品')) + '</a></div>';
    }
    return cart.items.map(function (it) {
      const offShelf = it.on_shelf === false;
      const dis = offShelf ? ' disabled aria-disabled="true"' : '';
      return '<article class="cart-item pf-reveal' + (offShelf ? ' is-off-shelf' : '') + '" data-item-id="' + it.id + '">' +
        '<img class="thumb" src="' + esc(it.img_url) + '" alt="' + esc(it.display_name || it.name) + '">' +
        '<div class="item-info">' +
          '<div class="item-name">' + esc(it.display_name || it.name) +
            (offShelf ? ' <span class="pill" style="background:#6B7280;color:#fff">' + esc(PF.t('off_shelf', '已下架')) + '</span>' : '') + '</div>' +
          '<div class="item-variant">' + esc(it.display_variant || it.variant || PF.t('js_default_variant', '默认款')) + '</div>' +
          '<div class="item-price-row">' +
            '<span class="item-price">' + money(it.line_total) + '</span>' +
            '<div class="qty">' +
              '<input type="number" min="1" max="99" value="' + it.qty + '" aria-label="' + esc(PF.t('js_qty_label', '数量')) + '" data-act="qty"' + dis + '>' +
              '<button class="qty-btn" type="button" data-act="inc" aria-label="' + esc(PF.t('js_inc_qty', '增加数量')) + '"' + dis + '>+</button>' +
              '<button class="qty-btn" type="button" data-act="dec" aria-label="' + esc(PF.t('js_dec_qty', '减少数量')) + '"' + dis + '>−</button>' +
            '</div>' +
          '</div>' +
        '</div>' +
        '<button class="remove-btn" type="button" data-act="remove" aria-label="' + esc(PF.t('js_remove_item', '删除该商品')) + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6.5h16M9.5 6.5V4.5h5v2M6.5 6.5 7.5 20h9l1-13.5M10 10v6.5M14 10v6.5"/></svg>' +
        '</button>' +
      '</article>';
    }).join('');
  }

  /* 可用优惠码提示：取自服务端下发的“当前启用中的优惠码”，不在前端写死 */
  function couponAvailableText() {
    const boot = window.PF_BOOTSTRAP || {};
    const codes = boot.promo_codes || [];
    if (!codes.length) return '';
    return PF.t('js_coupon_available_prefix') + codes.join(boot.lang === 'en' ? ', ' : '、');
  }

  function renderSummary() {
    $('cartTitleCount').textContent = cart.count || 0;
    $('itemCount').textContent = cart.count || 0;
    $('subtotal').textContent = money(cart.subtotal);
    $('totalVal').textContent = money(cart.total);
    const row = $('discountRow');
    if (cart.discount > 0) {
      row.style.display = 'flex';
      $('discountVal').textContent = '-' + money(cart.discount);
    } else {
      row.style.display = 'none';
    }
    const hint = $('couponHint');
    if (cart.coupon) {
      hint.className = 'coupon-hint ok';
      hint.textContent = PF.t('js_coupon_applied_prefix', '已应用 ') + cart.coupon.label;
    } else {
      hint.className = 'coupon-hint';
      hint.textContent = couponAvailableText();
    }
    const couponInput = $('couponInput');
    if (couponInput && document.activeElement !== couponInput) couponInput.value = cart.coupon_code || '';
    const hasOffShelf = cart.items.some(function (it) { return it.on_shelf === false; });
    $('checkoutBtn').disabled = !cart.items.length || hasOffShelf;
    const offHint = $('cartOffShelfHint');
    if (offHint) offHint.hidden = !hasOffShelf;
  }

  function renderAll() {
    cartList.innerHTML = itemsHtml();
    if (window.PFMotion) window.PFMotion.refresh(cartList);
    renderSummary();
  }

  function setCart(next) {
    if (!next) return;
    cart = next;
    PF.setCart(cart);
    renderAll();
  }

  /* ---------- 数量 / 删除 ---------- */
  async function updateQty(itemId, qty) {
    qty = parseInt(qty, 10);
    if (isNaN(qty) || qty < 1) qty = 1;
    if (qty > 99) qty = 99;
    try {
      const data = await PF.api('/api/cart/items/' + itemId, { method: 'PATCH', body: { qty: qty } });
      setCart(data.cart);
    } catch (err) {
      PF.showToast(err.message || PF.t('js_update_qty_failed', '更新数量失败'));
      renderAll();
    }
  }

  cartList.addEventListener('click', async function (e) {
    const btn = e.target.closest('button[data-act]');
    if (!btn) return;
    const itemEl = btn.closest('.cart-item');
    if (!itemEl) return;
    const itemId = Number(itemEl.dataset.itemId);
    const item = cart.items.find(function (x) { return x.id === itemId; });
    if (!item) return;
    const act = btn.dataset.act;
    if (act === 'inc') { btn.disabled = true; await updateQty(itemId, item.qty + 1); }
    if (act === 'dec') { btn.disabled = true; await updateQty(itemId, Math.max(1, item.qty - 1)); }
    if (act === 'remove') {
      btn.disabled = true;
      try {
        const data = await PF.api('/api/cart/items/' + itemId, { method: 'DELETE' });
        setCart(data.cart);
        PF.showToast(PF.t('js_removed_cart', '已从购物车移除'));
      } catch (err) {
        btn.disabled = false;
        PF.showToast(err.message || PF.t('js_delete_failed', '删除失败'));
      }
    }
  });

  cartList.addEventListener('change', function (e) {
    if (!e.target.matches('input[type="number"]')) return;
    const itemEl = e.target.closest('.cart-item');
    if (!itemEl) return;
    updateQty(Number(itemEl.dataset.itemId), e.target.value);
  });

  /* ---------- 加价购 ---------- */
  document.querySelectorAll('.upsell-add').forEach(function (btn) {
    btn.addEventListener('click', async function () {
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        const data = await PF.api('/api/cart/items', {
          method: 'POST',
          body: { product_id: Number(btn.dataset.productId), variant: btn.dataset.variant || '加价购', qty: 1 },
        });
        setCart(data.cart);
        PF.showToast(PF.t('js_cart_added_prefix', '已加入购物车：') + (btn.dataset.displayName || btn.dataset.name || PF.t('js_addon_fallback', '配件')));
      } catch (err) {
        PF.showToast(err.message || PF.t('js_add_cart_failed', '加购失败'));
      } finally {
        btn.disabled = false;
      }
    });
  });

  /* ---------- 优惠码 ---------- */
  let couponTask = null;
  function applyCoupon() {
    if (couponTask) return couponTask;
    couponTask = doApplyCoupon().finally(function () { couponTask = null; });
    return couponTask;
  }
  async function doApplyCoupon() {
    const input = $('couponInput');
    const hint = $('couponHint');
    const raw = input.value.trim().toUpperCase();
    if (!raw) {
      if (!cart.coupon_code) {
        hint.className = 'coupon-hint';
        hint.textContent = couponAvailableText();
        return;
      }
      try {
        const data = await PF.api('/api/cart/coupon', { method: 'DELETE' });
        setCart(data.cart);
        input.value = '';
        PF.showToast(PF.t('js_coupon_cleared', '优惠码已清除'));
      } catch (err) {
        PF.showToast(err.message || PF.t('js_action_failed', '操作失败'));
      }
      return;
    }
    // 只有优惠码当前真正生效（cart.coupon 非空，说明门槛/次数/有效期都满足）才算“已应用”；
    // 若减量后小计低于门槛，coupon 为 null 但 coupon_code 仍残留，必须重新交给服务端校验并提示原因
    if (raw === cart.coupon_code && cart.coupon) {
      hint.className = 'coupon-hint ok';
      hint.textContent = PF.t('js_coupon_applied_prefix', '已应用 ') + cart.coupon.label;
      return;
    }
    input.disabled = true;
    try {
      const data = await PF.api('/api/cart/coupon', { method: 'POST', body: { code: raw } });
      setCart(data.cart);
      input.value = data.cart.coupon_code || raw;
      PF.showToast(data.message || PF.t('js_coupon_applied_toast', '优惠码已生效'));
    } catch (err) {
      // 保留用户输入，显示错误但不改动已生效的优惠
      hint.className = 'coupon-hint err';
      hint.textContent = err.message || PF.t('js_coupon_invalid', '优惠码无效');
    } finally {
      input.disabled = false;
    }
  }
  $('couponInput').addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); applyCoupon(); }
  });
  $('couponInput').addEventListener('blur', function () { applyCoupon(); });

  /* ---------- 支付方式 ---------- */
  $('payGrid').addEventListener('click', function (e) {
    const btn = e.target.closest('.pay-option');
    if (!btn) return;
    selectedPay = btn.dataset.pay || 'paypal';
    document.querySelectorAll('.pay-option').forEach(function (b) {
      const on = b === btn;
      b.classList.toggle('active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    PF.api('/api/preferences', { method: 'PUT', body: { pay_pref: selectedPay } }).catch(function () {});
  });

  /* ---------- 提交订单 ---------- */
  const FIELD_IDS = ['fName', 'fPhone', 'fEmail', 'fCountry', 'fState', 'fCity', 'fZip', 'fAddr'];
  function collectFields() {
    const data = {};
    FIELD_IDS.forEach(function (id) { data[id] = $(id).value.trim(); });
    return data;
  }
  function validField(id, value) {
    if (!value) return false;
    if (id === 'fEmail') return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
    if (id === 'fPhone') return /^[+\d][\d\s-]{6,}$/.test(value);
    return true;
  }
  FIELD_IDS.forEach(function (id) {
    const f = $(id);
    f.addEventListener('input', function () { f.classList.remove('invalid'); });
    f.addEventListener('change', function () { f.classList.remove('invalid'); });
  });

  $('checkoutBtn').addEventListener('click', async function () {
    if (!cart.items.length) {
      PF.showToast(PF.t('js_cart_empty_toast', '购物车是空的，先去挑选商品吧'));
      return;
    }
    if (cart.items.some(function (it) { return it.on_shelf === false; })) {
      PF.showToast(PF.t('cart_off_shelf_hint', '购物车里有已下架商品，请先移除后再结算'));
      return;
    }
    // 用户输入优惠码后直接点结算时，等待优惠码请求落库后再下单，避免漏掉折扣
    const rawCoupon = $('couponInput').value.trim().toUpperCase();
    if (rawCoupon !== (cart.coupon_code || '')) {
      await applyCoupon();
    }
    const fields = collectFields();
    let firstBad = null;
    FIELD_IDS.forEach(function (id) {
      const bad = !validField(id, fields[id]);
      $(id).classList.toggle('invalid', bad);
      if (bad && !firstBad) firstBad = $(id);
    });
    if (firstBad) {
      $('cartMsg').textContent = PF.t('js_required_check', '请检查带 * 的必填信息（邮箱与电话需格式正确）');
      PF.showToast(PF.t('js_fill_address', '请填写完整的收货信息'));
      firstBad.focus();
      return;
    }
    $('cartMsg').textContent = '';
    const btn = $('checkoutBtn');
    btn.disabled = true;
    btn.textContent = PF.t('js_submitting', '提交中…');
    try {
      const data = await PF.api('/api/orders', {
        method: 'POST',
        body: {
          fName: fields.fName, fPhone: fields.fPhone, fEmail: fields.fEmail,
          fCountry: fields.fCountry, fState: fields.fState, fCity: fields.fCity,
          fZip: fields.fZip, fAddr: fields.fAddr,
          payment_method: selectedPay,
          vid: (PF.visitorId ? PF.visitorId() : ''),
        },
      });
      const order = data.order || {};
      setCart(data.cart);
      // purchase 事件统一由后端在「模拟支付首次成功回调」时写入；
      // 三种支付方式下单后都返回 cashierUrl，跳转收银台完成模拟支付。
      // 前端不再在下单/跳转收银台时上报，避免未付款或已取消订单被算成购买。
      const cashierUrl = data.cashierUrl || order.cashierUrl || '';
      if (cashierUrl) {
        // 微信 / 支付宝模拟支付：跳到模拟收银台完成扫码支付
        window.location.href = cashierUrl;
        return;
      }
      $('orderNo').textContent = order.order_no || data.orderNo || '';
      $('modalTotal').textContent = money(data.total || order.total) + ' · ' + (order.payment_name || '');
      $('modalEmailLine').textContent = PF.t('js_order_email_sent_prefix', '订单确认邮件已发送至 ') + (order.email || fields.fEmail) + PF.t('js_order_email_sent_suffix', '（演示）');
      $('overlay').classList.add('show');
    } catch (err) {
      $('cartMsg').textContent = err.message || PF.t('js_order_submit_failed', '提交订单失败');
      PF.showToast(err.message || PF.t('js_order_submit_failed', '提交订单失败'));
    } finally {
      btn.disabled = !cart.items.length;
      btn.textContent = PF.t('js_checkout', '去结算');
    }
  });

  /* ---------- 弹窗 ---------- */
  function closeModal(go) {
    $('overlay').classList.remove('show');
    if (go === 'orders') window.location.href = '/account#orders';
    if (go === 'shop') window.location.href = '/products';
  }
  $('modalClose').addEventListener('click', function () { closeModal('shop'); });
  $('modalOk').addEventListener('click', function () { closeModal('orders'); });
  $('overlay').addEventListener('click', function (e) {
    if (e.target === $('overlay')) $('overlay').classList.remove('show');
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') $('overlay').classList.remove('show');
  });

  renderAll();
  if (cart.items.length) {
    PF.track('begin_checkout', { value: cart.subtotal, items: cart.items.length });
  }

  /* ---------- AJAX 动态加载：进入购物车页后再向 /api/cart 取一次最新数据 ----------
     首屏先用后端注入的 PF_BOOTSTRAP.cart 渲染（无 JS / 请求失败时仍有内容），
     成功后用接口返回的 carts + cart_items 计算结果重绘列表与合计，失败则保留兜底并显示重试条。 */
  if (window.PFAjax) {
    window.PFAjax.loadBlock(cartList, {
      url: '/api/cart',
      name: 'cart',
      render: function (data) {
        if (data && data.cart) setCart(data.cart);
      },
    });
  }
})();