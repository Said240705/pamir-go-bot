/* Pamir Go Mini App — без сборщиков и фреймворков: мало трафика, быстро открывается в горах. */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  const $view = document.getElementById("view");
  const $tabs = document.getElementById("tabs");
  const $sheet = document.getElementById("sheet");
  const $toast = document.getElementById("toast");

  const S = { boot: null, tab: "home", stack: [], search: { from: null, to: null, days: "all" }, myTab: "b" };

  // ---------- утилиты ----------
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const T = (key, vars) => {
    let s = (S.boot && S.boot.strings[key]) || key;
    if (vars) for (const k in vars) s = s.replace(`{${k}}`, vars[k]);
    return s;
  };
  const place = (k) => T(`place.${k}`);
  const haptic = (kind) => { try { tg && tg.HapticFeedback && (kind === "ok" ? tg.HapticFeedback.notificationOccurred("success") : tg.HapticFeedback.impactOccurred(kind || "light")); } catch (e) { /* старый клиент */ } };

  const ICON = {
    search: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    home: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/></svg>',
    road: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3 4 21M16 3l4 18M12 4v3M12 11v3M12 18v2"/></svg>',
    my: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="17" rx="3"/><path d="M9 2v4M15 2v4M8 11h8M8 15h5"/></svg>',
    car: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 17h14M5 17a2 2 0 1 0 4 0M15 17a2 2 0 1 0 4 0M3 17v-4l2-5a2 2 0 0 1 1.9-1.4h10.2A2 2 0 0 1 19 8l2 5v4"/><path d="M5 12h14"/></svg>',
    box: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 8 12 3 3 8l9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8"/></svg>',
    mountain: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 20 6.5-11 4 6.5 2.5-4L21 20z"/></svg>',
    taxi: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3h4l1 3M5 17h14M5 17a2 2 0 1 0 4 0M15 17a2 2 0 1 0 4 0M3 17v-4l2-5a2 2 0 0 1 1.9-1.4h10.2A2 2 0 0 1 19 8l2 5v4"/></svg>',
    bag: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 7h12l1 14H5zM9 7a3 3 0 0 1 6 0"/></svg>',
    tour: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/></svg>',
    arrow: '<svg width="22" height="12" viewBox="0 0 22 12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 6h19M15 1l5 5-5 5"/></svg>',
    swap: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4v16M7 4 3 8M7 4l4 4M17 20V4M17 20l-4-4M17 20l4-4"/></svg>',
    lock: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>',
    phone: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/></svg>',
    plus: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    chev: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg>',
    check: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5 9-10"/></svg>',
  };
  const LOGO = '<svg viewBox="30 18 42 64"><path fill="#0B1524" fill-rule="evenodd" d="M30 50 L51 18 L72 50 A21 21 0 0 1 30 50 Z M53.5 42.5 a8 8 0 1 0 0 16 a8 8 0 1 0 0 -16 Z"/><path fill="#0B1524" d="M30 50 L45 27.1 L45 82 L30 82 Z"/></svg>';

  // ---------- сеть ----------
  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers: { "X-Init-Data": (tg && tg.initData) || "", "Content-Type": "application/json" },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* пустой ответ */ }
    if (!res.ok) { const e = new Error((data && data.error) || "net"); e.code = (data && data.error) || "net"; throw e; }
    return data;
  }

  function toast(text) {
    $toast.textContent = text;
    $toast.hidden = false;
    clearTimeout(toast.t);
    toast.t = setTimeout(() => { $toast.hidden = true; }, 2600);
  }

  function errorText(e) {
    if (e.code && S.boot && S.boot.strings[`bk.err.${e.code}`]) return T(`bk.err.${e.code}`);
    if (e.code === "auth") return T("app.auth");
    return T("app.error");
  }

  function openBot(param) {
    const url = `https://t.me/${S.boot.bot}${param ? `?start=${param}` : ""}`;
    if (tg && tg.openTelegramLink) { tg.openTelegramLink(url); tg.close && tg.close(); } else window.open(url, "_blank");
  }

  function confirmBox(text) {
    return new Promise((resolve) => {
      if (tg && tg.showConfirm && tg.platform !== "unknown") tg.showConfirm(text, resolve);
      else resolve(window.confirm(text));
    });
  }

  // ---------- навигация ----------
  // Вкладки (home/search/road/my) + стек вложенных экранов (поездка). Назад — системная кнопка Telegram.
  function go(screen, params) {
    S.stack.push({ screen, params });
    render();
  }
  function back() {
    if (S.stack.length) S.stack.pop();
    render();
  }
  function setTab(tab) {
    if (S.tab === tab && !S.stack.length) return;
    S.tab = tab; S.stack = [];
    haptic("light");
    render();
  }

  function renderTabs(show) {
    $tabs.hidden = !show;
    $view.classList.toggle("no-tabs", !show);
    if (!show) return;
    const items = [["home", ICON.home, "app.tab.home"], ["search", ICON.search.replace('width="20" height="20"', 'width="24" height="24"'), "app.tab.search"],
      ["road", ICON.road, "app.tab.road"], ["my", ICON.my, "app.tab.my"]];
    $tabs.innerHTML = items.map(([k, ic, label]) => `<button data-tab="${k}" class="${S.tab === k ? "on" : ""}">${ic}<span>${esc(T(label))}</span></button>`).join("");
  }

  function setHeader(color) {
    try { tg && tg.setHeaderColor && tg.setHeaderColor(color); } catch (e) { /* старый клиент */ }
  }

  function render() {
    window.scrollTo(0, 0);
    const top = S.stack[S.stack.length - 1];
    if (tg && tg.BackButton) S.stack.length ? tg.BackButton.show() : tg.BackButton.hide();
    renderTabs(!top);
    if (top) return SCREENS[top.screen](top.params);
    return SCREENS[S.tab]();
  }

  function loading(n = 3) {
    $view.innerHTML = `<div class="screen" style="padding-top:16px">${'<div class="skeleton"></div>'.repeat(n)}</div>`;
  }

  function failed(e, retry) {
    $view.innerHTML = `<div class="empty screen" style="padding-top:80px"><div class="ic">${ICON.mountain}</div>
      <p>${esc(errorText(e))}</p><button class="btn press" id="retry" style="max-width:220px;margin:0 auto">${esc(T("app.retry"))}</button></div>`;
    document.getElementById("retry").onclick = retry;
  }

  // ---------- общие кусочки ----------
  function roadState(seg) {
    const r = S.boot.road[seg] || {};
    if (!r.status) return { cls: "none", text: T("app.road.nodata"), sub: "" };
    if (r.stale) return { cls: "stale", text: T("app.road.stale"), sub: r.ago };
    return { cls: r.status, text: T(`road.word.${r.status}`), sub: [r.ago, r.comment].filter(Boolean).join(" · ") };
  }

  function tripCard(tr) {
    const tags = [`<span class="pill brand">${esc(tr.seats_text)}</span>`];
    if (tr.hours) tags.push(`<span class="pill none">${esc(T("app.trip.duration", { h: tr.hours }))}</span>`);
    if (tr.parcels) tags.push(`<span class="pill none">📦 ${esc(T("app.trip.parcels_yes"))}</span>`);
    return `<button class="card trip press" data-trip="${tr.id}" style="width:calc(100% - 32px);text-align:left">
      <div class="route">${esc(place(tr.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(tr.to))}</div>
      <div class="meta"><div class="when">${esc(tr.day)}, ${esc(tr.time)}</div><div class="price">${esc(tr.price_text)}</div></div>
      <div class="tags">${tags.join("")}</div></button>`;
  }

  function bindTrips(root) {
    root.querySelectorAll("[data-trip]").forEach((el) => { el.onclick = () => { haptic("light"); go("trip", { id: +el.dataset.trip }); }; });
  }

  function sheet(html, bind) {
    $sheet.innerHTML = `<div class="panel"><div class="grab"></div>${html}</div>`;
    $sheet.hidden = false;
    $sheet.onclick = (e) => { if (e.target === $sheet) closeSheet(); };
    bind && bind($sheet.querySelector(".panel"));
  }
  function closeSheet() { $sheet.hidden = true; $sheet.innerHTML = ""; }

  // ---------- экраны ----------
  const SCREENS = {};

  SCREENS.home = () => {
    setHeader("#0B1524");
    const b = S.boot;
    const segs = b.main_segments;
    const closed = Object.values(b.road).filter((r) => r.status === "closed" && !r.stale).length;
    const services = [
      ["rides", ICON.car, () => setTab("search")],
      ["parcels", ICON.box, () => go("parcels")],
      ["road", ICON.mountain, () => setTab("road")],
      ["taxi", ICON.taxi, null], ["delivery", ICON.bag, null], ["tours", ICON.tour, null],
    ];
    $view.innerHTML = `<div class="screen">
      <section class="hero">
        <svg class="mtn" viewBox="0 0 390 70" preserveAspectRatio="none"><path d="M0 70V44l60-26 40 16 60-30 46 26 40-14 54 22 40-12 50 18v26z" fill="#0F1C2E"/><path d="M0 70V58l80-12 70 10 80-14 90 14 70-8v22z" fill="#122237"/></svg>
        <div class="brandrow"><div class="logo">${LOGO}</div><b>pamir go</b></div>
        <div class="hello">${esc(b.greeting)}${b.me.name ? `, ${esc(b.me.name)}` : ""} 👋</div>
        <button class="searchbar press" id="hs">${ICON.search}<span>${esc(T("app.search.title"))}</span></button>
        <div class="stats">
          <div class="stat"><b>${b.stats.trips}</b><span>${esc(T("app.stats.trips"))}</span></div>
          <div class="stat"><b>${b.stats.parcels}</b><span>${esc(T("app.stats.parcels"))}</span></div>
        </div>
      </section>
      <h2>${esc(T("app.services"))}</h2>
      <div class="services">${services.map(([k, ic, fn], i) => `<button class="svc press ${fn ? "" : "off"}" data-svc="${i}">
          ${fn ? "" : `<span class="soon">${esc(T("app.soon"))}</span>`}<span class="ic">${ic}</span>${esc(T(`app.svc.${k}`))}</button>`).join("")}</div>
      <h2>${esc(T("app.road.title"))}</h2>
      <button class="card roadcard press" id="hr" style="width:calc(100% - 32px);text-align:left">
        <div class="top"><b>${esc(place(b.main_route[0]))} → ${esc(place(b.main_route[b.main_route.length - 1]))}</b>
          <span class="pill ${closed ? "closed" : "open"}"><span class="dot"></span>${esc(closed ? T("app.road.closed_n", { n: closed }) : T("app.road.all_clear"))}</span></div>
        <div class="minimap"><span class="stop end"></span>${segs.map((s, i) => `<span class="seg ${roadState(s).cls}"></span><span class="stop ${i === segs.length - 1 ? "end" : ""}"></span>`).join("")}</div>
        <div class="minilabels">${b.main_route.map((p) => `<span>${esc(place(p))}</span>`).join("")}</div>
      </button>
      <h2>${esc(T("app.upcoming"))}</h2>
      <div id="up">${b.upcoming.length ? b.upcoming.map(tripCard).join("") : `<div class="empty"><div class="ic">${ICON.car}</div>${esc(T("app.no_upcoming"))}</div>`}</div>
      <button class="linkbtn press" id="create">${ICON.plus}${esc(T("app.create_trip"))}</button>
    </div>`;
    document.getElementById("hs").onclick = () => setTab("search");
    document.getElementById("hr").onclick = () => setTab("road");
    document.getElementById("create").onclick = () => openBot("new_trip");
    $view.querySelectorAll("[data-svc]").forEach((el) => {
      const fn = services[+el.dataset.svc][2];
      el.onclick = () => { haptic("light"); fn ? fn() : toast(T("app.soon_toast")); };
    });
    bindTrips($view);
  };

  function pickPlace(which) {
    const other = which === "from" ? S.search.to : S.search.from;
    const cur = S.search[which];
    sheet(`<h3>${esc(T(which === "from" ? "app.from" : "app.to"))}</h3>
      ${S.boot.places.map((p) => `<button class="opt ${p === cur ? "on" : ""}" data-p="${p}" ${p === other ? "disabled" : ""}>${esc(place(p))}${p === cur ? ICON.check : ""}</button>`).join("")}`,
    (panel) => panel.querySelectorAll("[data-p]").forEach((el) => {
      el.onclick = () => { S.search[which] = el.dataset.p; haptic("light"); closeSheet(); SCREENS.search(); };
    }));
  }

  SCREENS.search = () => {
    setHeader(getComputedStyle(document.body).getPropertyValue("--bg").trim() || "#F3F5F8");
    const s = S.search;
    const days = ["0", "1", "3", "all"];
    $view.innerHTML = `<div class="screen">
      <div class="top-title"><h1>${esc(T("app.search.title"))}</h1></div>
      <div class="card routebox" style="margin-top:14px">
        <button class="field" id="pf"><span class="mark"></span><span><span class="k">${esc(T("app.from"))}</span>
          <span class="v ${s.from ? "" : "ph"}">${esc(s.from ? place(s.from) : "—")}</span></span></button>
        <button class="field" id="pt"><span class="mark to"></span><span><span class="k">${esc(T("app.to"))}</span>
          <span class="v ${s.to ? "" : "ph"}">${esc(s.to ? place(s.to) : "—")}</span></span></button>
        <button class="swap press" id="sw" aria-label="swap">${ICON.swap}</button>
      </div>
      <div class="label">${esc(T("app.when"))}</div>
      <div class="chips">${days.map((d) => `<button class="chip press ${s.days === d ? "on" : ""}" data-d="${d}">${esc(T(`app.day.${d}`))}</button>`).join("")}</div>
      <div class="pad" style="margin-top:18px"><button class="btn press" id="find" ${s.from && s.to ? "" : "disabled"}>${ICON.search}${esc(T("app.find"))}</button></div>
      <div id="res" style="margin-top:18px"></div>
      <button class="linkbtn press" id="create">${ICON.plus}${esc(T("app.create_trip"))}</button>
    </div>`;
    document.getElementById("pf").onclick = () => pickPlace("from");
    document.getElementById("pt").onclick = () => pickPlace("to");
    document.getElementById("sw").onclick = () => { [s.from, s.to] = [s.to, s.from]; haptic("light"); SCREENS.search(); };
    document.getElementById("create").onclick = () => openBot("new_trip");
    $view.querySelectorAll("[data-d]").forEach((el) => { el.onclick = () => { s.days = el.dataset.d; haptic("light"); SCREENS.search(); }; });
    document.getElementById("find").onclick = () => runSearch(0);
    if (s.results) showResults();
  };

  async function runSearch(offset) {
    const s = S.search;
    if (!s.from || !s.to) return toast(T("app.choose_route"));
    const $res = document.getElementById("res");
    if (!offset) $res.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
    try {
      const data = await api(`/api/trips?from=${s.from}&to=${s.to}&days=${s.days}&offset=${offset}`);
      s.results = offset ? s.results.concat(data.trips) : data.trips;
      s.more = data.more;
      s.key = `${s.from}-${s.to}-${s.days}`;
      showResults();
    } catch (e) { $res.innerHTML = `<div class="empty">${esc(errorText(e))}</div>`; }
  }

  function showResults() {
    const s = S.search;
    const $res = document.getElementById("res");
    if (!$res) return;
    if (s.key !== `${s.from}-${s.to}-${s.days}`) { $res.innerHTML = ""; return; }
    if (!s.results.length) { $res.innerHTML = `<div class="empty"><div class="ic">${ICON.car}</div>${esc(T("app.empty"))}</div>`; return; }
    $res.innerHTML = s.results.map(tripCard).join("") + (s.more ? `<button class="linkbtn press" id="more">${esc(T("app.more"))}</button>` : "");
    bindTrips($res);
    const more = document.getElementById("more");
    if (more) more.onclick = () => runSearch(s.results.length);
  }

  SCREENS.trip = async ({ id }) => {
    setHeader("#0B1524");
    loading(2);
    let tr;
    try { tr = await api(`/api/trips/${id}`); } catch (e) { return failed(e, () => SCREENS.trip({ id })); }
    const max = Math.min(tr.seats_free, 4);
    let seats = 1;
    const head = `<section class="triphead">
        <div class="tripline">
          <span class="c"></span><span class="p">${esc(place(tr.from))}</span><span class="t">${esc(tr.time)}</span>
          <span class="bar"></span><span></span><span></span>
          <span class="c to"></span><span class="p">${esc(place(tr.to))}</span><span class="t"></span>
        </div>
        <div class="tripdate"><span class="pill">📅 ${esc(tr.day)}, ${esc(tr.time)}</span>${tr.hours ? `<span class="pill">⏱ ${esc(T("app.trip.duration", { h: tr.hours }))}</span>` : ""}</div>
      </section>`;
    const info = `<div class="grid2">
        <div class="info"><div class="k">${esc(T("app.trip.free"))}</div><div class="v">${esc(tr.seats_text)}</div></div>
        <div class="info"><div class="k">${esc(T("app.trip.price"))}</div><div class="v">${esc(tr.price_text)}</div></div>
      </div>
      <div class="card" style="margin-top:10px">
        <div class="driver"><div class="ava">${esc((tr.driver.name || "?").slice(0, 1).toUpperCase())}</div>
          <div><div style="font-weight:750;font-size:17px">${esc(tr.driver.name)}</div><div class="muted small">${esc(tr.driver.badge)}</div></div></div>
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <div class="note" style="color:var(--text)">${ICON.car}<span><span class="muted small">${esc(T("app.trip.car"))}</span><br><b>${esc(tr.car)}</b></span></div>
        <div class="note" style="margin-top:12px;color:var(--text)">${ICON.box}<span>${esc(T(tr.parcels ? "app.trip.parcels_yes" : "app.trip.parcels_no"))}</span></div>
      </div>`;

    let bottom = "";
    if (tr.own) {
      bottom = `<div class="card note">${ICON.car}<span>${esc(T("app.trip.own"))}</span></div>`;
    } else if (tr.booking) {
      const bk = tr.booking;
      bottom = `<div class="card">
          <div class="status"><b>${esc(T("app.my_booking"))} · ${bk.seats}</b><span class="pill ${bk.status === "confirmed" ? "open" : "hard"}">${esc(T(`bk.status.${bk.status}`))}</span></div>
          ${bk.phone ? `<a class="phone press" href="tel:${esc(bk.phone)}">${ICON.phone}${esc(bk.phone)}</a>` : `<div class="note" style="margin-top:12px">${ICON.lock}<span>${esc(T("app.trip.phone_hidden"))}</span></div>`}
        </div>
        <div class="pad"><button class="btn danger press" id="cancel">${esc(T("app.cancel_booking"))}</button></div>`;
    } else {
      bottom = `<div class="card note">${ICON.lock}<span>${esc(T("app.trip.phone_hidden"))}</span></div>`;
    }
    const canBook = !tr.own && !tr.booking && max > 0;
    $view.innerHTML = `<div class="screen">${head}${info}<div style="margin-top:10px">${bottom}</div>
      ${canBook ? `<div class="bar-bottom">
        <div class="stepper"><div><div class="muted small">${esc(T("app.seats"))}</div>
          <div class="ctl"><button id="minus" aria-label="-">−</button><span class="n" id="n">1</span><button id="plus" aria-label="+">+</button></div></div>
          <div class="total"><span class="muted small">${esc(T("app.total"))}</span><b id="sum"></b></div></div>
        <button class="btn press" id="book">${esc(T("app.book"))}</button></div>` : ""}</div>`;

    if (canBook) {
      const upd = () => {
        document.getElementById("n").textContent = seats;
        document.getElementById("sum").textContent = tr.price_text.replace(/^\d+/, String(tr.price * seats));
        document.getElementById("minus").disabled = seats <= 1;
        document.getElementById("plus").disabled = seats >= max;
      };
      upd();
      document.getElementById("minus").onclick = () => { if (seats > 1) { seats--; haptic("light"); upd(); } };
      document.getElementById("plus").onclick = () => { if (seats < max) { seats++; haptic("light"); upd(); } };
      const $book = document.getElementById("book");
      $book.onclick = async () => {
        $book.disabled = true;
        try {
          await api(`/api/trips/${tr.id}/book`, { method: "POST", body: { seats } });
          haptic("ok");
          toast(T("app.booked"));
          SCREENS.trip({ id });
        } catch (e) { $book.disabled = false; toast(errorText(e)); }
      };
    }
    const $cancel = document.getElementById("cancel");
    if ($cancel) $cancel.onclick = () => cancelBooking(tr.booking.id, () => SCREENS.trip({ id }));
  };

  async function cancelBooking(bookingId, after) {
    if (!(await confirmBox(T("app.cancel_confirm")))) return;
    try {
      await api(`/api/bookings/${bookingId}/cancel`, { method: "POST" });
      haptic("ok");
      toast(T("app.cancelled"));
      after();
    } catch (e) { toast(errorText(e)); }
  }

  SCREENS.road = () => {
    setHeader(getComputedStyle(document.body).getPropertyValue("--bg").trim() || "#F3F5F8");
    const b = S.boot;
    const segRow = (seg) => {
      const st = roadState(seg);
      return `<button class="vrow press" data-seg="${seg}"><span class="vseg ${st.cls}"></span>
        <span class="vinfo"><span class="s ${st.cls}">${esc(st.text)}</span>${st.sub ? `<span class="c">${esc(st.sub)}</span>` : ""}</span><span class="chev">${ICON.chev}</span></button>`;
    };
    const main = b.main_route.map((p, i) => `<div class="vstop ${i === 0 || i === b.main_route.length - 1 ? "end" : ""}"><i></i>${esc(place(p))}</div>${i < b.main_segments.length ? segRow(b.main_segments[i]) : ""}`).join("");
    const others = b.other_segments.map((seg) => {
      const st = roadState(seg);
      return `<button class="row press" data-seg="${seg}"><span class="sdot ${st.cls}"></span>
        <span class="grow"><span class="ttl">${esc(T(`seg.${seg}`))}</span><br><span class="muted small">${esc([st.text, st.sub].filter(Boolean).join(" · "))}</span></span><span class="chev">${ICON.chev}</span></button>`;
    }).join("");
    $view.innerHTML = `<div class="screen">
      <div class="top-title"><h1>${esc(T("app.road.title"))}</h1><p>${esc(T("app.road.sub"))}</p></div>
      <div class="legend"><span class="pill open"><span class="dot"></span>${esc(T("road.word.open"))}</span>
        <span class="pill hard"><span class="dot"></span>${esc(T("road.word.hard"))}</span>
        <span class="pill closed"><span class="dot"></span>${esc(T("road.word.closed"))}</span></div>
      <div class="card vmap" style="margin-top:14px">${main}</div>
      <h2>${esc(T("app.road.others"))}</h2>
      <div class="card list" style="padding-top:2px;padding-bottom:2px">${others}</div>
      <div class="pad" style="margin-top:16px"><button class="btn press" id="report">${ICON.plus}${esc(T("app.road.report"))}</button></div>
    </div>`;
    document.getElementById("report").onclick = () => openBot("report");
    $view.querySelectorAll("[data-seg]").forEach((el) => { el.onclick = () => { haptic("light"); segmentSheet(el.dataset.seg); }; });
  };

  async function segmentSheet(seg) {
    sheet(`<h3>${esc(T(`seg.${seg}`))}</h3><div class="muted small" style="margin-bottom:10px">${esc(T("app.road.reports"))}</div><div class="skeleton" style="margin:0"></div>`);
    try {
      const data = await api(`/api/road/${seg}`);
      const items = data.reports.map((r) => `<div class="row"><span class="pill ${r.stale ? "none" : r.status}"><span class="dot"></span>${esc(T(`road.word.${r.status}`))}</span>
          <span class="grow"><span class="muted small">${esc(r.ago)}${r.photo ? ` · 📷 ${esc(T("app.road.photo"))}` : ""}</span>${r.comment ? `<br>${esc(r.comment)}` : ""}</span></div>`).join("");
      sheet(`<h3>${esc(T(`seg.${seg}`))}</h3><div class="muted small">${esc(T("app.road.reports"))}</div>
        <div class="list">${items || `<div class="empty">${esc(T("app.road.no_reports"))}</div>`}</div>
        <button class="btn press" id="rep" style="margin-top:12px">${ICON.plus}${esc(T("app.road.report"))}</button>`,
      (panel) => { panel.querySelector("#rep").onclick = () => openBot("report"); });
    } catch (e) { closeSheet(); toast(errorText(e)); }
  }

  SCREENS.parcels = () => {
    setHeader(getComputedStyle(document.body).getPropertyValue("--bg").trim() || "#F3F5F8");
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.svc.parcels"))}</h1></div>
      <div class="empty" style="padding-top:40px"><div class="ic">${ICON.box}</div><p>${esc(T("app.parcels_text"))}</p></div>
      <div class="pad"><button class="btn press" id="ob">${esc(T("app.open_bot"))}</button></div></div>`;
    document.getElementById("ob").onclick = () => openBot("parcels");
  };

  SCREENS.my = async () => {
    setHeader(getComputedStyle(document.body).getPropertyValue("--bg").trim() || "#F3F5F8");
    loading(2);
    let data;
    try { data = await api("/api/my"); } catch (e) { return failed(e, SCREENS.my); }
    if (S.tab !== "my" || S.stack.length) return; // пока грузили, пользователь ушёл
    const tab = S.myTab;
    let body;
    if (tab === "b") {
      body = data.bookings.length ? data.bookings.map((b) => `<div class="card">
          <button class="trip press" data-trip="${b.trip.id}" style="width:100%;text-align:left">
            <div class="route">${esc(place(b.trip.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(b.trip.to))}</div>
            <div class="meta"><div class="when">${esc(b.trip.day)}, ${esc(b.trip.time)} <span>· ${esc(T("app.seats"))}: ${b.seats}</span></div></div></button>
          <div class="status" style="margin-top:12px"><span class="pill ${b.status === "confirmed" ? "open" : "hard"}">${esc(T(`bk.status.${b.status}`))}</span>
            <button class="small press" style="color:var(--red);font-weight:650" data-cancel="${b.id}">${esc(T("app.cancel_booking"))}</button></div>
          ${b.phone ? `<a class="phone press" href="tel:${esc(b.phone)}">${ICON.phone}${esc(b.phone)}</a>` : ""}
        </div>`).join("") : `<div class="empty"><div class="ic">${ICON.my}</div>${esc(T("app.my.empty_bookings"))}</div>`;
    } else {
      body = data.trips.length ? data.trips.map((x) => `<div class="card">
          <div class="trip"><div class="route">${esc(place(x.trip.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(x.trip.to))}</div>
          <div class="meta"><div class="when">${esc(x.trip.day)}, ${esc(x.trip.time)}</div><div class="price">${esc(x.trip.price_text)}</div></div>
          <div class="tags"><span class="pill ${x.pending ? "hard" : "none"}">${esc(T("app.my.pending", { n: x.pending }))}</span>
            <span class="pill brand">${esc(T("app.my.confirmed", { n: x.confirmed }))}</span></div></div></div>`).join("")
        + `<button class="linkbtn press" id="manage">${esc(T("app.my.manage"))}</button>`
        : `<div class="empty"><div class="ic">${ICON.car}</div>${esc(T("app.my.empty_trips"))}</div>`;
      body += `<div class="pad"><button class="btn ghost press" id="create">${ICON.plus}${esc(T("app.create_trip"))}</button></div>`;
    }
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.tab.my"))}</h1></div>
      <div class="seg-ctl"><button data-mt="b" class="${tab === "b" ? "on" : ""}">${esc(T("app.my.bookings"))}</button>
        <button data-mt="t" class="${tab === "t" ? "on" : ""}">${esc(T("app.my.trips"))}</button></div>${body}</div>`;
    $view.querySelectorAll("[data-mt]").forEach((el) => { el.onclick = () => { S.myTab = el.dataset.mt; haptic("light"); SCREENS.my(); }; });
    $view.querySelectorAll("[data-cancel]").forEach((el) => { el.onclick = () => cancelBooking(+el.dataset.cancel, SCREENS.my); });
    const manage = document.getElementById("manage");
    if (manage) manage.onclick = () => openBot("my");
    const create = document.getElementById("create");
    if (create) create.onclick = () => openBot("new_trip");
    bindTrips($view);
  };

  // ---------- запуск ----------
  async function boot() {
    if (tg) {
      tg.ready();
      tg.expand && tg.expand();
      try { tg.disableVerticalSwipes && tg.disableVerticalSwipes(); } catch (e) { /* старый клиент */ }
      if (tg.colorScheme === "dark") document.documentElement.classList.add("dark");
      tg.onEvent && tg.onEvent("themeChanged", () => document.documentElement.classList.toggle("dark", tg.colorScheme === "dark"));
      tg.BackButton && tg.BackButton.onClick(back);
      try { tg.setBackgroundColor && tg.setBackgroundColor(tg.colorScheme === "dark" ? "#0B1524" : "#F3F5F8"); } catch (e) { /* старый клиент */ }
    }
    $tabs.onclick = (e) => { const b = e.target.closest("[data-tab]"); if (b) setTab(b.dataset.tab); };
    loading(3);
    try {
      S.boot = await api("/api/bootstrap");
      document.documentElement.lang = S.boot.me.lang;
      render();
    } catch (e) { failed(e, boot); }
  }

  boot();
})();
