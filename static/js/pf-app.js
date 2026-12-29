(function () {
  'use strict';

  if (window.PF && typeof window.PF.t !== 'function') {
    window.PF.t = function (key, fallback) {
      var d = (window.PF_BOOTSTRAP && window.PF_BOOTSTRAP.i18n) || {};
      return (typeof d[key] === 'string' && d[key]) ? d[key] : (fallback || key);
    };
  }

  /* 通用自定义下拉：原生 select 继续负责取值 / 表单提交 / 无障碍回退，
     仅把外观与展开面板换成站点风格，替代系统原生灰底列表。 */
  function enhanceSelect(select, cls) {
    if (!select || select.dataset.pfEnhanced === '1') return;

    cls = cls || {};
    const PICKER = cls.picker || 'pf-select';
    const MENU = cls.menu || 'pf-select-menu';
    const OPTION = cls.option || 'pf-select-option';
    const CHECK = cls.check || 'pf-select-check';
    const ID_PREFIX = cls.idPrefix || ((select.id || 'pfSelect') + '-opt-');
    const ENHANCED = '1';

    select.dataset.pfEnhanced = ENHANCED;

    let picker = select.closest('.' + PICKER);
    if (!picker) {
      picker = document.createElement('div');
      picker.className = PICKER;
      select.parentNode.insertBefore(picker, select);
      picker.appendChild(select);
    }

    const menu = document.createElement('ul');
    menu.className = MENU;
    menu.id = (select.id || 'pfSelect') + 'Menu';
    menu.hidden = true;
    menu.tabIndex = -1;
    menu.setAttribute('role', 'listbox');

    const ariaLabel = select.getAttribute('aria-label') ||
      (select.id && document.querySelector('label[for="' + select.id + '"]')
        ? document.querySelector('label[for="' + select.id + '"]').textContent.trim()
        : '');
    if (ariaLabel) menu.setAttribute('aria-label', ariaLabel);

    const options = Array.from(select.options).map(function (opt, idx) {
      const li = document.createElement('li');
      li.className = OPTION;
      li.id = ID_PREFIX + idx;
      li.setAttribute('role', 'option');
      li.setAttribute('data-value', opt.value);
      li.setAttribute('aria-selected', opt.selected ? 'true' : 'false');

      const label = document.createElement('span');
      label.className = OPTION + '-label';
      label.textContent = (opt.textContent || opt.value || '').trim();
      li.appendChild(label);

      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('class', CHECK);
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('fill', 'none');
      svg.setAttribute('stroke', 'currentColor');
      svg.setAttribute('stroke-width', '2.6');
      svg.setAttribute('stroke-linecap', 'round');
      svg.setAttribute('stroke-linejoin', 'round');
      svg.setAttribute('aria-hidden', 'true');
      const path = document.createElementNS(ns, 'path');
      path.setAttribute('d', 'M5 12.5l4.2 4.2L19 7');
      svg.appendChild(path);
      li.appendChild(svg);

      li.addEventListener('click', function () { choose(opt.value); });
      li.addEventListener('mousemove', function () {
        if (activeIndex !== idx) setActive(idx);
      });
      menu.appendChild(li);
      return li;
    });

    picker.appendChild(menu);

    select.setAttribute('aria-haspopup', 'listbox');
    select.setAttribute('aria-expanded', 'false');
    select.setAttribute('aria-controls', menu.id);

    let open = false;
    let openedByKeyboard = false;
    let activeIndex = Math.max(0, select.selectedIndex);

    function syncSelected() {
      options.forEach(function (li, i) {
        li.setAttribute('aria-selected', i === select.selectedIndex ? 'true' : 'false');
      });
    }

    function setActive(idx) {
      if (!options.length) return;
      activeIndex = (idx + options.length) % options.length;
      options.forEach(function (li, i) {
        li.classList.toggle('is-active', i === activeIndex);
      });
      menu.setAttribute('aria-activedescendant', options[activeIndex].id);
    }

    function onDocPointerDown(e) {
      if (!picker.contains(e.target)) closeMenu(false);
    }

    function onMenuKeydown(e) {
      if (!open) return;
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActive(activeIndex + 1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActive(activeIndex - 1);
      } else if (e.key === 'Home') {
        e.preventDefault();
        setActive(0);
      } else if (e.key === 'End') {
        e.preventDefault();
        setActive(options.length - 1);
      } else if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        choose(options[activeIndex].getAttribute('data-value'));
      } else if (e.key === 'Escape' || e.key === 'Esc') {
        e.preventDefault();
        e.stopPropagation();
        closeMenu(true);
      } else if (e.key === 'Tab') {
        closeMenu(false);
      }
    }

    function openMenu(startIndex, viaKeyboard) {
      if (open) return;
      open = true;
      openedByKeyboard = !!viaKeyboard;
      syncSelected();
      menu.hidden = false;
      picker.classList.add('is-open');
      select.setAttribute('aria-expanded', 'true');
      setActive(typeof startIndex === 'number' ? startIndex : Math.max(0, select.selectedIndex));
      menu.focus({ preventScroll: true });
      document.addEventListener('pointerdown', onDocPointerDown, true);
      document.addEventListener('keydown', onMenuKeydown, true);
    }

    function closeMenu(refocusSelect) {
      if (!open) return;
      open = false;
      menu.hidden = true;
      picker.classList.remove('is-open');
      select.setAttribute('aria-expanded', 'false');
      menu.removeAttribute('aria-activedescendant');
      document.removeEventListener('pointerdown', onDocPointerDown, true);
      document.removeEventListener('keydown', onMenuKeydown, true);
      if (refocusSelect) select.focus({ preventScroll: true });
    }

    function choose(val) {
      const changed = select.value !== val;
      const viaKeyboard = openedByKeyboard;
      syncSelected();
      closeMenu(viaKeyboard);
      // 鼠标 / 触屏选完后让控件回到未聚焦的常态，不残留聚焦描边
      if (!viaKeyboard) select.blur();
      if (!changed) return;
      select.value = val;
      select.dispatchEvent(new Event('change', { bubbles: true }));
    }

    /* 鼠标 / 触屏：拦截原生下拉，改走自定义面板 */
    select.addEventListener('mousedown', function (e) {
      e.preventDefault();
      if (open) {
        closeMenu(true);
      } else {
        select.focus({ preventScroll: true });
        openMenu(undefined, false);
      }
    });

    select.addEventListener('touchstart', function (e) {
      if (e.cancelable) e.preventDefault();
      if (!open) openMenu(undefined, false);
    }, { passive: false });

    /* 键盘：Enter / 空格 / 方向键同样打开自定义面板 */
    select.addEventListener('keydown', function (e) {
      if (open) return;
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        openMenu(e.key === 'ArrowUp' ? options.length - 1 : Math.max(0, select.selectedIndex), true);
      }
    });

    select.addEventListener('change', syncSelected);

    select.addEventListener('blur', function () {
      // 焦点离开选择器且未在面板内时收起
      window.setTimeout(function () {
        if (open && document.activeElement !== menu && !menu.contains(document.activeElement)) {
          closeMenu(false);
        }
      }, 0);
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    const langSelect = document.getElementById('langSelect');
    if (langSelect) {
      /* 语言下拉始终以“当前页面实际渲染的语言”（<html lang>）为准：
         防止浏览器回退缓存 / 表单选项恢复把下拉留在另一种语言上，出现“页面中文但下拉显示 English”的错位 */
      const pageLang = function () {
        const tag = (document.documentElement.lang || '').toLowerCase();
        if (tag.indexOf('en') === 0) return 'en';
        if (tag) return 'zh';
        return langSelect.value === 'en' ? 'en' : 'zh';
      };
      langSelect.value = pageLang();
      langSelect.addEventListener('change', function () {
        const val = langSelect.value === 'en' ? 'en' : 'zh';
        document.cookie = 'lang=' + val + '; path=/; max-age=' + (60 * 60 * 24 * 30) + '; SameSite=Lax';
        if (window.PF) {
          PF.api('/api/preferences', { method: 'PUT', body: { lang: val } }).catch(function () {});
        }
        try {
          const url = new URL(window.location.href);
          url.searchParams.delete('lang');
          const target = url.pathname + (url.search ? url.search : '') + url.hash;
          const here = window.location.pathname + (window.location.search ? window.location.search : '') + window.location.hash;
          /* 目标地址与当前地址相同（去掉 ?lang= 后）时，location.href 赋同值在各浏览器表现不一致，统一用 reload 保证真的重新渲染 */
          if (target === here) {
            window.location.reload();
          } else {
            window.location.href = target;
          }
        } catch (e) {
          window.location.reload();
        }
      });
      /* 标签页前进/后退：若是缓存恢复的旧页面，强制重载成当前语言；否则把下拉同步回页面语言 */
      window.addEventListener('pageshow', function (ev) {
        if (ev.persisted) {
          window.location.reload();
          return;
        }
        langSelect.value = pageLang();
      });
      enhanceSelect(langSelect, {
        picker: 'lang-picker',
        menu: 'lang-menu',
        option: 'lang-option',
        check: 'lang-option-check',
        idPrefix: 'langOption-'
      });
    }

    /* 商品列表筛选栏（宠物 / 多宠 / 容量）：保持现有浅色配色，只换掉原生灰底下拉 */
    Array.prototype.forEach.call(document.querySelectorAll('.filter-item select'), function (sel) {
      enhanceSelect(sel, {
        picker: 'pf-select',
        menu: 'pf-select-menu',
        option: 'pf-select-option',
        check: 'pf-select-check'
      });
    });

    ['cookieSettingsBtn', 'cookiePrefBtn'].forEach(function (id) {
      const btn = document.getElementById(id);
      if (btn && window.PF) {
        btn.addEventListener('click', function () {
          PF.track('cookie_preferences_open', { page: window.location.pathname });
          PF.openCookieConsent(true);
        });
      }
    });

    const policyLinks = Array.from(document.querySelectorAll('.policy-nav a'));
    policyLinks.forEach(function (a) {
      a.addEventListener('click', function () {
        policyLinks.forEach(function (x) { x.classList.toggle('active', x === a); });
      });
    });
  });
})();
