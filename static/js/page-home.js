(function () {
  'use strict';

  /* ---------- 首页轮播图（1 张时与原静态首屏一致，>1 张启用箭头/圆点/5 秒自动轮播） ---------- */
  const hero = document.getElementById('heroCarousel');
  if (hero) {
    const slides = Array.from(hero.querySelectorAll('.hero-slide'));
    const dots = Array.from(hero.querySelectorAll('.hero-dot'));
    let cur = 0;
    let timer = null;

    function show(idx, track) {
      if (!slides.length) return;
      cur = (idx + slides.length) % slides.length;
      slides.forEach(function (s, i) {
        s.classList.toggle('active', i === cur);
      });
      dots.forEach(function (d, i) {
        d.classList.toggle('active', i === cur);
        d.setAttribute('aria-selected', i === cur ? 'true' : 'false');
      });
      if (track) PF.track('banner_change', { index: cur });
    }

    function stopTimer() {
      if (timer) { clearInterval(timer); timer = null; }
    }

    function startTimer() {
      stopTimer();
      if (slides.length > 1) {
        timer = setInterval(function () { show(cur + 1, false); }, 5000);
      }
    }

    if (slides.length > 1) {
      const prevBtn = document.getElementById('heroPrev');
      const nextBtn = document.getElementById('heroNext');
      if (prevBtn) prevBtn.addEventListener('click', function () { show(cur - 1, true); startTimer(); });
      if (nextBtn) nextBtn.addEventListener('click', function () { show(cur + 1, true); startTimer(); });
      dots.forEach(function (dot) {
        dot.addEventListener('click', function () {
          show(Number(dot.dataset.idx || 0), true);
          startTimer();
        });
      });
      hero.addEventListener('mouseenter', stopTimer);
      hero.addEventListener('mouseleave', startTimer);
      // 触摸左右滑动切换
      let touchX = null;
      hero.addEventListener('touchstart', function (e) {
        if (e.touches && e.touches.length === 1) touchX = e.touches[0].clientX;
      }, { passive: true });
      hero.addEventListener('touchend', function (e) {
        if (touchX === null || !e.changedTouches || !e.changedTouches.length) return;
        const dx = e.changedTouches[0].clientX - touchX;
        touchX = null;
        if (Math.abs(dx) > 40) {
          show(dx < 0 ? cur + 1 : cur - 1, true);
          startTimer();
        }
      }, { passive: true });
      startTimer();
    }

    // 点击轮播图片区域跳转后台配置的链接
    slides.forEach(function (slide) {
      const media = slide.querySelector('.hero-media');
      if (!media) return;
      media.addEventListener('click', function () {
        const link = slide.dataset.link;
        if (link) window.location.href = link;
      });
    });
  }

  const grid = document.getElementById('productGrid');
  if (grid) {
    grid.addEventListener('click', async function (e) {
      const btn = e.target.closest('.add-cart');
      if (!btn || btn.disabled) return;
      const original = btn.textContent;
      btn.disabled = true;
      btn.textContent = '…';
      try {
        const data = await PF.addToCart({
          product_id: Number(btn.dataset.productId),
          variant: btn.dataset.variant || '',
          qty: 1,
        });
        PF.showToast(PF.t('js_cart_added_prefix', '已加入购物车：') + (data.item_name || PF.t('js_item_fallback', '商品')));
        btn.textContent = PF.t('js_added_check', '已加入 ✓');
        setTimeout(function () { btn.textContent = original; btn.disabled = false; }, 1200);
      } catch (err) {
        btn.textContent = original;
        btn.disabled = false;
        PF.showToast(err.message || PF.t('js_add_cart_failed', '加入购物车失败'));
      }
    });
  }

  /* ---------- KOL 实测弹层（原来只有 toast，现在打开可关闭卡片） ---------- */
  const kolButtons = document.querySelectorAll('.kol-media');
  let dialog = null;
  function closeDialog() {
    if (dialog) { dialog.remove(); dialog = null; }
  }
  function openDialog(btn) {
    closeDialog();
    dialog = document.createElement('div');
    dialog.className = 'kol-dialog-backdrop';
    dialog.innerHTML = '<div class="kol-dialog" role="dialog" aria-modal="true" aria-label="' + PF.esc(btn.dataset.title || PF.t('js_kol_default_title', '实测说明')) + '">' +
      '<button type="button" class="kol-dialog-close" aria-label="' + PF.esc(PF.t('js_close', '关闭')) + '">×</button>' +
      '<span class="kol-dialog-eyebrow">' + PF.esc(PF.t('js_kol_eyebrow', 'KOL 实测摘要')) + '</span>' +
      '<h3>' + PF.esc(btn.dataset.title || PF.t('js_kol_video', '实测视频')) + '</h3>' +
      '<p>“' + PF.esc(btn.dataset.quote || '') + '”</p>' +
      '<p class="kol-dialog-note">' + PF.esc(PF.t('js_kol_note', '当前为课程演示站：已记录播放事件，完整视频素材尚未接入。')) + '</p>' +
      '<button type="button" class="btn-primary kol-dialog-ok">' + PF.esc(PF.t('js_got_it', '知道了')) + '</button>' +
    '</div>';
    document.body.appendChild(dialog);
    dialog.addEventListener('click', function (e) {
      if (e.target === dialog || e.target.closest('.kol-dialog-close') || e.target.closest('.kol-dialog-ok')) {
        closeDialog();
      }
    });
  }
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeDialog();
  });
  kolButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      PF.track('kol_video_play', { kol: btn.dataset.kol });
      openDialog(btn);
    });
  });

  /* ---------- 邮件订阅（后端数据库） ---------- */
  const nlForm = document.getElementById('newsletterForm');
  const nlEmail = document.getElementById('newsletterEmail');
  const nlMsg = document.getElementById('newsletterMsg');
  const nlBtn = document.getElementById('newsletterBtn');
  if (nlForm) {
    nlForm.addEventListener('submit', async function (e) {
      e.preventDefault();
      const email = nlEmail.value.trim();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        nlMsg.textContent = PF.t('js_email_example', '请输入有效的邮箱地址，例如 name@example.com');
        nlMsg.className = 'newsletter-msg err';
        nlEmail.focus();
        return;
      }
      nlBtn.disabled = true;
      const original = nlBtn.textContent;
      nlBtn.textContent = PF.t('js_submitting', '提交中…');
      try {
        const sub = await PF.subscribe(email);
        nlMsg.textContent = PF.t('js_sub_success_prefix', '订阅成功！通知邮箱：') + sub.email;
        nlMsg.className = 'newsletter-msg ok';
        nlBtn.textContent = PF.t('js_subscribed_check', '已订阅 ✓');
        PF.showToast(PF.t('js_sub_success', '订阅成功'));
      } catch (err) {
        nlMsg.textContent = err.message || PF.t('js_sub_failed', '订阅失败，请稍后重试');
        nlMsg.className = 'newsletter-msg err';
        nlBtn.textContent = original;
      } finally {
        nlBtn.disabled = false;
      }
    });
  }
})();