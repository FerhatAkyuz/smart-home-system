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
  me: null, devices: new Map(), rooms: [], scenes: [], roomFilter: "all", view: "dashboard",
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
  const [devices, rooms, scenes, history] = await Promise.all([
    api("/api/devices"), api("/api/rooms"), api("/api/scenes"), api("/api/energy/history"),
  ]);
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
const VIEW_TITLES = {
  dashboard: "Panel", devices: "Cihazlar", scenes: "Sahneler", rules: "Otomasyon", energy: "Enerji",
  security: "Güvenlik", notifications: "Bildirimler", events: "Olay Akışı", users: "Kullanıcılar",
};

function showView(view) {
  state.view = view;
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $(`#view-${view}`).classList.remove("hidden");
  $$("nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  $("#view-title").textContent = VIEW_TITLES[view];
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

function toggle(id, attr, checked, disabled = false) {
  return `<label class="switch"><input type="checkbox" data-id="${esc(id)}" data-attr="${attr}"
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
      body = `<input type="range" min="0" max="100" value="${s.brightness}" data-id="${id}" data-attr="brightness">
        <div class="meta"><span>Parlaklık %${s.brightness}</span>
        <input type="color" value="${esc(s.color)}" data-id="${id}" data-attr="color"></div>`;
      break;
    case "thermostat":
      body = `<div class="value">${s.current_temperature.toFixed(1)}°C <small class="muted">${
          { heating: "🔥 ısıtıyor", cooling: "❄️ soğutuyor", idle: "beklemede" }[d.hvac_action] || ""}</small></div>
        <div class="stepper"><button class="ghost" data-step="-0.5" data-id="${id}">−</button>
          <b>Hedef ${s.target_temperature.toFixed(1)}°C</b>
          <button class="ghost" data-step="0.5" data-id="${id}">+</button></div>
        <select data-id="${id}" data-attr="mode">${["off", "heat", "cool", "auto", "eco"].map((m) =>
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
      body = `<input type="range" min="0" max="100" value="${s.position}" data-id="${id}" data-attr="position">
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
  }
  const admin = isAdmin() ? `<div class="actions">
      <button class="ghost small" data-online="${id}">${d.online ? "Bağlantıyı kes" : "Bağla"}</button>
      <button class="ghost small" data-remove="${id}">Sil</button></div>` : "";
  return `<div class="device ${on ? "on" : ""} ${d.online ? "" : "offline"}" id="dev-${id}">
    <div class="device-head"><span class="icon">${ICONS[d.type] || "❔"}</span>
      <span class="name">${esc(d.name)}<small>${esc(TYPE_LABELS[d.type])} · ${esc(d.vendor)}${d.online ? "" : " · çevrimdışı"}</small></span>${head}</div>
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
  $("#rule-create").disabled = !manage;
}

const toggleRule = (r) => `<label class="switch"><input type="checkbox" data-rule-toggle="${esc(r.id)}" ${r.enabled ? "checked" : ""}><span></span></label>`;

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
async function renderEnergy() {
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
  const [events, history] = await Promise.all([api("/api/events?limit=80"), api("/api/history?limit=50")]);
  $("#event-stream").innerHTML = events.map(eventRow).join("");
  $("#command-history").innerHTML = history.items.map((h) => `<li><span class="time">${fmtTime(h.executed_at)}</span>
    <span class="topic">${esc(h.actor)}</span><span>${esc(h.description)} ${h.undone ? "<i class='muted'>(geri alındı)</i>" : ""}</span></li>`).join("")
    || '<li class="muted">Henüz komut yok</li>';
}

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
}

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
  if (e.topic.startsWith("security.") && state.view === "security") renderSecurity();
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
  if (ds.view) return showView(ds.view);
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

// ------------------------------------------------------------- başlangıç
if (state.token) login(state.token); else $("#login").classList.remove("hidden");
