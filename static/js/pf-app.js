(function () {
  'use strict';

  if (window.PF && typeof window.PF.t !== 'function') {
    window.PF.t = function (key, fallback) {
      var d = (window.PF_BOOTSTRAP && window.PF_BOOTSTRAP.i18n) || {};
      return (typeof d[key] === 'string' && d[key]) ? d[key] : (fallback || key);
    };
  }

  document.addEventListener('DOMContentLoaded', function () {
    const langSelect = document.getElementById('langSelect');
    if (langSelect) {
      langSelect.addEventListener('change', function () {
        const val = langSelect.value === 'en' ? 'en' : 'zh';
        document.cookie = 'lang=' + val + '; path=/; max-age=' + (60 * 60 * 24 * 30) + '; SameSite=Lax';
        if (window.PF) {
          PF.api('/api/preferences', { method: 'PUT', body: { lang: val } }).catch(function () {});
        }
        try {
          const url = new URL(window.location.href);
          url.searchParams.delete('lang');
          window.location.href = url.pathname + (url.search ? url.search : '') + url.hash;
        } catch (e) {
          window.location.reload();
        }
      });
    }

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