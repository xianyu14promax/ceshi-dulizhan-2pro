/* =====================================================================
   PurrFeeder 全球数据大屏脚本
   - 数据源：GET /api/admin/screen（需管理员登录；未登录 401 → 显示引导层）
   - 依赖：static/vendor/echarts/echarts.min.js + vendor/echarts/world.json（本地文件，不连外网）
   - 每 15 秒轮询刷新；卡片内金额/订单等数字滚动过渡
   ===================================================================== */
(function () {
  "use strict";

  var ds = document.body.dataset || {};
  var WORLD_URL = ds.worldUrl;
  var API_URL = ds.apiUrl;
  var ADMIN_URL = ds.adminUrl || "/admin";

  function $(id) { return document.getElementById(id); }

  /* ---------- 国家 → 两位字母徽章 / 徽章色 / 地图坐标（按 world.json 的英文名） ---------- */
  var ISO = {
    "美国": "US", "加拿大": "CA", "墨西哥": "MX", "巴西": "BR", "英国": "GB", "德国": "DE", "法国": "FR", "西班牙": "ES",
    "意大利": "IT", "荷兰": "NL", "瑞典": "SE", "阿联酋": "AE", "南非": "ZA", "印度": "IN", "新加坡": "SG", "日本": "JP",
    "韩国": "KR", "澳大利亚": "AU", "中国": "CN", "新西兰": "NZ", "阿根廷": "AR", "智利": "CL", "哥伦比亚": "CO",
    "俄罗斯": "RU", "土耳其": "TR", "印度尼西亚": "ID", "泰国": "TH", "越南": "VN", "菲律宾": "PH", "马来西亚": "MY",
    "沙特阿拉伯": "SA", "以色列": "IL", "埃及": "EG", "尼日利亚": "NG", "肯尼亚": "KE", "瑞士": "CH", "波兰": "PL",
    "挪威": "NO", "丹麦": "DK", "芬兰": "FI", "爱尔兰": "IE", "葡萄牙": "PT", "奥地利": "AT", "秘鲁": "PE"
  };
  var CC = {
    "美国": "#63b8ff", "加拿大": "#ff8a73", "墨西哥": "#3fe0b0", "巴西": "#ffd479", "英国": "#b798ff", "德国": "#ffd479",
    "法国": "#63b8ff", "西班牙": "#ff8a73", "意大利": "#3fe0b0", "荷兰": "#ffd479", "瑞典": "#63b8ff", "阿联酋": "#3fe0b0",
    "南非": "#ffd479", "印度": "#ff8a73", "新加坡": "#63b8ff", "日本": "#ff8a73", "韩国": "#3fe0b0", "澳大利亚": "#ffd479"
  };
  var COORDS = {
    "United States": [-98.5, 39.8], "Canada": [-106, 56], "Mexico": [-102.5, 23.6], "Brazil": [-51, -10],
    "United Kingdom": [-2.5, 54], "Germany": [10.4, 51.2], "France": [2.3, 46.6], "Spain": [-3.7, 40.2],
    "Italy": [12.5, 42.8], "Netherlands": [5.3, 52.2], "Sweden": [15.6, 62], "United Arab Emirates": [54, 24],
    "South Africa": [24.5, -29], "India": [78.9, 21.8], "Singapore": [103.8, 1.35], "Japan": [138.5, 36.2],
    "Korea": [127.8, 36.2], "Australia": [134.5, -25.5], "China": [104, 35], "New Zealand": [172, -41]
  };
  // 发货仓（飞线起点）：北加州仓 / 深圳保税仓
  var ORIGIN_WEST = [-121.9, 37.3];
  var ORIGIN_CN = [114.06, 22.55];

  var CONT_COLORS = ["#3fe0b0", "#ffd479", "#63b8ff", "#b798ff", "#ff8a73", "#5ee6d0", "#9aa7b0"];
  var STATUS_COLORS = { "已下单": "#ffd479", "已发货": "#63b8ff", "运输中": "#b798ff", "已签收": "#3fe0b0", "已退款": "#ff8a73", "已取消": "#9aa7b0" };
  var STATUS_ORDER = ["已下单", "已发货", "运输中", "已签收", "已退款", "已取消"];
  var TIP_BG = "rgba(5, 26, 22, .94)";
  var TIP_BD = "rgba(63, 224, 176, .5)";
  var TIP_INK = "#e9fff8";

  var state = {
    data: null, geo: null, map: null, cont: null, trend: null, byGeo: {},
    ordersKey: "", ordersTimer: null, prevKpi: {}, pollTimer: null
  };

  /* ------------------------------ 工具函数 ------------------------------ */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }
  function money(v) {
    var n = Number(v || 0);
    return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function int(v) { return Number(v || 0).toLocaleString("en-US"); }
  function pad(n) { return n < 10 ? "0" + n : "" + n; }
  function shortTime(s) {
    var t = String(s || "");
    return t.length >= 16 ? t.slice(5, 16) : t;
  }

  /* ------------------------------ 时钟 ------------------------------ */
  var WK = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];
  function tick() {
    var d = new Date();
    $("scrClock").textContent = pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
    $("scrDate").textContent = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + WK[d.getDay()];
  }

  function setLive(ok) {
    var el = $("scrLive");
    el.classList.toggle("off", !ok);
    el.querySelector("em").textContent = ok ? "LIVE" : "重连中";
  }

  /* ------------------------------ KPI 数字滚动 ------------------------------ */
  function kpi(id, val, fmt) {
    var el = $(id);
    if (!el) return;
    var to = Number(val || 0);
    var from = state.prevKpi[id];
    state.prevKpi[id] = to;
    if (from === undefined || from === to) { el.textContent = fmt(to); return; }
    var t0 = performance.now(), dur = 850;
    function step(t) {
      var k = Math.min(1, (t - t0) / dur);
      var e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(from + (to - from) * e);
      if (k < 1) window.requestAnimationFrame(step);
    }
    window.requestAnimationFrame(step);
  }

  /* ------------------------------ 国家排行 ------------------------------ */
  function renderRank(j) {
    var list = (j.countries || []).slice(0, 12);
    var total = (j.countries || []).length;
    $("scrRankSub").textContent = total > 12 ? "共 " + total + " 国 · 前 12" : "按销售额排序";
    var maxRev = 1;
    list.forEach(function (c) { if (c.revenue > maxRev) maxRev = c.revenue; });
    var html = list.map(function (c, i) {
      var w = Math.max(6, Math.round(c.revenue / maxRev * 100));
      return '<li>' +
        '<span class="no">' + (i + 1) + '</span>' +
        '<span class="nm">' + esc(c.country) + '<small>' + esc(c.continent || "") + '</small></span>' +
        '<span class="bar"><i style="width:' + w + '%"></i></span>' +
        '<span class="val">' + money(c.revenue) + '<small>' + c.orders + '单</small></span>' +
        '</li>';
    }).join("");
    $("scrRank").innerHTML = html || '<li style="display:block;color:rgba(196,236,225,.55)">暂无订单数据</li>';
  }

  /* ------------------------------ 履约状态 ------------------------------ */
  function renderStatus(j) {
    var mix = (j.statusMix || []).slice();
    mix.sort(function (a, b) {
      var ia = STATUS_ORDER.indexOf(a.status), ib = STATUS_ORDER.indexOf(b.status);
      if (ia < 0) ia = 99; if (ib < 0) ib = 99;
      return ia - ib;
    });
    var total = mix.reduce(function (s, x) { return s + x.count; }, 0) || 1;
    $("scrStatus").innerHTML = mix.map(function (m) {
      var pct = Math.round(m.count / total * 100);
      var c = STATUS_COLORS[m.status] || "#9fd8c8";
      return '<div class="st-row"><span>' + esc(m.status) + '</span>' +
        '<div class="st-bar"><i style="--c:' + c + ';width:' + Math.max(4, pct) + '%"></i></div>' +
        '<b>' + m.count + '<small>' + pct + '%</small></b></div>';
    }).join("") || '<div style="color:rgba(196,236,225,.55);font-size:.76rem">暂无履约数据</div>';
  }

  /* ------------------------------ 热销商品 ------------------------------ */
  function renderProds(j) {
    var list = (j.topProducts || []).slice(0, 4);
    $("scrProds").innerHTML = list.map(function (p) {
      return '<li>' +
        '<img src="' + esc(p.img) + '" alt="" onerror="this.style.visibility=\'hidden\'">' +
        '<div class="pn">' + esc(p.name) + '<i>售出 ' + int(p.qty) + ' 件</i></div>' +
        '<div class="pv">' + money(p.revenue) + '<small>销售额</small></div>' +
        '</li>';
    }).join("") || '<li style="display:block;color:rgba(196,236,225,.55)">暂无销售数据</li>';
  }

  /* ------------------------------ 最新全球订单（循环滚动） ------------------------------ */
  function stopOrdersScroll() {
    if (state.ordersTimer) { clearInterval(state.ordersTimer); state.ordersTimer = null; }
    var ul = $("scrOrders");
    ul.style.transition = "none";
    ul.style.transform = "none";
  }

  function setupOrdersScroll() {
    var ul = $("scrOrders");
    var wrap = ul.parentElement;
    var n = ul.children.length;
    if (n < 5) return;
    window.requestAnimationFrame(function () {
      var rowH = ul.children[0].offsetHeight || 0;
      if (!rowH || ul.scrollHeight <= wrap.clientHeight + rowH) return; // 一屏能放下就不滚
      state.ordersTimer = setInterval(function () {
        if (document.hidden || state.ordersTimer === null) return;
        var first = ul.firstElementChild;
        if (!first) return;
        var busy = false;
        ul.style.transition = "transform .55s ease";
        ul.style.transform = "translateY(-" + rowH + "px)";
        function done() {
          if (busy) return;
          busy = true;
          ul.removeEventListener("transitionend", done);
          ul.style.transition = "none";
          ul.style.transform = "none";
          if (ul.firstElementChild) ul.appendChild(ul.firstElementChild);
        }
        ul.addEventListener("transitionend", done);
        window.setTimeout(done, 750); // 后台标签页不触发 transitionend 时的兜底
      }, 2600);
    });
  }

  function renderOrders(j) {
    var list = j.recentOrders || [];
    $("scrOrderSub").textContent = "最近 " + list.length + " 笔 · 实时循环";
    var key = JSON.stringify(list);
    if (key === state.ordersKey) return; // 数据没变不重建 DOM，避免滚动被打断
    state.ordersKey = key;
    stopOrdersScroll();
    $("scrOrders").innerHTML = list.map(function (o) {
      var code = ISO[o.country] || (o.country || "??").slice(0, 2);
      var bg = CC[o.country] || "#3fe0b0";
      var sc = STATUS_COLORS[o.status] || "#9fd8c8";
      return '<li>' +
        '<span class="cc" style="--c:' + bg + '">' + esc(code) + '</span>' +
        '<div class="om"><b>' + esc(o.name) + ' · ' + esc(o.country) + '</b>' +
        '<i title="' + esc(o.id) + '">' + esc(o.city) + ' · ' + esc(shortTime(o.createdAt)) + '</i></div>' +
        '<div class="or"><em>' + money(o.total) + '</em><span style="--c:' + sc + '">' + esc(o.status) + '</span></div>' +
        '</li>';
    }).join("") || '<li style="display:block;color:rgba(196,236,225,.55)">暂无订单数据</li>';
    if (list.length) setupOrdersScroll();
  }

  /* ------------------------------ 大洲销售占比（玫瑰环形图） ------------------------------ */
  function renderCont(j) {
    if (!state.cont) return;
    var conts = (j.continents || []).filter(function (c) { return c.revenue > 0; });
    if (!conts.length) { state.cont.clear(); return; }
    state.cont.setOption({
      color: CONT_COLORS,
      tooltip: {
        trigger: "item", confine: true, backgroundColor: TIP_BG, borderColor: TIP_BD, borderWidth: 1,
        textStyle: { color: TIP_INK, fontSize: 12 },
        formatter: function (p) {
          var c = conts.filter(function (x) { return x.name === p.name; })[0] || {};
          return "<b>" + esc(p.name) + "</b><br>销售额 " + money(p.value) + "（" + (c.revenueShare || 0) + "%）" +
            "<br>订单 " + (c.orders || 0) + " 笔 · 覆盖 " + (c.countries || 0) + " 国";
        }
      },
      legend: {
        orient: "vertical", right: "2%", top: "middle", itemWidth: 9, itemHeight: 9, itemGap: 9, icon: "roundRect",
        textStyle: { color: "#bfe6db", fontSize: 11.5 },
        formatter: function (name) {
          var c = conts.filter(function (x) { return x.name === name; })[0];
          return name + "  " + (c ? c.orders : 0) + " 单";
        }
      },
      series: [{
        name: "大洲销售占比", type: "pie", radius: ["44%", "70%"], center: ["31%", "53%"], roseType: "radius", minAngle: 14,
        itemStyle: { borderColor: "#08221e", borderWidth: 2, borderRadius: 4 },
        label: { show: false }, labelLine: { show: false },
        emphasis: { scale: true, scaleSize: 5, itemStyle: { shadowBlur: 16, shadowColor: "rgba(63,224,176,.55)" } },
        data: conts.map(function (c) { return { name: c.name, value: c.revenue, orders: c.orders }; })
      }]
    }, true);
  }

  /* ------------------------------ 近 7 日趋势（柱 + 线，双轴） ------------------------------ */
  function renderTrend(j) {
    if (!state.trend) return;
    var tr = j.trend || [];
    state.trend.setOption({
      grid: { left: "2%", right: "3%", top: "22%", bottom: "4%", containLabel: true },
      tooltip: {
        trigger: "axis", confine: true, backgroundColor: TIP_BG, borderColor: TIP_BD, borderWidth: 1,
        textStyle: { color: TIP_INK, fontSize: 12 },
        formatter: function (ps) {
          if (!ps || !ps.length) return "";
          var s = "<b>" + esc(ps[0].axisValue) + "</b>";
          ps.forEach(function (p) {
            s += "<br>" + p.marker + p.seriesName + "：" + (p.seriesName === "销售额" ? money(p.value) : int(p.value) + " 单");
          });
          return s;
        }
      },
      legend: { right: "1%", top: "0%", itemWidth: 10, itemHeight: 7, textStyle: { color: "#a9d8cc", fontSize: 11 }, data: ["订单数", "销售额"] },
      xAxis: {
        type: "category", data: tr.map(function (d) { return d.label; }),
        axisLine: { lineStyle: { color: "rgba(63,224,176,.35)" } }, axisTick: { show: false },
        axisLabel: { color: "#9fc9be", fontSize: 11 }
      },
      yAxis: [
        { type: "value", minInterval: 1, splitLine: { lineStyle: { color: "rgba(63,224,176,.10)" } }, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: "#9fc9be", fontSize: 10.5 } },
        { type: "value", minInterval: 1, splitLine: { show: false }, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: "#c9b27a", fontSize: 10.5, formatter: "${value}" } }
      ],
      series: [
        {
          name: "订单数", type: "bar", barWidth: "38%", data: tr.map(function (d) { return d.orders; }),
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: "#3fe0b0" }, { offset: 1, color: "rgba(63,224,176,.12)" }])
          }
        },
        {
          name: "销售额", type: "line", yAxisIndex: 1, smooth: true, symbol: "circle", symbolSize: 6,
          data: tr.map(function (d) { return d.total; }),
          lineStyle: { color: "#ffd479", width: 2, shadowColor: "rgba(255,212,121,.6)", shadowBlur: 8 },
          itemStyle: { color: "#ffd479", borderColor: "#fff6dd", borderWidth: 1 },
          areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: "rgba(255,212,121,.28)" }, { offset: 1, color: "rgba(255,212,121,0)" }]) }
        }
      ]
    }, true);
  }

  /* ------------------------------ 世界地图（热力 + 涟漪点 + 飞线） ------------------------------ */
  function mapTip(p) {
    var cs = (state.data && state.data.countries) || [];
    var info = null;
    for (var i = 0; i < cs.length; i++) {
      if (cs[i].countryEn === p.name || cs[i].country === p.name) { info = cs[i]; break; }
    }
    if (!info) return '<span style="color:#9fd8c8">' + esc(p.name || "") + "</span><br>暂无订单";
    return '<b style="font-size:13.5px">' + esc(info.country) + '</b> <span style="color:#7fa89c">' + esc(info.countryEn) + "</span>" +
      "<br>订单：<b>" + info.orders + "</b> 笔 · 销量：<b>" + info.units + "</b> 件" +
      '<br>销售额：<b style="color:#ffd479">' + money(info.revenue) + "</b>" +
      "<br>大洲：" + esc(info.continent) + " · 城市：" + info.cities + " 个";
  }

  function initMap() {
    if (!state.geo || state.map) return;
    echarts.registerMap("pf-world", state.geo);
    state.map = echarts.init($("scrMap"));
    state.map.setOption({
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item", confine: true, backgroundColor: TIP_BG, borderColor: TIP_BD, borderWidth: 1,
        padding: [8, 12], textStyle: { color: TIP_INK, fontSize: 12 }, formatter: mapTip
      },
      geo: {
        map: "pf-world", roam: false, left: "1%", right: "1%", top: "2%", bottom: "2%", zoom: 1.16, center: [8, 20],
        itemStyle: {
          areaColor: "#0c2c27", borderColor: "rgba(96, 210, 178, .34)", borderWidth: 0.55,
          shadowColor: "rgba(0, 0, 0, .45)", shadowBlur: 8
        },
        emphasis: { itemStyle: { areaColor: "#1b7a64" }, label: { show: false } }
      },
      visualMap: {
        type: "continuous", min: 1, max: 10, calculable: false, realtime: false, seriesIndex: 0,
        left: "2%", bottom: "5%", itemWidth: 9, itemHeight: 64, text: ["高", "低"],
        textStyle: { color: "#a9d8cc", fontSize: 11 },
        inRange: { color: ["#0f4a40", "#17705e", "#28b892", "#7ff0c6"] },
        formatter: function (v) { return "$" + Math.round(v); }
      },
      series: [
        { name: "销售额", type: "map", geoIndex: 0, data: [] },
        {
          name: "订单", type: "effectScatter", coordinateSystem: "geo", geoIndex: 0, zlevel: 2, data: [],
          symbolSize: function (val) { return 5 + Math.sqrt(val[2]) * 4.4; },
          showEffectOn: "render", rippleEffect: { brushType: "stroke", scale: 3.4, period: 4 },
          itemStyle: { color: "#ffd479", shadowBlur: 10, shadowColor: "rgba(255,212,121,.85)" },
          label: {
            show: false, formatter: function (p) { return p.name; }, position: "top", color: "#f2fffb", fontSize: 10.5, fontWeight: 600,
            textBorderColor: "rgba(3,18,15,.94)", textBorderWidth: 2.6, distance: 6
          },
          hoverAnimation: true, z: 5
        },
        {
          name: "物流", type: "lines", coordinateSystem: "geo", geoIndex: 0, zlevel: 1, data: [],
          effect: { show: true, period: 5, trailLength: 0.22, symbol: "arrow", symbolSize: 5, color: "#a5ffe0" },
          lineStyle: { color: "#3fe0b0", width: 0.9, opacity: 0.34, curveness: 0.26 }
        }
      ]
    });
  }

  function renderMap(j) {
    if (!state.map) return;
    var cs = (j.countries || []).filter(function (c) { return c.countryEn; });
    var maxRev = 1;
    cs.forEach(function (c) { if (c.revenue > maxRev) maxRev = c.revenue; });
    var pts = [], lines = [];
    cs.forEach(function (c, idx) {
      var coord = COORDS[c.countryEn];
      if (!coord) return;
      pts.push({
        name: c.country, cn: c.countryEn, value: [coord[0], coord[1], c.orders, c.revenue],
        label: { show: idx < 4 }
      });
      var from = (c.continent === "亚洲" || c.continent === "大洋洲") ? ORIGIN_CN : ORIGIN_WEST;
      lines.push({ coords: [from, coord], value: c.orders });
    });
    state.map.setOption({
      visualMap: { min: 1, max: Math.max(2, Math.ceil(maxRev)) },
      series: [
        { data: cs.map(function (c) { return { name: c.countryEn, value: c.revenue }; }) },
        { data: pts },
        { data: lines }
      ]
    });
  }

  /* ------------------------------ 渲染总入口 ------------------------------ */
  function render(j) {
    state.data = j;
    var s = j.summary || {};
    kpi("kpiRevenue", s.revenue, money);
    kpi("kpiOrders", s.orders, function (v) { return int(Math.round(v)); });
    kpi("kpiCountries", s.countries, function (v) { return int(Math.round(v)); });
    kpi("kpiUnits", s.units, function (v) { return int(Math.round(v)); });
    kpi("kpiAov", s.aov, money);
    kpi("kpiPending", s.pendingShip, function (v) { return int(Math.round(v)); });
    $("kpiPendingSub").textContent = "PENDING SHIPMENT · 待审核售后 " + (s.pendingReturns || 0);
    $("scrContTotal").textContent = int(s.orders || 0);
    $("scrEmpty").hidden = (s.orders || 0) > 0;
    $("scrMapHint").textContent = (s.countries || 0) + " 国 · " + (s.continents || 0) + " 大洲 · " + (s.orders || 0) + " 单";
    renderRank(j);
    renderStatus(j);
    renderProds(j);
    renderOrders(j);
    renderCont(j);
    renderTrend(j);
    renderMap(j);
  }

  /* ------------------------------ 数据加载 / 门禁 ------------------------------ */
  function showGate(code) {
    setLive(false);
    var gate = $("scrGate");
    gate.hidden = false;
    $("scrGateMsg").textContent = code === 403
      ? "当前登录的不是管理员账号，请退出后使用管理员账号登录商家后台，再刷新本页面。"
      : "该大屏仅对管理员开放，请先在商家后台登录，再刷新本页面。";
  }

  function load() {
    return fetch(API_URL, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (res) {
        if (res.status === 401 || res.status === 403) return { gate: res.status };
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (j) {
        if (j && j.gate) { showGate(j.gate); return; }
        if (!j || !j.ok) throw new Error("bad payload");
        $("scrGate").hidden = true;
        render(j);
        setLive(true);
      })
      .catch(function (e) {
        setLive(false);
        if (window.console && console.warn) console.warn("[screen] refresh failed:", e);
      });
  }

  /* ------------------------------ 初始化 ------------------------------ */
  function bindUi() {
    $("scrFull").addEventListener("click", function () {
      if (document.fullscreenElement) {
        document.exitFullscreen();
      } else if (document.documentElement.requestFullscreen) {
        document.documentElement.requestFullscreen().catch(function () {});
      }
    });
    document.addEventListener("fullscreenchange", function () {
      $("scrFull").textContent = document.fullscreenElement ? "退出全屏" : "全屏";
    });
    window.addEventListener("resize", function () {
      [state.map, state.cont, state.trend].forEach(function (c) { if (c) c.resize(); });
    });
  }

  function init() {
    tick();
    setInterval(tick, 1000);
    bindUi();
    state.cont = echarts.init($("scrCont"));
    state.trend = echarts.init($("scrTrend"));
    fetch(WORLD_URL, { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (geo) {
        state.geo = geo;
        initMap();
        if (state.data) renderMap(state.data);
      })
      .catch(function (e) {
        if (window.console && console.warn) console.warn("[screen] world map load failed:", e);
      });
    load();
    state.pollTimer = setInterval(load, 15000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) load(); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();