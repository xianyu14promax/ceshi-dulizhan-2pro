(function () {
  'use strict';

  /* ---------- 滚动入场动画 + 数据条数字滚动 ---------- */
  (function initHomeReveal() {
    const root = document.documentElement;
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const nodes = document.querySelectorAll('.reveal, .reveal-item');
    if (!nodes.length) return;

    // 同一容器内的条目按出现顺序错峰入场
    nodes.forEach(function (el) {
      if (!el.classList.contains('reveal-item') || !el.parentElement) return;
      const siblings = Array.prototype.filter.call(el.parentElement.children, function (c) {
        return c.classList && c.classList.contains('reveal-item');
      });
      const idx = Math.max(0, siblings.indexOf(el));
      el.style.setProperty('--rd', Math.min(idx, 8) * 110 + 'ms');
    });

    function runCounters() {
      document.querySelectorAll('.stat-count').forEach(function (el, idx) {
        if (el.dataset.counted) return;
        el.dataset.counted = '1';
        const target = parseFloat(el.dataset.target || '0') || 0;
        const prefix = el.dataset.prefix || '';
        const duration = 1500;
        setTimeout(function () {
          const start = performance.now();
          function tick(now) {
            const p = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - p, 4);
            el.textContent = prefix + Math.round(target * eased);
            if (p < 1) requestAnimationFrame(tick);
            else el.textContent = prefix + Math.round(target);
          }
          requestAnimationFrame(tick);
        }, idx * 100);
      });
    }

    if (reduce || !('IntersectionObserver' in window)) {
      root.classList.remove('home-reveal-ready');
      return;
    }

    window.__homeRevealInit = true;
    root.classList.add('home-reveal-ready');
    const io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-in');
        if (entry.target.classList.contains('stats')) runCounters();
        io.unobserve(entry.target);
      });
    }, { threshold: 0.06, rootMargin: '0px 0px -6% 0px' });
    nodes.forEach(function (el) { io.observe(el); });
  })();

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

  /* ---------- AJAX 动态加载：热销商品（/api/home/hot-products）+ 用户评价（/api/home/reviews） ----------
     首屏仍保留后端渲染的内容作为无 JS 兜底；脚本就绪后再用 JSON 接口的数据重绘一次，
     这样热销商品与精选评价变化时无需改模板。加载失败会保留兜底内容并给出重试条。 */
  if (grid && window.PFAjax) {
    var t = window.PFAjax.t;
    var esc = window.PFAjax.esc;
    var hotUrl = grid.dataset.ajaxEndpoint || '/api/home/hot-products';

    function hotCardHtml(p) {
      var name = esc(p.display_name || p.name || '');
      var url = esc(p.url || ('/products/' + p.id));
      var badge = esc(p.display_tag || p.display_badge || '');
      var origin = p.origin_price ? ' <span class="price-origin">$' + Number(p.origin_price).toFixed(2) + '</span>' : '';
      var soldout = Number(p.stock) <= 0;
      var variant = Number(p.id) === 1 ? '深青绿 · 3L' : '';
      return '<article class="card reveal-item is-in" data-product-id="' + p.id + '">' +
        '<a class="card-img" href="' + url + '" aria-label="' + name + '">' +
          '<img src="' + esc(p.img_url) + '" alt="' + name + '" loading="lazy">' +
          '<span class="card-badge">' + badge + '</span>' +
        '</a>' +
        '<a class="card-title" href="' + url + '">' + name + '</a>' +
        '<div class="card-price">$' + Number(p.price).toFixed(2) + origin + '</div>' +
        '<div class="stars" aria-label="' + esc(t('rating_prefix', '评分 ') + p.rating + t('rating_suffix', ' 分')) + '">' +
          window.PFAjax.starParts(p.rating) +
          '<span class="rating-text">' + esc(p.rating) + '</span>' +
        '</div>' +
        '<button class="add-cart" type="button" data-product-id="' + p.id + '" data-variant="' + esc(variant) + '"' +
          (soldout ? ' disabled aria-disabled="true"' : '') + '>' +
          esc(soldout ? t('sold_out', '已售罄') : t('add_cart', '加入购物车')) +
        '</button>' +
      '</article>';
    }

    window.PFAjax.loadBlock(grid, {
      url: hotUrl,
      name: 'home-hot-products',
      render: function (data, el) {
        var items = data.items || [];
        el.innerHTML = items.map(hotCardHtml).join('');
      },
    });
  }

  var homeReviews = document.getElementById('homeReviews');
  if (homeReviews && window.PFAjax) {
    var rt = window.PFAjax.t;
    var resc = window.PFAjax.esc;

    function reviewHtml(r) {
      var link = r.display_product_name
        ? '<a class="review-product" href="' + resc(r.product_url || ('/products/' + r.product_id)) + '">' +
            resc(rt('reviews_from', '')) + resc(r.display_product_name) + '</a>'
        : '';
      return '<article class="review reveal-item is-in" data-review-id="' + r.id + '">' +
        '<div class="stars" aria-label="' + resc(rt('rating_prefix', '评分 ') + r.rating + rt('rating_suffix', ' 分')) + '">' +
          window.PFAjax.starIcons(r.rating) +
        '</div>' +
        '<p>“' + resc(r.display_text) + '”</p>' +
        '<div class="review-author">' +
          '<div class="avatar">' + resc(r.display_avatar) + '</div>' +
          '<div><strong>' + resc(r.display_author) + '</strong><small>' + resc(r.display_location) + '</small></div>' +
        '</div>' + link +
      '</article>';
    }

    window.PFAjax.loadBlock(homeReviews, {
      url: homeReviews.dataset.ajaxEndpoint || '/api/home/reviews',
      name: 'home-reviews',
      render: function (data, el) {
        var list = data.reviews || [];
        el.innerHTML = list.length
          ? list.map(reviewHtml).join('')
          : '<p class="reviews-empty reveal-item is-in">' + resc(rt('reviews_empty', '暂无评价')) + '</p>';
      },
    });
  }
})();