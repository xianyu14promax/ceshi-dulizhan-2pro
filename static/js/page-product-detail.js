(function () {
  'use strict';

  const root = document.getElementById('productDetail');
  if (!root) return;
  const productId = Number(root.dataset.productId);
  const addBtn = document.getElementById('addCart');
  const buyBtn = document.getElementById('buyNow');
  const heroImg = document.getElementById('heroImg');
  const galleryVideoCta = document.getElementById('galleryVideoCta');
  const thumbs = document.getElementById('thumbs');

  const buyCard = document.getElementById('buyCard');
  let chosen = {
    color: (buyCard && buyCard.dataset.defaultColor) || '',
    size: (buyCard && buyCard.dataset.defaultSize) || '',
    colorDisplay: (buyCard && buyCard.dataset.defaultColorDisplay) || (buyCard && buyCard.dataset.defaultColor) || '',
    sizeDisplay: (buyCard && buyCard.dataset.defaultSize) || '',
  };

  if (thumbs && heroImg) {
    thumbs.addEventListener('click', function (e) {
      const btn = e.target.closest('.thumb');
      if (!btn) return;
      heroImg.src = btn.dataset.src;
      if (btn.dataset.alt) heroImg.alt = btn.dataset.alt;
      thumbs.querySelectorAll('.thumb').forEach(function (t) {
        t.classList.toggle('active', t === btn);
      });
      if (galleryVideoCta) galleryVideoCta.hidden = !btn.dataset.video;
    });
  }

  /* ---------- 用户评价：星级选择 + 发表评价（无刷新插入，DOM 纯文本防 XSS） ---------- */
  const reviewSubmit = document.getElementById('reviewSubmit');
  if (reviewSubmit) {
    let reviewRating = 5;
    const pickBtns = Array.from(document.querySelectorAll('.star-pick'));
    const pickLabel = document.getElementById('reviewStarLabel');
    function paintStars(n) {
      reviewRating = n;
      pickBtns.forEach(function (b) {
        const on = Number(b.dataset.star) <= n;
        b.classList.toggle('active', on);
        b.setAttribute('aria-checked', Number(b.dataset.star) === n ? 'true' : 'false');
      });
      if (pickLabel) pickLabel.textContent = n + PF.t('js_star_suffix_label', ' 星');
    }
    pickBtns.forEach(function (b) {
      b.addEventListener('click', function () { paintStars(Number(b.dataset.star) || 5); });
    });
    paintStars(5);

    function buildReviewNode(rv) {
      const item = document.createElement('article');
      item.className = 'review-item';
      item.dataset.reviewId = String(rv.id || '');
      const top = document.createElement('div');
      top.className = 'review-item-top';
      const author = document.createElement('strong');
      author.className = 'review-item-author';
      author.textContent = rv.display_author || rv.author || PF.t('js_review_me', '我');
      const stars = document.createElement('span');
      stars.className = 'review-item-stars';
      const rating = Number(rv.rating || reviewRating);
      stars.setAttribute('aria-label', PF.t('rating_prefix', '评分 ') + rating + PF.t('rating_suffix', ' 分'));
      for (let i = 1; i <= 5; i += 1) {
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('aria-hidden', 'true');
        if (rating >= i) svg.setAttribute('class', 'on');
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1L12 2z');
        svg.appendChild(path);
        stars.appendChild(svg);
      }
      top.appendChild(author);
      top.appendChild(stars);
      const p = document.createElement('p');
      p.className = 'review-item-text';
      p.textContent = rv.display_text || rv.text || '';
      const meta = document.createElement('div');
      meta.className = 'review-item-meta';
      meta.textContent = [rv.display_location || rv.location, rv.display_variant_label || rv.variant_label, rv.created_at].filter(Boolean).join(' · ');
      item.appendChild(top);
      item.appendChild(p);
      item.appendChild(meta);
      return item;
    }

    reviewSubmit.addEventListener('click', async function () {
      const msg = document.getElementById('reviewMsg');
      const textEl = document.getElementById('reviewText');
      const text = (textEl.value || '').trim();
      if (msg) { msg.className = 'review-write-msg'; msg.textContent = ''; }
      if (!text) {
        if (msg) msg.textContent = PF.t('js_review_content_required', '请填写评价内容');
        textEl.focus();
        return;
      }
      if (text.length > 1000) {
        if (msg) msg.textContent = PF.t('js_review_max_1000', '评价最多 1000 字');
        return;
      }
      const original = reviewSubmit.textContent;
      reviewSubmit.disabled = true;
      reviewSubmit.textContent = PF.t('js_submitting', '提交中…');
      try {
        const data = await PF.api('/api/products/' + productId + '/reviews', {
          method: 'POST',
          body: { rating: reviewRating, text: text },
        });
        const rv = data.review || {};
        const list = document.getElementById('reviewList');
        if (list) {
          const empty = document.getElementById('reviewEmpty');
          if (empty) empty.remove();
          list.insertBefore(buildReviewNode(rv), list.firstChild);
          list.dataset.userEdited = '1';
          list.scrollTop = 0;
        }
        textEl.value = '';
        if (msg) { msg.className = 'review-write-msg ok'; msg.textContent = PF.t('js_review_posted', '评价已发表'); }
        PF.showToast(PF.t('js_review_posted', '评价已发表'));
        PF.track('detail_review_submit', { product_id: productId, rating: reviewRating });
      } catch (err) {
        if (err.status === 401) {
          if (msg) msg.textContent = PF.t('js_review_login_hint', '请先登录后再发表评价，正在跳转登录页…');
          setTimeout(function () {
            window.location.href = '/login?next=' + encodeURIComponent('/products/' + productId);
          }, 700);
        } else if (msg) {
          msg.textContent = err.message || PF.t('js_review_failed', '发表失败，请稍后再试');
        }
      } finally {
        reviewSubmit.disabled = false;
        reviewSubmit.textContent = original;
      }
    });
  }

  document.querySelectorAll('.opt-color').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelectorAll('.opt-color').forEach(function (x) {
        const on = x === b;
        x.classList.toggle('active', on);
        x.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      chosen.color = b.dataset.color || '';
      chosen.colorDisplay = b.dataset.display || chosen.color;
    });
  });
  document.querySelectorAll('.opt-size').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelectorAll('.opt-size').forEach(function (x) {
        const on = x === b;
        x.classList.toggle('active', on);
        x.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      chosen.size = b.dataset.size || '';
      chosen.sizeDisplay = b.dataset.display || chosen.size;
    });
  });

  function variantLabel() {
    if (chosen.color && chosen.size) return chosen.color + ' · ' + chosen.size;
    return chosen.size || chosen.color || '';
  }
  function variantDisplay() {
    const c = chosen.colorDisplay || chosen.color;
    const s = chosen.sizeDisplay || chosen.size;
    if (c && s) return c + ' · ' + s;
    return s || c || '';
  }

  async function addCurrent() {
    const data = await PF.addToCart({ product_id: productId, variant: variantLabel(), qty: 1 });
    return data;
  }

  if (addBtn) {
    addBtn.addEventListener('click', async function () {
      if (addBtn.disabled) return;
      const original = addBtn.textContent;
      addBtn.disabled = true;
      addBtn.textContent = '…';
      try {
        await addCurrent();
        const label = variantLabel();
        PF.showToast(PF.t('js_cart_added_prefix', '已加入购物车：') + (variantDisplay() || PF.t('js_item_fallback', '商品')));
        PF.track('detail_add_cart', { product_id: productId, variant: label });
        addBtn.textContent = PF.t('js_added_check', '已加入 ✓');
        setTimeout(function () { addBtn.textContent = original; addBtn.disabled = false; }, 1000);
      } catch (err) {
        addBtn.disabled = false;
        addBtn.textContent = original;
        PF.showToast(err.message || PF.t('js_add_cart_failed', '加入购物车失败'));
      }
    });
  }

  if (buyBtn) {
    buyBtn.addEventListener('click', async function () {
      if (buyBtn.disabled) return;
      buyBtn.disabled = true;
      try {
        await addCurrent();
        PF.track('buy_now_click', { product_id: productId, variant: variantLabel() });
        window.location.href = '/cart';
      } catch (err) {
        buyBtn.disabled = false;
        PF.showToast(err.message || PF.t('js_action_failed', '操作失败'));
      }
    });
  }

  document.querySelectorAll('.addon').forEach(function (b) {
    b.addEventListener('click', async function () {
      if (b.disabled) return;
      b.disabled = true;
      try {
        const data = await PF.addToCart({
          product_id: Number(b.dataset.productId),
          variant: b.dataset.variant || '加价购',
          qty: 1,
        });
        PF.showToast(PF.t('js_cart_added_prefix', '已加入购物车：') + (b.dataset.displayName || data.item_name || PF.t('js_addon_fallback', '配件')));
        PF.track('detail_addon_add', { product_id: b.dataset.productId });
      } catch (err) {
        PF.showToast(err.message || PF.t('js_add_cart_failed', '加入购物车失败'));
      } finally {
        b.disabled = false;
      }
    });
  });

  if (window.PF && typeof PF.track === 'function') {
    PF.track('detail_view', { product_id: productId });
  }

  /* ---------- 演示播放器（防卡粮 / 易清洗 / App 操作） ---------- */
  function runClip(cfg) {
    const stage = cfg.stage;
    if (!stage || !cfg.button || stage.classList.contains('playing')) return;
    stage.classList.add('playing');
    cfg.button.disabled = true;
    const label = cfg.button.querySelector('.lbl');
    if (label) label.textContent = cfg.playingLabel || PF.t('js_demo_playing', '演示中…');
    PF.track(cfg.event, { product_id: productId });
    const started = performance.now();
    cfg.status.textContent = cfg.steps[0];
    if (cfg.bar) cfg.bar.style.width = '0%';
    clearInterval(stage._clipTimer);
    stage._clipTimer = setInterval(function () {
      const p = Math.min(1, (performance.now() - started) / cfg.duration);
      if (cfg.bar) cfg.bar.style.width = (p * 100) + '%';
      const idx = Math.min(cfg.steps.length - 1, Math.floor(p * cfg.steps.length));
      cfg.status.textContent = cfg.steps[idx];
      if (cfg.onStep) cfg.onStep(idx);
      if (p >= 1) {
        clearInterval(stage._clipTimer);
        stage.classList.remove('playing');
        cfg.button.disabled = false;
        if (label) label.textContent = cfg.doneLabel || PF.t('js_demo_replay', '重播演示');
        cfg.status.textContent = cfg.finalText;
      }
    }, 80);
  }

  const kibbleStage = document.getElementById('kibbleStage');
  const kibbleBtn = document.getElementById('kibblePlay');
  if (kibbleStage && kibbleBtn) {
    const kibbleCfg = {
      stage: kibbleStage,
      button: kibbleBtn,
      status: document.getElementById('kibbleStatus'),
      bar: document.getElementById('kibbleBar'),
      duration: 4500,
      steps: [
        PF.t('detail_kibble_step1', '红外感应：检测到宠物靠近'),
        PF.t('detail_kibble_step2', '螺旋出粮：低速推进，不挤压颗粒'),
        PF.t('detail_kibble_step3', '出粮称重：本次出粮 42g'),
      ],
      finalText: PF.t('detail_kibble_final', '演示完成 · 出粮顺畅，未检测到卡粮'),
      playingLabel: PF.t('detail_kibble_playing', '慢动作演示中…'),
      doneLabel: PF.t('detail_kibble_done', '重播慢动作'),
      event: 'detail_kibble_play',
    };
    kibbleBtn.addEventListener('click', function () { runClip(kibbleCfg); });
    if (galleryVideoCta) {
      galleryVideoCta.addEventListener('click', function () {
        const card = document.getElementById('kibbleDemoCard');
        if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        setTimeout(function () { runClip(kibbleCfg); }, 380);
      });
    }
  }

  const cleanStage = document.getElementById('cleanStage');
  const cleanBtn = document.getElementById('cleanPlay');
  if (cleanStage && cleanBtn) {
    const cleanCfg = {
      stage: cleanStage,
      button: cleanBtn,
      status: document.getElementById('cleanStatus'),
      duration: 3600,
      steps: [
        PF.t('detail_clean_step1', '步骤 1：一键拆下粮仓与食盆'),
        PF.t('detail_clean_step2', '步骤 2：清水冲洗，无死角'),
        PF.t('detail_clean_step3', '步骤 3：放入洗碗机，一键完成'),
      ],
      finalText: PF.t('detail_clean_final', '演示完成 · 支持洗碗机清洗'),
      playingLabel: PF.t('detail_clean_playing', '清洗演示中…'),
      doneLabel: PF.t('detail_clean_done', '重播清洗演示'),
      event: 'detail_clean_play',
    };
    cleanBtn.addEventListener('click', function () { runClip(cleanCfg); });
  }

  const appStage = document.getElementById('appDemo');
  const appPlay = document.getElementById('appPlay');
  if (appStage && appPlay) {
    const appLabels = Array.from(document.querySelectorAll('#appLabels span'));
    const appCfg = {
      stage: appStage,
      button: appPlay,
      status: document.getElementById('appStatus'),
      duration: 4500,
      steps: [
        PF.t('detail_app_step1', '正在演示 多宠数据：每只宠物吃了多少一目了然'),
        PF.t('detail_app_step2', '正在演示 喂食计划：按体重和餐次分配'),
        PF.t('detail_app_step3', '正在演示 卡粮提醒：出粮异常即时推送'),
      ],
      finalText: PF.t('detail_app_final', '演示完成 · 已展示多宠数据、喂食计划、卡粮提醒'),
      playingLabel: PF.t('detail_app_playing', 'App 演示中…'),
      doneLabel: PF.t('detail_app_done', '重播 App 演示'),
      event: 'detail_app_play',
      onStep: function (idx) { appLabels.forEach(function (sp, i) { sp.classList.toggle('active', i === idx); }); },
    };
    appPlay.addEventListener('click', function () { runClip(appCfg); });
  }

  /* ---------- 隐私模式开关（持久化到后端会话/账户偏好） ---------- */
  const privacySwitch = document.getElementById('privacySwitch');
  const privacyCard = document.getElementById('privacyCard');
  const privacyLabel = document.getElementById('privacyLabel');
  const privacyDesc = document.getElementById('privacyDesc');
  const psState = document.getElementById('psState');
  const psPreviewText = document.getElementById('psPreviewText');
  const psStatus = document.getElementById('psStatus');
  let privacyOn = privacySwitch ? privacySwitch.getAttribute('aria-checked') === 'true' : true;

  function renderPrivacy() {
    if (!privacySwitch) return;
    privacySwitch.setAttribute('aria-checked', privacyOn ? 'true' : 'false');
    if (privacyCard) privacyCard.classList.toggle('off', !privacyOn);
    if (privacyLabel) privacyLabel.textContent = privacyOn ? PF.t('privacy_on', '已开启') : PF.t('privacy_off', '已关闭');
    if (privacyDesc) {
      privacyDesc.textContent = privacyOn
        ? PF.t('privacy_desc_on', '开启后摄像头仅在本地识别宠物，画面不上传云端；App 只展示进食量等必要数据。')
        : PF.t('privacy_desc_off', '关闭后画面会上传云端用于多宠识别；你仍可随时在账户的隐私设置中重新开启。');
    }
    if (psState) psState.textContent = privacyOn ? 'ON' : 'OFF';
    if (psPreviewText) psPreviewText.textContent = privacyOn ? PF.t('detail_privacy_ps_local', '本地识别中') : PF.t('detail_privacy_ps_cloud', '云端识别中');
    if (psStatus) psStatus.textContent = privacyOn ? PF.t('detail_privacy_ps_no_upload', '画面不上传云端') : PF.t('detail_privacy_ps_encrypted', '云端加密传输中');
  }

  if (privacySwitch) {
    privacySwitch.addEventListener('click', async function () {
      const next = !privacyOn;
      privacySwitch.disabled = true;
      try {
        const data = await PF.api('/api/preferences', { method: 'PUT', body: { privacy_mode: next } });
        privacyOn = !!(data.prefs && data.prefs.privacy_mode);
        PF.track('privacy_mode_toggle', { enabled: privacyOn });
        renderPrivacy();
        PF.showToast(privacyOn ? PF.t('privacy_toast_on', '隐私模式已开启') : PF.t('privacy_toast_off', '隐私模式已关闭'));
      } catch (err) {
        PF.showToast(err.message || PF.t('js_save_failed', '保存失败'));
      } finally {
        privacySwitch.disabled = false;
      }
    });
  }
  renderPrivacy();

  /* ---------- 详情长图区（.story）：点击图片打开全屏 lightbox，点击 / ESC 关闭 ---------- */
  const storySection = document.querySelector('.story');
  if (storySection) {
    let lightbox = null;
    let lightboxImg = null;
    let lastFocused = null;

    function ensureLightbox() {
      if (lightbox) return lightbox;
      lightbox = document.createElement('div');
      lightbox.className = 'story-lightbox';
      lightbox.id = 'storyLightbox';
      lightbox.setAttribute('role', 'dialog');
      lightbox.setAttribute('aria-modal', 'true');
      lightbox.setAttribute('aria-label', PF.t('story_lightbox_hint', '点击任意处或按 ESC 关闭'));

      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'story-lightbox-close';
      closeBtn.setAttribute('aria-label', PF.t('story_lightbox_close', '关闭大图'));
      closeBtn.textContent = '×';

      lightboxImg = document.createElement('img');
      lightboxImg.className = 'story-lightbox-img';
      lightboxImg.alt = '';

      const hint = document.createElement('span');
      hint.className = 'story-lightbox-hint';
      hint.textContent = PF.t('story_lightbox_hint', '点击任意处或按 ESC 关闭');

      lightbox.appendChild(closeBtn);
      lightbox.appendChild(lightboxImg);
      lightbox.appendChild(hint);
      document.body.appendChild(lightbox);

      lightbox.addEventListener('click', closeLightbox);
      return lightbox;
    }

    function openLightbox(src, alt) {
      lastFocused = document.activeElement;
      ensureLightbox();
      lightboxImg.src = src;
      lightboxImg.alt = alt || '';
      lightbox.classList.add('open');
      document.documentElement.style.overflow = 'hidden';
      const closeBtn = lightbox.querySelector('.story-lightbox-close');
      if (closeBtn) closeBtn.focus();
    }

    function closeLightbox() {
      if (!lightbox || !lightbox.classList.contains('open')) return;
      lightbox.classList.remove('open');
      lightboxImg.removeAttribute('src');
      document.documentElement.style.overflow = '';
      if (lastFocused && typeof lastFocused.focus === 'function') lastFocused.focus();
    }

    storySection.addEventListener('click', function (e) {
      const img = e.target.closest('img');
      if (!img || !storySection.contains(img)) return;
      openLightbox(img.currentSrc || img.src, img.alt);
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeLightbox();
    });
  }

  /* ---------- 评价列表：按商品 ID（路径参数）从 /api/products/<id>/reviews 异步加载 reviews 表 ----------
     首屏评价仍由后端渲染兜底；用户刚发表过评价（data-user-edited）时不覆盖，避免把新评价刷掉。 */
  (function initReviewList() {
    const list = document.getElementById('reviewList');
    if (!list || !window.PFAjax) return;
    const i18n = (window.PF_BOOTSTRAP && PF_BOOTSTRAP.i18n) || {};
    const emptyText = i18n.detail_reviews_empty || '暂无评价';

    function reviewNode(rv) {
      const item = document.createElement('article');
      item.className = 'review-item';
      item.dataset.reviewId = String(rv.id || '');
      const top = document.createElement('div');
      top.className = 'review-item-top';
      const author = document.createElement('strong');
      author.className = 'review-item-author';
      author.textContent = rv.display_author || rv.author || '';
      const stars = document.createElement('span');
      stars.className = 'review-item-stars';
      const rating = Number(rv.rating || 0);
      stars.setAttribute('aria-label', PF.t('rating_prefix', '评分 ') + rating + PF.t('rating_suffix', ' 分'));
      for (let i = 1; i <= 5; i += 1) {
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('aria-hidden', 'true');
        if (rating >= i) svg.setAttribute('class', 'on');
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1L12 2z');
        svg.appendChild(path);
        stars.appendChild(svg);
      }
      top.appendChild(author);
      top.appendChild(stars);
      const p = document.createElement('p');
      p.className = 'review-item-text';
      p.textContent = rv.display_text || rv.text || '';
      const meta = document.createElement('div');
      meta.className = 'review-item-meta';
      meta.textContent = [rv.display_location || rv.location, rv.display_variant_label || rv.variant_label, rv.created_at].filter(Boolean).join(' · ');
      item.appendChild(top);
      item.appendChild(p);
      item.appendChild(meta);
      item.setAttribute('data-review-source', 'json');
      return item;
    }

    window.PFAjax.loadBlock(list, {
      url: '/api/products/' + productId + '/reviews',
      name: 'detail-reviews',
      errorContainer: list.parentNode,
      render: function (data, el) {
        if (el.dataset.userEdited === '1') return;
        const reviews = data.reviews || [];
        el.innerHTML = '';
        if (!reviews.length) {
          const p = document.createElement('p');
          p.className = 'review-empty';
          p.id = 'reviewEmpty';
          p.textContent = emptyText;
          el.appendChild(p);
          return;
        }
        const frag = document.createDocumentFragment();
        reviews.forEach(function (rv) { frag.appendChild(reviewNode(rv)); });
        el.appendChild(frag);
      },
    });
  })();
})();