/* PurrFeeder shared scroll-reveal controller for inner pages.
   - Elements marked .pf-reveal fade/rise in when they enter the viewport.
   - Children of .pf-stagger-reveal get a 100ms-per-item sibling delay.
   - Dynamic lists (product filter results, cart re-render) can call PFMotion.refresh(root).
   - Falls back to always-visible when reduced motion or IntersectionObserver is unavailable. */
(function () {
  'use strict';

  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var hasIO = typeof window.IntersectionObserver === 'function';
  var io = null;

  function prepare(list) {
    list.forEach(function (el) {
      if (el.dataset.pfIndexed === '1') return;
      el.dataset.pfIndexed = '1';
      var parent = el.parentElement;
      if (!parent || !parent.classList.contains('pf-stagger-reveal')) {
        el.style.setProperty('--pf-i', '0');
        return;
      }
      var siblings = Array.prototype.filter.call(parent.children, function (child) {
        return child.classList && child.classList.contains('pf-reveal');
      });
      var idx = siblings.indexOf(el);
      el.style.setProperty('--pf-i', String(idx < 0 ? 0 : Math.min(idx, 8)));
    });
  }

  function ensureObserver() {
    if (io || !hasIO) return;
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-in');
        io.unobserve(entry.target);
      });
    }, { threshold: 0.06, rootMargin: '0px 0px -6% 0px' });
  }

  function collect(scope) {
    if (!scope || scope.nodeType !== 1) {
      return Array.prototype.slice.call(document.querySelectorAll('.pf-reveal:not(.is-in)'));
    }
    var list = [];
    if (scope.classList && scope.classList.contains('pf-reveal') && !scope.classList.contains('is-in')) {
      list.push(scope);
    }
    if (scope.querySelectorAll) {
      list = list.concat(Array.prototype.slice.call(scope.querySelectorAll('.pf-reveal:not(.is-in)')));
    }
    return list;
  }

  function showAll(scope) {
    collect(scope).forEach(function (el) { el.classList.add('is-in'); });
  }

  function init(scope) {
    var list = collect(scope);
    if (!list.length) return;
    if (reduce || !hasIO) {
      list.forEach(function (el) { el.classList.add('is-in'); });
      return;
    }
    prepare(list);
    ensureObserver();
    list.forEach(function (el) {
      if (el.dataset.pfObserved === '1') return;
      el.dataset.pfObserved = '1';
      io.observe(el);
    });
  }

  window.PFMotion = {
    refresh: function (scope) {
      if (reduce || !hasIO) {
        root.classList.remove('pf-motion-ready');
        showAll(scope);
        return;
      }
      root.classList.add('pf-motion-ready');
      init(scope);
    }
  };

  if (reduce || !hasIO) {
    root.classList.remove('pf-motion-ready');
    showAll(document);
    window.__pfMotionInit = true;
    return;
  }

  window.__pfMotionInit = true;
  root.classList.add('pf-motion-ready');
  init(document);
})();