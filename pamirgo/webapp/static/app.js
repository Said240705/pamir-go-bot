/* Pamir Go Mini App — без сборщиков и фреймворков: мало трафика, быстро открывается в горах. */
(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  const $view = document.getElementById("view");
  const $tabs = document.getElementById("tabs");
  const $sheet = document.getElementById("sheet");
  const $toast = document.getElementById("toast");

  const S = { boot: null, tab: "home", stack: [], search: { from: null, to: null, days: "all" }, myTab: null };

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
    x: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    user: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
    shield: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/></svg>',
    steer: '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 14.5V21M9.6 11.2 3.3 9.5M14.4 11.2l6.3-1.7"/></svg>',
    seat: '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 3h5a2 2 0 0 1 2 2v8H8a2 2 0 0 1-2-2V4a1 1 0 0 1 1-1zM6 13h11a2 2 0 0 1 2 2v2H6zM8 17v4M17 17v4"/></svg>',
    eye: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
    copy: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="3"/><path d="M5 15V6a3 3 0 0 1 3-3h9"/></svg>',
    edit: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/></svg>',
    up: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M6 11l6-6 6 6"/></svg>',
    archive: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="5" rx="1.5"/><path d="M5 9v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9M10 13h4"/></svg>',
    restore: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>',
    trash: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
    flag: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 21V4M5 4h11l-2 4 2 4H5"/></svg>',
    pin: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21s7-6.2 7-11.5a7 7 0 0 0-14 0C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>',
    bell: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4"/></svg>',
    cal: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
    clock: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    bulb: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/></svg>',
    heart: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M12 20.5s-7.5-4.6-9.3-9.4C1.4 7.6 3.7 4 7.3 4c2 0 3.6 1.1 4.7 2.7C13.1 5.1 14.7 4 16.7 4c3.6 0 5.9 3.6 4.6 7.1-1.8 4.8-9.3 9.4-9.3 9.4z"/></svg>',
    list: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>',
    chat: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>',
  };
  // Знак Pamir Go: белая «p», в чаше — горы Памира (branding/logo-icon.svg)
  const LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><defs><linearGradient id="lg1" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#0A7DFF"/><stop offset=".55" stop-color="#12C2B0"/><stop offset="1" stop-color="#5CFFC8"/></linearGradient><radialGradient id="lg2" cx=".8" cy=".1" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><filter id="lg3" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="12" stdDeviation="12" flood-color="#06306B" flood-opacity=".4"/></filter><clipPath id="lg4"><circle cx="262" cy="232" r="62"/></clipPath></defs><rect width="512" height="512" rx="112" fill="url(#lg1)"/><rect width="512" height="512" rx="112" fill="url(#lg2)"/><g filter="url(#lg3)"><path d="M180 408V244" stroke="#fff" stroke-width="66" stroke-linecap="round" fill="none"/><circle cx="262" cy="232" r="114" fill="#fff"/><circle cx="262" cy="232" r="62" fill="#0B1524"/><g clip-path="url(#lg4)"><path d="M196 300 244 214 268 248 292 200 334 300Z" fill="url(#lg1)"/><path d="M292 200 305 224 296 221 290 228 284 221 278 223Z M244 214 254 232 247 229 242 235 237 230Z" fill="#fff"/></g></g></svg>';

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

  const acc = () => S.boot.account;
  const isDriver = () => acc().role === "driver";
  const personReady = () => acc().phone_verified && !!acc().name;
  const driverReady = () => personReady() && !!acc().driver;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // Время Душанбе по часам сервера (часы телефона могут стоять в другом поясе).
  function serverNow() {
    const [h, m] = (S.boot.now || "00:00").split(":").map(Number);
    const d = new Date(`${S.boot.today}T00:00:00`);
    d.setHours(h, m);
    return new Date(d.getTime() + (Date.now() - S.bootAt));
  }
  const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const hhmm = (d) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;

  async function reloadBoot() {
    S.boot = await api("/api/bootstrap");
    S.bootAt = Date.now();
    document.documentElement.lang = S.boot.me.lang;
  }

  function errorText(e) {
    if (e.code && S.boot && S.boot.strings[`app.err.${e.code}`]) return T(`app.err.${e.code}`);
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
    if (S.viewer) { closeViewer(); if (tg && tg.BackButton && !S.stack.length) tg.BackButton.hide(); return; }
    if (!$sheet.hidden) return closeSheet();
    if (S.stack.length) S.stack.pop();
    render();
  }
  const isTop = (name) => { const t = S.stack[S.stack.length - 1]; return !!t && t.screen === name; };

  // Всегда светлая тема: белый фон, как в супер-приложениях.
  const bgColor = () => "#FFFFFF";
  function setHeader() {
    try { tg && tg.setHeaderColor && tg.setHeaderColor("#FFFFFF"); } catch (e) { /* старый клиент */ }
  }

  // Корень — главная; поиск, «Мои», профиль и всё остальное открываются поверх, «Назад» — системная кнопка.
  function render() {
    window.scrollTo(0, 0);
    $tabs.hidden = true;
    const top = S.stack[S.stack.length - 1];
    $view.classList.toggle("root", !top);
    if (!acc().registered && !S.stack.length && !launchMode()) {  // первый вход — выбор роли (в режиме запуска сразу доска)
      if (tg && tg.BackButton) tg.BackButton.hide();
      return SCREENS.welcome();
    }
    if (tg && tg.BackButton) top ? tg.BackButton.show() : tg.BackButton.hide();
    if (top) return SCREENS[top.screen](top.params);
    return SCREENS.home();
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
  function tripCard(tr) {
    const tags = [`<span class="pill brand">${esc(tr.seats_text)}</span>`];
    if (tr.rating) tags.push(ratingPill(tr.rating));
    if (tr.hours) tags.push(`<span class="pill none">${esc(T("app.trip.duration", { h: tr.hours }))}</span>`);
    if (tr.parcels) tags.push(`<span class="pill none">${esc(T("app.trip.parcels_yes"))}</span>`);
    return `<button class="card trip press" data-trip="${tr.id}" style="width:calc(100% - 32px);text-align:left">
      <div class="route">${esc(place(tr.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(tr.to))}</div>
      <div class="meta"><div class="when">${esc(tr.day)}, ${esc(tr.time)}</div><div class="price">${esc(tr.price_text)}</div></div>
      <div class="tags">${tags.join("")}</div></button>`;
  }

  function ratingPill(r) {
    return `<span class="rating ${r && r.avg ? "" : "new"}">${esc(r ? r.text : T("app.rv.driver"))}</span>`;
  }

  function bindTrips(root) {
    root.querySelectorAll("[data-trip]").forEach((el) => { el.onclick = () => { haptic("light"); go("trip", { id: +el.dataset.trip }); }; });
  }

  function sheet(html, bind) {
    $sheet.innerHTML = `<div class="panel"><div class="grab"></div>${html}</div>`;
    $sheet.hidden = false;
    if (tg && tg.BackButton) tg.BackButton.show();
    $sheet.onclick = (e) => { if (e.target === $sheet) closeSheet(); };
    bind && bind($sheet.querySelector(".panel"));
  }
  function closeSheet() {
    $sheet.hidden = true; $sheet.innerHTML = "";
    if (tg && tg.BackButton && !S.stack.length) tg.BackButton.hide();
  }

  // ---------- экраны ----------
  const SCREENS = {};

  // ---------- главная (в стиле супер-приложения: белый фон, плитки сервисов, лента карточек) ----------
  // Иллюстрации плиток — свои SVG, без внешних картинок: мало трафика в горах.
  const car = (id, c1, c2, extra = "") => `<svg viewBox="0 0 96 56"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient></defs>
    <ellipse cx="49" cy="52" rx="40" ry="3" fill="#0B1524" opacity=".1"/>
    <path d="M8 36q0-8 8-10l11-12q3-4 9-4h22q6 0 9 4l11 12q9 2 9 10v6q0 4-4 4H12q-4 0-4-4z" fill="url(#${id})"/>
    <path d="M31 15h11v11H22z" fill="#0B1524" opacity=".82"/><path d="M47 15h10q3 0 5 3l6 8H47z" fill="#0B1524" opacity=".82"/>
    <path d="M14 31h68" stroke="#fff" stroke-opacity=".45" stroke-width="2" stroke-linecap="round"/>
    <rect x="80" y="33" width="6" height="3" rx="1.5" fill="#FFE08A"/>
    <circle cx="27" cy="46" r="8.5" fill="#1F2937"/><circle cx="27" cy="46" r="3.5" fill="#D1D5DB"/>
    <circle cx="70" cy="46" r="8.5" fill="#1F2937"/><circle cx="70" cy="46" r="3.5" fill="#D1D5DB"/>${extra}</svg>`;
  const ART = {
    board: '<svg viewBox="0 0 64 64"><rect x="8" y="10" width="48" height="44" rx="8" fill="#F5C77E"/><rect x="11" y="13" width="42" height="38" rx="6" fill="#E9AE5B"/><rect x="15" y="17" width="16" height="15" rx="2" fill="#fff" transform="rotate(-4 23 24)"/><rect x="34" y="18" width="15" height="13" rx="2" fill="#E0F7F4"/><rect x="17" y="35" width="14" height="12" rx="2" fill="#FFE1E1"/><rect x="34" y="34" width="15" height="14" rx="2" fill="#fff" transform="rotate(3 41 41)"/><circle cx="23" cy="18" r="2.2" fill="#DC2626"/><circle cx="41.5" cy="19" r="2.2" fill="#12C2B0"/><circle cx="24" cy="36" r="2.2" fill="#2563EB"/><circle cx="41" cy="35" r="2.2" fill="#DC2626"/><path d="M18 23h9M18 26.5h6M37 23h8M37 26h5M37 39h8M37 42.5h6" stroke="#9CA3AF" stroke-width="1.6" stroke-linecap="round"/></svg>',
    rides: car("gRide", "#43E3D2", "#0EA696"),
    create: car("gCreate", "#43E3D2", "#0EA696", '<circle cx="84" cy="12" r="11" fill="#0B1524"/><path d="M84 6.5v11M78.5 12h11" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'),
    taxi: car("gTaxi", "#FFC067", "#F08A1C"),
    parcels: '<svg viewBox="0 0 64 64"><path d="M32 8 55 18 32 28 9 18z" fill="#F9C487"/><path d="M9 18l23 10v28L9 46z" fill="#E89448"/><path d="M55 18 32 28v28l23-10z" fill="#C9712A"/><path d="M20 13l23 10v9l-6-3v-6L15 15z" fill="#FFE7C7"/></svg>',
    drive: '<svg viewBox="0 0 64 64"><circle cx="32" cy="33" r="21" fill="none" stroke="#243247" stroke-width="7"/><path d="M32 40v14M25 31 12 28M39 31l13-3" stroke="#243247" stroke-width="6" stroke-linecap="round"/><circle cx="32" cy="33" r="8" fill="#12C2B0"/><circle cx="29" cy="30" r="2" fill="#fff" opacity=".6"/></svg>',
    my: '<svg viewBox="0 0 64 64"><rect x="12" y="9" width="40" height="47" rx="9" fill="#fff" stroke="#E5E7EB" stroke-width="2"/><path d="M12 18a9 9 0 0 1 9-9h22a9 9 0 0 1 9 9v4H12z" fill="#12C2B0"/><rect x="19" y="30" width="26" height="4" rx="2" fill="#CBD5E1"/><rect x="19" y="39" width="17" height="4" rx="2" fill="#CBD5E1"/><circle cx="45" cy="47" r="8" fill="#FFB020"/><path d="m41.5 47 2.5 2.5 4.5-5" stroke="#fff" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    reviews: '<svg viewBox="0 0 64 64"><defs><linearGradient id="gStar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFDD55"/><stop offset="1" stop-color="#FF9F0A"/></linearGradient></defs><path d="M32 7l7.6 15.4 17 2.5-12.3 12 2.9 16.9L32 45.8l-15.2 8 2.9-16.9-12.3-12 17-2.5z" fill="url(#gStar)"/><path d="M24 24l6-1" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".6"/></svg>',
    profile: '<svg viewBox="0 0 64 64"><circle cx="32" cy="22" r="11" fill="#FFC8A2"/><path d="M21 18a11 11 0 0 1 22 0c-4-3-9-4-11-4s-7 1-11 4z" fill="#3B2A20"/><path d="M12 56c0-12 9-19 20-19s20 7 20 19z" fill="#12C2B0"/></svg>',
    bot: '<svg viewBox="0 0 64 64"><path d="M9 29c0-11 10.3-19 23-19s23 8 23 19-10.3 19-23 19c-3 0-6-.4-8.6-1.3L12 52l3.2-10C11.4 38.5 9 34 9 29z" fill="#2AABEE"/><circle cx="22" cy="29" r="3.2" fill="#fff"/><circle cx="32" cy="29" r="3.2" fill="#fff"/><circle cx="42" cy="29" r="3.2" fill="#fff"/></svg>',
    find: '<svg viewBox="0 0 64 64"><circle cx="27" cy="27" r="15" fill="#E0F7F4" stroke="#12C2B0" stroke-width="6"/><path d="M38.5 38.5 52 52" stroke="#243247" stroke-width="7" stroke-linecap="round"/></svg>',
    delivery: '<svg viewBox="0 0 64 64"><path d="M14 22h36l-3.5 33h-29z" fill="#FF5A4E"/><path d="M14 22h36l-1 8H15z" fill="#E2453A"/><path d="M24 22a8 8 0 0 1 16 0" stroke="#B9342A" stroke-width="4.5" fill="none" stroke-linecap="round"/></svg>',
    tours: '<svg viewBox="0 0 64 64"><circle cx="47" cy="17" r="7" fill="#FFC93C"/><path d="M5 55 25 20l12 19 6-9 16 25z" fill="#6B7A99"/><path d="M25 20l-6.5 11.5 4.5-2 2 3 3-3 3.6 4.2z" fill="#fff"/><path d="M43 30l-3.6 5.5 3.6-1 3 2z" fill="#fff"/></svg>',
    hotels: '<svg viewBox="0 0 64 64"><rect x="14" y="10" width="36" height="46" rx="5" fill="#8B7CF6"/><rect x="14" y="10" width="36" height="8" rx="4" fill="#7465E6"/>' +
      [0, 1, 2].map((r) => [0, 1, 2].map((c) => `<rect x="${20 + c * 9}" y="${23 + r * 9}" width="6" height="5" rx="1.5" fill="#E9E5FF"/>`).join("")).join("") +
      '<rect x="27" y="47" width="10" height="9" rx="2" fill="#4B3FC0"/></svg>',
  };

  const PIN = '<svg width="20" height="20" viewBox="0 0 24 24"><path d="M12 22s7-6.6 7-12a7 7 0 0 0-14 0c0 5.4 7 12 7 12z" fill="#C5CAD3"/><circle cx="12" cy="10" r="2.6" fill="#fff"/></svg>';
  const POPULAR = [["dushanbe", "khorog"], ["khorog", "dushanbe"], ["dushanbe", "rushan"], ["khorog", "ishkashim"], ["khorog", "murgab"], ["dushanbe", "kalaikhumb"]];

  function recentRoutes() {
    let saved = [];
    try { saved = JSON.parse(localStorage.getItem("pg.routes") || "[]"); } catch (e) { /* приватный режим */ }
    const all = saved.concat(POPULAR).filter(([f, t]) => S.boot.places.includes(f) && S.boot.places.includes(t));
    const seen = new Set();
    return all.filter(([f, t]) => { const k = `${f}-${t}`; if (seen.has(k)) return false; seen.add(k); return true; }).slice(0, 6);
  }
  function rememberRoute(f, t) {
    try {
      const list = [[f, t]].concat(JSON.parse(localStorage.getItem("pg.routes") || "[]").filter(([a, b]) => a !== f || b !== t));
      localStorage.setItem("pg.routes", JSON.stringify(list.slice(0, 4)));
    } catch (e) { /* приватный режим */ }
  }

  function topbar() {
    const a = acc();
    const letter = ((a.name && a.name.first) || S.boot.me.full_name || "?").slice(0, 1).toUpperCase();
    return `<header class="topbar"><div class="brand"><span class="logo">${LOGO}</span>pamir go</div>
      ${isMod() ? `<button class="pillbtn mod press" id="tmod" aria-label="moderation">${ICON.shield}</button>` : ""}
      <button class="pillbtn press" id="tmy">${ICON.my.replace('width="24" height="24"', 'width="18" height="18"')}${esc(T(launchMode() ? "app.tab.my" : "app.tile.my"))}</button>
      <button class="iconbtn press" id="tprof" aria-label="profile">${esc(letter)}</button></header>`;
  }

  // Плитки сервисов: страницы по 4 в ряд, листаются вбок с точками, как в супер-приложениях.
  function tiles(pages) {
    return `<div class="pager" id="pager">${pages.map((page) => `<div class="page">${page.map((x) => `<button class="tile press ${x.wide ? "wide" : ""} ${x.soon ? "soon" : ""}" data-tile="${x.k}">
        ${x.badge ? `<span class="badge ${x.soon ? "grey" : ""}">${esc(x.badge)}</span>` : ""}<span class="art">${ART[x.art || x.k]}</span>
        <span class="lbl">${esc(x.label)}${x.sub ? `<span class="muted"> · ${esc(x.sub)}</span>` : ""}</span></button>`).join("")}</div>`).join("")}</div>
      ${pages.length > 1 ? `<div class="dots">${pages.map((_, i) => `<i class="${i ? "" : "on"}"></i>`).join("")}</div>` : ""}`;
  }
  function bindTiles(actions) {
    $view.querySelectorAll("[data-tile]").forEach((el) => {
      el.onclick = () => { haptic("light"); const fn = actions[el.dataset.tile]; fn ? fn() : toast(T("app.soon_toast")); };
    });
    const pager = document.getElementById("pager");
    if (pager) pager.onscroll = () => {
      const i = Math.round(pager.scrollLeft / pager.clientWidth);
      $view.querySelectorAll(".dots i").forEach((d, k) => d.classList.toggle("on", k === i));
    };
  }

  const SOON = () => [
    { k: "taxi", label: T("app.svc.taxi"), soon: true, badge: T("app.soon") },
    { k: "delivery", label: T("app.svc.delivery"), soon: true, badge: T("app.soon") },
    { k: "tours", label: T("app.svc.tours"), soon: true, badge: T("app.soon") },
    { k: "hotels", label: T("app.svc.hotels"), soon: true, badge: T("app.soon") },
  ];

  function feedTrip(tr, attr) {
    return `<button class="fcard ftrip press" ${attr}>
      <span class="art"><span class="when"><b>${esc(tr.time)}</b><small>${esc(tr.day)}</small></span>${ART.rides}</span>
      <span class="body"><span class="r">${esc(place(tr.from))} → ${esc(place(tr.to))}</span>
        <span class="price">${esc(tr.price_text)}</span>
        <span class="sub">${tr.rating ? ratingPill(tr.rating) : ""}<span class="muted small">${esc(tr.seats_text)}</span></span></span></button>`;
  }
  function feedPromo(k, art, title, sub) {
    return `<button class="fcard promo press" data-promo="${k}"><span class="art">${ART[art]}</span>
      <span class="body"><b>${esc(title)}</b><span class="muted small">${esc(sub)}</span></span></button>`;
  }
  function reviewCard() {
    const n = S.boot.to_review;
    return n ? `<button class="fcard rvcardmini press" id="rvb"><span class="art">${ART.reviews}</span>
      <span class="body"><b>${esc(T("app.rv.banner"))}</b><span class="muted small">${esc(T("app.rv.banner_sub", { n }))}</span></span></button>` : "";
  }
  function bindTop() {
    document.getElementById("tmy").onclick = () => { haptic("light"); go("my"); };
    document.getElementById("tprof").onclick = () => { haptic("light"); go("profile"); };
    const m = document.getElementById("tmod");
    if (m) m.onclick = () => { haptic("light"); go("mod"); };
  }
  function bindHome(actions) {
    bindTop();
    const rv = document.getElementById("rvb");
    if (rv) rv.onclick = () => { haptic("light"); go("reviews"); };
    $view.querySelectorAll("[data-promo]").forEach((el) => { el.onclick = () => { haptic("light"); actions[el.dataset.promo](); }; });
    bindTiles(actions);
  }

  function openRoute(f, t) {
    Object.assign(S.search, { from: f, to: t, days: "all", results: null, key: null });
    go("search");
    runSearch(0);
  }

  SCREENS.home = () => {
    if (launchMode()) return SCREENS.boardHome();
    if (isDriver()) return SCREENS.driverHome();
    setHeader();
    const b = S.boot;
    const name = acc().name ? acc().name.first : b.me.name;
    const actions = {
      rides: () => go("search"), parcels: () => go("parcels"), drive: startCreate, my: () => go("my"),
      reviews: () => go("reviews"), profile: () => go("profile"), bot: () => openBot(""), board: () => go("board"),
    };
    const pages = [[
      { k: "rides", wide: true, label: T("app.tile.rides"), sub: T("app.week", { n: b.stats.trips }) },
      { k: "parcels", label: T("app.tile.parcels") },
      { k: "drive", label: T("app.tile.drive") },
      { k: "board", wide: true, label: T("app.tile.board"), sub: boardTotal() },
      { k: "my", label: T("app.tile.short_my") },
      { k: "reviews", label: T("app.tile.reviews"), badge: b.to_review ? String(b.to_review) : "" },
    ], [{ k: "profile", label: T("app.tile.profile") }, { k: "bot", label: T("app.tile.bot") }, ...SOON()]];
    const ads = b.board.latest.slice(0, 2).map(feedListing);
    const feed = [reviewCard(), ...b.upcoming.slice(0, 2).map((tr) => feedTrip(tr, `data-trip="${tr.id}"`)),
      ...ads, feedPromo("board", "board", T("app.bd.promo_t"), T("app.bd.promo_s")),
      ...b.upcoming.slice(2).map((tr) => feedTrip(tr, `data-trip="${tr.id}"`)),
      feedPromo("parcels", "parcels", T("app.promo.parcel_t"), T("app.promo.parcel_s")),
      feedPromo("drive", "drive", T("app.promo.driver_t"), T("app.promo.driver_s"))].filter(Boolean);
    $view.innerHTML = `<div class="screen home">${topbar()}
      <div class="meta">${esc(b.greeting)}${name ? `, ${esc(name)}` : ""}</div>
      <h1 class="headline">${esc(T("app.h.where"))}</h1>
      <div class="quick">${recentRoutes().map(([f, t]) => `<button class="qchip press" data-q="${f}:${t}">${PIN}${esc(place(f))} → ${esc(place(t))}</button>`).join("")}</div>
      ${tiles(pages)}
      <div class="feed">${feed.join("")}</div>
    </div>
    <button class="fab press" id="fab">${ICON.search.replace('width="20" height="20"', 'width="24" height="24"')}<span>${esc(T("app.h.where"))}</span></button>`;
    $view.querySelectorAll("[data-q]").forEach((el) => { el.onclick = () => { haptic("light"); const [f, t] = el.dataset.q.split(":"); openRoute(f, t); }; });
    document.getElementById("fab").onclick = () => { haptic("light"); go("search"); };
    bindHome(actions);
    bindTrips($view);
    bindListings($view);
  };

  SCREENS.driverHome = async () => {
    setHeader();
    const b = S.boot;
    const actions = {
      create: startCreate, parcels: () => go("parcels"), my: () => { S.myTab = "t"; go("my"); }, find: () => go("search"),
      reviews: () => go("reviews"), profile: () => go("profile"), bot: () => openBot(""), board: () => go("board"),
    };
    const pages = [[
      { k: "create", wide: true, label: T("app.tile.create") },
      { k: "my", label: T("app.tile.short_my") },
      { k: "parcels", label: T("app.tile.parcels") },
      { k: "board", wide: true, label: T("app.tile.board"), sub: boardTotal() },
      { k: "find", label: T("app.tile.short_find") },
      { k: "reviews", label: T("app.tile.reviews"), badge: b.to_review ? String(b.to_review) : "" },
    ], [{ k: "profile", label: T("app.tile.profile") }, { k: "bot", label: T("app.tile.bot") }, ...SOON()]];
    const name = acc().name ? acc().name.first : b.me.name;
    $view.innerHTML = `<div class="screen home">${topbar()}
      <div class="meta">${esc(b.greeting)}${name ? `, ${esc(name)}` : ""}<span class="pill drv">${esc(T("app.role.driver"))}</span></div>
      <h1 class="headline">${esc(T("app.h.driver"))}</h1>
      <div class="quick one" id="dstats"><span class="qchip">${esc(T("app.driver.upcoming"))} <b>·</b></span><span class="qchip">${esc(T("app.driver.pending"))} <b>·</b></span></div>
      ${tiles(pages)}
      <div class="feed" id="dfeed">${reviewCard()}<div class="skeleton" style="margin:0 0 10px"></div></div>
    </div>
    <button class="fab press" id="fab">${ICON.plus}<span>${esc(T("app.tile.create"))}</span></button>`;
    document.getElementById("fab").onclick = startCreate;
    bindHome(actions);
    let data;
    try { data = await api("/api/my"); } catch (e) { document.getElementById("dfeed").innerHTML = `<div class="empty">${esc(errorText(e))}</div>`; return; }
    if (S.stack.length || !document.getElementById("dfeed")) return;
    const pending = data.trips.reduce((n, x) => n + x.pending, 0);
    document.getElementById("dstats").innerHTML = `<span class="qchip"><b>${data.trips.length}</b> ${esc(T("app.driver.upcoming"))}</span>
      <span class="qchip ${pending ? "hot" : ""}"><b>${pending}</b> ${esc(T("app.driver.pending"))}</span>`;
    const cards = data.trips.map((x) => feedTrip({ ...x.trip, seats_text: T("app.my.pending", { n: x.pending }) }, `data-manage="${x.trip.id}"`));
    document.getElementById("dfeed").innerHTML = [reviewCard(), ...cards,
      cards.length ? "" : feedPromo("create", "create", T("app.tile.create"), T("app.driver.no_trips")),
      ...b.board.latest.slice(0, 2).map(feedListing)].join("");
    const rv = document.getElementById("rvb");
    if (rv) rv.onclick = () => { haptic("light"); go("reviews"); };
    $view.querySelectorAll("[data-promo]").forEach((el) => { el.onclick = startCreate; });
    bindListings($view);
    $view.querySelectorAll("[data-manage]").forEach((el) => { el.onclick = () => { haptic("light"); go("manage", { id: +el.dataset.manage }); }; });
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
    setHeader(bgColor());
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
    document.getElementById("create").onclick = startCreate;
    $view.querySelectorAll("[data-d]").forEach((el) => { el.onclick = () => { s.days = el.dataset.d; haptic("light"); SCREENS.search(); }; });
    document.getElementById("find").onclick = () => runSearch(0);
    if (s.results) showResults();
  };

  async function runSearch(offset) {
    const s = S.search;
    if (!s.from || !s.to) return toast(T("app.choose_route"));
    rememberRoute(s.from, s.to);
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
    const alertBtn = `<button class="linkbtn press" id="alert">${ICON.bell}${esc(T("app.al.btn"))}</button>`;
    if (!s.results.length) {
      $res.innerHTML = `<div class="empty"><div class="ic">${ICON.car}</div>${esc(T("app.empty"))}</div>${alertBtn}`;
    } else {
      $res.innerHTML = s.results.map(tripCard).join("") + (s.more ? `<button class="linkbtn press" id="more">${esc(T("app.more"))}</button>` : "") + alertBtn;
      bindTrips($res);
    }
    const more = document.getElementById("more");
    if (more) more.onclick = () => runSearch(s.results.length);
    document.getElementById("alert").onclick = () => alertSheet(s.from, s.to);
  }

  // «Сообщить, когда появится»: одна дата — одно сообщение в бот.
  function alertSheet(from, to) {
    const now = serverNow();
    const day = (i) => { const d = new Date(now); d.setDate(d.getDate() + i); return isoDate(d); };
    const max = day(60);
    let date = day(1);
    const draw = () => sheet(`<h3>${esc(T("app.al.title"))}</h3>
      <p class="muted small" style="margin:0 0 12px">${esc(T("app.al.sub", { frm: place(from), to: place(to) }))}</p>
      <div class="chips wrap" style="padding:0">${[0, 1, 2].map((i) => `<button class="chip press ${date === day(i) ? "on" : ""}" data-ad="${day(i)}">${esc(T(i === 0 ? "app.day.0" : i === 1 ? "app.day.1" : "app.new.after_tomorrow"))}</button>`).join("")}
        <label class="chip press ${[0, 1, 2].some((i) => day(i) === date) ? "" : "on"}" style="position:relative">${esc([0, 1, 2].some((i) => day(i) === date) ? T("app.new.other_date") : date.split("-").reverse().slice(0, 2).join("."))}
          <input type="date" id="ad" min="${day(0)}" max="${max}" value="${date}" class="overlay-input"></label></div>
      <button class="btn press" id="asave" style="margin-top:14px">${esc(T("app.al.save"))}</button>`, (panel) => {
      panel.querySelectorAll("[data-ad]").forEach((el) => { el.onclick = () => { date = el.dataset.ad; haptic("light"); draw(); }; });
      panel.querySelector("#ad").onchange = (e) => { if (e.target.value) { date = e.target.value; draw(); } };
      const $b = panel.querySelector("#asave");
      $b.onclick = async () => {
        $b.disabled = true;
        try {
          await api("/api/alerts", { method: "POST", body: { from, to, date } });
          haptic("ok"); closeSheet(); toast(T("app.al.saved"));
        } catch (e) { $b.disabled = false; toast(errorText(e)); }
      };
    });
    draw();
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
        <div class="tripdate"><span class="pill">${ICON.cal}${esc(tr.day)}, ${esc(tr.time)}</span>${tr.hours ? `<span class="pill">${ICON.clock}${esc(T("app.trip.duration", { h: tr.hours }))}</span>` : ""}</div>
      </section>`;
    const info = `<div class="grid2">
        <div class="info"><div class="k">${esc(T("app.trip.free"))}</div><div class="v">${esc(tr.seats_text)}</div></div>
        <div class="info"><div class="k">${esc(T("app.trip.price"))}</div><div class="v">${esc(tr.price_text)}</div></div>
      </div>
      <div class="card" style="margin-top:10px">
        <div class="driver"><div class="ava">${esc((tr.driver.name || "?").slice(0, 1).toUpperCase())}</div>
          <div><div style="font-weight:750;font-size:17px">${esc(tr.driver.name)}${tr.driver.verified ? ` <span class="verified">${ICON.shield}</span>` : ""}</div>
          <div class="muted small">${esc([tr.driver.badge, tr.driver.experience].filter(Boolean).join(" · "))}</div>
          <div style="margin-top:6px">${ratingPill(tr.driver.rating)}${tr.driver.rating.no_show ? ` <span class="pill closed">${esc(T("app.rt.no_show", { n: tr.driver.rating.no_show }))}</span>` : ""}</div></div></div>
        ${tr.driver.reviews.length ? `<div class="reviews">${tr.driver.reviews.map((r) => `<div class="review"><span class="stars">${"★".repeat(r.stars)}<i>${"★".repeat(5 - r.stars)}</i></span>${esc(r.text)}</div>`).join("")}</div>` : ""}
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <div class="note" style="color:var(--text)">${ICON.car}<span><span class="muted small">${esc(T("app.trip.car"))}</span><br><b>${esc(tr.car)}</b></span></div>
        <div class="note" style="margin-top:12px;color:var(--text)">${ICON.box}<span>${esc(T(tr.parcels ? "app.trip.parcels_yes" : "app.trip.parcels_no"))}</span></div>
      </div>`;

    let bottom = "";
    if (tr.own) {
      bottom = `<div class="card note">${ICON.car}<span>${esc(T("app.trip.own"))}</span></div>
        <div class="pad"><button class="btn press" id="manage">${esc(T("app.trip.manage"))}</button></div>`;
    } else if (tr.booking) {
      const bk = tr.booking;
      bottom = `<div class="card">
          <div class="status"><b>${esc(T("app.my_booking"))} · ${bk.seats}</b><span class="pill ${bk.status === "confirmed" ? "open" : "hard"}">${esc(T(`bk.status.${bk.status}`))}</span></div>
          ${bk.plate ? `<div class="platebox"><span class="muted small">${esc(T("app.plate"))}</span><b>${esc(bk.plate)}</b></div>` : ""}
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
    const $manage = document.getElementById("manage");
    if ($manage) $manage.onclick = () => { S.stack[S.stack.length - 1] = { screen: "manage", params: { id } }; render(); };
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

  SCREENS.parcels = () => {
    setHeader(bgColor());
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.svc.parcels"))}</h1></div>
      <div class="empty" style="padding-top:40px"><div class="ic">${ICON.box}</div><p>${esc(T("app.parcels_text"))}</p></div>
      <div class="pad"><button class="btn press" id="ob">${esc(T("app.open_bot"))}</button></div></div>`;
    document.getElementById("ob").onclick = () => openBot("parcels");
  };

  SCREENS.my = async () => {
    setHeader(bgColor());
    loading(2);
    const rides = !launchMode();
    let data = { bookings: [], trips: [] }, alerts = { items: [] }, ads, favs;
    try {
      [ads, favs] = await Promise.all([api("/api/my/listings"), api("/api/favorites")]);
      if (rides) [data, alerts] = await Promise.all([api("/api/my"), api("/api/alerts")]);
    } catch (e) { return failed(e, SCREENS.my); }
    if (!isTop("my")) return; // пока грузили, пользователь ушёл
    const showTrips = rides && (isDriver() || data.trips.length > 0);
    const tabs = (rides ? ["b"] : []).concat(showTrips ? ["t"] : [], ["l", "a", "f"]);
    const tab = tabs.includes(S.myTab) ? S.myTab : !rides ? "l" : (isDriver() ? "t" : "b");
    let body;
    if (tab === "f") {
      body = favs.items.length ? `<div class="bgrid">${favs.items.map(lcard).join("")}</div>`
        : `<div class="empty"><div class="ic">${ICON.heart}</div>${esc(T("app.bd.fav_empty"))}</div>`;
    } else if (tab === "l" || tab === "a") {
      const arch = tab === "a";
      const items = ads.items.filter((x) => !!x.archived === arch || (arch && x.status === "removed" && !x.archived));
      const list = arch ? items : items.filter((x) => x.status !== "removed");
      body = list.length ? `<div class="card list mylist">${list.map((x) => `<button class="row press" data-listing="${x.id}" style="width:100%;text-align:left">
          <span class="mthumb" style="background:${catBg(x.cat)}">${x.photo ? `<img src="${esc(x.photo)}" alt="">` : catArt(x.cat)}</span>
          <span class="grow"><span class="ttl">${esc(x.title)}</span><br><span class="muted small">${esc(x.price_text)}</span>
            ${x.status === "active" && !x.archived ? `<br>${viewsLine(x)}` : ""}</span>
          <span class="pill ${statusPill(x.status)}">${esc(x.status === "active" ? T("app.bd.days_left", { n: x.days_left }) : T(`app.bd.st.${x.status}`))}</span></button>`).join("")}</div>`
        : `<div class="empty"><div class="ic">${arch ? ICON.archive : ICON.list}</div>${esc(T(arch ? "app.bd.archive_empty" : "app.bd.mine_empty"))}</div>`;
      if (arch && list.length) body = `<p class="muted small" style="margin:0 16px 10px">${esc(T("app.bd.archive_hint"))}</p>` + body;
      if (!arch) body += `<div class="pad"><button class="btn ghost press" id="newad">${ICON.plus}${esc(T("app.bd.add"))}</button></div>`;
    } else if (tab === "b") {
      body = data.bookings.length ? data.bookings.map((b) => `<div class="card">
          <button class="trip press" data-trip="${b.trip.id}" style="width:100%;text-align:left">
            <div class="route">${esc(place(b.trip.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(b.trip.to))}</div>
            <div class="meta"><div class="when">${esc(b.trip.day)}, ${esc(b.trip.time)} <span>· ${esc(T("app.seats"))}: ${b.seats}</span></div></div></button>
          <div class="status" style="margin-top:12px"><span class="pill ${b.status === "confirmed" ? "open" : "hard"}">${esc(T(`bk.status.${b.status}`))}</span>
            <button class="small press" style="color:var(--red);font-weight:650" data-cancel="${b.id}">${esc(T("app.cancel_booking"))}</button></div>
          ${b.phone ? `<a class="phone press" href="tel:${esc(b.phone)}">${ICON.phone}${esc(b.phone)}</a>` : ""}
        </div>`).join("") : `<div class="empty"><div class="ic">${ICON.my}</div>${esc(T("app.my.empty_bookings"))}</div>`;
    } else {
      body = data.trips.length ? data.trips.map((x) => `<div class="card press" data-manage="${x.trip.id}">
          <div class="trip"><div class="route">${esc(place(x.trip.from))}<span class="arrow">${ICON.arrow}</span>${esc(place(x.trip.to))}</div>
          <div class="meta"><div class="when">${esc(x.trip.day)}, ${esc(x.trip.time)}</div><div class="price">${esc(x.trip.price_text)}</div></div>
          <div class="tags"><span class="pill ${x.pending ? "hard" : "none"}">${esc(T("app.my.pending", { n: x.pending }))}</span>
            <span class="pill brand">${esc(T("app.my.confirmed", { n: x.confirmed }))}</span></div></div></div>`).join("")
        : `<div class="empty"><div class="ic">${ICON.car}</div>${esc(T("app.my.empty_trips"))}</div>`;
      body += `<div class="pad"><button class="btn ghost press" id="create">${ICON.plus}${esc(T("app.create_trip"))}</button></div>`;
    }
    if (tab === "b" && alerts.items.length) {
      body += `<h2>${esc(T("app.al.list"))}</h2><div class="card list" style="padding-top:2px;padding-bottom:2px">${alerts.items.map((a) => `<div class="row">
          <span class="grow"><span class="ttl">${esc(place(a.from))} → ${esc(place(a.to))}</span><br><span class="muted small">${esc(a.day)}</span></span>
          <button class="mini no press" data-unalert="${a.id}" aria-label="delete">${ICON.x}</button></div>`).join("")}</div>`;
    }
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.tab.my"))}</h1></div>
      <div class="seg-ctl" style="grid-template-columns:repeat(${tabs.length},1fr)">${tabs.map((k) => `<button data-mt="${k}" class="${tab === k ? "on" : ""}">${esc(T({ b: "app.my.bookings", t: "app.my.trips", l: "app.bd.mine", a: "app.bd.archive", f: "app.bd.favs" }[k]))}</button>`).join("")}</div>${body}</div>`;
    $view.querySelectorAll("[data-mt]").forEach((el) => { el.onclick = () => { S.myTab = el.dataset.mt; haptic("light"); SCREENS.my(); }; });
    $view.querySelectorAll("[data-cancel]").forEach((el) => { el.onclick = () => cancelBooking(+el.dataset.cancel, SCREENS.my); });
    $view.querySelectorAll("[data-unalert]").forEach((el) => {
      el.onclick = async () => {
        try { await api(`/api/alerts/${el.dataset.unalert}`, { method: "DELETE" }); haptic("ok"); toast(T("app.al.deleted")); SCREENS.my(); } catch (e) { toast(errorText(e)); }
      };
    });
    $view.querySelectorAll("[data-manage]").forEach((el) => { el.onclick = () => { haptic("light"); go("manage", { id: +el.dataset.manage }); }; });
    const create = document.getElementById("create");
    if (create) create.onclick = startCreate;
    const newad = document.getElementById("newad");
    if (newad) newad.onclick = startListing;
    bindTrips($view);
    bindListings($view);
  };

  // ---------- регистрация ----------
  SCREENS.welcome = () => {
    setHeader("#0B1524");
    const langs = [["ru", "Русский"], ["tg", "Тоҷикӣ"]];
    $view.innerHTML = `<div class="screen welcome">
      <section class="hero welcome-hero">
        <svg class="mtn" viewBox="0 0 390 70" preserveAspectRatio="none"><path d="M0 70V44l60-26 40 16 60-30 46 26 40-14 54 22 40-12 50 18v26z" fill="#0F1C2E"/><path d="M0 70V58l80-12 70 10 80-14 90 14 70-8v22z" fill="#122237"/></svg>
        <div class="brandrow" style="justify-content:space-between"><span style="display:flex;align-items:center;gap:10px"><div class="logo">${LOGO}</div><b>pamir go</b></span>
          <span class="langs">${langs.map(([k, n]) => `<button data-lang="${k}" class="${S.boot.me.lang === k ? "on" : ""}">${n}</button>`).join("")}</span></div>
        <div class="hello" style="margin-top:34px">${esc(T("app.welcome.title"))}</div>
        <p class="welcome-sub">${esc(T("app.welcome.sub"))}</p>
      </section>
      <h2>${esc(T("app.welcome.who"))}</h2>
      <button class="card role press" data-role="passenger"><span class="ric">${ICON.seat}</span>
        <span class="grow"><b>${esc(T("app.role.passenger"))}</b><span class="muted">${esc(T("app.role.passenger_sub"))}</span></span><span class="chev">${ICON.chev}</span></button>
      <button class="card role press" data-role="driver"><span class="ric">${ICON.steer}</span>
        <span class="grow"><b>${esc(T("app.role.driver"))}</b><span class="muted">${esc(T("app.role.driver_sub"))}</span></span><span class="chev">${ICON.chev}</span></button>
      <button class="linkbtn press" id="browse">${ICON.list}${esc(T("app.bd.browse"))}</button>
      <p class="muted small" style="text-align:center;padding:4px 24px">${esc(T("app.welcome.note"))}</p>
    </div>`;
    document.getElementById("browse").onclick = () => { haptic("light"); go("board"); };
    $view.querySelectorAll("[data-lang]").forEach((el) => { el.onclick = () => setLang(el.dataset.lang); });
    $view.querySelectorAll("[data-role]").forEach((el) => { el.onclick = () => chooseRole(el.dataset.role); });
  };

  async function setLang(lang) {
    if (lang === S.boot.me.lang) return;
    haptic("light");
    try { await api("/api/settings", { method: "POST", body: { lang } }); await reloadBoot(); render(); } catch (e) { toast(errorText(e)); }
  }

  // Регистрация: номер → имя и фамилия → (водителю) машина. Роль сервер включает только после всех
  // шагов. Пока они не пройдены, «Назад» ведёт на прошлый шаг и туда, откуда начали, а не на главную.
  async function setRole(role) {
    S.boot.account = (await api("/api/register", { method: "POST", body: { role } })).account;
  }

  const REG_STEPS = { passenger: ["regPhone", "regName"], driver: ["regPhone", "regName", "regCar"] };

  async function chooseRole(role, then) {
    haptic("light");
    S.afterOnboarding = then || null;
    S.pendingRole = role;
    if (!(role === "driver" ? driverReady() : personReady())) { S.stack = []; return nextStep(); }
    try { await setRole(role); finishOnboarding(); } catch (e) { toast(errorText(e)); }
  }

  // Следующий незаполненный шаг. Готовые шаги пропускаем.
  async function nextStep() {
    const role = S.pendingRole || acc().role || "passenger";
    const a = acc();
    if (!a.phone_verified) return go("regPhone");
    if (!a.name) return go("regName");
    if (role === "driver" && !a.driver) return go("regCar");
    try { await setRole(role); finishOnboarding(); } catch (e) { toast(errorText(e)); }
  }

  function finishOnboarding() {
    S.pendingRole = null;
    const then = S.afterOnboarding;
    S.afterOnboarding = null;
    S.stack = [];
    if (then === "profile") { S.stack = [{ screen: "profile" }]; return render(); }
    if (then === "newTrip" && isDriver()) return go("newTrip");
    if (then && then.screen) { S.stack = [{ screen: "board" }, { screen: then.screen, params: then.params }]; return render(); }
    render();
  }

  function steps(screen) {
    const list = REG_STEPS[S.pendingRole || "passenger"];
    const n = list.indexOf(screen) + 1;
    return `<div class="steps">${list.map((_, i) => `<span class="${i < n ? "on" : ""}"></span>`).join("")}</div>
      <div class="muted small" style="padding:0 16px">${esc(T("app.step", { n, total: list.length }))}</div>`;
  }

  SCREENS.regPhone = () => {
    setHeader(bgColor());
    const a = acc();
    $view.innerHTML = `<div class="screen">${steps("regPhone")}
      <div class="top-title"><h1>${esc(T("app.phone.title"))}</h1><p>${esc(T("app.phone.sub"))}</p></div>
      <div class="empty" style="padding-top:28px"><div class="ic big">${ICON.phone}</div>
        ${a.phone_verified ? `<div class="pill open" style="font-size:16px">${ICON.check}${esc(a.phone)}</div>` : ""}</div>
      <div class="pad" id="phwrap">${a.phone_verified
        ? `<button class="btn press" id="next">${esc(T("app.continue"))}</button>`
        : `<button class="btn press" id="ph">${ICON.phone}${esc(T("app.phone.btn"))}</button>`}</div>
    </div>`;
    const next = document.getElementById("next");
    if (next) next.onclick = nextStep;
    const ph = document.getElementById("ph");
    if (ph) ph.onclick = requestPhone;
  };

  function requestPhone() {
    if (!tg || !tg.requestContact) return toast(T("app.phone.fail"));
    tg.requestContact(async (shared, res) => {
      if (!shared) return;
      const $w = document.getElementById("phwrap");
      if ($w) $w.innerHTML = `<button class="btn" disabled>${esc(T("app.phone.wait"))}</button>`;
      let ok = false;
      if (res && res.response) {  // подписанный Telegram ответ — проверяем на сервере сразу
        try { S.boot.account = (await api("/api/phone", { method: "POST", body: { response: res.response } })).account; ok = true; } catch (e) { /* ниже — запасной путь */ }
      }
      for (let i = 0; !ok && i < 10; i++) {  // старые клиенты: номер приходит боту, ждём его
        await sleep(1500);
        try { const a = (await api("/api/account")).account; if (a.phone_verified) { S.boot.account = a; ok = true; } } catch (e) { /* сеть */ }
      }
      if (!ok) { toast(T("app.phone.fail")); return render(); }
      haptic("ok"); toast(T("app.phone.ok"));
      const top = S.stack[S.stack.length - 1];
      if (top && top.screen === "regPhone") nextStep(); else render();
    });
  }

  // Имя и фамилия: при регистрации — шаг, из профиля — правка ({ edit: true }).
  SCREENS.regName = (params) => {
    setHeader(bgColor());
    const edit = params && params.edit;
    const n = acc().name || {};
    const tgName = (S.boot.me.full_name || "").split(" ");
    $view.innerHTML = `<div class="screen">${edit ? "" : steps("regName")}
      <div class="top-title"><h1>${esc(T("app.name.title"))}</h1><p>${esc(T("app.name.sub"))}</p></div>
      <div class="form">
        <label>${esc(T("app.name.first"))}<input id="first" maxlength="32" autocomplete="given-name" placeholder="${esc(T("app.name.first_ph"))}" value="${esc(n.first || tgName[0] || "")}"></label>
        <label>${esc(T("app.name.last"))}<input id="last" maxlength="32" autocomplete="family-name" placeholder="${esc(T("app.name.last_ph"))}" value="${esc(n.last || tgName.slice(1).join(" ") || "")}"></label>
      </div>
      <div class="pad" style="margin-top:20px"><button class="btn press" id="save">${esc(T(edit ? "app.car.save" : "app.continue"))}</button></div>
    </div>`;
    const $save = document.getElementById("save");
    $save.onclick = async () => {
      $save.disabled = true;
      try {
        const r = await api("/api/name", { method: "PUT", body: {
          first: document.getElementById("first").value, last: document.getElementById("last").value } });
        S.boot.account = r.account;
        haptic("ok");
        if (edit) { toast(T("app.name.saved")); return back(); }
        nextStep();
      } catch (e) { $save.disabled = false; toast(errorText(e)); }
    };
  };

  const COLORS = ["white", "black", "silver", "grey", "blue", "red", "green"];

  SCREENS.regCar = () => {
    setHeader(bgColor());
    const d = acc().driver || {};
    const year = +S.boot.today.slice(0, 4);
    const colorKeys = COLORS.map((c) => T(`app.color.${c}`));
    let color = d.car_color || "";
    let seats = d.seats || 3;
    const custom = color && !colorKeys.includes(color);
    const editing = isDriver() && !!acc().driver;
    $view.innerHTML = `<div class="screen">${editing ? "" : steps("regCar")}
      <div class="top-title"><h1>${esc(T("app.car.title"))}</h1><p>${esc(T("app.car.sub"))}</p></div>
      <div class="form">
        <label>${esc(T("app.car.model"))}<input id="model" maxlength="48" autocomplete="off" placeholder="${esc(T("app.car.model_ph"))}" value="${esc(d.car_model || "")}"></label>
        <div class="flabel">${esc(T("app.car.color"))}</div>
        <div class="chips wrap">${colorKeys.map((c) => `<button class="chip press ${c === color ? "on" : ""}" data-color="${esc(c)}">${esc(c)}</button>`).join("")}
          <button class="chip press ${custom ? "on" : ""}" data-color="">${esc(T("app.car.color_other"))}</button></div>
        <input id="color" maxlength="24" placeholder="${esc(T("app.car.color_other"))}" value="${custom ? esc(color) : ""}" ${custom ? "" : "hidden"}>
        <label>${esc(T("app.car.plate"))}<input id="plate" maxlength="16" autocomplete="off" autocapitalize="characters" placeholder="${esc(T("app.car.plate_ph"))}" value="${esc(d.plate || "")}"></label>
        <div class="row2"><div class="flabel" style="margin:0">${esc(T("app.car.seats"))}</div>
          <div class="ctl stepper"><button id="sm">−</button><span class="n" id="sn">${seats}</span><button id="sp">+</button></div></div>
        <label>${esc(T("app.car.since"))}<select id="year">${Array.from({ length: 50 }, (_, i) => year - i).map((y) => `<option ${y === (d.license_year || year - 5) ? "selected" : ""}>${y}</option>`).join("")}</select></label>
      </div>
      <div class="pad" style="margin-top:20px"><button class="btn press" id="save">${esc(T(editing ? "app.car.save" : "app.continue"))}</button></div>
    </div>`;
    const $color = document.getElementById("color");
    $view.querySelectorAll("[data-color]").forEach((el) => {
      el.onclick = () => {
        $view.querySelectorAll("[data-color]").forEach((x) => x.classList.remove("on"));
        el.classList.add("on"); haptic("light");
        color = el.dataset.color;
        $color.hidden = !!color;
        if (!color) $color.focus();
      };
    });
    const upd = () => { document.getElementById("sn").textContent = seats; };
    document.getElementById("sm").onclick = () => { if (seats > 1) { seats--; haptic("light"); upd(); } };
    document.getElementById("sp").onclick = () => { if (seats < S.boot.max_seats) { seats++; haptic("light"); upd(); } };
    const $save = document.getElementById("save");
    $save.onclick = async () => {
      $save.disabled = true;
      try {
        const r = await api("/api/driver", { method: "PUT", body: {
          car_model: document.getElementById("model").value, car_color: color || $color.value,
          plate: document.getElementById("plate").value, seats, license_year: +document.getElementById("year").value } });
        S.boot.account = r.account;
        haptic("ok"); toast(T("app.car.saved"));
        if (editing) { S.stack = [{ screen: "profile" }]; return render(); }
        nextStep();
      } catch (e) { $save.disabled = false; toast(errorText(e)); }
    };
  };

  // ---------- профиль ----------
  SCREENS.profile = () => {
    setHeader(bgColor());
    const a = acc(), me = S.boot.me, d = a.driver;
    const fullName = a.name ? `${a.name.first} ${a.name.last}` : me.full_name;
    const rt = (role) => { const r = a.rating[role]; return `<div class="row"><span class="grow ttl">${esc(T(role === "driver" ? "app.rv.driver" : "app.rv.passenger"))}</span>
      ${ratingPill(r)}${r.no_show ? `<span class="pill closed" style="margin-left:6px">${esc(T("app.rt.no_show", { n: r.no_show }))}</span>` : ""}</div>`; };
    const seg = (items, cur, attr) => `<div class="seg-ctl" style="margin:0">${items.map(([k, n]) => `<button ${attr}="${k}" class="${cur === k ? "on" : ""}">${esc(n)}</button>`).join("")}</div>`;
    $view.innerHTML = `<div class="screen">
      <div class="profile-head"><div class="ava xl">${esc((fullName || "?").slice(0, 1).toUpperCase())}</div>
        <div><div class="pname">${esc(fullName)}</div>
        ${a.phone_verified ? `<div class="verified-row">${ICON.shield}${esc(a.phone)} · ${esc(T("app.profile.verified"))}</div>`
          : `<button class="linkbtn" id="verify" style="padding:4px 0;justify-content:flex-start">${ICON.phone}${esc(T("app.phone.btn"))}</button>`}
        <button class="linkbtn press" id="editname" style="padding:4px 0;justify-content:flex-start">${esc(T("app.profile.edit_name"))}</button></div></div>
      ${launchMode() ? `<div class="card list" style="padding-top:6px;padding-bottom:6px;margin-top:16px">
        <button class="row press" id="pmy"><span class="rico">${ICON.list}</span><span class="grow ttl">${esc(T("app.bd.mine"))}</span><span class="chev">${ICON.chev}</span></button>
        <button class="row press" id="pfav"><span class="rico">${ICON.heart}</span><span class="grow ttl">${esc(T("app.bd.favs"))}</span><span class="chev">${ICON.chev}</span></button>
        ${isMod() ? `<button class="row press" id="pmod"><span class="rico">${ICON.shield}</span><span class="grow ttl">${esc(T("app.mod.title"))}</span><span class="chev">${ICON.chev}</span></button>` : ""}</div>` : `
      <div class="label">${esc(T("app.rt.mine"))}</div>
      <div class="card list" style="padding-top:6px;padding-bottom:6px">${rt("passenger")}${a.driver ? rt("driver") : ""}</div>
      ${isMod() ? `<div class="pad" style="margin-top:12px"><button class="btn ghost press" id="pmod">${ICON.shield}${esc(T("app.mod.title"))}</button></div>` : ""}
      <div class="label">${esc(T("app.profile.mode"))}</div>
      <div class="pad">${seg([["passenger", T("app.role.passenger")], ["driver", T("app.role.driver")]], a.role, "data-role")}</div>`}
      ${a.role === "driver" && !launchMode() ? `<div class="label">${esc(T("app.profile.car"))}</div>
        ${d ? `<div class="card"><div class="driver"><div class="ava">${ICON.car}</div><div class="grow"><b>${esc(d.car_model)}, ${esc(d.car_color)}</b>
            <div class="muted small">${esc(d.plate)} · ${esc(T("app.seats"))}: ${d.seats} · ${esc(T("app.since_year", { y: d.license_year }))}</div></div></div>
            <button class="linkbtn press" id="editcar" style="padding-bottom:0">${esc(T("app.profile.edit"))}</button></div>`
          : `<div class="card note">${ICON.car}<span>${esc(T("app.profile.no_car"))}</span></div><div class="pad"><button class="btn press" id="editcar">${esc(T("app.continue"))}</button></div>`}` : ""}
      <div class="label">${esc(T("app.profile.settings"))}</div>
      <div class="card list" style="padding-top:6px;padding-bottom:6px">
        <div class="row"><span class="grow ttl">${esc(T("app.profile.lang"))}</span>${seg([["ru", "Русский"], ["tg", "Тоҷикӣ"]], me.lang, "data-lang")}</div>
        <div class="row"><span class="grow ttl">${esc(T("app.profile.currency"))}</span>${seg([["TJS", T("cur.TJS")], ["RUB", T("cur.RUB")]], me.currency, "data-cur")}</div>
        <button class="row press" id="bot"><span class="grow ttl">${esc(T("app.profile.bot"))}</span><span class="muted">@${esc(S.boot.bot)}</span><span class="chev">${ICON.chev}</span></button>
      </div>
    </div>`;
    const v = document.getElementById("verify");
    if (v) v.onclick = requestPhone;
    document.getElementById("editname").onclick = () => go("regName", { edit: true });
    const ec = document.getElementById("editcar");
    if (ec) ec.onclick = () => go("regCar");
    const link = (elId, fn) => { const el = document.getElementById(elId); if (el) el.onclick = () => { haptic("light"); fn(); }; };
    link("pmy", () => { S.myTab = "l"; go("my"); });
    link("pfav", () => { S.myTab = "f"; go("my"); });
    link("pmod", () => go("mod"));
    document.getElementById("bot").onclick = () => openBot("");
    $view.querySelectorAll("[data-lang]").forEach((el) => { el.onclick = () => setLang(el.dataset.lang); });
    $view.querySelectorAll("[data-cur]").forEach((el) => {
      el.onclick = async () => {
        haptic("light");
        try { await api("/api/settings", { method: "POST", body: { currency: el.dataset.cur } }); S.boot.me.currency = el.dataset.cur; SCREENS.profile(); } catch (e) { toast(errorText(e)); }
      };
    });
    $view.querySelectorAll("[data-role]").forEach((el) => {
      el.onclick = async () => {
        const role = el.dataset.role;
        if (role === a.role) return;
        await chooseRole(role, "profile");
      };
    });
  };

  // ---------- водитель ----------
  function startCreate() {
    if (isDriver()) { haptic("light"); return go("newTrip"); }
    chooseRole("driver", "newTrip");
  }

  // ---------- оценки после поездки ----------
  SCREENS.reviews = async () => {
    setHeader(bgColor());
    loading(2);
    let data;
    try { data = await api("/api/reviews"); } catch (e) { return failed(e, SCREENS.reviews); }
    S.boot.to_review = data.items.length;
    const top = S.stack[S.stack.length - 1];
    if (!top || top.screen !== "reviews") return;
    const picks = {};
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.rv.title"))}</h1></div>
      ${data.items.length ? data.items.map((it) => `<div class="card rvcard" data-b="${it.booking_id}">
          <div class="muted small">${esc(T(it.role === "driver" ? "app.rv.driver" : "app.rv.passenger"))} · ${esc(place(it.from))} → ${esc(place(it.to))}, ${esc(it.day)} ${esc(it.time)}</div>
          <div class="pname" style="margin:4px 0 10px">${esc(it.name)}</div>
          <div class="starpick">${[1, 2, 3, 4, 5].map((n) => `<button data-star="${n}" aria-label="${n}">★</button>`).join("")}</div>
          <label class="row2 toggle" style="margin-top:12px"><span class="small">${esc(T(it.role === "driver" ? "app.rv.no_show_driver" : "app.rv.no_show_passenger"))}</span>
            <input type="checkbox" data-ns><span class="switch"></span></label>
          <textarea maxlength="200" rows="2" placeholder="${esc(T("app.rv.text_ph"))}"></textarea>
          <button class="btn press" data-send disabled>${esc(T("app.rv.send"))}</button>
        </div>`).join("") : `<div class="empty" style="padding-top:40px"><div class="ic">★</div>${esc(T("app.rv.empty"))}</div>`}
    </div>`;
    $view.querySelectorAll(".rvcard").forEach((card) => {
      const id = +card.dataset.b;
      const $send = card.querySelector("[data-send]");
      const $ns = card.querySelector("[data-ns]");
      const paint = () => {
        const v = $ns.checked ? 1 : picks[id] || 0;
        card.querySelectorAll("[data-star]").forEach((b) => b.classList.toggle("on", +b.dataset.star <= v));
        card.querySelector(".starpick").classList.toggle("off", $ns.checked);
        $send.disabled = !v;
      };
      card.querySelectorAll("[data-star]").forEach((b) => { b.onclick = () => { if ($ns.checked) return; picks[id] = +b.dataset.star; haptic("light"); paint(); }; });
      $ns.onchange = paint;
      $send.onclick = async () => {
        $send.disabled = true;
        try {
          await api("/api/reviews", { method: "POST", body: { booking_id: id, stars: picks[id] || null, no_show: $ns.checked, text: card.querySelector("textarea").value } });
          haptic("ok"); toast(T("app.rv.thanks"));
          card.remove();
          S.boot.to_review = Math.max(0, S.boot.to_review - 1);
          if (!$view.querySelector(".rvcard")) back();
        } catch (e) { $send.disabled = false; toast(errorText(e)); }
      };
    });
  };

  SCREENS.newTrip = () => {
    setHeader(bgColor());
    const now = serverNow();
    const today = new Date(now); today.setHours(0, 0, 0, 0);
    const iso = isoDate;
    const nowT = hhmm(now);
    if (!S.newTrip) {  // утренний выезд: если 05:00 сегодня уже прошло — по умолчанию завтра
      const tomorrow = new Date(today); tomorrow.setDate(tomorrow.getDate() + 1);
      S.newTrip = { from: null, to: null, date: nowT < "05:00" ? iso(today) : iso(tomorrow), time: "05:00",
        seats: acc().driver.seats, price: "", parcels: true };
    }
    const f = S.newTrip;
    const isToday = f.date === iso(today);
    const past = (t) => isToday && t <= nowT;
    const days = [0, 1, 2].map((i) => { const d = new Date(today); d.setDate(d.getDate() + i); return [iso(d), T(i === 0 ? "app.day.0" : i === 1 ? "app.day.1" : "app.new.after_tomorrow")]; });
    const maxDate = new Date(today); maxDate.setDate(maxDate.getDate() + 60);
    const custom = !days.some(([d]) => d === f.date);
    const times = ["04:00", "05:00", "06:00", "07:00", "08:00", "10:00", "14:00", "18:00"];
    $view.innerHTML = `<div class="screen">
      <div class="top-title"><h1>${esc(T("app.new.title"))}</h1></div>
      <div class="card routebox" style="margin-top:14px">
        <button class="field" id="pf"><span class="mark"></span><span><span class="k">${esc(T("app.from"))}</span>
          <span class="v ${f.from ? "" : "ph"}">${esc(f.from ? place(f.from) : "—")}</span></span></button>
        <button class="field" id="pt"><span class="mark to"></span><span><span class="k">${esc(T("app.to"))}</span>
          <span class="v ${f.to ? "" : "ph"}">${esc(f.to ? place(f.to) : "—")}</span></span></button>
        <button class="swap press" id="sw">${ICON.swap}</button>
      </div>
      <div class="label">${esc(T("app.new.date"))}</div>
      <div class="chips">${days.map(([d, n]) => `<button class="chip press ${f.date === d ? "on" : ""}" data-date="${d}">${esc(n)}</button>`).join("")}
        <label class="chip press ${custom ? "on" : ""}" style="position:relative">${esc(custom ? f.date.split("-").reverse().slice(0, 2).join(".") : T("app.new.other_date"))}
          <input type="date" id="dt" min="${iso(today)}" max="${iso(maxDate)}" value="${f.date}" class="overlay-input"></label></div>
      <div class="label">${esc(T("app.new.time"))}</div>
      <div class="chips">${times.map((t) => `<button class="chip press ${f.time === t ? "on" : ""}" data-time="${t}" ${past(t) ? "disabled" : ""}>${t}</button>`).join("")}
        <label class="chip press ${times.includes(f.time) ? "" : "on"}" style="position:relative">${times.includes(f.time) ? ICON.clock : f.time}
          <input type="time" id="tm" value="${f.time}" class="overlay-input"></label></div>
      <div class="card" style="margin-top:18px">
        <div class="row2"><b>${esc(T("app.trip.free"))}</b><div class="ctl stepper"><button id="sm">−</button><span class="n" id="sn">${f.seats}</span><button id="sp">+</button></div></div>
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <div class="row2"><b>${esc(T("app.new.price"))}</b><span class="price-in"><input id="price" inputmode="numeric" pattern="[0-9]*" placeholder="450" value="${esc(f.price)}"><span class="muted">${esc(T(`cur.${S.boot.me.currency}`))}</span></span></div>
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <label class="row2 toggle"><span><b>${esc(T("app.new.parcels"))}</b><br><span class="muted small">${esc(T("app.new.parcels_sub"))}</span></span>
          <input type="checkbox" id="parcels" ${f.parcels ? "checked" : ""}><span class="switch"></span></label>
      </div>
      <div class="card note">${ICON.car}<span>${esc(acc().driver.car_model)}, ${esc(acc().driver.car_color)} · ${esc(acc().phone)}</span></div>
    </div>
    <div class="bar-bottom"><button class="btn press" id="pub">${esc(T("app.new.publish"))}</button></div>`;
    $view.classList.add("no-tabs");
    const pick = (which) => {
      const other = which === "from" ? f.to : f.from;
      sheet(`<h3>${esc(T(which === "from" ? "app.from" : "app.to"))}</h3>${S.boot.places.map((p) => `<button class="opt ${p === f[which] ? "on" : ""}" data-p="${p}" ${p === other ? "disabled" : ""}>${esc(place(p))}${p === f[which] ? ICON.check : ""}</button>`).join("")}`,
        (panel) => panel.querySelectorAll("[data-p]").forEach((el) => { el.onclick = () => { f[which] = el.dataset.p; closeSheet(); SCREENS.newTrip(); }; }));
    };
    const keep = () => { f.price = document.getElementById("price").value.replace(/\D/g, ""); f.parcels = document.getElementById("parcels").checked; };
    document.getElementById("pf").onclick = () => { keep(); pick("from"); };
    document.getElementById("pt").onclick = () => { keep(); pick("to"); };
    document.getElementById("sw").onclick = () => { keep(); [f.from, f.to] = [f.to, f.from]; SCREENS.newTrip(); };
    $view.querySelectorAll("[data-date]").forEach((el) => { el.onclick = () => { keep(); f.date = el.dataset.date; haptic("light"); SCREENS.newTrip(); }; });
    $view.querySelectorAll("[data-time]").forEach((el) => { el.onclick = () => { keep(); f.time = el.dataset.time; haptic("light"); SCREENS.newTrip(); }; });
    document.getElementById("dt").onchange = (e) => { if (e.target.value) { keep(); f.date = e.target.value; SCREENS.newTrip(); } };
    document.getElementById("tm").onchange = (e) => { if (e.target.value) { keep(); f.time = e.target.value.slice(0, 5); SCREENS.newTrip(); } };
    const upd = () => { document.getElementById("sn").textContent = f.seats; };
    document.getElementById("sm").onclick = () => { if (f.seats > 1) { f.seats--; haptic("light"); upd(); } };
    document.getElementById("sp").onclick = () => { if (f.seats < S.boot.max_seats) { f.seats++; haptic("light"); upd(); } };
    const $pub = document.getElementById("pub");
    $pub.onclick = async () => {
      keep();
      if (!f.from || !f.to) return toast(T("app.choose_route"));
      if (f.date < iso(today) || (f.date === iso(today) && f.time <= hhmm(serverNow()))) return toast(T("app.err.bad_date"));
      if (!f.price) return toast(T("app.err.bad_price"));
      $pub.disabled = true;
      try {
        const r = await api("/api/trips", { method: "POST", body: { ...f, price: +f.price } });
        haptic("ok");
        S.newTrip = null;
        toast(r.parcels_on_route ? `${T("app.new.published")}\n${T("app.new.parcels_hint", { n: r.parcels_on_route })}` : T("app.new.published"));
        S.stack = []; go("manage", { id: r.trip.id });
      } catch (e) { $pub.disabled = false; toast(errorText(e)); }
    };
  };

  SCREENS.manage = async ({ id }) => {
    setHeader("#0B1524");
    loading(2);
    let tr;
    try { tr = await api(`/api/driver/trips/${id}`); } catch (e) { return failed(e, () => SCREENS.manage({ id })); }
    const booked = tr.seats_total - tr.seats_free;
    const rows = tr.bookings.map((b) => `<div class="row"><div class="ava">${esc((b.name || "?").slice(0, 1).toUpperCase())}</div>
        <span class="grow"><span class="ttl">${esc(b.name)}</span> ${ratingPill(b.rating)}${b.rating.no_show ? ` <span class="pill closed">${esc(T("app.rt.no_show", { n: b.rating.no_show }))}</span>` : ""}
          <br><span class="muted small">${esc(T("app.seats"))}: ${b.seats} · ${esc(T(`bk.status.${b.status}`))}</span></span>
        ${b.status === "pending" ? `<span class="acts"><button class="mini ok press" data-acc="${b.id}">${esc(T("app.manage.accept"))}</button><button class="mini no press" data-rej="${b.id}">${ICON.x}</button></span>`
          : `<span class="acts">${b.phone ? `<a class="mini ghost press" href="tel:${esc(b.phone)}">${ICON.phone}</a>` : ""}${b.username ? `<a class="mini ghost press" href="https://t.me/${esc(b.username)}" data-tg="${esc(b.username)}">${ICON.chat}</a>` : ""}</span>`}</div>`).join("");
    $view.innerHTML = `<div class="screen">
      <section class="triphead">
        <div class="tripline">
          <span class="c"></span><span class="p">${esc(place(tr.from))}</span><span class="t">${esc(tr.time)}</span>
          <span class="bar"></span><span></span><span></span>
          <span class="c to"></span><span class="p">${esc(place(tr.to))}</span><span class="t"></span>
        </div>
        <div class="tripdate"><span class="pill">${ICON.cal}${esc(tr.day)}, ${esc(tr.time)}</span><span class="pill">${esc(tr.price_text)}</span></div>
      </section>
      <div class="card" style="margin-top:14px"><div class="row2"><b>${esc(T("app.manage.booked_seats", { n: booked, total: tr.seats_total }))}</b><span class="pill brand">${esc(tr.seats_text)}</span></div>
        <div class="seatbar">${Array.from({ length: tr.seats_total }, (_, i) => `<span class="${i < booked ? "on" : ""}"></span>`).join("")}</div></div>
      <h2>${esc(T("app.manage.requests"))}</h2>
      ${rows ? `<div class="card list" style="padding-top:2px;padding-bottom:2px">${rows}</div>` : `<div class="empty"><div class="ic">${ICON.seat}</div>${esc(T("app.manage.no_requests"))}</div>`}
      <div class="pad" style="margin-top:14px"><button class="btn danger press" id="cancel">${esc(T("app.manage.cancel"))}</button></div>
    </div>`;
    const answer = async (bid, action) => {
      try {
        await api(`/api/driver/bookings/${bid}/${action}`, { method: "POST" });
        haptic("ok"); toast(T(action === "accept" ? "app.manage.accepted" : "app.manage.rejected"));
        SCREENS.manage({ id });
      } catch (e) { toast(errorText(e)); SCREENS.manage({ id }); }
    };
    $view.querySelectorAll("[data-acc]").forEach((el) => { el.onclick = () => answer(el.dataset.acc, "accept"); });
    $view.querySelectorAll("[data-rej]").forEach((el) => { el.onclick = () => answer(el.dataset.rej, "reject"); });
    $view.querySelectorAll("[data-tg]").forEach((el) => {
      el.onclick = (e) => { if (tg && tg.openTelegramLink) { e.preventDefault(); tg.openTelegramLink(`https://t.me/${el.dataset.tg}`); } };
    });
    document.getElementById("cancel").onclick = async () => {
      if (!(await confirmBox(T("app.manage.cancel_confirm")))) return;
      try {
        await api(`/api/driver/trips/${id}/cancel`, { method: "POST" });
        haptic("ok"); toast(T("app.manage.cancelled")); back();
      } catch (e) { toast(errorText(e)); }
    };
  };

  // ---------- доска объявлений ----------
  const CAT_BG = { rent: "#DDF8F3", rent_need: "#E4ECFF", sell: "#FFEEDD", buy: "#FFE6E4", job: "#EEE9FF", service: "#FFF4CC" };
  const CAT_COLOR = { rent: "#0EA696", rent_need: "#3F6BF5", sell: "#F08A1C", buy: "#F04438", job: "#7A5AF8", service: "#D99A06" };
  const CAT_ICON = {
    rent: '<path d="M3 11 12 4l9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
    rent_need: '<circle cx="8" cy="12" r="4"/><path d="M12 12h9v3M18 12v3"/>',
    sell: '<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>',
    buy: '<path d="M3 4h3l2.5 11h10L21 7H7"/><circle cx="10" cy="19.5" r="1.5"/><circle cx="17" cy="19.5" r="1.5"/>',
    job: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
    service: '<path d="M15 4a5 5 0 0 0-4.6 6.9L4 17.3A2 2 0 0 0 6.7 20l6.4-6.4A5 5 0 0 0 20 9l-3 3-3-1-1-3 3-3a5 5 0 0 0-1-1z"/>',
  };
  const catIcon = (c) => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${CAT_ICON[c] || CAT_ICON.sell}</svg>`;
  const catBg = (c) => CAT_BG[c] || "#F2F3F5";
  const catColor = (c) => CAT_COLOR[c] || "#5B6472";
  const catArt = (c) => CAT_ART[c] || CAT_ART.sell;
  const CAT_ART = {
    rent: '<svg viewBox="0 0 64 64"><path d="M10 30 32 12l22 18v22a3 3 0 0 1-3 3H13a3 3 0 0 1-3-3z" fill="#12C2B0"/><path d="M6 31 32 9l26 22" stroke="#0B8F82" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><rect x="26" y="37" width="12" height="18" rx="2" fill="#fff"/><rect x="15" y="34" width="8" height="8" rx="1.5" fill="#E0F7F4"/><rect x="41" y="34" width="8" height="8" rx="1.5" fill="#E0F7F4"/></svg>',
    rent_need: '<svg viewBox="0 0 64 64"><circle cx="22" cy="30" r="13" fill="#4F7BFF"/><circle cx="22" cy="30" r="5" fill="#E8F0FF"/><path d="M33 30h23v7h-5v6h-6v-6h-12z" fill="#4F7BFF"/></svg>',
    sell: '<svg viewBox="0 0 64 64"><path d="M8 30V10h20l26 26-20 20z" fill="#FF9F43"/><circle cx="19" cy="21" r="5" fill="#fff"/><path d="m31 36 9-9" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".7"/></svg>',
    buy: '<svg viewBox="0 0 64 64"><path d="M6 12h9l6 28h30l6-20H18" stroke="#FF5A4E" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M19 20h37l-6 20H23z" fill="#FF5A4E" opacity=".25"/><circle cx="25" cy="50" r="5" fill="#FF5A4E"/><circle cx="46" cy="50" r="5" fill="#FF5A4E"/></svg>',
    job: '<svg viewBox="0 0 64 64"><rect x="8" y="20" width="48" height="34" rx="6" fill="#8B7CF6"/><path d="M23 20v-5a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v5" stroke="#6E5FE0" stroke-width="5" fill="none"/><rect x="8" y="32" width="48" height="5" fill="#6E5FE0"/><rect x="28" y="30" width="8" height="9" rx="2" fill="#FFD66B"/></svg>',
    service: '<svg viewBox="0 0 64 64"><path d="M40 8a14 14 0 0 0-13 19L9 45a6 6 0 0 0 9 9l18-18A14 14 0 0 0 55 23l-8 8-9-2-2-9 8-8a14 14 0 0 0-4-4z" fill="#F5B82E"/><circle cx="14" cy="49" r="2.6" fill="#fff"/></svg>',
  };
  const HEART = '<svg width="20" height="20" viewBox="0 0 24 24"><path d="M12 20.5s-7.5-4.6-9.3-9.4C1.4 7.6 3.7 4 7.3 4c2 0 3.6 1.1 4.7 2.7C13.1 5.1 14.7 4 16.7 4c3.6 0 5.9 3.6 4.6 7.1-1.8 4.8-9.3 9.4-9.3 9.4z"/></svg>';
  const SHARE = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v13M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>';
  const FILTER = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M4 6h16M7 12h10M10 18h4"/></svg>';
  const BOARD = () => S.boot.board;
  const FEAT = () => BOARD().features || {};
  const launchMode = () => !FEAT().rides;
  const isMod = () => !!BOARD().mod;
  const boardTotal = () => { const n = Object.values(BOARD().counts).reduce((a, x) => a + x, 0); return n ? String(n) : ""; };
  const sub = (k) => T(`app.sub.${k}`);

  function lcard(x) {
    const pic = x.photo ? `<img src="${esc(x.photo)}" alt="" loading="lazy">` : `<span class="noph">${catArt(x.cat)}</span>`;
    return `<button class="lcard press" data-listing="${x.id}">
      <span class="pic" style="background:${catBg(x.cat)}">${pic}${x.photos > 1 ? `<span class="cnt">${x.photos}</span>` : ""}
        <span class="heart ${x.fav ? "on" : ""}" data-fav="${x.id}" role="button" aria-label="favorite">${HEART}</span></span>
      <span class="body"><b class="price">${esc(x.price_text)}</b><span class="ttl">${esc(x.title)}</span>
        ${x.tags && x.tags.length ? `<span class="tagline">${esc(x.tags.join(" · "))}</span>` : ""}
        <span class="muted small">${esc(x.where || place(x.place))} · ${esc(x.ago)}</span>
        ${x.status && x.status !== "active" ? `<span class="pill ${statusPill(x.status)}" style="align-self:flex-start;margin-top:4px">${esc(T(`app.bd.st.${x.status}`))}</span>` : ""}</span></button>`;
  }
  const statusPill = (st) => ({ active: "open", expired: "hard", pending: "hard", fix: "hard", draft: "none", closed: "none", archived: "none", removed: "closed" }[st] || "none");

  async function toggleFav(el) {
    const id = +el.dataset.fav, on = !el.classList.contains("on");
    el.classList.toggle("on", on);
    haptic("light");
    try { await api(`/api/board/${id}/fav`, { method: "POST", body: { on } }); if (on) toast(T("app.bd.fav_added")); } catch (e) { el.classList.toggle("on", !on); toast(errorText(e)); }
  }
  function bindListings(root) {
    root.querySelectorAll("[data-fav]").forEach((el) => { el.onclick = (e) => { e.stopPropagation(); toggleFav(el); }; });
    root.querySelectorAll("[data-listing]").forEach((el) => { el.onclick = () => { haptic("light"); go("listing", { id: +el.dataset.listing }); }; });
  }

  // Подать объявление может только зарегистрированный (номер + имя) — так меньше спама.
  function startListing() {
    haptic("light");
    S.form = null;
    if (!personReady()) return chooseRole("passenger", { screen: "newListing" });
    go("newListing");
  }

  // ----- лента с фильтрами (общая для главной и экрана «Объявления») -----
  const newFilter = () => ({ cat: null, sub: null, place: null, district: null, q: "", min: "", max: "", photo: false, sort: "new", items: null, more: false, key: null });
  const filterKey = (f) => [f.cat, f.sub, f.place, f.district, f.q, f.min, f.max, f.photo, f.sort].join("|");
  const filterCount = (f) => [f.place, f.district, f.min, f.max, f.photo, f.sort !== "new"].filter(Boolean).length;

  async function loadList(f, more) {
    const key = filterKey(f);
    const qs = new URLSearchParams({ offset: more ? f.items.length : 0, sort: f.sort });
    for (const [k, v] of [["cat", f.cat], ["sub", f.sub], ["place", f.place], ["district", f.district], ["q", f.q], ["min", f.min], ["max", f.max]]) if (v) qs.set(k, v);
    if (f.photo) qs.set("photo", "1");
    f.key = key;
    const r = await api(`/api/board?${qs}`);
    if (f.key !== key) return false;  // пока грузили, фильтр поменяли
    f.items = more ? f.items.concat(r.items) : r.items;
    f.more = r.more;
    return true;
  }
  function drawList(f) {
    const $list = document.getElementById("blist");
    if (!$list) return;
    if (!f.items) { $list.innerHTML = `<div class="bgrid">${'<div class="skeleton" style="margin:0;height:230px"></div>'.repeat(4)}</div>`; return; }
    $list.innerHTML = f.items.length
      ? `<div class="bgrid">${f.items.map(lcard).join("")}</div>${f.more ? `<div class="pad"><button class="btn ghost press" id="bmore">${esc(T("app.bd.more"))}</button></div>` : ""}`
      : `<div class="empty"><div class="ic">${ICON.search}</div>${esc(T(f.q || filterCount(f) || f.cat ? "app.bd.nothing" : "app.bd.empty"))}</div>`;
    bindListings($list);
    const $more = document.getElementById("bmore");
    if ($more) $more.onclick = async () => {
      $more.disabled = true;
      try { await loadList(f, true); drawList(f); } catch (e) { $more.disabled = false; toast(errorText(e)); }
    };
  }
  async function refreshList(f) {
    f.items = null;
    drawList(f);
    try { if (await loadList(f, false)) drawList(f); } catch (e) { const $l = document.getElementById("blist"); if ($l) $l.innerHTML = `<div class="empty">${esc(errorText(e))}</div>`; }
  }
  function showList(f) { if (f.items && f.key === filterKey(f)) drawList(f); else refreshList(f); }

  function filterSheet(f, apply) {
    const d = { ...f };
    const draw = () => {
      const dists = BOARD().districts[d.place] || [];
      sheet(`<h3>${esc(T("app.bd.filters"))}</h3>
        <div class="flabel">${esc(T("app.bd.sort"))}</div>
        <div class="chips wrap">${BOARD().sorts.map((s) => `<button class="chip press ${d.sort === s ? "on" : ""}" data-sort="${s}">${esc(T(`app.sort.${s}`))}</button>`).join("")}</div>
        <div class="flabel">${esc(T("app.bd.f.place"))}</div>
        <div class="chips wrap"><button class="chip press ${d.place ? "" : "on"}" data-pl="">${esc(T("app.bd.everywhere"))}</button>${BOARD().places.map((p) => `<button class="chip press ${d.place === p ? "on" : ""}" data-pl="${p}">${esc(place(p))}</button>`).join("")}</div>
        ${dists.length ? `<div class="flabel">${esc(T("app.bd.district"))}</div><div class="chips wrap"><button class="chip press ${d.district ? "" : "on"}" data-di="">${esc(T("app.bd.all"))}</button>${dists.map((k) => `<button class="chip press ${d.district === k ? "on" : ""}" data-di="${k}">${esc(T(`app.dist.${k}`))}</button>`).join("")}</div>` : ""}
        <div class="flabel">${esc(T("app.bd.price"))}</div>
        <div class="range"><input id="fmin" inputmode="numeric" pattern="[0-9]*" placeholder="${esc(T("app.bd.from"))}" value="${esc(d.min)}"><span>—</span><input id="fmax" inputmode="numeric" pattern="[0-9]*" placeholder="${esc(T("app.bd.to"))}" value="${esc(d.max)}"></div>
        <label class="row2 toggle" style="margin:16px 0 6px"><b>${esc(T("app.bd.with_photo"))}</b><input type="checkbox" id="fph" ${d.photo ? "checked" : ""}><span class="switch"></span></label>
        <div class="duo" style="margin-top:14px"><button class="btn ghost press" id="freset">${esc(T("app.bd.reset"))}</button><button class="btn press" id="fapply">${esc(T("app.bd.show"))}</button></div>`,
      (panel) => {
        const keep = () => { d.min = panel.querySelector("#fmin").value.replace(/\D/g, ""); d.max = panel.querySelector("#fmax").value.replace(/\D/g, ""); d.photo = panel.querySelector("#fph").checked; };
        panel.querySelectorAll("[data-sort]").forEach((el) => { el.onclick = () => { keep(); d.sort = el.dataset.sort; draw(); }; });
        panel.querySelectorAll("[data-pl]").forEach((el) => { el.onclick = () => { keep(); d.place = el.dataset.pl || null; d.district = null; draw(); }; });
        panel.querySelectorAll("[data-di]").forEach((el) => { el.onclick = () => { keep(); d.district = el.dataset.di || null; draw(); }; });
        panel.querySelector("#freset").onclick = () => { Object.assign(f, { place: null, district: null, min: "", max: "", photo: false, sort: "new" }); closeSheet(); apply(); };
        panel.querySelector("#fapply").onclick = () => { keep(); Object.assign(f, { sort: d.sort, place: d.place, district: d.district, min: d.min, max: d.max, photo: d.photo }); closeSheet(); apply(); };
      });
    };
    draw();
  }

  function soonRow() {
    const items = [["rides", "app.svc.rides"], ["parcels", "app.svc.parcels"], ["taxi", "app.svc.taxi"], ["tours", "app.svc.tours"], ["hotels", "app.svc.hotels"]];
    return `<div class="soonrow">${items.map(([k, l]) => `<button class="soon press" data-soon="${k}"><span class="sart">${ART[k]}</span>${esc(T(l))}<i>${esc(T("app.soon"))}</i></button>`).join("")}</div>`;
  }

  // Главная в режиме запуска: только доска. Остальные сервисы — серые «скоро».
  SCREENS.boardHome = () => {
    setHeader();
    if (!S.home) S.home = newFilter();
    const b = S.boot, counts = BOARD().counts;
    const name = acc().name ? acc().name.first : b.me.name;
    $view.innerHTML = `<div class="screen home">${topbar()}
      <div class="meta">${esc(b.greeting)}${name ? `, ${esc(name)}` : ""}</div>
      <h1 class="headline">${esc(T("app.h.board"))}</h1>
      <button class="search-in press" id="hsearch">${ICON.search}<span>${esc(T("app.bd.search"))}</span></button>
      <div class="cats">${BOARD().categories.map((c) => `<button class="cat press" data-cat="${c}"><span class="art" style="background:${CAT_BG[c]}">${CAT_ART[c]}</span>
        <span class="lbl">${esc(T(`app.cat.${c}`))}</span>${counts[c] ? `<span class="muted small">${counts[c]}</span>` : ""}</button>`).join("")}</div>
      ${soonRow()}
      <h2>${esc(T("app.bd.latest"))}</h2>
      <div id="blist"></div>
    </div>
    <button class="fab press" id="fab">${ICON.plus}<span>${esc(T("app.bd.add"))}</span></button>`;
    bindTop();
    document.getElementById("hsearch").onclick = () => { haptic("light"); S.board = newFilter(); S.focusSearch = true; go("board"); };
    $view.querySelectorAll("[data-cat]").forEach((el) => { el.onclick = () => { haptic("light"); S.board = { ...newFilter(), cat: el.dataset.cat }; go("board"); }; });
    $view.querySelectorAll("[data-soon]").forEach((el) => { el.onclick = () => { haptic("light"); toast(T("app.soon_toast")); }; });
    document.getElementById("fab").onclick = startListing;
    showList(S.home);
  };

  SCREENS.board = () => {
    setHeader(bgColor());
    if (!S.board) S.board = newFilter();
    const f = S.board;
    const counts = BOARD().counts;
    const cats = [[null, T("app.bd.all"), ""]].concat(BOARD().categories.map((c) => [c, T(`app.cat.${c}`), counts[c] ? ` ${counts[c]}` : ""]));
    const subs = f.cat ? BOARD().subcats[f.cat] : [];
    const nf = filterCount(f);
    $view.innerHTML = `<div class="screen">
      <div class="top-title"><h1>${esc(f.cat ? T(`app.cat.${f.cat}`) : T("app.bd.title"))}</h1></div>
      <div class="searchrow"><label class="search-in">${ICON.search}<input id="bq" type="search" enterkeyhint="search" placeholder="${esc(T("app.bd.search"))}" value="${esc(f.q)}"></label>
        <button class="fbtn press ${nf ? "on" : ""}" id="bfilter" aria-label="filters">${FILTER}${nf ? `<b>${nf}</b>` : ""}</button></div>
      <div class="chips" id="bcats">${cats.map(([c, n, k]) => `<button class="chip press ${f.cat === c ? "on" : ""}" data-cat="${c || ""}">${c ? `<span class="ci" style="color:${f.cat === c ? "#fff" : catColor(c)}">${catIcon(c)}</span>` : ""}${esc(n)}<span class="cn">${esc(k)}</span></button>`).join("")}</div>
      ${subs.length ? `<div class="chips" style="margin-top:8px"><button class="chip sm press ${f.sub ? "" : "on"}" data-sub="">${esc(T("app.bd.all"))}</button>${subs.map((s) => `<button class="chip sm press ${f.sub === s ? "on" : ""}" data-sub="${s}">${esc(sub(s))}</button>`).join("")}</div>` : ""}
      ${nf ? `<div class="muted small" style="padding:10px 16px 0">${esc([f.place && place(f.place), f.district && T(`app.dist.${f.district}`), (f.min || f.max) && `${f.min || 0} — ${f.max || "∞"}`, f.photo && T("app.bd.with_photo"), f.sort !== "new" && T(`app.sort.${f.sort}`)].filter(Boolean).join(" · "))}</div>` : ""}
      <div id="blist" style="margin-top:14px"></div>
    </div>
    <button class="fab press" id="fab">${ICON.plus}<span>${esc(T("app.bd.add"))}</span></button>`;
    $view.querySelectorAll("[data-cat]").forEach((el) => {
      el.onclick = () => { haptic("light"); f.cat = el.dataset.cat || null; f.sub = null; SCREENS.board(); };
    });
    $view.querySelectorAll("[data-sub]").forEach((el) => {
      el.onclick = () => { haptic("light"); f.sub = el.dataset.sub || null; SCREENS.board(); };
    });
    document.getElementById("bfilter").onclick = () => filterSheet(f, () => SCREENS.board());
    const $q = document.getElementById("bq");
    $q.oninput = () => {
      clearTimeout(SCREENS.board.t);
      SCREENS.board.t = setTimeout(() => { f.q = $q.value.trim(); refreshList(f); }, 400);
    };
    $q.onkeydown = (e) => { if (e.key === "Enter") { $q.blur(); clearTimeout(SCREENS.board.t); f.q = $q.value.trim(); refreshList(f); } };
    if (S.focusSearch) { S.focusSearch = false; setTimeout(() => $q.focus(), 50); }
    document.getElementById("fab").onclick = startListing;
    const active = $view.querySelector("#bcats .chip.on");
    if (active && active.scrollIntoView) active.scrollIntoView({ inline: "center", block: "nearest" });
    showList(f);
  };

  // ----- просмотр фото на весь экран -----
  function openViewer(photos, start) {
    closeViewer();
    const v = document.createElement("div");
    v.className = "viewer";
    v.innerHTML = `<div class="vtrack">${photos.map((p) => `<div class="vslide"><img src="${esc(p)}" alt=""></div>`).join("")}</div>
      <div class="vcount"><span id="vi">${start + 1}</span> / ${photos.length}</div><button class="vclose press" aria-label="close">${ICON.x}</button>`;
    document.body.appendChild(v);
    S.viewer = v;
    const track = v.querySelector(".vtrack");
    track.scrollLeft = start * track.clientWidth;
    track.onscroll = () => { v.querySelector("#vi").textContent = Math.round(track.scrollLeft / track.clientWidth) + 1; };
    v.querySelector(".vclose").onclick = closeViewer;
    if (tg && tg.BackButton) tg.BackButton.show();
  }
  function closeViewer() { if (S.viewer) { S.viewer.remove(); S.viewer = null; } }

  function shareListing(x) {
    const link = `https://t.me/${S.boot.bot}?start=l_${x.id}`;
    const url = `https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(`${x.title} — ${x.price_text}`)}`;
    haptic("light");
    if (tg && tg.openTelegramLink) tg.openTelegramLink(url); else window.open(url, "_blank");
  }

  SCREENS.listing = async ({ id }) => {
    setHeader(bgColor());
    loading(3);
    let x;
    try { x = await api(`/api/board/${id}`); } catch (e) { return failed(e, () => SCREENS.listing({ id })); }
    if (!isTop("listing")) return;
    const st = x.status || "active";
    const live = st === "active";
    const pics = x.photos.length
      ? `<div class="gallery" id="gal">${x.photos.map((p, i) => `<img src="${esc(p)}" alt="" data-i="${i}">`).join("")}</div>${x.photos.length > 1 ? `<div class="gcount" id="gcount">1 / ${x.photos.length}</div>` : ""}`
      : `<div class="gallery none" style="background:${catBg(x.cat)}"><span class="bigart">${catArt(x.cat)}</span></div>`;
    const tools = `<div class="gtools"><button class="gbtn press" id="share" aria-label="share">${SHARE}</button>
      ${live ? `<button class="gbtn heart ${x.fav ? "on" : ""} press" data-fav="${x.id}" aria-label="favorite">${HEART}</button>` : ""}</div>`;
    const note = x.note ? `<div class="notebox ${st === "fix" ? "warn" : "bad"}">
        <b>${ICON.flag}${esc(T(st === "fix" ? "app.bd.fix_title" : "app.bd.removed_title"))}</b>
        ${x.note.reasons.map((r) => `<span>• ${esc(r)}</span>`).join("")}${x.note.text ? `<p>${esc(x.note.text)}</p>` : ""}</div>` : "";
    let actions = "";
    if (x.own || (isMod() && x.can_edit)) {
      const arch = x.archived;
      const btns = [];
      if (st === "pending" && isMod()) btns.push(`<button class="btn press" id="approve">${ICON.check}${esc(T("app.mod.approve"))}</button>
        <div class="duo"><button class="btn soft press" id="tofix">${ICON.edit}${esc(T("app.mod.to_fix"))}</button><button class="btn danger press" id="reject">${esc(T("app.mod.reject"))}</button></div>`);
      if (st === "fix" && x.own) btns.push(`<button class="btn press" id="edit">${ICON.edit}${esc(T("app.bd.fix_now"))}</button>`);
      else if (!arch && st !== "removed") btns.push(`<button class="btn ${st === "draft" ? "" : "ghost"} press" id="edit">${ICON.edit}${esc(T(st === "draft" ? "app.bd.finish_draft" : "app.bd.edit"))}</button>`);
      if (live && !arch) btns.push(x.can_bump ? `<button class="btn press" id="bump">${ICON.up}${esc(T("app.bd.bump"))}</button>`
        : `<div class="hint">${ICON.up}${esc(T("app.bd.bump_after", { d: x.next_bump }))}</div>`);
      if (arch) btns.push(`<button class="btn press" id="restore">${ICON.restore}${esc(T("app.bd.restore"))}</button>`);
      if (live && !arch) btns.push(`<button class="btn ghost press" id="close">${ICON.archive}${esc(T("app.bd.close"))}</button>`);
      if (x.own && st !== "removed") btns.push(`<button class="btn danger press" id="del">${ICON.trash}${esc(T(arch || st === "draft" ? "app.bd.delete_forever" : "app.bd.delete"))}</button>`);
      if (!x.own && isMod() && live) btns.push(`<div class="duo"><button class="btn soft press" id="tofix">${ICON.edit}${esc(T("app.mod.to_fix"))}</button><button class="btn danger press" id="hide">${esc(T("app.mod.hide"))}</button></div>`);
      actions = `<div class="card owner">
        <div class="row2"><span class="pill ${statusPill(st)}">${esc(T(`app.bd.st.${st}`))}${x.sold ? ` · ${esc(T(`app.bd.sold.${x.sold}`))}` : ""}</span>
          ${live && !arch ? `<span class="muted small">${esc(T("app.bd.days_left", { n: x.days_left }))}</span>` : ""}</div>
        <div class="statrow">${viewsLine(x)}</div>
        ${note}
        <div class="stack">${btns.join("")}</div>
        ${x.mod && !x.own ? `<div class="muted small" style="margin-top:12px">${esc(T("app.mod.author", { name: x.mod.author, id: x.mod.author_id }))}</div>
          ${x.mod.banned ? `<span class="pill closed">${esc(T("app.mod.banned"))}</span>` : `<button class="linkbtn press" id="ban" style="color:var(--red)">${esc(T("app.mod.ban"))}</button>`}` : ""}
      </div>`;
    }
    let contact = "";
    if (!x.own && live) {
      if (x.contact) {
        const c = x.contact;
        contact = (c.phone || c.username) ? `<div class="bar-bottom duo">
          ${c.phone ? `<button class="btn press" id="call">${ICON.phone}${esc(T("app.bd.call"))}</button>` : ""}
          ${c.username ? `<button class="btn ${c.phone ? "dark" : ""} press" id="write">${ICON.chat}${esc(T("app.bd.write"))}</button>` : ""}</div>` : "";
      } else {
        contact = `<div class="card note">${ICON.lock}<span>${esc(T("app.bd.locked"))}</span></div>
          <div class="bar-bottom"><button class="btn press" id="reg">${esc(T("app.bd.register"))}</button></div>`;
      }
    }
    const letter = (x.author.name || "?").slice(0, 1).toUpperCase();
    $view.innerHTML = `<div class="screen listing"><div class="gwrap">${pics}${tools}</div>
      <div class="lhead"><div class="price">${esc(x.price_text)}</div><h1>${esc(x.title)}</h1>
        <div class="crumbs"><span class="ci" style="color:${catColor(x.cat)}">${catIcon(x.cat)}</span>${esc(x.cat ? T(`app.cat.${x.cat}`) : "")}${x.sub ? ` · ${esc(sub(x.sub))}` : ""}</div>
        <div class="crumbs">${ICON.pin}${esc(x.where)} · ${esc(x.ago)}</div>
        ${x.tags.length ? `<div class="chips wrap" style="margin-top:12px">${x.tags.map((g) => `<span class="tagpill">${esc(g)}</span>`).join("")}</div>` : ""}</div>
      ${actions || !note ? "" : note}
      ${x.text ? `<div class="ltext">${esc(x.text)}</div>` : ""}
      ${actions}
      <div class="card person"><span class="ava grad">${esc(letter)}</span><span class="grow"><b>${esc(x.author.name)}</b><br>
        <span class="muted small">${x.author.by_mod ? `${ICON.shield} ${esc(T("app.bd.by_mod"))}` : esc(T("app.bd.author_since", { d: x.author.since }))}</span></span></div>
      ${contact}
      <div class="metaline">${esc(T("app.bd.published_at", { d: x.date }))}${x.own ? "" : ` · ${viewsLine(x)}`}</div>
      ${x.own || !live ? "" : `<button class="linkbtn press" id="cmp">${ICON.flag}${esc(T("app.bd.complain"))}</button>`}
      ${x.similar && x.similar.length ? `<h2>${esc(T("app.bd.similar"))}</h2><div class="bgrid">${x.similar.map(lcard).join("")}</div>` : ""}
    </div>`;
    const gal = document.getElementById("gal");
    if (gal) {
      gal.onscroll = () => {
        const i = Math.round(gal.scrollLeft / gal.clientWidth);
        const c = document.getElementById("gcount"); if (c) c.textContent = `${i + 1} / ${x.photos.length}`;
      };
      gal.querySelectorAll("img").forEach((img) => { img.onclick = () => openViewer(x.photos, +img.dataset.i); });
    }
    document.getElementById("share").onclick = () => shareListing(x);
    bindListings($view);
    const on = (elId, fn) => { const el = document.getElementById(elId); if (el) el.onclick = fn; };
    on("call", () => callSheet(x));
    on("write", () => writeTo(x));
    on("reg", () => chooseRole("passenger", { screen: "listing", params: { id } }));
    const act = async (path, opts, confirmKey, doneKey, after) => {
      if (confirmKey && !(await confirmBox(T(confirmKey)))) return;
      try { const r = await api(path, opts); haptic("ok"); toast(T(typeof doneKey === "function" ? doneKey(r) : doneKey)); dropLists(); after(r); } catch (e) { toast(errorText(e)); }
    };
    const again = () => SCREENS.listing({ id });
    on("edit", () => { S.form = null; go("newListing", { id }); });
    on("bump", () => act(`/api/board/${id}/bump`, { method: "POST" }, null, "app.bd.bumped", again));
    on("restore", () => act(`/api/board/${id}/restore`, { method: "POST" }, null, (r) => r.status === "pending" ? "app.bd.sent_review" : "app.bd.restored", again));
    on("close", () => closeSheet2(id, again));
    on("del", () => act(`/api/board/${id}`, { method: "DELETE" }, x.archived || st === "draft" ? "app.bd.delete_forever_confirm" : "app.bd.delete_confirm",
      (r) => r.status === "archived" ? "app.bd.to_archive" : "app.bd.deleted", (r) => (r.status === "archived" ? again() : back())));
    on("approve", () => act(`/api/board/${id}/approve`, { method: "POST" }, null, "app.mod.approved", again));
    on("reject", () => reasonSheet(id, "reject", again));
    on("tofix", () => reasonSheet(id, "fix", again));
    on("hide", () => reasonSheet(id, "hide", again));
    on("ban", () => act("/api/mod/ban", { method: "POST", body: { user_id: x.mod.author_id } }, "app.mod.ban_confirm", "app.mod.banned_done", again));
    on("cmp", () => {
      const reasons = ["fraud", "spam", "other"];
      sheet(`<h3>${esc(T("app.bd.complain_title"))}</h3>${reasons.map((r) => `<button class="opt" data-r="${r}">${esc(T(`cm.r.${r}`))}</button>`).join("")}`,
        (panel) => panel.querySelectorAll("[data-r]").forEach((el) => {
          el.onclick = async () => {
            closeSheet();
            try { await api(`/api/board/${id}/complain`, { method: "POST", body: { reason: el.dataset.r } }); haptic("ok"); toast(T("app.bd.complained")); } catch (e) { toast(errorText(e)); }
          };
        }));
    });
  };

  const viewsLine = (x) => `<span class="views">${ICON.eye}${x.views || 0}${x.views_today ? `<em>+${x.views_today} ${esc(T("app.bd.today"))}</em>` : ""}</span>`;

  // Звонок: tel:-ссылки внутри Telegram на iPhone не открываются — показываем номер крупно,
  // даём скопировать или получить сообщением от бота (там номер нажимается и звонит).
  function callSheet(x) {
    const phone = x.contact.phone;
    haptic("light");
    sheet(`<h3>${esc(x.author.name)}</h3><div class="bignum">${esc(phone)}</div>
      <a class="btn press" href="tel:${esc(phone.replace(/[^+\d]/g, ""))}" id="tel">${ICON.phone}${esc(T("app.bd.call_now"))}</a>
      <div class="duo" style="margin-top:10px"><button class="btn ghost press" id="copy">${ICON.copy}${esc(T("app.bd.copy"))}</button>
        <button class="btn ghost press" id="tochat">${ICON.chat}${esc(T("app.bd.to_chat"))}</button></div>
      <p class="muted small" style="margin:12px 2px 0">${esc(T("app.bd.call_hint"))}</p>`, (panel) => {
      panel.querySelector("#copy").onclick = async () => {
        if (await copyText(phone)) { haptic("ok"); toast(T("app.bd.copied")); } else toast(phone);
      };
      panel.querySelector("#tochat").onclick = async () => {
        try { await api(`/api/board/${x.id}/phone`, { method: "POST" }); haptic("ok"); closeSheet(); toast(T("app.bd.sent_to_chat")); } catch (e) { toast(errorText(e)); }
      };
    });
  }
  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* старый WebView */ }
    const ta = document.createElement("textarea");
    ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;opacity:0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  // «Написать»: чат с продавцом, в поле уже текст про объявление — продавец сразу понимает, о чём речь.
  function writeTo(x) {
    haptic("light");
    const text = T("app.bd.write_text", { title: x.title, price: x.price_text, link: `https://t.me/${S.boot.bot}?start=l_${x.id}` });
    const url = `https://t.me/${x.contact.username}?text=${encodeURIComponent(text)}`;
    if (tg && tg.openTelegramLink) tg.openTelegramLink(url); else window.open(url, "_blank");
  }

  function closeSheet2(id, after) {
    sheet(`<h3>${esc(T("app.bd.close_q"))}</h3>
      <button class="opt" data-sold="here">${esc(T("app.bd.sold.here"))}</button>
      <button class="opt" data-sold="other">${esc(T("app.bd.sold.other"))}</button>
      <button class="opt" data-sold="">${esc(T("app.bd.sold.none"))}</button>
      <p class="muted small" style="margin:10px 2px 0">${esc(T("app.bd.close_hint"))}</p>`, (panel) => {
      panel.querySelectorAll("[data-sold]").forEach((el) => {
        el.onclick = async () => {
          closeSheet();
          try { await api(`/api/board/${id}/close`, { method: "POST", body: { sold: el.dataset.sold || null } }); haptic("ok"); toast(T("app.bd.to_archive")); dropLists(); after(); } catch (e) { toast(errorText(e)); }
        };
      });
    });
  }

  // Модератор: причины («На доработку», «Отклонить», «Скрыть») — несколько готовых и свой текст.
  const MOD_REASONS = ["photo", "text", "price", "category", "contact", "duplicate", "forbidden"];
  function reasonSheet(id, action, after) {
    const picked = new Set();
    sheet(`<h3>${esc(T(`app.mod.reason_${action}`))}</h3>
      <div class="chips wrap">${MOD_REASONS.map((r) => `<button class="chip press" data-mr="${r}">${esc(T(`mr.${r}`))}</button>`).join("")}</div>
      <textarea id="mrtext" class="mtext" rows="3" maxlength="300" placeholder="${esc(T("app.mod.reason_ph"))}"></textarea>
      <button class="btn ${action === "fix" ? "" : "danger"} press" id="mrgo" style="margin-top:12px">${esc(T(`app.mod.do_${action}`))}</button>`, (panel) => {
      panel.querySelectorAll("[data-mr]").forEach((el) => {
        el.onclick = () => { const r = el.dataset.mr; picked.has(r) ? picked.delete(r) : picked.add(r); el.classList.toggle("on", picked.has(r)); haptic("light"); };
      });
      panel.querySelector("#mrgo").onclick = async () => {
        const text = panel.querySelector("#mrtext").value.trim();
        if (action !== "hide" && !picked.size && !text) return toast(T("app.mod.need_reason"));
        try {
          await api(`/api/board/${id}/${action}`, { method: "POST", body: { reasons: [...picked], text } });
          haptic("ok"); closeSheet(); toast(T(`app.mod.done_${action}`)); dropLists(); after();
        } catch (e) { toast(errorText(e)); }
      };
    });
  }

  function dropLists() { for (const f of [S.board, S.home]) if (f) f.items = null; reloadBoot().catch(() => {}); }

  // Фото уменьшаем на телефоне до 1280 px: меньше трафика в горах, а перекодирование убирает EXIF.
  async function shrinkPhoto(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((resolve, reject) => { const i = new Image(); i.onload = () => resolve(i); i.onerror = reject; i.src = url; });
      const k = Math.min(1, 1280 / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return await new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.82));
    } finally { URL.revokeObjectURL(url); }
  }
  async function uploadPhoto(blob) {
    const res = await fetch("/api/photos", { method: "POST", body: blob,
      headers: { "X-Init-Data": (tg && tg.initData) || "", "Content-Type": "image/jpeg" } });
    let data = null;
    try { data = await res.json(); } catch (e) { /* пустой ответ */ }
    if (!res.ok) { const e = new Error((data && data.error) || "net"); e.code = (data && data.error) || "net"; throw e; }
    return data;
  }

  // ----- подача и правка объявления -----
  const blankForm = () => ({ id: null, category: null, subcat: null, title: "", text: "", price: "", currency: S.boot.me.currency,
    place: null, district: null, photos: [], show_phone: true, attrs: {}, contact_name: "", contact_phone: "", status: null, uploading: 0 });

  SCREENS.newListing = async (params) => {
    setHeader(bgColor());
    const editId = params && params.id;
    if (editId && (!S.form || S.form.id !== editId)) {
      loading(3);
      let x;
      try { x = await api(`/api/board/${editId}`); } catch (e) { return failed(e, () => SCREENS.newListing(params)); }
      if (!isTop("newListing")) return;
      if (!x.form) return failed({ code: "not_found" }, back);
      S.form = { ...blankForm(), ...x.form, id: editId, uploading: 0 };
    }
    if (!S.form || (!editId && S.form.id)) S.form = blankForm();
    const f = S.form, a = f.attrs;
    const max = BOARD().max_photos;
    const housing = f.category === "rent" || f.category === "rent_need";
    const rooms = housing && (f.subcat === "flat" || f.subcat === "house");
    const auto = (f.category === "sell" || f.category === "buy") && f.subcat === "auto";
    const cond = f.category === "sell" && !auto && f.subcat;
    const dists = BOARD().districts[f.place] || [];
    const priceLabel = f.category === "job" ? T("app.bd.f.salary") : f.category === "rent" ? T(a.term === "daily" ? "app.bd.f.price_day" : "app.bd.f.price_month") : T("app.bd.f.price");
    const chip = (attr, val, cur, label) => `<button class="chip press ${cur === val ? "on" : ""}" ${attr}="${val}">${esc(label)}</button>`;
    const title = f.status === "draft" ? T("app.bd.draft_title") : f.id ? T("app.bd.edit_title") : T("app.bd.new_title");
    $view.innerHTML = `<div class="screen">
      <div class="top-title"><h1>${esc(title)}</h1></div>
      <div class="label">${esc(T("app.bd.cat"))}</div>
      <div class="chips wrap" style="padding:0 16px">${BOARD().categories.map((c) => `<button class="chip press ${f.category === c ? "on" : ""}" data-cat="${c}"><span class="ci" style="color:${f.category === c ? "#fff" : catColor(c)}">${catIcon(c)}</span>${esc(T(`app.cat.${c}`))}</button>`).join("")}</div>
      ${f.category ? `<div class="chips wrap" style="padding:10px 16px 0">${BOARD().subcats[f.category].map((s) => chip("data-sub", s, f.subcat, sub(s))).join("")}</div>` : ""}
      <div class="form" style="margin-top:12px">
        <label>${esc(T("app.bd.f.title"))}<input id="ltitle" maxlength="80" placeholder="${esc(T("app.bd.f.title_ph"))}" value="${esc(f.title)}"></label>
        <label>${esc(T("app.bd.f.text"))}<textarea id="ltext" maxlength="1000" rows="5" placeholder="${esc(T("app.bd.f.text_ph"))}">${esc(f.text)}</textarea></label>
      </div>
      ${rooms ? `<div class="label">${esc(T("app.bd.f.rooms"))}</div><div class="chips">${[1, 2, 3, 4, 5].map((n) => chip("data-rooms", String(n), String(a.rooms || ""), n === 5 ? "5+" : String(n))).join("")}</div>` : ""}
      ${f.category === "rent" ? `<div class="label">${esc(T("app.bd.f.term"))}</div><div class="chips">${chip("data-term", "long", a.term || "long", T("app.at.long"))}${chip("data-term", "daily", a.term || "long", T("app.at.daily"))}</div>` : ""}
      ${cond ? `<div class="label">${esc(T("app.bd.f.condition"))}</div><div class="chips">${chip("data-cond", "new", a.condition, T("app.cond.new"))}${chip("data-cond", "used", a.condition, T("app.cond.used"))}</div>` : ""}
      ${auto ? `<div class="form" style="margin-top:12px;flex-direction:row"><label style="flex:2">${esc(T("app.bd.f.brand"))}<input id="lbrand" maxlength="30" placeholder="Toyota Prado" value="${esc(a.brand || "")}"></label>
        <label style="flex:1">${esc(T("app.bd.f.year"))}<input id="lyear" inputmode="numeric" pattern="[0-9]*" maxlength="4" placeholder="2012" value="${esc(a.year || "")}"></label></div>` : ""}
      <div class="label">${esc(T("app.bd.f.photos"))} · ${f.photos.length}/${max}</div>
      <div class="thumbs">${f.photos.map((p, i) => `<span class="thumb ${i ? "" : "main"}" data-main="${i}"><img src="${esc(p.url)}" alt="">${i ? "" : `<em>${esc(T("app.bd.f.main"))}</em>`}<button class="rm press" data-rm="${i}" aria-label="delete">${ICON.x}</button></span>`).join("")}
        ${"<span class=\"thumb busy\"><span class=\"skeleton\"></span></span>".repeat(f.uploading)}
        ${f.photos.length + f.uploading < max ? `<label class="thumb add press">${ICON.plus}<input type="file" id="lfile" accept="image/*" multiple class="overlay-input"></label>` : ""}</div>
      <div class="muted small" style="padding:6px 16px 0">${esc(T("app.bd.f.photos_hint2", { n: max }))}</div>
      <div class="card" style="margin-top:18px">
        <button class="row2 press" id="lplace" style="width:100%;text-align:left"><b>${esc(T("app.bd.f.place"))}</b><span class="${f.place ? "" : "muted"}">${esc(f.place ? place(f.place) : "—")} ${ICON.chev}</span></button>
        ${dists.length ? `<div class="chips wrap" style="padding:12px 0 0">${dists.map((k) => chip("data-dist", k, f.district, T(`app.dist.${k}`))).join("")}</div>` : ""}
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <div class="row2"><span><b>${esc(priceLabel)}</b><br><span class="muted small">${esc(T("app.bd.f.price_hint"))}</span></span>
          <span class="price-in"><input id="lprice" inputmode="numeric" pattern="[0-9]*" placeholder="—" value="${esc(f.price)}">
          <button class="cur press" id="lcur">${esc(T(`cur.${f.currency}`))}</button></span></div>
        ${f.category === "rent" ? `<div style="height:1px;background:var(--line);margin:14px 0"></div>
          <label class="row2 toggle"><b>${esc(T("app.at.students_q"))}</b><input type="checkbox" id="lstud" ${a.students ? "checked" : ""}><span class="switch"></span></label>` : ""}
        <div style="height:1px;background:var(--line);margin:14px 0"></div>
        <label class="row2 toggle"><span><b>${esc(T("app.bd.f.show_phone"))}</b><br><span class="muted small">${esc(T("app.bd.f.show_phone_sub"))}</span></span>
          <input type="checkbox" id="lphone" ${f.show_phone ? "checked" : ""}><span class="switch"></span></label>
      </div>
      ${isMod() ? `<div class="label">${esc(T("app.mod.for_other"))}</div>
        <div class="form" style="padding-top:0"><label>${esc(T("app.mod.owner_name"))}<input id="lcname" maxlength="64" value="${esc(f.contact_name)}"></label>
        <label>${esc(T("app.mod.owner_phone"))}<input id="lcphone" inputmode="tel" maxlength="20" placeholder="+992 …" value="${esc(f.contact_phone)}"></label></div>
        <div class="muted small" style="padding:6px 16px 0">${esc(T("app.mod.consent"))}</div>` : ""}
    </div>
    <div class="bar-bottom"><button class="btn press" id="lpub">${esc(T(f.id && f.status !== "draft" ? "app.bd.save" : "app.bd.publish"))}</button></div>`;
    const val = (elId) => { const el = document.getElementById(elId); return el ? el.value : null; };
    const keep = () => {
      if (!document.getElementById("ltitle")) return;
      f.title = val("ltitle"); f.text = val("ltext");
      f.price = val("lprice").replace(/\D/g, "");
      f.show_phone = document.getElementById("lphone").checked;
      if (val("lbrand") !== null) a.brand = val("lbrand");
      if (val("lyear") !== null) a.year = val("lyear").replace(/\D/g, "");
      const st = document.getElementById("lstud"); if (st) a.students = st.checked;
      if (val("lcname") !== null) { f.contact_name = val("lcname"); f.contact_phone = val("lcphone"); }
    };
    const redraw = () => { if (isTop("newListing")) { keep(); SCREENS.newListing(params); } };
    const bindAll = (sel, fn) => $view.querySelectorAll(sel).forEach((el) => { el.onclick = () => { keep(); haptic("light"); fn(el); SCREENS.newListing(params); }; });
    bindAll("[data-cat]", (el) => { if (f.category !== el.dataset.cat) { f.category = el.dataset.cat; f.subcat = null; f.attrs = {}; } });
    bindAll("[data-sub]", (el) => { f.subcat = el.dataset.sub; });
    bindAll("[data-rooms]", (el) => { a.rooms = a.rooms === +el.dataset.rooms ? null : +el.dataset.rooms; });
    bindAll("[data-term]", (el) => { a.term = el.dataset.term; });
    bindAll("[data-cond]", (el) => { a.condition = el.dataset.cond; });
    bindAll("[data-dist]", (el) => { f.district = f.district === el.dataset.dist ? null : el.dataset.dist; });
    $view.querySelectorAll("[data-rm]").forEach((el) => { el.onclick = (e) => { e.stopPropagation(); keep(); f.photos.splice(+el.dataset.rm, 1); SCREENS.newListing(params); }; });
    $view.querySelectorAll("[data-main]").forEach((el) => {
      el.onclick = () => { const i = +el.dataset.main; if (!i) return; keep(); f.photos.unshift(f.photos.splice(i, 1)[0]); haptic("light"); SCREENS.newListing(params); };
    });
    document.getElementById("lcur").onclick = () => {
      keep(); const list = BOARD().currencies;
      f.currency = list[(list.indexOf(f.currency) + 1) % list.length]; SCREENS.newListing(params);
    };
    document.getElementById("lplace").onclick = () => {
      keep();
      sheet(`<h3>${esc(T("app.bd.f.place"))}</h3>${BOARD().places.map((p) => `<button class="opt ${f.place === p ? "on" : ""}" data-p="${p}">${esc(place(p))}${f.place === p ? ICON.check : ""}</button>`).join("")}`,
        (panel) => panel.querySelectorAll("[data-p]").forEach((el) => { el.onclick = () => { if (f.place !== el.dataset.p) f.district = null; f.place = el.dataset.p; closeSheet(); SCREENS.newListing(params); }; }));
    };
    const $file = document.getElementById("lfile");
    if ($file) $file.onchange = async () => {
      const files = Array.from($file.files || []).slice(0, max - f.photos.length - f.uploading);
      if (!files.length) return;
      keep();
      f.uploading += files.length;
      SCREENS.newListing(params);
      for (const file of files) {
        try {
          const blob = await shrinkPhoto(file);
          if (!blob) throw Object.assign(new Error("bad_photo"), { code: "bad_photo" });
          f.photos.push(await uploadPhoto(blob));
        } catch (e) { toast(e.code ? errorText(e) : T("app.err.bad_photo")); }
        f.uploading--;
        redraw();
      }
    };
    const $pub = document.getElementById("lpub");
    $pub.onclick = async () => {
      keep();
      if (f.uploading) return toast(T("app.bd.uploading"));
      if (!f.category) return toast(T("app.bd.choose_cat"));
      if (f.title.trim().length < 3) return toast(T("app.err.bad_title"));
      if (!f.place) return toast(T("app.bd.choose_place"));
      $pub.disabled = true;
      const payload = { category: f.category, subcat: f.subcat, title: f.title, text: f.text, price: f.price ? +f.price : null,
        currency: f.currency, place: f.place, district: f.district, show_phone: f.show_phone, attrs: f.attrs,
        contact_name: f.contact_name, contact_phone: f.contact_phone, photos: f.photos.map((p) => p.name) };
      try {
        const r = f.id ? await api(`/api/board/${f.id}`, { method: "PUT", body: payload }) : await api("/api/board", { method: "POST", body: payload });
        haptic("ok");
        toast(T(r.listing.status === "pending" ? "app.bd.sent_review" : f.id && f.status !== "draft" ? "app.bd.saved" : "app.bd.published"));
        S.form = null;
        dropLists();
        S.stack = S.stack.filter((s) => s.screen !== "newListing" && !(s.screen === "listing" && s.params && s.params.id === r.listing.id));
        go("listing", { id: r.listing.id });
      } catch (e) { $pub.disabled = false; toast(errorText(e)); }
    };
  };

  function feedListing(x) {
    const pic = x.photo ? `<img src="${esc(x.photo)}" alt="" loading="lazy">` : `<span class="noph">${catArt(x.cat)}</span>`;
    return `<button class="fcard flist press" data-listing="${x.id}"><span class="art" style="background:${catBg(x.cat)}">${pic}</span>
      <span class="body"><span class="price">${esc(x.price_text)}</span><span class="r">${esc(x.title)}</span>
        <span class="muted small">${esc(x.where || place(x.place))} · ${esc(x.ago)}</span></span></button>`;
  }

  // ----- панель модератора -----
  SCREENS.mod = async () => {
    setHeader(bgColor());
    loading(3);
    let d;
    try { d = await api("/api/mod"); } catch (e) { return failed(e, SCREENS.mod); }
    if (!isTop("mod")) return;
    const s = d.stats;
    const stat = (n, k) => `<div class="stat"><b>${n}</b><span>${esc(T(k))}</span></div>`;
    $view.innerHTML = `<div class="screen"><div class="top-title"><h1>${esc(T("app.mod.title"))}</h1>
        <p>${esc(T(d.premod ? "app.mod.premod_on" : "app.mod.premod_off"))}</p></div>
      <div class="stats">${stat(s.live, "app.mod.s.live")}${stat(s.new_day, "app.mod.s.new_day")}${stat(s.pending, "app.mod.s.pending")}
        ${stat(s.views, "app.mod.s.views")}${stat(s.views_today, "app.mod.s.views_today")}${stat(s.users, "app.mod.s.users")}
        ${stat(s.fix, "app.mod.s.fix")}${stat(s.favorites, "app.mod.s.favorites")}</div>
      <div class="pad" style="margin-top:14px"><button class="btn press" id="madd">${ICON.plus}${esc(T("app.bd.add"))}</button></div>
      <div class="card note tip" style="margin-top:12px">${ICON.bulb}<span>${esc(T("app.mod.forward_hint"))}</span></div>
      <h2>${esc(T("app.mod.pending"))} · ${d.pending.length}</h2>
      ${d.pending.length ? `<div class="bgrid">${d.pending.map(lcard).join("")}</div>` : `<div class="empty small">${esc(T("app.mod.none"))}</div>`}
      <h2>${esc(T("app.mod.complaints"))} · ${d.complaints.length}</h2>
      ${d.complaints.length ? d.complaints.map((c) => `<div class="card cmpl">
          <div class="row2"><b>${esc(c.reason)}</b><span class="pill ${statusPill(c.status)}">${esc(T(`app.bd.st.${c.status}`))}</span></div>
          <button class="row press" data-listing="${c.listing.id}" style="width:100%;text-align:left;margin-top:8px"><span class="mthumb" style="background:${catBg(c.listing.cat)}">${c.listing.photo ? `<img src="${esc(c.listing.photo)}" alt="">` : catArt(c.listing.cat)}</span>
            <span class="grow"><span class="ttl">${esc(c.listing.title)}</span><br><span class="muted small">${esc(c.listing.price_text)}</span></span></button>
          <div class="duo" style="margin-top:10px"><button class="btn ghost press" data-cmp="${c.id}:dismiss">${esc(T("app.mod.dismiss"))}</button>
            <button class="btn danger press" data-cmp="${c.id}:delete">${esc(T("app.mod.remove"))}</button></div>
          <button class="linkbtn press" data-cmp="${c.id}:ban" style="color:var(--red)">${esc(T("app.mod.remove_ban"))}</button></div>`).join("")
        : `<div class="empty small">${esc(T("app.mod.none"))}</div>`}
      <h2>${esc(T("app.mod.all"))}</h2>
      <label class="search-in">${ICON.search}<input id="mq" type="search" enterkeyhint="search" placeholder="${esc(T("app.bd.search"))}"></label>
      <div id="mall"></div>
    </div>`;
    document.getElementById("madd").onclick = startListing;
    bindListings($view);
    $view.querySelectorAll("[data-cmp]").forEach((el) => {
      el.onclick = async () => {
        const [cid, a] = el.dataset.cmp.split(":");
        if (a !== "dismiss" && !(await confirmBox(T(a === "ban" ? "app.mod.ban_confirm" : "app.mod.hide_confirm")))) return;
        try { await api(`/api/mod/complaints/${cid}/${a}`, { method: "POST" }); haptic("ok"); dropLists(); SCREENS.mod(); } catch (e) { toast(errorText(e)); }
      };
    });
    const $mq = document.getElementById("mq");
    const search = async () => {
      try {
        const r = await api(`/api/mod/listings?q=${encodeURIComponent($mq.value.trim())}`);
        const $m = document.getElementById("mall");
        if (!$m) return;
        $m.innerHTML = r.items.length ? `<div class="bgrid">${r.items.map(lcard).join("")}</div>` : `<div class="empty small">${esc(T("app.bd.nothing"))}</div>`;
        bindListings($m);
      } catch (e) { toast(errorText(e)); }
    };
    $mq.oninput = () => { clearTimeout(SCREENS.mod.t); SCREENS.mod.t = setTimeout(search, 400); };
    search();
  };

  // ---------- запуск ----------
  async function boot() {
    if (tg) {
      tg.ready();
      tg.expand && tg.expand();
      try { tg.disableVerticalSwipes && tg.disableVerticalSwipes(); } catch (e) { /* старый клиент */ }
      tg.BackButton && tg.BackButton.onClick(back);
      try { tg.setBackgroundColor && tg.setBackgroundColor("#FFFFFF"); tg.setBottomBarColor && tg.setBottomBarColor("#FFFFFF"); } catch (e) { /* старый клиент */ }
    }
    loading(3);
    try {
      await reloadBoot();
      render();
      const q = new URLSearchParams(location.search);
      if (q.get("screen") === "board") go("board");
      else if (q.get("screen") === "mod" && isMod()) go("mod");
      else if (/^\d+$/.test(q.get("edit") || "")) go("newListing", { id: +q.get("edit") });
      else if (/^\d+$/.test(q.get("listing") || "")) go("listing", { id: +q.get("listing") });
      else if (acc().registered && q.get("screen") === "reviews") go("reviews");
      else if (acc().registered && /^\d+$/.test(q.get("trip") || "")) go("trip", { id: +q.get("trip") });
    } catch (e) { failed(e, boot); }
  }

  boot();
})();
