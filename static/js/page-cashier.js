(function () {
  'use strict';

  const card = document.getElementById('cashierCard');
  const mainBox = document.getElementById('cashierMain');
  if (!card || !mainBox) return;

  const orderNo = card.dataset.orderNo || '';
  const channelBtns = Array.from(document.querySelectorAll('.cashier-channel'));
  const canvas = document.getElementById('cashierQr');
  const prepayEl = document.getElementById('cashierPrepay');
  const statusEl = document.getElementById('cashierStatus');
  const payBtn = document.getElementById('cashierPayBtn');
  const cancelBtn = document.getElementById('cashierCancelBtn');
  const paidBox = document.getElementById('cashierPaidBox');
  const cancelledBox = document.getElementById('cashierCancelledBox');
  // 支付回调返回的订单确认邮件发送结果：{sent, demo, to, error}
  let mailInfo = null;

  const PAY_CHANNELS = ['wechat', 'alipay', 'paypal'];
  const CHANNEL_META = {
    wechat: { color: '#07C160', dark: '#0a7a41' },
    alipay: { color: '#1677FF', dark: '#0f4fb8' },
    paypal: { color: '#009cde', dark: '#006f9e' },
  };
  function channelName(code) {
    if (code === 'alipay') return PF.t('js_cashier_channel_alipay', '支付宝支付');
    if (code === 'paypal') return PF.t('js_cashier_channel_paypal', 'PayPal');
    return PF.t('js_cashier_channel_wechat', '微信支付');
  }
  function normalizeChannel(value) {
    return PAY_CHANNELS.indexOf(value) >= 0 ? value : 'wechat';
  }

  let channel = normalizeChannel(card.dataset.channel);
  let prepayData = null;
  let pollTimer = null;
  let pollCount = 0;
  let busy = false;

  function setStatus(text, kind) {
    if (!statusEl) return;
    statusEl.textContent = text || '';
    statusEl.className = 'cashier-status' + (kind ? ' ' + kind : '');
  }

  function paintChannels() {
    channelBtns.forEach(function (b) {
      const on = b.dataset.channel === channel;
      b.classList.toggle('active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
      b.classList.toggle('wechat', on && channel === 'wechat');
      b.classList.toggle('alipay', on && channel === 'alipay');
      b.classList.toggle('paypal', on && channel === 'paypal');
    });
  }

  /* ---------- 25×25 伪二维码（Canvas 本地绘制，无外部依赖） ---------- */
  function hashStr(s) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < s.length; i += 1) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function inFinder(r, c, top, left) {
    return r >= top && r < top + 7 && c >= left && c < left + 7;
  }
  function drawQr(text, ch) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const N = 25;
    const size = canvas.width;
    const cell = size / N;
    const meta = CHANNEL_META[normalizeChannel(ch)];
    const color = meta.color;
    const dark = meta.dark;
    ctx.clearRect(0, 0, size, size);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, size, size);

    const rand = mulberry32(hashStr(String(text || 'purrfeeder') + '|' + ch));
    const finders = [[0, 0], [0, N - 7], [N - 7, 0]];

    for (let r = 0; r < N; r += 1) {
      for (let c = 0; c < N; c += 1) {
        let draw = false;
        let isFinder = false;
        let finderColor = false;
        for (let f = 0; f < finders.length; f += 1) {
          const top = finders[f][0];
          const left = finders[f][1];
          if (inFinder(r, c, top, left)) {
            isFinder = true;
            const rr = r - top;
            const cc = c - left;
            // 回字定位框：外圈 7×7 框 + 中间 3×3 实心块
            const outer = (rr === 0 || rr === 6 || cc === 0 || cc === 6);
            const inner = (rr >= 2 && rr <= 4 && cc >= 2 && cc <= 4);
            draw = outer || inner;
            finderColor = true;
            break;
          }
        }
        if (isFinder) {
          // skip random fill
        } else if (r >= 10 && r <= 14 && c >= 10 && c <= 14) {
          draw = false; // 中间留白给「模拟」水印
        } else if (r === 6 || c === 6) {
          draw = ((r + c) % 2 === 0);
        } else {
          draw = rand() > 0.52;
        }
        if (draw) {
          ctx.fillStyle = finderColor ? color : dark;
          ctx.fillRect(Math.floor(c * cell), Math.floor(r * cell), Math.ceil(cell), Math.ceil(cell));
        }
      }
    }

    // 中间「模拟」水印
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(9.2 * cell, 9.6 * cell, 6.6 * cell, 5.8 * cell);
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.strokeRect(9.4 * cell + 0.75, 9.8 * cell + 0.75, 6.2 * cell - 1.5, 5.4 * cell - 1.5);
    ctx.fillStyle = color;
    ctx.font = 'bold ' + Math.round(cell * 2.1) + 'px "Microsoft YaHei", "PingFang SC", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(PF.t('js_qr_watermark', '模拟'), size / 2, size / 2);
  }

  function stopPoll() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }

  function showPaid() {
    stopPoll();
    if (mainBox) mainBox.hidden = true;
    if (cancelledBox) cancelledBox.hidden = true;
    if (paidBox) paidBox.hidden = false;
    const mailLine = document.getElementById('cashierMailLine');
    if (mailLine && mailInfo) {
      let text = '';
      if (mailInfo.sent && mailInfo.demo) {
        text = PF.t('cashier_mail_demo', '演示模式：未配置发件邮箱，订单确认邮件已打印在服务器控制台');
      } else if (mailInfo.sent) {
        text = PF.t('cashier_mail_sent_prefix', '订单确认邮件已发送至 ') + (mailInfo.to || '') + PF.t('cashier_mail_sent_suffix', '，请查收邮箱');
      } else {
        text = PF.t('cashier_mail_failed', '订单已支付成功，但订单确认邮件发送失败，可稍后在「我的账户」查看订单');
      }
      mailLine.textContent = text;
      mailLine.hidden = false;
    }
    card.dataset.state = 'paid';
    PF.showToast(PF.t('js_pay_success', '支付成功'));
  }

  function showCancelled() {
    stopPoll();
    if (mainBox) mainBox.hidden = true;
    if (paidBox) paidBox.hidden = true;
    if (cancelledBox) cancelledBox.hidden = false;
    card.dataset.state = 'cancelled';
  }

  async function checkStatus(silent) {
    if (!orderNo || card.dataset.state) return;
    pollCount += 1;
    if (pollCount > 180) { stopPoll(); return; }
    try {
      const data = await PF.api('/api/pay/status?order_no=' + encodeURIComponent(orderNo));
      if (data.payStatus === 'paid') {
        showPaid();
        return;
      }
      if (data.status === '已取消') {
        showCancelled();
        return;
      }
      if (!silent) setStatus(PF.t('js_pay_waiting_prefix', '等待支付结果…（') + (data.display_status || data.status || PF.t('js_pay_waiting_unpaid', '待付款')) + PF.t('js_pay_waiting_suffix', '）'), '');
    } catch (err) {
      if (!silent) setStatus(err.message || PF.t('js_pay_status_failed', '查询支付状态失败'), 'err');
    }
  }

  function startPoll() {
    stopPoll();
    pollCount = 0;
    pollTimer = setInterval(function () { checkStatus(true); }, 2000);
  }

  async function prepay() {
    if (!orderNo || busy) return;
    busy = true;
    prepayData = null;
    if (payBtn) payBtn.disabled = true;
    paintChannels();
    if (prepayEl) prepayEl.textContent = PF.t('js_prepay_creating', '正在创建预支付订单…');
    setStatus('', '');
    try {
      const data = await PF.api('/api/pay/prepay', {
        method: 'POST',
        body: { orderNo: orderNo, channel: channel },
      });
      prepayData = data;
      drawQr(data.qrContent, data.channel);
      if (prepayEl) {
        const chMeta = CHANNEL_META[normalizeChannel(data.channel)];
        prepayEl.textContent = (chMeta ? channelName(normalizeChannel(data.channel)) : (data.channelName || channelName('wechat'))) + PF.t('js_prepay_no', ' · 预支付单号 ') + data.prepayId + PF.t('js_amount_due', ' · 应付 $') + Number(data.amount).toFixed(2);
      }
      if (payBtn) payBtn.disabled = false;
      setStatus(PF.t('js_qr_scan_tip', '请使用手机扫描左侧模拟二维码，或直接点击「我已完成支付」模拟扫码成功。'), 'info');
      PF.track('pay_prepay', { order_no: orderNo, channel: channel });
      startPoll();
    } catch (err) {
      if (prepayEl) prepayEl.textContent = PF.t('js_prepay_failed_create', '创建预支付订单失败');
      setStatus(err.message || PF.t('js_prepay_failed_retry', '预支付失败，请刷新页面重试'), 'err');
      if (payBtn) payBtn.disabled = true;
    } finally {
      busy = false;
    }
  }

  channelBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      const next = normalizeChannel(btn.dataset.channel);
      if (next === channel || busy) return;
      channel = next;
      prepay();
    });
  });

  if (payBtn) {
    payBtn.addEventListener('click', async function () {
      if (!prepayData || busy) return;
      busy = true;
      payBtn.disabled = true;
      const original = payBtn.textContent;
      payBtn.textContent = PF.t('js_pay_confirming', '模拟回调验签中…');
      setStatus(PF.t('js_sending_callback', '正在发送模拟支付回调…'), 'info');
      try {
        const payload = {
          prepay_id: prepayData.prepayId,
          order_no: orderNo,
          amount: prepayData.amount,
          channel: prepayData.channel,
          timestamp: prepayData.timestamp,
          sign: prepayData.sign,
          trade_no: prepayData.tradeNo,
        };
        const res = await PF.api('/api/pay/notify', { method: 'POST', body: payload });
        mailInfo = res.email || null;
        PF.track('pay_notify_success', { order_no: orderNo, channel: prepayData.channel, firstPaid: !!res.firstPaid });
        setStatus(PF.t('js_callback_ok', '回调验签成功，正在确认订单状态…'), 'ok');
        // 支付成功后按 2 秒间隔轮询订单状态，直到确认 paid
        stopPoll();
        let tries = 0;
        const confirm = async function () {
          tries += 1;
          try {
            const st = await PF.api('/api/pay/status?order_no=' + encodeURIComponent(orderNo));
            if (st.payStatus === 'paid') { showPaid(); return; }
          } catch (e) { /* 继续下一轮 */ }
          if (tries >= 8) {
            setStatus(PF.t('js_status_slow', '订单状态确认较慢，可前往「我的订单」查看最新状态。'), 'info');
            await checkStatus(false);
            return;
          }
          pollTimer = setTimeout(confirm, 2000);
        };
        pollTimer = setTimeout(confirm, 300);
      } catch (err) {
        setStatus(err.message || PF.t('js_callback_failed', '支付回调失败'), 'err');
        payBtn.disabled = false;
        payBtn.textContent = original;
      } finally {
        busy = false;
      }
    });
  }

  if (cancelBtn) {
    cancelBtn.addEventListener('click', async function () {
      if (busy) return;
      if (!window.confirm(PF.t('js_cashier_cancel_confirm', '确定取消该订单吗？取消后预扣库存会释放，需要重新下单。'))) return;
      busy = true;
      cancelBtn.disabled = true;
      try {
        await PF.api('/api/orders/' + encodeURIComponent(orderNo) + '/cancel', { method: 'POST', body: {} });
        PF.showToast(PF.t('js_order_cancelled', '订单已取消'));
        stopPoll();
        window.location.href = '/cart';
      } catch (err) {
        setStatus(err.message || PF.t('js_cancel_failed', '取消订单失败'), 'err');
        cancelBtn.disabled = false;
      } finally {
        busy = false;
      }
    });
  }

  paintChannels();
  prepay();
})();