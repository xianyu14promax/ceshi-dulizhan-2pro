/*!
 * page-policy.js —— 政策页「配送与物流」表格：通过 AJAX 从 /api/shipping-methods 动态加载
 * 数据来自数据库 shipping_methods 表（地区 × 配送方式、时效、运费、关税）。
 */
(function () {
  'use strict';

  var tbody = document.getElementById('shippingTableBody');
  if (!tbody || !window.PFAjax) return;
  var esc = window.PFAjax.esc;
  var wrap = tbody.closest('.policy-table-wrap') || tbody.parentNode;

  function rowHtml(m) {
    return '<tr data-shipping-code="' + esc(m.code) + '">' +
      '<td>' + esc(m.display_method) + '</td>' +
      '<td>' + esc(m.display_eta) + '</td>' +
      '<td>' + esc(m.display_fee) + '</td>' +
      '<td>' + esc(m.display_duty) + '</td>' +
    '</tr>';
  }

  window.PFAjax.loadBlock(tbody, {
    url: tbody.dataset.ajaxEndpoint || '/api/shipping-methods',
    name: 'shipping-methods',
    errorContainer: wrap,
    render: function (data, el) {
      var list = data.items || [];
      if (!list.length) return; // 空表时保留后端渲染的兜底行
      el.innerHTML = list.map(rowHtml).join('');
    },
  });
})();