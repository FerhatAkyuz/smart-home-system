/* Akıllı Ev — kontrol paneli (framework'süz, tek dosya).
 * Sunucuyla REST + WebSocket üzerinden konuşur. Tüm iş kuralları sunucudadır;
 * bu dosya yalnızca sunum katmanıdır. */
"use strict";

const ICONS = {
  light: "💡", thermostat: "🌡️", door_lock: "🔒", smart_plug: "🔌", camera: "📷", blinds: "🪟",
  motion_sensor: "🚶", temperature_sensor: "🌡", smoke_detector: "🔥", contact_sensor: "🚪",
};
const TYPE_LABELS = {
  light: "Işık", thermostat: "Termostat", door_lock: "Kapı Kilidi", smart_plug: "Akıllı Priz",
  camera: "Kamera", blinds: "Panjur/Perde", motion_sensor: "Hareket Sensörü",
  temperature_sensor: "Sıcaklık Sensörü", smoke_detector: "Duman Dedektörü", contact_sensor: "Kapı/Pencere Sensörü",
};
const SECURITY_LABELS = {
  disarmed: ["🔓", "Devre Dışı"], arming: ["⏱️", "Kuruluyor"], armed_home: ["🏠", "Kurulu · Evde"],
  armed_away: ["🛡️", "Kurulu · Dışarıda"], pending: ["⏳", "PIN Bekleniyor"], triggered: ["🚨", "ALARM!"],
};
const RULE_EXAMPLE = {
  name: "Akşam salon ışığı",
  description: "Akşam salonda hareket olursa ışığı sıcak renkte aç",
  trigger: { event: "sensor.reported", device_id: "motion-salon", attribute: "motion", value: true },
  condition: { all: [{ time_between: ["18:00", "23:59"] }, { not: { security_mode: "armed_away" } },
                     { device: "light-salon", attribute: "power", op: "==", value: false }] },
  actions: [
    { type: "set", device_id: "light-salon", attribute: "color", value: "#FFC78A" },
    { type: "set", device_id: "light-salon", attribute: "power", value: true },
    { type: "notify", title: "Hoş geldin", message: "Salon ışığı açıldı", severity: "info" },
    { type: "set", device_id: "light-salon", attribute: "power", value: false, delay_seconds: 600 },
  ],
  cooldown_seconds: 0,
};

const state = {
  token: localStorage.getItem("smarthome.token"),
  me: null, devices: new Map(), rooms: [], scenes: [], roomFilter: "all", view: viewFromHash() || "dashboard",
  powerHistory: [], ws: null, catalog: [],
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtTime = (iso) => new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const isAdmin = () => state.me?.role === "admin";
const can = (p) => state.me?.permissions.includes(p);

// ------------------------------------------------------------------ API
async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${state.token}` },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail?.[0]?.msg || `HTTP ${res.status}`;
    if (res.status === 401) logout();
    throw new Error(msg);
  }
  return data;
}

function toast(message, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  if (kind === "alarm" || kind === "error") el.setAttribute("role", "alert"); // hemen okunsun
  el.textContent = message;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), kind === "alarm" ? 8000 : 3500);
}

async function attempt(fn, success) {
  try { const r = await fn(); if (success) toast(success); return r; }
  catch (e) { toast(e.message, "error"); }
}

// --------------------------------------------------------------- giriş
async function login(token) {
  state.token = token;
  try {
    state.me = await api("/api/me");
  } catch (e) {
    $("#login-error").textContent = "Giriş başarısız: " + e.message;
    state.token = null;
    return;
  }
  localStorage.setItem("smarthome.token", token);
  $("#login").classList.add("hidden");
  $("#app").classList.remove("hidden");
  $("#me").innerHTML = `<b>${esc(state.me.name)}</b><small>${esc(state.me.role)}</small>`;
  $$(".admin-only").forEach((el) => el.classList.toggle("hidden", !isAdmin()));
  await loadAll();
  connectSocket();
  showView(state.view);
}

function logout() {
  localStorage.removeItem("smarthome.token");
  state.token = null;
  state.ws?.close();
  $("#app").classList.add("hidden");
  $("#login").classList.remove("hidden");
}

// ------------------------------------------------------------ veri yükle
async function loadAll() {
  const [devices, rooms, scenes, history, catalog] = await Promise.all([
    api("/api/devices"), api("/api/rooms"), api("/api/scenes"), api("/api/energy/history"), api("/api/devices/catalog"),
  ]);
  state.catalog = new Map(catalog.map((c) => [`${c.type}/${c.vendor}`, c]));
  state.devices = new Map(devices.map((d) => [d.id, d]));
  state.rooms = rooms;
  state.scenes = scenes;
  state.powerHistory = history.map((p) => p.watts);
  await refreshDashboard();
}

async function refreshDashboard() {
  const d = await api("/api/dashboard");
  $("#home-name").textContent = d.home_name;
  $("#power-badge").textContent = `⚡ ${d.total_watts.toLocaleString("tr-TR")} W`;
  renderSecurityBadge(d.security);
  const unread = $("#nav-unread");
  unread.textContent = d.unread_notifications;
  unread.classList.toggle("hidden", !d.unread_notifications);
  $("#stats").innerHTML = [
    ["Cihazlar", `${d.online_count}/${d.device_count}`, "çevrimiçi"],
    ["Açık Işıklar", d.lights_on, "adet"],
    ["Anlık Güç", `${d.total_watts.toLocaleString("tr-TR")} W`, ""],
    ["Günlük Tahmini", `₺${d.estimated_daily_cost.toLocaleString("tr-TR")}`, ""],
    ["Enerji Modu", d.energy_mode, ""],
    ["Aktif Kurallar", d.active_rules, `${d.scene_count} sahne`],
    ["Güneş", `🌅 ${d.sun.sunrise ?? "–"} · 🌇 ${d.sun.sunset ?? "–"}`, d.sun.is_dark ? "hava karanlık" : "gündüz"],
    ...(d.presence ? [["Evde", `${d.presence.home_count}/${d.presence.residents.length}`,
      d.presence.occupied ? "kişi evde" : "ev boş"]] : []),
    ["Cihaz Sağlığı", `${d.health.ok} iyi`,
      `${d.health.warning} uyarı · ${d.health.offline} çevrimdışı`],
  ].map(([k, v, s]) => `<div class="stat"><small>${k}</small><b>${esc(v)}</b> <span class="muted">${esc(s)}</span></div>`).join("");
  const h = await api("/api/history?limit=1");
  $("#undo").disabled = !h.can_undo;
  $("#redo").disabled = !h.can_redo;
}

function renderSecurityBadge(sec) {
  const [icon, label] = SECURITY_LABELS[sec.mode] || ["?", sec.mode];
  const b = $("#security-badge");
  const left = sec.seconds_remaining != null ? ` · ${sec.seconds_remaining} sn` : "";
  b.textContent = `${icon} ${label}${left}`;
  b.className = "badge " + (["triggered", "pending"].includes(sec.mode) ? "triggered" : sec.armed ? "armed" : "");
}

// ------------------------------------------------------------ görünümler
function viewFromHash() {
  const view = location.hash.slice(1);
  return ["dashboard", "devices", "scenes", "rules", "energy", "security", "notifications", "events", "users"]
    .includes(view) ? view : null;
}

const VIEW_TITLES = {
  dashboard: "Panel", devices: "Cihazlar", scenes: "Sahneler", rules: "Otomasyon", energy: "Enerji",
  security: "Güvenlik", notifications: "Bildirimler", events: "Olay Akışı", users: "Kullanıcılar",
};

function showView(view, { focus = false } = {}) {
  state.view = view;
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $(`#view-${view}`).classList.remove("hidden");
  $$("nav a").forEach((a) => {
    const active = a.dataset.view === view;
    a.classList.toggle("active", active);
    if (active) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  $("#view-title").textContent = VIEW_TITLES[view];
  document.title = `${VIEW_TITLES[view]} · Akıllı Ev`;
  if (focus) $("#view-title").focus(); // ekran okuyucu yeni sayfanın başlığını okur
  ({
    dashboard: renderDashboard, devices: renderDevices, scenes: renderScenes, rules: renderRules,
    energy: renderEnergy, security: renderSecurity, notifications: renderNotifications,
    events: renderHistory, users: renderUsers,
  })[view]?.();
}

async function renderDashboard() {
  $("#quick-scenes").innerHTML = state.scenes.map((s) =>
    `<button class="scene-btn" data-scene="${esc(s.id)}"><span>${esc(s.icon)}</span>${esc(s.name)}</button>`).join("");
  const events = await api("/api/events?limit=12");
  $("#dash-events").innerHTML = events.map(eventRow).join("");
  drawChart($("#mini-chart"), state.powerHistory.slice(-60));
}

// ---- cihazlar
function renderDevices() {
  const chips = [["all", "Tümü"], ...state.rooms.map((r) => [r.id, `${r.icon} ${r.name}`])];
  $("#room-filter").innerHTML = chips.map(([id, label]) =>
    `<span class="chip ${state.roomFilter === id ? "active" : ""}" data-room="${esc(id)}">${esc(label)}</span>`).join("");
  const rooms = state.roomFilter === "all" ? state.rooms : state.rooms.filter((r) => r.id === state.roomFilter);
  const byRoom = (id) => [...state.devices.values()].filter((d) => d.room_id === id);
  let html = rooms.map((r) => `
    <div class="room">
      <div class="room-head"><h3>${esc(r.icon)} ${esc(r.name)}</h3><span class="muted">${esc(r.floor)}</span></div>
      <div class="devices">${byRoom(r.id).map(deviceCard).join("") || '<p class="muted">Cihaz yok</p>'}</div>
    </div>`).join("");
  const orphans = byRoom(null);
  if (state.roomFilter === "all" && orphans.length) {
    html += `<div class="room"><div class="room-head"><h3>📦 Atanmamış</h3></div>
      <div class="devices">${orphans.map(deviceCard).join("")}</div></div>`;
  }
  $("#rooms").innerHTML = html;
}

/** Eklenti türleri için genel kontroller: yazılabilir bool → anahtar, aralıklı sayı → kaydırıcı. */
function genericControls(d) {
  const spec = (state.catalog?.get(`${d.type}/${d.vendor}`) || state.catalog?.get(`${d.type}/generic`))?.attributes || {};
  const id = esc(d.id);
  const head = spec.power?.writable ? toggle(d.id, "power", d.state.power) : "";
  const rows = Object.entries(d.state).filter(([k]) => k !== "power").map(([k, v]) => {
    const a = spec[k] || {};
    if (a.writable && (a.type === "int" || a.type === "float") && a.min != null && a.max != null) {
      return `<label class="generic-attr">${esc(k)} <b>${esc(v)}</b>
        <input type="range" min="${a.min}" max="${a.max}" step="${a.type === "int" ? 1 : 0.5}" value="${esc(v)}"
          data-id="${id}" data-attr="${esc(k)}" aria-label="${esc(d.name)} ${esc(k)}"></label>`;
    }
    return `<div class="generic-attr"><span class="muted">${esc(k)}</span> <b>${esc(String(v))}</b></div>`;
  }).join("");
  return [head, `<div class="generic">${rows}</div>`];
}

const ATTR_LABELS = { power: "açık", locked: "kilitli", recording: "kayıt", armed: "kurulu", open: "açık" };

function toggle(id, attr, checked, disabled = false) {
  const name = state.devices.get(id)?.name ?? id;
  return `<label class="switch"><input type="checkbox" data-id="${esc(id)}" data-attr="${attr}"
    aria-label="${esc(name)}: ${esc(ATTR_LABELS[attr] || attr)}"
    ${checked ? "checked" : ""} ${disabled ? "disabled" : ""}><span></span></label>`;
}

function deviceCard(d) {
  const s = d.state;
  const on = s.power === true || s.recording === true || (d.type === "door_lock" && !s.locked);
  const id = esc(d.id);
  let head = "", body = "";
  switch (d.type) {
    case "light":
      head = toggle(d.id, "power", s.power);
      body = `<input type="range" min="0" max="100" value="${s.brightness}" data-id="${id}" data-attr="brightness"
        aria-label="${esc(d.name)} parlaklığı" aria-valuetext="%${s.brightness}">
        <div class="meta"><span>Parlaklık %${s.brightness}</span>
        <button class="ghost small" data-fade="${id}" data-to="${s.power ? 0 : 100}"
          title="${s.power ? "30 saniyede yavaşça söndür" : "30 saniyede yavaşça yak"}">${s.power ? "🌙 Yavaşça söndür" : "🌅 Yavaşça yak"}</button>
        <input type="color" value="${esc(s.color)}" data-id="${id}" data-attr="color" aria-label="${esc(d.name)} rengi"></div>`;
      break;
    case "thermostat":
      body = `<div class="value">${s.current_temperature.toFixed(1)}°C <small class="muted">${
          { heating: "🔥 ısıtıyor", cooling: "❄️ soğutuyor", idle: "beklemede" }[d.hvac_action] || ""}</small></div>
        <div class="stepper"><button class="ghost" data-step="-0.5" data-id="${id}">−</button>
          <b>Hedef ${s.target_temperature.toFixed(1)}°C</b>
          <button class="ghost" data-step="0.5" data-id="${id}">+</button></div>
        <select data-id="${id}" data-attr="mode" aria-label="${esc(d.name)} modu">${["off", "heat", "cool", "auto", "eco"].map((m) =>
          `<option ${m === s.mode ? "selected" : ""}>${m}</option>`).join("")}</select>`;
      break;
    case "door_lock":
      head = toggle(d.id, "locked", s.locked);
      body = `<div class="value">${s.locked ? "🔒 Kilitli" : "🔓 Açık"}</div><div class="meta"><span>Pil %${s.battery}</span></div>`;
      break;
    case "smart_plug":
      head = toggle(d.id, "power", s.power);
      body = `<div class="value">${s.load_watts.toFixed(0)} W</div>`;
      break;
    case "camera":
      head = toggle(d.id, "power", s.power);
      body = `<div class="row">${toggle(d.id, "recording", s.recording, !s.power)}
        <span>${s.recording ? "🔴 Kayıtta" : "Kayıt kapalı"}</span></div>`;
      break;
    case "blinds":
      body = `<input type="range" min="0" max="100" value="${s.position}" data-id="${id}" data-attr="position"
        aria-label="${esc(d.name)} konumu" aria-valuetext="%${s.position}">
        <div class="meta"><span>Açıklık %${s.position}</span></div>`;
      break;
    case "temperature_sensor":
      body = `<div class="value">${s.temperature.toFixed(1)}°C</div><div class="meta"><span>Nem %${s.humidity.toFixed(0)}</span></div>`;
      break;
    case "motion_sensor":
      body = `<div class="value">${s.motion ? "🟠 Hareket var" : "Sakin"}</div>`;
      break;
    case "smoke_detector":
      body = `<div class="value">${s.smoke ? "🔥 DUMAN!" : "✅ Normal"}</div>`;
      break;
    case "contact_sensor":
      body = `<div class="value">${s.open ? "Açık" : "Kapalı"}</div>`;
      break;
    default:
      [head, body] = genericControls(d);  // eklentiden gelen tür: katalogdaki öznitelik tanımlarından
  }
  const admin = isAdmin() ? `<div class="actions">
      <button class="ghost small" data-online="${id}">${d.online ? "Bağlantıyı kes" : "Bağla"}</button>
      <button class="ghost small" data-remove="${id}">Sil</button></div>` : "";
  return `<div class="device ${on ? "on" : ""} ${d.online ? "" : "offline"}" id="dev-${id}">
    <div class="device-head"><span class="icon">${ICONS[d.type] || "❔"}</span>
      <span class="name">${esc(d.name)}<small>${esc(TYPE_LABELS[d.type] || d.type)} · ${esc(d.vendor)}${d.online ? "" : " · çevrimdışı"}</small></span>${head}</div>
    ${body}
    <div class="meta"><span>${d.power_watts} W</span><span class="mono">${id}</span></div>${admin}</div>`;
}

function updateDeviceCard(device) {
  state.devices.set(device.id, device);
  const el = document.getElementById(`dev-${device.id}`);
  if (!el) return;
  const active = document.activeElement;
  if (active && el.contains(active) && active.type === "range") return; // sürükleme sırasında bozma
  el.outerHTML = deviceCard(device);
  const fresh = document.getElementById(`dev-${device.id}`);
  fresh.classList.add("flash");
  setTimeout(() => fresh.classList.remove("flash"), 300);
}

async function control(id, attribute, value) {
  // İyimser kilitleme: ekranda gördüğümüz sürümü gönderiyoruz
  const expected_version = state.devices.get(id)?.version;
  try {
    const device = await api(`/api/devices/${id}/control`, { method: "POST", body: { attribute, value, expected_version } });
    updateDeviceCard(device);
    refreshDashboard();
  } catch (e) {
    toast(e.message, "error");
    updateDeviceCard(await api(`/api/devices/${id}`)); // güncel durumu göster
  }
}

// ---- sahneler
async function renderScenes() {
  state.scenes = await api("/api/scenes");
  $("#scene-list").innerHTML = state.scenes.map((s) => `
    <div class="list-item"><span style="font-size:24px">${esc(s.icon)}</span>
      <div class="grow"><b>${esc(s.name)}</b><small>${s.actions.length} eylem · ${esc(s.actions.map((a) => a.device_id).join(", "))}</small></div>
      <button data-scene="${esc(s.id)}">Uygula</button>
      ${can("manage_automations") ? `<button class="ghost small" data-dup="${esc(s.id)}">Kopyala</button>
      <button class="ghost small" data-del-scene="${esc(s.id)}">Sil</button>` : ""}</div>`).join("");
  $("#capture-devices").innerHTML = [...state.devices.values()]
    .filter((d) => !d.type.endsWith("sensor") && d.type !== "smoke_detector")
    .map((d) => `<label><input type="checkbox" value="${esc(d.id)}"> ${ICONS[d.type]} ${esc(d.name)}</label>`).join("");
}

async function activateScene(id) {
  const r = await attempt(() => api(`/api/scenes/${id}/activate`, { method: "POST" }));
  if (!r) return;
  toast(r.failures.length ? `Sahne uygulandı (${r.failures.length} cihaz atlandı)` : "Sahne uygulandı ✨");
  await loadAll();
  if (state.view === "devices") renderDevices();
}

// ---- kurallar
async function renderRules() {
  const [rules, log, timers, analysis] = await Promise.all([api("/api/rules"), api("/api/rules/log?limit=20"),
    api("/api/timers"), api("/api/rules/analysis")]);
  $("#rule-analysis").textContent = `🔗 Bağımlılık grafiği: ${analysis.edges.length} kenar · ` +
    (analysis.cycle ? `⚠️ döngü: ${analysis.cycle.join(" → ")}` : "döngü yok ✓");
  $("#timer-list").innerHTML = timers.map((t) => `<div class="list-item"><span>⏲️</span>
    <div class="grow"><b>${esc(t.description || t.key)}</b><small>${t.seconds_remaining} sn sonra · ${esc(t.key)}</small></div>
    ${can("manage_automations") ? `<button class="ghost small" data-timer="${esc(t.key)}">İptal</button>` : ""}</div>`).join("")
    || '<p class="muted">Bekleyen zamanlayıcı yok</p>';
  const manage = can("manage_automations");
  $("#rule-list").innerHTML = rules.map((r) => `
    <div class="list-item ${r.enabled ? "" : "disabled"}">
      ${manage ? toggleRule(r) : ""}
      <div class="grow"><b>${esc(r.name)}</b>
        <small>⚡ ${esc(describeTrigger(r.trigger))} · ${r.actions.length} eylem${
          r.actions.some((a) => a.delay_seconds) ? " (⏲️ gecikmeli)" : ""} · ${r.fire_count}× çalıştı</small>
        ${r.description ? `<small>${esc(r.description)}</small>` : ""}</div>
      ${manage ? `<button class="ghost small" data-run="${esc(r.id)}">Çalıştır</button>
      <button class="ghost small" data-del-rule="${esc(r.id)}">Sil</button>` : ""}</div>`).join("");
  $("#rule-log").innerHTML = log.map((l) => `<li><span class="time">${fmtTime(l.at)}</span>
    <span class="topic">${esc(l.trigger)}</span><span>${esc(l.rule_name)} ${l.errors.length ? "⚠️ " + esc(l.errors.join("; ")) : "✓"}</span></li>`).join("")
    || '<li class="muted">Henüz çalışan kural yok</li>';
  if (!$("#rule-json").value) $("#rule-json").value = JSON.stringify(RULE_EXAMPLE, null, 2);
  await ensureBuilder();
  $("#rule-create").disabled = !manage;
}

const toggleRule = (r) => `<label class="switch"><input type="checkbox" data-rule-toggle="${esc(r.id)}" ${r.enabled ? "checked" : ""}
  aria-label="${esc(r.name)} kuralı etkin"><span></span></label>`;

function describeTrigger(t) {
  if (t.sun) {
    const label = t.sun === "sunset" ? "Gün batımı" : "Gün doğumu";
    return t.offset_minutes ? `${label} ${t.offset_minutes > 0 ? "+" : ""}${t.offset_minutes} dk` : label;
  }
  if (t.time) return `Saat ${t.time}${t.weekdays ? " (" + t.weekdays.map((d) => "PtSaÇaPeCuCtPz".slice(d * 2, d * 2 + 2)).join(",") + ")" : ""}`;
  let s = t.event;
  if (t.device_id) s += ` · ${t.device_id}`;
  if (t.attribute) s += `.${t.attribute}`;
  if (t.value !== undefined) s += ` = ${JSON.stringify(t.value)}`;
  if (t.above !== undefined) s += ` > ${t.above}`;
  if (t.below !== undefined) s += ` < ${t.below}`;
  return s;
}

// ---- enerji
const BUDGET_LEVEL = { ok: ["Yolunda", "ok"], warning: ["Dikkat: bütçe aşılabilir", "warn"], exceeded: ["Bütçe aşıldı", "bad"] };

async function renderBudget() {
  const b = await api("/api/energy/budget");
  const manage = can("manage_automations");
  $$("#budget-form input, #budget-form button").forEach((el) => { el.disabled = !manage; });
  if (document.activeElement !== $("#budget-amount")) $("#budget-amount").value = b.monthly_budget ?? "";
  $("#budget-eco").checked = b.auto_eco;
  const c = b.current;
  if (!c) { $("#budget-status").innerHTML = '<p class="muted">Bütçe tanımlı değil. Tanımlarsanız ay sonu tahmini aşınca bildirim alırsınız.</p>'; return; }
  const [label, cls] = BUDGET_LEVEL[c.level];
  const money = (n) => n == null ? "–" : `₺${Number(n).toLocaleString("tr-TR", { maximumFractionDigits: n < 100 ? 2 : 0 })}`;
  const pct = Math.min(c.percent, 100);
  const projPct = c.projected != null ? Math.min((c.projected / c.budget) * 100, 100) : null;
  $("#budget-status").innerHTML = `
    <div class="budget-bar ${cls}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"
      aria-label="Bütçenin yüzde ${c.percent}'i harcandı">
      <span class="spent" style="width:${pct}%"></span>
      ${projPct != null ? `<span class="projected" style="left:${projPct}%" title="Ay sonu tahmini"></span>` : ""}
    </div>
    <p><b class="${cls}">${label}</b> · ${money(c.spent)} / ${money(c.budget)} harcandı (%${c.percent}) ·
      ay sonu tahmini <b>${money(c.projected)}</b> · kalan günler için günde ${money(c.daily_allowance)}</p>`;
}

$("#budget-form").onsubmit = async (e) => {
  e.preventDefault();
  const amount = Number($("#budget-amount").value);
  if (!amount) return toast("Geçerli bir tutar girin", "error");
  const r = await attempt(() => api("/api/energy/budget", { method: "PUT", body: { monthly_budget: amount, auto_eco: $("#budget-eco").checked } }));
  if (r) { toast("Bütçe kaydedildi"); renderBudget(); }
};
$("#budget-off").onclick = async () => {
  await attempt(() => api("/api/energy/budget", { method: "PUT", body: { monthly_budget: null } }), "Bütçe kapatıldı");
  $("#budget-amount").value = "";
  renderBudget();
};

async function renderEnergy() {
  renderBudget();
  const [modes, report, history] = await Promise.all([
    api("/api/energy/modes"), api("/api/energy/report"), api("/api/energy/history")]);
  state.powerHistory = history.map((p) => p.watts);
  $("#energy-modes").innerHTML = modes.map((m) => `
    <button class="mode ${m.active ? "active" : ""}" data-mode="${m.key}"><b>${esc(m.label)}</b><small>${esc(m.description)}</small></button>`).join("");
  const m = report.measured || {};
  const fmt = (n, d = 3) => n == null ? "–" : Number(n).toLocaleString("tr-TR", { maximumFractionDigits: d });
  $("#energy-stats").innerHTML = [
    ["Anlık Güç", `${fmt(report.total_watts, 1)} W`],
    ["Bugün (ölçülen)", `${fmt(m.today_kwh)} kWh`],
    ["Bugünkü Maliyet", `₺${fmt(m.today_cost, 2)}`],
    ["Gün Sonu Tahmini", `${fmt(report.estimated_daily_kwh, 2)} kWh · ₺${fmt(report.estimated_daily_cost, 2)}`],
    ["Aylık Tahmin", `₺${fmt(report.estimated_monthly_cost, 0)}`],
    ["Toplam Sayaç", `${fmt(m.total_kwh)} kWh`],
  ].map(([k, v]) => `<div class="stat"><small>${k}</small><b>${v}</b></div>`).join("");
  const roomName = (id) => state.rooms.find((r) => r.id === id)?.name || id;
  $("#energy-rooms").innerHTML = bars(Object.entries(report.by_room).map(([k, v]) => [roomName(k), v]));
  $("#energy-top").innerHTML = m.by_device?.length
    ? bars(m.by_device.map((c) => [c.name, c.today_kwh]), "kWh")
    : bars(report.top_consumers.map((c) => [c.name, c.watts]));
  drawChart($("#energy-chart"), state.powerHistory);
}

function bars(items, unit = "W") {
  const max = Math.max(1, ...items.map(([, v]) => v));
  return items.map(([label, v]) => `<div class="bar"><span>${esc(label)}</span>
    <div class="track"><div class="fill" style="width:${(v / max) * 100}%"></div></div>
    <span class="num">${v.toLocaleString("tr-TR", { maximumFractionDigits: 3 })} ${unit}</span></div>`).join("");
}

function drawChart(canvas, values) {
  const dpr = window.devicePixelRatio || 1;
  const h = Number(canvas.dataset.h || (canvas.dataset.h = canvas.getAttribute("height")));
  canvas.style.height = h + "px";
  const w = canvas.clientWidth || 600;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (values.length < 2) {
    ctx.fillStyle = "#8a94a8"; ctx.font = "13px sans-serif";
    ctx.fillText("Veri toplanıyor…", 10, h / 2);
    return;
  }
  const max = Math.max(...values) * 1.1, min = 0, pad = 26;
  const x = (i) => pad + (i / (values.length - 1)) * (w - pad - 6);
  const y = (v) => h - 18 - ((v - min) / (max - min || 1)) * (h - 30);
  ctx.strokeStyle = "#2a3140"; ctx.lineWidth = 1; ctx.fillStyle = "#8a94a8"; ctx.font = "11px sans-serif";
  for (let i = 0; i <= 3; i++) {
    const v = (max / 3) * i, yy = y(v);
    ctx.beginPath(); ctx.moveTo(pad, yy); ctx.lineTo(w, yy); ctx.stroke();
    ctx.fillText(Math.round(v), 0, yy + 4);
  }
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, "rgba(245,165,36,.35)"); grad.addColorStop(1, "rgba(245,165,36,0)");
  ctx.beginPath(); ctx.moveTo(x(0), y(values[0]));
  values.forEach((v, i) => ctx.lineTo(x(i), y(v)));
  ctx.lineTo(x(values.length - 1), h - 18); ctx.lineTo(x(0), h - 18); ctx.closePath();
  ctx.fillStyle = grad; ctx.fill();
  ctx.beginPath(); values.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
  ctx.strokeStyle = "#f5a524"; ctx.lineWidth = 2; ctx.stroke();
}

// ---- güvenlik
async function renderSecurity() {
  const s = await api("/api/security");
  const [icon, label] = SECURITY_LABELS[s.mode];
  $("#security-icon").textContent = icon;
  const countdown = s.seconds_remaining != null
    ? ` · ${s.seconds_remaining} sn${s.mode === "arming" ? ` sonra ${s.target_mode === "armed_home" ? "evde" : "dışarıda"} kurulacak` : " içinde PIN girin"}` : "";
  $("#security-mode").textContent = label + countdown + (s.locked_out ? " · KİLİTLİ" : "");
  $("#security-reason").textContent = s.last_alarm_reason || "";
  $("#security-help").textContent =
    `Demo PIN: 1234 · Çıkış gecikmesi ${s.exit_delay_seconds} sn · Giriş gecikmesi ${s.entry_delay_seconds} sn`;
  $$("#state-machine div").forEach((d) => d.classList.toggle("current", d.dataset.state === s.mode));
  renderSecurityBadge(s);
  await renderPresence();
  await renderVacation();
}

const hm = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };

async function renderVacation() {
  const v = await api("/api/vacation");
  const toggle = $("#vacation-toggle");
  toggle.checked = v.enabled;
  toggle.disabled = !can("manage_security");
  const start = hm(v.plan.window.start), end = hm(v.plan.window.end);
  const span = Math.max(end - start, 1);
  const rows = Object.entries(v.plan.lights).map(([id, intervals]) => {
    const name = state.devices.get(id)?.name ?? id;
    const bars = intervals.map((i) => {
      const left = ((hm(i.on) - start) / span) * 100, width = ((hm(i.off) - hm(i.on)) / span) * 100;
      return `<span class="bar" style="left:${left}%;width:${width}%" title="${i.on}–${i.off}"></span>`;
    }).join("");
    const text = intervals.map((i) => `${i.on}–${i.off}`).join(", ") || "yanmayacak";
    return `<div class="plan-row"><span class="plan-name">${esc(name)}</span>
      <span class="plan-track" role="img" aria-label="${esc(name)}: ${text}">${bars}</span></div>`;
  }).join("");
  $("#vacation-plan").innerHTML = `<p class="muted">Bu akşamın planı · ${v.plan.window.start}–${v.plan.window.end}
    ${v.enabled ? "" : "(mod kapalı — önizleme)"}</p>${rows}`;
}

$("#vacation-toggle").onchange = async (e) => {
  const r = await attempt(() => api("/api/vacation", { method: "PUT", body: { enabled: e.target.checked } }));
  if (r) toast(r.enabled ? "🧳 Tatil modu açık" : "Tatil modu kapatıldı");
  renderVacation();
};

async function renderPresence() {
  const p = await api("/api/presence");
  const me = state.me || {};
  $("#presence-list").innerHTML = p.residents.map((r) => {
    const mine = r.user_id === me.id;
    const canEdit = mine || me.role === "admin";
    const since = r.since ? ` · ${fmtTime(r.since)}` : "";
    return `<li><span>${r.home ? "🏠" : "🚗"} <b>${esc(r.name)}</b>${mine ? " (sen)" : ""}</span>
      <span class="muted">${r.home ? "evde" : "dışarıda"}${since} · ${esc(r.source)}</span>
      ${canEdit ? `<button class="ghost small" data-presence="${esc(r.user_id)}" data-home="${r.home ? "0" : "1"}"
        data-mine="${mine ? 1 : 0}">${r.home ? "Çıktı" : "Geldi"}</button>` : ""}</li>`;
  }).join("") || '<li class="muted">Hane üyesi yok</li>';
}

async function securityAction(path, body) {
  const s = await attempt(() => api(path, { method: "POST", body }));
  $("#pin").value = "";
  if (s) { toast("Güvenlik durumu güncellendi"); renderSecurity(); }
}

// ---- bildirimler
async function renderNotifications() {
  const n = await api("/api/notifications?limit=100");
  $("#chain").textContent = n.chain.join(" → ");
  $("#notification-list").innerHTML = n.items.map((i) => `
    <li class="sev-${i.severity} ${i.read ? "" : "unread"}"><span class="time">${fmtTime(i.created_at)}</span>
      <span><b>${esc(i.title)}</b> — ${esc(i.message)}<br><small class="muted">📨 ${esc(i.delivered_via.join(", "))}</small></span></li>`).join("")
    || '<li class="muted">Bildirim yok</li>';
}

// ---- olaylar & geçmiş
function eventRow(e) {
  const detail = e.attribute ? `${e.device_id}.${e.attribute} = ${JSON.stringify(e.new_value ?? e.value)}`
    : e.reason || e.rule_name || e.scene_name || (e.new_mode ? `${e.old_mode} → ${e.new_mode}` : e.device_id || "");
  return `<li><span class="time">${fmtTime(e.occurred_at)}</span><span class="topic">${esc(e.topic)}</span><span>${esc(detail)}</span></li>`;
}

async function renderHistory() {
  if (!$("#time-travel-at").value) $("#time-travel-at").value = localInput(new Date(Date.now() - 15 * 60000));
  const [events, history] = await Promise.all([api("/api/events?limit=80"), api("/api/history?limit=50")]);
  $("#event-stream").innerHTML = events.map(eventRow).join("");
  $("#command-history").innerHTML = history.items.map((h) => `<li><span class="time">${fmtTime(h.executed_at)}</span>
    <span class="topic">${esc(h.actor)}</span><span>${esc(h.description)} ${h.undone ? "<i class='muted'>(geri alındı)</i>" : ""}</span></li>`).join("")
    || '<li class="muted">Henüz komut yok</li>';
}

// ---- zamanda yolculuk
const localInput = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const fmtValue = (v) => typeof v === "boolean" ? (v ? "açık" : "kapalı") : v === null || v === undefined ? "–" : String(v);

async function travelTo(at) {
  const r = await attempt(() => api(`/api/time-travel?at=${encodeURIComponent(at)}`));
  if (!r) return;
  const when = new Date(r.at).toLocaleString("tr-TR");
  const rows = r.changes.map((c) => `<tr><td>${esc(c.name)}</td><td>${esc(c.attribute)}</td>
    <td><b>${esc(fmtValue(c.then))}</b></td><td>${esc(fmtValue(c.now))}</td></tr>`).join("");
  $("#time-travel-result").innerHTML = `
    <p>${when} · alarm: <b>${esc(SECURITY_LABELS[r.security_mode]?.[1] ?? r.security_mode)}</b> ·
      enerji: <b>${esc(r.energy_mode)}</b> · ${r.events_reverted} olay geri sarıldı
      ${r.complete ? "" : `<br><span class="error">⚠️ ${esc(r.note)}</span>`}</p>
    ${rows ? `<table class="table"><caption class="muted">O andan bu yana değişenler</caption>
      <thead><tr><th scope="col">Cihaz</th><th scope="col">Öznitelik</th><th scope="col">O an</th><th scope="col">Şimdi</th></tr></thead>
      <tbody>${rows}</tbody></table>` : '<p class="muted">O andan bu yana hiçbir cihaz değişmemiş.</p>'}`;
}

$("#time-travel-form").onsubmit = (e) => { e.preventDefault(); travelTo($("#time-travel-at").value); };
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-tt]");
  if (!b) return;
  const at = localInput(new Date(Date.now() + Number(b.dataset.tt) * 60000));
  $("#time-travel-at").value = at;
  travelTo(at);
});

// ---- kullanıcılar
async function renderUsers() {
  if (!isAdmin()) return;
  const users = await api("/api/users");
  const expiry = (u) => u.disabled ? "⛔ iptal edildi"
    : u.token_expires_at ? `anahtar ${new Date(u.token_expires_at).toLocaleDateString("tr-TR")} tarihine kadar geçerli` : "süresiz anahtar (demo)";
  $("#user-list").innerHTML = users.map((u) => `<div class="list-item ${u.disabled ? "disabled" : ""}"><div class="grow"><b>${esc(u.name)}</b>
    <small>${esc(u.role)} · ${esc(expiry(u))}</small></div>
    ${u.id !== state.me.id ? `<button class="ghost small" data-reset-user="${esc(u.id)}">Yeni anahtar</button>
      ${u.disabled ? "" : `<button class="ghost small" data-revoke-user="${esc(u.id)}">İptal et</button>`}
      <button class="ghost small" data-del-user="${esc(u.id)}">Sil</button>` : ""}</div>`).join("");
  await renderAudit();
}

const OUTCOME_ICON = { ok: "✅", denied: "⛔", error: "⚠️" };

async function renderAudit() {
  const outcome = $("#audit-outcome").value;
  const [rows, summary] = await Promise.all([
    api(`/api/audit?limit=60${outcome ? `&outcome=${outcome}` : ""}`), api("/api/audit/summary"),
  ]);
  const o = summary.by_outcome;
  $("#audit-summary").textContent = `${summary.total} kayıt · ${o.ok} başarılı · ${o.denied} yetkisiz deneme · ${o.error} hatalı`;
  $("#audit-list").innerHTML = rows.map((r) => `<li><span class="time">${fmtTime(r.occurred_at)}</span>
    <span aria-label="${esc(r.outcome)}">${OUTCOME_ICON[r.outcome] || ""}</span>
    <span><b>${esc(r.actor)}</b> <span class="muted">(${esc(r.role)})</span> · ${esc(r.action)}${r.target ? ` → <code>${esc(r.target)}</code>` : ""}
    ${r.error_code ? `<span class="error">${esc(r.error_code)}</span>` : ""}</span></li>`).join("")
    || '<li class="muted">Kayıt yok</li>';
}

$("#audit-outcome").onchange = () => renderAudit();
$("#audit-csv").onclick = async () => {
  const res = await fetch("/api/audit.csv", { headers: { Authorization: `Bearer ${state.token}` } });
  if (!res.ok) return toast("CSV indirilemedi", "error");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: "denetim-kaydi.csv" });
  a.click();
  URL.revokeObjectURL(url);
};

// ------------------------------------------------------------ WebSocket
function connectSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(state.token)}`);
  state.ws = ws;
  ws.onopen = () => $("#ws-status").className = "dot on";
  ws.onclose = () => {
    $("#ws-status").className = "dot off";
    if (state.token) setTimeout(connectSocket, 3000);
  };
  ws.onmessage = (msg) => handleEvent(JSON.parse(msg.data));
}

let refreshTimer = null;
function scheduleRefresh() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => refreshDashboard().catch(() => {}), 400);
}

async function handleEvent(e) {
  if (e.topic === "hello") return;
  if (e.device_id && (e.topic.startsWith("device.") || e.topic === "sensor.reported")) {
    if (e.topic === "device.removed") state.devices.delete(e.device_id);
    else {
      try { updateDeviceCard(await api(`/api/devices/${e.device_id}`)); } catch { /* silinmiş olabilir */ }
    }
  }
  if (e.topic === "security.alarm_triggered") toast(`🚨 ALARM: ${e.reason}`, "alarm");
  if (e.topic === "automation.rule_fired") toast(`⚙️ Kural çalıştı: ${e.rule_name}`);
  if ((e.topic.startsWith("security.") || e.topic.startsWith("presence.")) && state.view === "security") renderSecurity();
  if (e.topic === "presence.changed") toast(`${e.home ? "🏠" : "🚗"} ${e.name} ${e.home ? "eve geldi" : "evden çıktı"}`);
  if (e.topic === "automation.rule_fired" && state.view === "rules") renderRules();
  if (state.view === "events") {
    const list = $("#event-stream");
    list.insertAdjacentHTML("afterbegin", eventRow(e));
    while (list.children.length > 150) list.lastChild.remove();
  }
  if (state.view === "dashboard") {
    const list = $("#dash-events");
    list.insertAdjacentHTML("afterbegin", eventRow(e));
    while (list.children.length > 12) list.lastChild.remove();
  }
  scheduleRefresh();
}

// Geri sayım sürerken güvenlik durumunu saniyede bir yenile
setInterval(async () => {
  if (!state.token || !state.me) return;
  const badge = $("#security-badge").textContent;
  if (!badge.includes(" sn")) return;
  try {
    if (state.view === "security") await renderSecurity();
    else renderSecurityBadge(await api("/api/security"));
  } catch { /* yoksay */ }
}, 1000);

// Güç grafiği: her 5 sn'de geçmişi çek
setInterval(async () => {
  if (!state.token || !state.me) return;
  try {
    const history = await api("/api/energy/history");
    state.powerHistory = history.map((p) => p.watts);
    if (state.view === "dashboard") drawChart($("#mini-chart"), state.powerHistory.slice(-60));
    if (state.view === "energy") drawChart($("#energy-chart"), state.powerHistory);
  } catch { /* yoksay */ }
}, 5000);

// ------------------------------------------------------------- olaylar
document.addEventListener("click", async (ev) => {
  const t = ev.target.closest("button, a, .chip");
  if (!t) return;
  const ds = t.dataset;
  if (ds.token) return login(ds.token);
  if (ds.view) {
    ev.preventDefault();
    history.replaceState(null, "", `#${ds.view}`); // derin bağlantı: yenilemede aynı sayfa açılır
    return showView(ds.view, { focus: true });
  }
  if (ds.room) { state.roomFilter = ds.room; return renderDevices(); }
  if (ds.scene) return activateScene(ds.scene);
  if (ds.step) {
    const d = state.devices.get(ds.id);
    return control(ds.id, "target_temperature", Math.round((d.state.target_temperature + Number(ds.step)) * 2) / 2);
  }
  if (ds.online) {
    const d = state.devices.get(ds.online);
    const r = await attempt(() => api(`/api/devices/${ds.online}/online`, { method: "POST", body: { online: !d.online } }));
    if (r) updateDeviceCard(r);
    return;
  }
  if (ds.remove) {
    if (!confirm(`${ds.remove} silinsin mi?`)) return;
    await attempt(() => api(`/api/devices/${ds.remove}`, { method: "DELETE" }), "Cihaz silindi");
    state.devices.delete(ds.remove); return renderDevices();
  }
  if (ds.dup) {
    const name = prompt("Yeni sahne adı:");
    if (name) { await attempt(() => api(`/api/scenes/${ds.dup}/duplicate`, { method: "POST", body: { name } }), "Sahne kopyalandı"); renderScenes(); }
    return;
  }
  if (ds.delScene) { await attempt(() => api(`/api/scenes/${ds.delScene}`, { method: "DELETE" }), "Sahne silindi"); return renderScenes(); }
  if (ds.run) { await attempt(() => api(`/api/rules/${ds.run}/run`, { method: "POST" })); return renderRules(); }
  if (ds.timer) { await attempt(() => api(`/api/timers/${ds.timer}`, { method: "DELETE" }), "Zamanlayıcı iptal edildi"); return renderRules(); }
  if (ds.delRule) { await attempt(() => api(`/api/rules/${ds.delRule}`, { method: "DELETE" }), "Kural silindi"); return renderRules(); }
  if (ds.mode) { await attempt(() => api("/api/energy/mode", { method: "POST", body: { mode: ds.mode } }), "Enerji modu değişti"); await loadAll(); return renderEnergy(); }
  if (ds.arm) return securityAction("/api/security/arm", { mode: ds.arm, pin: $("#pin").value });
  if (ds.fade) {
    await attempt(() => api(`/api/devices/${ds.fade}/fade`, { method: "POST", body: { to: Number(ds.to), duration_seconds: 30 } }),
      Number(ds.to) ? "🌅 Işık 30 sn'de yavaşça yanacak" : "🌙 Işık 30 sn'de yavaşça sönecek");
    return;
  }
  if (ds.presence) {
    const path = ds.mine === "1" ? "/api/presence/me" : `/api/presence/${ds.presence}`;
    const r = await attempt(() => api(path, { method: "POST", body: { home: ds.home === "1" } }));
    if (r) { toast(r.occupied ? "Varlık güncellendi" : "Ev boş — alarm otomatik kuruluyor"); renderSecurity(); }
    return;
  }
  if (ds.sim) {
    const [device_id, attribute] = ds.sim.split(":");
    await attempt(() => api("/api/simulate/sensor", { method: "POST", body: { device_id, attribute, value: true } }), "Sensör olayı gönderildi");
    return renderSecurity();
  }
  if (ds.resetUser) {
    const r = await attempt(() => api(`/api/users/${ds.resetUser}/token`, { method: "POST" }));
    if (r) { $("#new-user-token").innerHTML = `${esc(r.name)} için yeni anahtar (bir kez gösterilir): <code>${esc(r.token)}</code>`; renderUsers(); }
    return;
  }
  if (ds.revokeUser) {
    if (!confirm("Bu hesabın anahtarı hemen geçersiz olacak. Devam edilsin mi?")) return;
    await attempt(() => api(`/api/users/${ds.revokeUser}/revoke`, { method: "POST" }), "Hesap iptal edildi");
    return renderUsers();
  }
  if (ds.delUser) { await attempt(() => api(`/api/users/${ds.delUser}`, { method: "DELETE" }), "Kullanıcı silindi"); return renderUsers(); }
});

document.addEventListener("change", (ev) => {
  const t = ev.target;
  if (t.dataset.ruleToggle) {
    return attempt(() => api(`/api/rules/${t.dataset.ruleToggle}/enabled`, { method: "PATCH", body: { enabled: t.checked } }))
      .then(renderRules);
  }
  if (!t.dataset.id || !t.dataset.attr) return;
  let value = t.type === "checkbox" ? t.checked : t.type === "range" ? Number(t.value) : t.value;
  if (t.type === "color") value = value.toUpperCase();
  control(t.dataset.id, t.dataset.attr, value);
});

$("#token-form").addEventListener("submit", (e) => { e.preventDefault(); login($("#token-input").value.trim()); });
$("#logout").onclick = logout;
$("#rotate-token").onclick = async () => {
  if (!confirm("Erişim anahtarınız yenilenecek; eski anahtar (ve onu kullanan diğer cihazlarınız) hemen geçersiz olur.")) return;
  const r = await attempt(() => api("/api/me/token", { method: "POST" }));
  if (!r) return;
  state.token = r.token;
  localStorage.setItem("smarthome.token", r.token);
  state.ws?.close(); // yeni anahtarla yeniden bağlanır
  prompt("Yeni erişim anahtarınız (bir kez gösterilir, kopyalayın):", r.token);
};
$("#undo").onclick = async () => { const r = await attempt(() => api("/api/history/undo", { method: "POST" })); if (r) { toast(r.description); await loadAll(); showView(state.view); } };
$("#redo").onclick = async () => { const r = await attempt(() => api("/api/history/redo", { method: "POST" })); if (r) { toast(r.description); await loadAll(); showView(state.view); } };
$("#disarm").onclick = () => securityAction("/api/security/disarm", { pin: $("#pin").value });
$("#reset-lockout").onclick = () => securityAction("/api/security/reset-lockout");
$("#mark-read").onclick = async () => { await api("/api/notifications/read", { method: "POST" }); renderNotifications(); refreshDashboard(); };
$("#rule-example").onclick = () => { $("#rule-json").value = JSON.stringify(RULE_EXAMPLE, null, 2); };
$("#rule-create").onclick = async () => {
  $("#rule-error").textContent = "";
  let body;
  try { body = JSON.parse($("#rule-json").value); } catch (e) { $("#rule-error").textContent = "Geçersiz JSON: " + e.message; return; }
  try { await api("/api/rules", { method: "POST", body }); toast("Kural kaydedildi"); renderRules(); }
  catch (e) { $("#rule-error").textContent = e.message; }
};
$("#capture-btn").onclick = async () => {
  const device_ids = $$("#capture-devices input:checked").map((i) => i.value);
  const name = $("#capture-name").value.trim();
  if (!name || !device_ids.length) return toast("Ad ve en az bir cihaz seçin", "error");
  const r = await attempt(() => api("/api/scenes/capture", { method: "POST", body: { name, device_ids } }), "Sahne kaydedildi 📸");
  if (r) { $("#capture-name").value = ""; renderScenes(); }
};
$("#backup-download").onclick = async () => {
  const data = await attempt(() => api("/api/backup"));
  if (!data) return;
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `smarthome-yedek-${data.created_at.slice(0, 10)}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
  $("#backup-result").textContent = `${data.rooms.length} oda, ${data.devices.length} cihaz, ${data.scenes.length} sahne, ${data.rules.length} kural indirildi.`;
};
$("#backup-file").onchange = async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { return toast("Dosya geçerli JSON değil", "error"); }
  // Önce yalnızca doğrula (dry_run), sonra onay iste
  const check = await attempt(() => api("/api/backup/restore?dry_run=true", { method: "POST", body: data }));
  if (!check) return;
  const ok = confirm(`${check.rooms} oda, ${check.devices} cihaz, ${check.scenes} sahne ve ${check.rules} kural yüklenecek.\nMevcut yapılandırma tamamen değiştirilecek. Devam edilsin mi?`);
  if (!ok) return;
  const done = await attempt(() => api("/api/backup/restore", { method: "POST", body: data }), "Yedek geri yüklendi");
  if (done) { $("#backup-result").textContent = "Geri yükleme tamamlandı."; await loadAll(); }
};
$("#create-user").onclick = async () => {
  const u = await attempt(() => api("/api/users", { method: "POST", body: { name: $("#new-user-name").value, role: $("#new-user-role").value } }));
  if (u) { $("#new-user-token").innerHTML = `Erişim anahtarı: <code>${esc(u.token)}</code>`; $("#new-user-name").value = ""; renderUsers(); }
};
$("#add-device-btn").onclick = async () => {
  if (!state.catalog.length) state.catalog = await api("/api/devices/catalog");
  const types = [...new Set(state.catalog.map((c) => c.type))];
  $("#dev-type").innerHTML = types.map((t) => `<option value="${t}">${ICONS[t]} ${TYPE_LABELS[t]}</option>`).join("");
  const syncVendors = () => {
    $("#dev-vendor").innerHTML = state.catalog.filter((c) => c.type === $("#dev-type").value)
      .map((c) => `<option>${c.vendor}</option>`).join("");
  };
  $("#dev-type").onchange = syncVendors; syncVendors();
  $("#dev-room").innerHTML = state.rooms.map((r) => `<option value="${esc(r.id)}">${esc(r.icon)} ${esc(r.name)}</option>`).join("");
  $("#device-dialog").showModal();
};
$("#device-form").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "save") return;
  const body = { name: $("#dev-name").value, type: $("#dev-type").value, vendor: $("#dev-vendor").value, room_id: $("#dev-room").value };
  const d = await attempt(() => api("/api/devices", { method: "POST", body }), "Cihaz eklendi");
  if (d) { state.devices.set(d.id, d); $("#dev-name").value = ""; renderDevices(); }
});
window.addEventListener("resize", () => showView(state.view));
window.addEventListener("hashchange", () => { const v = viewFromHash(); if (v && v !== state.view) showView(v, { focus: true }); });

// ------------------------------------------------------- görsel kural oluşturucu
// Form → kural JSON'u. Sunucu aynı JSON'u Interpreter ile ayrıştırıp doğrular;
// oluşturucu yalnızca bir sunum kolaylığıdır, iş kuralı içermez.
const DAYS = ["Pt", "Sa", "Ça", "Pe", "Cu", "Ct", "Pz"];
const isSensor = (d) => d && (d.type.endsWith("_sensor") || d.type === "smoke_detector");
const builder = {
  catalog: null,
  modes: [],
  model: null,
  fresh() {
    const first = [...state.devices.values()].find(isSensor) || [...state.devices.values()][0];
    const target = [...state.devices.values()].find((d) => d.type === "light") || first;
    return {
      name: "",
      trigger: { kind: "device", device: first?.id, attribute: Object.keys(first?.state || {})[0], op: "==",
        value: "true", time: "07:00", weekdays: [0, 1, 2, 3, 4, 5, 6], sun: "sunset", offset: 0 },
      cond: { dark: false, notAway: false, onlyHome: false, window: false, from: "22:00", to: "06:00" },
      actions: [{ type: "set", device: target?.id, attribute: "power", value: "true", delay: 0,
        scene: state.scenes[0]?.id || "", mode: "eco", message: "", severity: "info",
        fadeTo: 100, fadeMinutes: 15 }],
      cooldown: 0,
    };
  },
};

function specOf(deviceId, attribute) {
  const d = state.devices.get(deviceId);
  if (!d || !builder.catalog) return null;
  const entry = builder.catalog.find((c) => c.type === d.type && c.vendor === "generic") ||
    builder.catalog.find((c) => c.type === d.type);
  return entry?.attributes?.[attribute] || null;
}

function parseValue(spec, raw) {
  if (!spec) return raw;
  if (spec.type === "bool") return raw === true || raw === "true";
  if (spec.type === "int") return parseInt(raw, 10);
  if (spec.type === "float") return parseFloat(raw);
  return raw;
}

function valueInput(path, spec, current) {
  if (!spec || spec.type === "bool") {
    return `<select data-b="${path}"><option value="true" ${String(current) === "true" ? "selected" : ""}>açık / evet</option>
      <option value="false" ${String(current) === "false" ? "selected" : ""}>kapalı / hayır</option></select>`;
  }
  if (spec.choices) {
    return `<select data-b="${path}">${spec.choices.map((c) => `<option ${c === current ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  }
  if (spec.type === "int" || spec.type === "float") {
    return `<input type="number" data-b="${path}" value="${esc(current)}" ${spec.min != null ? `min="${spec.min}"` : ""} ${spec.max != null ? `max="${spec.max}"` : ""} step="${spec.type === "int" ? 1 : 0.5}">`;
  }
  return `<input data-b="${path}" value="${esc(current)}">`;
}

const deviceOptions = (selected, filter = () => true) => [...state.devices.values()].filter(filter)
  .map((d) => `<option value="${esc(d.id)}" ${d.id === selected ? "selected" : ""}>${ICONS[d.type]} ${esc(d.name)}</option>`).join("");

function attrOptions(deviceId, selected, writableOnly) {
  const d = state.devices.get(deviceId);
  return Object.keys(d?.state || {}).filter((a) => !writableOnly || specOf(deviceId, a)?.writable)
    .map((a) => `<option ${a === selected ? "selected" : ""}>${esc(a)}</option>`).join("");
}

function renderBuilder() {
  const m = builder.model;
  const t = m.trigger;
  let trig = `<div class="grid"><label>Tür<select data-b="trigger.kind">
      <option value="device" ${t.kind === "device" ? "selected" : ""}>Cihaz / sensör olayı</option>
      <option value="time" ${t.kind === "time" ? "selected" : ""}>Belirli saat</option>
      <option value="sun" ${t.kind === "sun" ? "selected" : ""}>Gün doğumu / batımı</option></select></label>`;
  if (t.kind === "device") {
    const spec = specOf(t.device, t.attribute);
    const numeric = spec && (spec.type === "int" || spec.type === "float");
    trig += `<label>Cihaz<select data-b="trigger.device">${deviceOptions(t.device)}</select></label>
      <label>Öznitelik<select data-b="trigger.attribute">${attrOptions(t.device, t.attribute, false)}</select></label>
      ${numeric ? `<label>Karşılaştırma<select data-b="trigger.op"><option value="==" ${t.op === "==" ? "selected" : ""}>=</option>
        <option value=">" ${t.op === ">" ? "selected" : ""}>&gt;</option><option value="<" ${t.op === "<" ? "selected" : ""}>&lt;</option></select></label>` : ""}
      <label>Değer${valueInput("trigger.value", spec, t.value)}</label></div>`;
  } else if (t.kind === "time") {
    trig += `<label>Saat<input type="time" data-b="trigger.time" value="${esc(t.time)}"></label></div>
      <div class="days">${DAYS.map((d, i) => `<label><input type="checkbox" data-day="${i}" ${t.weekdays.includes(i) ? "checked" : ""}>${d}</label>`).join("")}</div>`;
  } else {
    trig += `<label>Olay<select data-b="trigger.sun"><option value="sunset" ${t.sun === "sunset" ? "selected" : ""}>Gün batımı</option>
      <option value="sunrise" ${t.sun === "sunrise" ? "selected" : ""}>Gün doğumu</option></select></label>
      <label>Fark (dk, − önce)<input type="number" min="-720" max="720" data-b="trigger.offset" value="${t.offset}"></label></div>`;
  }
  const c = m.cond;
  const conds = `<label class="check"><input type="checkbox" data-b="cond.dark" ${c.dark ? "checked" : ""}>Yalnızca hava karanlıkken</label>
    <label class="check"><input type="checkbox" data-b="cond.notAway" ${c.notAway ? "checked" : ""}>Alarm “dışarıda” kuruluyken çalışmasın</label>
    <label class="check"><input type="checkbox" data-b="cond.onlyHome" ${c.onlyHome ? "checked" : ""}>Yalnızca evde biri varken</label>
    <label class="check"><input type="checkbox" data-b="cond.window" ${c.window ? "checked" : ""}>Yalnızca şu saatler arasında</label>
    ${c.window ? `<div class="grid"><label>Başlangıç<input type="time" data-b="cond.from" value="${esc(c.from)}"></label>
      <label>Bitiş<input type="time" data-b="cond.to" value="${esc(c.to)}"></label></div>` : ""}`;
  const acts = m.actions.map((a, i) => {
    let body = `<label>Ne yapılsın?<select data-b="actions.${i}.type">
      ${[["set", "Cihazı ayarla"], ["fade", "Işığı yavaşça değiştir"], ["scene", "Sahne uygula"], ["energy_mode", "Enerji modu"], ["notify", "Bildirim gönder"]]
        .map(([v, l]) => `<option value="${v}" ${a.type === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>`;
    if (a.type === "set") {
      body += `<label>Cihaz<select data-b="actions.${i}.device">${deviceOptions(a.device, (d) => !isSensor(d))}</select></label>
        <label>Öznitelik<select data-b="actions.${i}.attribute">${attrOptions(a.device, a.attribute, true)}</select></label>
        <label>Değer${valueInput(`actions.${i}.value`, specOf(a.device, a.attribute), a.value)}</label>`;
    } else if (a.type === "fade") {
      body += `<label>Işık<select data-b="actions.${i}.device">${deviceOptions(a.device, (d) => d.type === "light")}</select></label>
        <label>Hedef parlaklık (%)<input type="number" min="0" max="100" data-b="actions.${i}.fadeTo" value="${a.fadeTo}"></label>
        <label>Süre (dk)<input type="number" min="0" max="180" data-b="actions.${i}.fadeMinutes" value="${a.fadeMinutes}"></label>`;
    } else if (a.type === "scene") {
      body += `<label>Sahne<select data-b="actions.${i}.scene">${state.scenes.map((s) => `<option value="${esc(s.id)}" ${s.id === a.scene ? "selected" : ""}>${esc(s.icon)} ${esc(s.name)}</option>`).join("")}</select></label>`;
    } else if (a.type === "energy_mode") {
      body += `<label>Mod<select data-b="actions.${i}.mode">${builder.modes.map((md) => `<option value="${md.key}" ${md.key === a.mode ? "selected" : ""}>${esc(md.label)}</option>`).join("")}</select></label>`;
    } else {
      body += `<label>Mesaj<input data-b="actions.${i}.message" value="${esc(a.message)}" placeholder="ör. Kapı açık kaldı"></label>
        <label>Önem<select data-b="actions.${i}.severity">${["info", "warning", "critical"].map((s) => `<option ${s === a.severity ? "selected" : ""}>${s}</option>`).join("")}</select></label>`;
    }
    body += `<label>Gecikme (sn)<input type="number" min="0" max="86400" data-b="actions.${i}.delay" value="${a.delay}"></label>`;
    return `<div class="action"><div class="grid">${body}</div>
      ${m.actions.length > 1 ? `<button class="ghost small" data-bact="remove" data-i="${i}">Eylemi kaldır</button>` : ""}</div>`;
  }).join("");
  $("#rule-builder").innerHTML = `
    <label>Kural adı<input data-b="name" value="${esc(m.name)}" placeholder="ör. Akşam salon ışığı"></label>
    <fieldset><legend>1 · Ne zaman?</legend>${trig}</fieldset>
    <fieldset><legend>2 · Hangi koşulda? <small class="muted">(isteğe bağlı)</small></legend>${conds}</fieldset>
    <fieldset><legend>3 · Ne yapılsın?</legend>${acts}
      <button class="ghost small" data-bact="add">+ Eylem ekle</button></fieldset>
    <label>Tekrar tetiklenme beklemesi (sn)<input type="number" min="0" data-b="cooldown" value="${m.cooldown}"></label>`;
  $("#rule-preview").textContent = JSON.stringify(builderToRule(m), null, 2);
}

function builderToRule(m) {
  const t = m.trigger;
  let trigger;
  if (t.kind === "device") {
    const d = state.devices.get(t.device);
    const value = parseValue(specOf(t.device, t.attribute), t.value);
    trigger = { event: isSensor(d) ? "sensor.reported" : "device.state_changed", device_id: t.device, attribute: t.attribute };
    if (t.op === ">") trigger.above = value; else if (t.op === "<") trigger.below = value; else trigger.value = value;
  } else if (t.kind === "time") {
    trigger = { time: t.time };
    if (t.weekdays.length < 7) trigger.weekdays = [...t.weekdays].sort();
  } else {
    trigger = { sun: t.sun, offset_minutes: parseInt(t.offset, 10) || 0 };
  }
  const parts = [];
  if (m.cond.dark) parts.push({ sun: "dark" });
  if (m.cond.notAway) parts.push({ not: { security_mode: "armed_away" } });
  if (m.cond.onlyHome) parts.push({ presence: "home" });
  if (m.cond.window) parts.push({ time_between: [m.cond.from, m.cond.to] });
  const rule = { name: m.name.trim() || "Adsız kural", trigger };
  if (parts.length === 1) rule.condition = parts[0];
  else if (parts.length > 1) rule.condition = { all: parts };
  rule.actions = m.actions.map((a) => {
    let out;
    if (a.type === "set") out = { type: "set", device_id: a.device, attribute: a.attribute, value: parseValue(specOf(a.device, a.attribute), a.value) };
    else if (a.type === "fade") {
      out = { type: "fade", device_id: a.device, to: parseInt(a.fadeTo, 10) || 0,
        duration_seconds: (parseInt(a.fadeMinutes, 10) || 0) * 60 };
    } else if (a.type === "scene") out = { type: "scene", scene_id: a.scene };
    else if (a.type === "energy_mode") out = { type: "energy_mode", mode: a.mode };
    else out = { type: "notify", title: m.name.trim() || "Otomasyon", message: a.message, severity: a.severity };
    const delay = parseInt(a.delay, 10) || 0;
    if (delay > 0) out.delay_seconds = delay;
    return out;
  });
  const cooldown = parseInt(m.cooldown, 10) || 0;
  if (cooldown > 0) rule.cooldown_seconds = cooldown;
  return rule;
}

async function ensureBuilder() {
  if (!builder.catalog) [builder.catalog, builder.modes] = await Promise.all([api("/api/devices/catalog"), api("/api/energy/modes")]);
  if (!builder.model) builder.model = builder.fresh();
  renderBuilder();
}

function setPath(obj, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  const target = keys.reduce((o, k) => o[k], obj);
  target[last] = value;
}

$("#rule-builder").addEventListener("change", (ev) => {
  const el = ev.target;
  const m = builder.model;
  if (el.dataset.day !== undefined) {
    const day = Number(el.dataset.day);
    m.trigger.weekdays = el.checked ? [...new Set([...m.trigger.weekdays, day])] : m.trigger.weekdays.filter((d) => d !== day);
  } else if (el.dataset.b) {
    setPath(m, el.dataset.b, el.type === "checkbox" ? el.checked : el.value);
    // Metin/sayı alanı: formu yeniden çizme (aynı anda tıklanan düğme kaybolmasın), yalnızca önizleme
    if (el.tagName === "INPUT" && el.type !== "checkbox") {
      $("#rule-preview").textContent = JSON.stringify(builderToRule(m), null, 2);
      return;
    }
    // Cihaz değişince öznitelik/değeri o cihaza uygun ilk değerlere çek
    if (el.dataset.b === "trigger.device") {
      m.trigger.attribute = Object.keys(state.devices.get(m.trigger.device).state)[0];
      m.trigger.value = "true"; m.trigger.op = "==";
    }
    const act = el.dataset.b.match(/^actions\.(\d+)\.device$/);
    if (act) {
      const a = m.actions[Number(act[1])];
      a.attribute = Object.keys(state.devices.get(a.device).state).find((k) => specOf(a.device, k)?.writable);
      const spec = specOf(a.device, a.attribute);
      a.value = spec?.type === "bool" ? "true" : spec?.choices ? spec.choices[0] : spec?.min ?? "";
    }
    if (/^actions\.\d+\.attribute$/.test(el.dataset.b)) {
      const a = m.actions[Number(el.dataset.b.split(".")[1])];
      const spec = specOf(a.device, a.attribute);
      a.value = spec?.type === "bool" ? "true" : spec?.choices ? spec.choices[0] : spec?.min ?? "";
    }
  }
  renderBuilder();
});
$("#rule-builder").addEventListener("input", (ev) => {
  // Metin/sayı alanlarında yazarken yalnızca önizlemeyi güncelle (odak kaybolmasın)
  if (ev.target.dataset.b && ev.target.tagName === "INPUT" && ev.target.type !== "checkbox") {
    setPath(builder.model, ev.target.dataset.b, ev.target.value);
    $("#rule-preview").textContent = JSON.stringify(builderToRule(builder.model), null, 2);
  }
});
$("#rule-builder").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-bact]");
  if (!b) return;
  ev.preventDefault();
  ev.stopPropagation();
  if (b.dataset.bact === "add") builder.model.actions.push({ ...builder.fresh().actions[0] });
  if (b.dataset.bact === "remove") builder.model.actions.splice(Number(b.dataset.i), 1);
  renderBuilder();
});
$("#builder-save").onclick = async () => {
  $("#rule-error").textContent = "";
  try {
    await api("/api/rules", { method: "POST", body: builderToRule(builder.model) });
    toast("Kural kaydedildi ✓");
    builder.model = builder.fresh();
    renderRules();
  } catch (e) { $("#rule-error").textContent = e.message; }
};
$("#builder-reset").onclick = () => { builder.model = builder.fresh(); renderBuilder(); };
$("#builder-to-json").onclick = () => {
  $("#rule-json").value = JSON.stringify(builderToRule(builder.model), null, 2);
  switchRuleTab("json");
};
function switchRuleTab(tab) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tab));
  $("#tab-builder").classList.toggle("hidden", tab !== "builder");
  $("#tab-json").classList.toggle("hidden", tab !== "json");
}
$$(".tab").forEach((t) => { t.onclick = (ev) => { ev.stopPropagation(); switchRuleTab(t.dataset.tab); }; });

// ------------------------------------------------------------- başlangıç
if (state.token) login(state.token); else $("#login").classList.remove("hidden");
