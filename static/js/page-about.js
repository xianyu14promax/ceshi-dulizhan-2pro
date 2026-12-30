/*!
 * page-about.js —— 关于页：买家口碑区通过 AJAX 从 /api/about 动态加载
 * （精选评价 reviews + 评价总数/平均分，均来自数据库）
 */
(function () {
  'use strict';

  var grid = document.getElementById('aboutReviewGrid');
  if (!grid || !window.PFAjax) return;
  var score = document.getElementById('aboutReviewScore');
  var t = window.PFAjax.t;
  var esc = window.PFAjax.esc;

  function scoreHtml(avg, count) {
    var stars = '';
    for (var i = 1; i <= 5; i++) {
      stars += '<svg class="' + (avg >= i - 0.5 ? 'on' : '') + '" viewBox="0 0 24 24"><path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1L12 2z"/></svg>';
    }
    var tpl = t('about_reviews_rating_count', '{count} 条评价');
    return '<strong>' + Number(avg).toFixed(1) + '<small>' + esc(t('about_reviews_rating_out', '/5')) + '</small></strong>' +
      '<div class="about-review-stars" aria-hidden="true">' + stars + '</div>' +
      '<span>' + esc(tpl.replace('{count}', String(count))) + '</span>';
  }

  function cardHtml(r) {
    var label = t('rating_prefix', '评分 ') + r.rating + t('rating_suffix', ' 分');
    var link = r.display_product_name
      ? '<a class="about-review-product" href="' + esc(r.product_url || ('/products/' + r.product_id)) + '">' + esc(r.display_product_name) + '</a>'
      : '';
    return '<article class="about-review about-reveal is-in">' +
      '<div class="about-review-stars" aria-label="' + esc(label) + '">' + window.PFAjax.starIcons(r.rating) + '</div>' +
      '<blockquote>“' + esc(r.display_text) + '”</blockquote>' +
      '<footer>' +
        '<div class="about-review-person">' +
          '<span class="about-review-avatar" aria-hidden="true">' + esc(r.display_avatar) + '</span>' +
          '<div class="about-review-who"><strong>' + esc(r.display_author) + '</strong><small>' + esc(r.display_location) + '</small></div>' +
        '</div>' + link +
      '</footer>' +
    '</article>';
  }

  window.PFAjax.loadBlock(grid, {
    url: grid.dataset.ajaxEndpoint || '/api/about',
    name: 'about-reviews',
    render: function (data, el) {
      var reviews = data.reviews || [];
      el.innerHTML = reviews.map(cardHtml).join('');
      if (score && data.review_count) {
        score.innerHTML = scoreHtml(data.review_avg || 0, data.review_count);
      }
    },
  });
})();