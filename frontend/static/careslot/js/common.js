/* CareSlot AI - shared browser helpers used by every page.
 *
 * Everything lives on window.CS:
 *   CS.api.get/post/patch/put/del(url, body)  JSON calls to /api/ with the CSRF token
 *   CS.html`...${value}...`                    builds HTML and escapes every value (XSS-safe)
 *   CS.raw(string)                              marks trusted HTML so CS.html does not escape it
 *   CS.t("English text")                        the text in the visitor's language (Bangla from Day 11)
 *   CS.icon("calendar") / CS.avatar(name, photoUrl, size)
 *   CS.toast(message, "ok" | "error"), CS.confirm({...}), CS.modal(html)
 *   CS.fmt.date / time / money / dateTime / weekday / ...
 *   CS.badge.status(appointment) / CS.badge.risk(risk)
 *   CS.form.values(form) / errors(form, err) / clear(form)
 */
(function () {
  "use strict";

  // ---------------------------------------------------------------- language
  const STRINGS = (() => {
    try { return JSON.parse(document.getElementById("cs-strings").textContent) || {}; } catch (e) { return {}; }
  })();
  const t = (text) => STRINGS[text] || text;

  // ---------------------------------------------------------------- escaping
  class Raw { constructor(value) { this.value = String(value); } toString() { return this.value; } }
  const raw = (value) => new Raw(value);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
  const piece = (value) => {
    if (value instanceof Raw) return value.value;
    if (Array.isArray(value)) return value.map(piece).join("");
    if (value === null || value === undefined || value === false) return "";
    return esc(value);
  };
  function html(strings, ...values) {
    let out = strings[0];
    values.forEach((value, i) => { out += piece(value) + strings[i + 1]; });
    return raw(out);
  }

  const icon = (name, cls = "") => raw(`<svg class="i ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`);

  const PALETTE = ["#2F6BFF", "#7C5CFF", "#0EA5A0", "#E26D3D", "#D9467C", "#3B9B5A", "#B7791F", "#4A63C7"];
  function initials(name) {
    return String(name || "?").replace(/^(Dr|Prof)\.?\s+/i, "").split(/\s+/).filter(Boolean).slice(0, 2)
      .map((p) => p[0]).join("").toUpperCase();
  }
  function avatar(name, photo, size = "") {
    if (photo) return html`<span class="avatar ${size}"><img src="${photo}" alt="${name}"></span>`;
    let hash = 0;
    for (const ch of String(name || "")) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
    const color = PALETTE[hash % PALETTE.length];
    return html`<span class="avatar ${size}" style="background:${color}" aria-hidden="true">${initials(name)}</span>`;
  }

  // ---------------------------------------------------------------- API
  function cookie(name) {
    const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[1]) : "";
  }

  class ApiError extends Error {
    constructor(status, data) {
      super(ApiError.message(status, data));
      this.status = status;
      this.data = data || {};
    }
    static message(status, data) {
      if (!data || typeof data === "string") {
        return status >= 500 ? t("Something went wrong on the server. Please try again.") : t("Request failed.");
      }
      if (data.detail) return typeof data.detail === "string" ? data.detail : Object.values(data.detail).flat().join(" ");
      const first = Object.entries(data)[0];
      if (first) {
        const [field, value] = first;
        const text = Array.isArray(value) ? value.flat().map((v) => (typeof v === "object" ? Object.values(v).flat().join(" ") : v)).join(" ")
          : (typeof value === "object" ? Object.values(value).flat().join(" ") : value);
        return field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
      }
      return t("Request failed.");
    }
  }

  async function request(method, url, body) {
    const options = { method, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    if (method !== "GET") options.headers["X-CSRFToken"] = cookie("csrftoken");
    let response;
    try {
      response = await fetch(url, options);
    } catch (err) {
      throw new ApiError(0, { detail: t("Cannot reach the server. Check your connection.") });
    }
    if (response.status === 204) return null;
    const type = response.headers.get("Content-Type") || "";
    const data = type.includes("application/json") ? await response.json() : await response.text();
    const signedOut = response.status === 401 ||
      (response.status === 403 && data && /credentials were not provided/i.test(data.detail || ""));
    if (signedOut && !url.startsWith("/api/auth/")) {
      window.location.href = "/login/?next=" + encodeURIComponent(location.pathname + location.search);
    }
    if (!response.ok) throw new ApiError(response.status, data);
    return data;
  }

  const api = {
    get: (url) => request("GET", url),
    post: (url, body) => request("POST", url, body ?? {}),
    patch: (url, body) => request("PATCH", url, body),
    put: (url, body) => request("PUT", url, body),
    del: (url) => request("DELETE", url),
  };

  const qs = (params) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v !== "" && v !== null && v !== undefined && v !== false) search.set(k, v); });
    const text = search.toString();
    return text ? "?" + text : "";
  };

  // ---------------------------------------------------------------- formatting
  const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const LONG_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const parseDate = (iso) => { const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
  const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const fmt = {
    date: (iso) => { if (!iso) return ""; const d = parseDate(iso); return `${t(DAYS[d.getDay()])}, ${d.getDate()} ${t(MONTHS[d.getMonth()])} ${d.getFullYear()}`; },
    shortDate: (iso) => { const d = parseDate(iso); return `${d.getDate()} ${t(MONTHS[d.getMonth()])}`; },
    monthYear: (d) => `${t(LONG_MONTHS[d.getMonth()])} ${d.getFullYear()}`,
    weekday: (iso) => t(DAYS[parseDate(iso).getDay()]),
    time: (hhmm) => {
      if (!hhmm) return "";
      const [h, m] = String(hhmm).split(":").map(Number);
      return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
    },
    dateTime: (iso) => {
      if (!iso) return "";
      const d = new Date(iso);
      return `${d.getDate()} ${t(MONTHS[d.getMonth()])} ${d.getFullYear()}, ${fmt.time(`${d.getHours()}:${d.getMinutes()}`)}`;
    },
    money: (value) => "৳" + Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 }),
    percent: (value) => (value === null || value === undefined ? "–" : `${value}%`),
    stars: (rating) => rating ? "★".repeat(Math.round(rating)) + "☆".repeat(5 - Math.round(rating)) : "",
    compact: (n) => (n >= 1000 ? `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k` : String(n)),
    initials,
    parse: parseDate,
    iso: isoDate,
    today: () => isoDate(new Date()),
    addDays: (iso, n) => { const d = parseDate(iso); d.setDate(d.getDate() + n); return isoDate(d); },
  };

  const STATUS_LABELS = { booked: "Booked", in_progress: "In Progress", completed: "Completed", cancelled: "Cancelled", no_show: "No-show" };
  const badge = {
    status: (a) => html`<span class="badge ${a.status}">${t(STATUS_LABELS[a.status] || a.status_label || a.status)}</span>`,
    risk: (risk) => {
      const level = (risk && risk.level) || "unavailable";
      const words = { high: "High risk", medium: "Medium risk", low: "Low risk", unavailable: "Risk unavailable" };
      const title = risk && risk.score !== null && risk.score !== undefined ? `${Math.round(risk.score * 100)}% · ${risk.model_version || ""}` : t("No model score");
      return html`<span class="badge plain risk-${level}" title="${title}">${t(words[level])}</span>`;
    },
  };

  // ---------------------------------------------------------------- UI helpers
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const setHTML = (el, content) => { (typeof el === "string" ? $(el) : el).innerHTML = piece(content); };

  function toast(message, kind = "") {
    let box = $("#toast");
    if (!box) { box = document.createElement("div"); box.id = "toast"; document.body.appendChild(box); }
    const item = document.createElement("div");
    item.className = "msg " + kind;
    item.textContent = message;
    box.appendChild(item);
    setTimeout(() => item.remove(), kind === "error" ? 6000 : 3500);
  }

  function modal(content) {
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = `<div class="modal" role="dialog" aria-modal="true">${piece(content)}</div>`;
    const close = () => { backdrop.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    backdrop.addEventListener("click", (e) => { if (e.target === backdrop || e.target.closest("[data-close]")) close(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(backdrop);
    const first = backdrop.querySelector("input, select, textarea, button:not([data-close])");
    if (first) first.focus();
    return { el: backdrop.firstElementChild, close };
  }

  function confirmDialog({ title, body = "", ok = t("Confirm"), danger = false }) {
    return new Promise((resolve) => {
      const dlg = modal(html`<h2>${title}</h2><div class="muted">${body}</div>
        <div class="row end" style="margin-top:20px">
          <button class="btn secondary" data-close>${t("Back")}</button>
          <button class="btn ${danger ? "danger" : ""}" data-ok>${ok}</button>
        </div>`);
      let answered = false;
      dlg.el.querySelector("[data-ok]").addEventListener("click", () => { answered = true; dlg.close(); resolve(true); });
      const observer = new MutationObserver(() => {
        if (!document.body.contains(dlg.el)) { observer.disconnect(); if (!answered) resolve(false); }
      });
      observer.observe(document.body, { childList: true });
    });
  }

  async function withBusy(button, task) {
    const label = button ? button.innerHTML : "";
    if (button) { button.disabled = true; button.textContent = t("Please wait…"); }
    try { return await task(); } finally { if (button) { button.disabled = false; button.innerHTML = label; } }
  }

  const form = {
    values(formEl) {
      const data = {};
      new FormData(formEl).forEach((value, key) => { data[key] = typeof value === "string" ? value.trim() : value; });
      $$("input[type=checkbox]", formEl).forEach((box) => { if (box.name) data[box.name] = box.checked; });
      return data;
    },
    clear(formEl) {
      $$(".field.invalid", formEl).forEach((f) => f.classList.remove("invalid"));
      $$(".field .error", formEl).forEach((e) => e.remove());
      const alert = $(".form-alert", formEl);
      if (alert) alert.remove();
    },
    errors(formEl, err) {
      form.clear(formEl);
      const data = (err && err.data) || {};
      let shown = false;
      Object.entries(data).forEach(([name, messages]) => {
        const input = formEl.querySelector(`[name="${name}"]`);
        const field = input && input.closest(".field");
        if (!field) return;
        field.classList.add("invalid");
        const div = document.createElement("div");
        div.className = "error";
        div.textContent = Array.isArray(messages) ? messages.flat().join(" ") : String(messages);
        field.appendChild(div);
        shown = true;
      });
      if (!shown) {
        const div = document.createElement("div");
        div.className = "alert error form-alert";
        div.textContent = (err && err.message) || t("Please check the form.");
        formEl.prepend(div);
      }
    },
  };

  // ---------------------------------------------------------------- page chrome
  document.addEventListener("DOMContentLoaded", () => {
    $$("[data-toggle-nav]").forEach((btn) => btn.addEventListener("click", () => {
      const target = $(btn.dataset.toggleNav);
      if (target) target.classList.toggle("open");
    }));
    const userBtn = $("#user-menu-btn");
    if (userBtn) {
      userBtn.addEventListener("click", (e) => { e.stopPropagation(); $("#user-menu").classList.toggle("hidden"); });
      document.addEventListener("click", () => { const m = $("#user-menu"); if (m) m.classList.add("hidden"); });
    }
    $$("[data-logout]").forEach((btn) => btn.addEventListener("click", async () => {
      try { await api.post("/api/auth/logout/"); } finally { window.location.href = "/login/"; }
    }));
    const path = location.pathname;
    $$(".nav-item, .pill-nav a").forEach((a) => {
      const href = a.getAttribute("href");
      if (href === path || (href.length > 1 && path.startsWith(href) && a.dataset.exact === undefined)) a.classList.add("active");
    });
    const dateChip = $("[data-today]");
    if (dateChip) dateChip.textContent = fmt.date(fmt.today());
  });

  window.CS = {
    api, ApiError, qs, html, raw, esc, t, icon, avatar, fmt, badge, $, $$, setHTML, toast, modal,
    confirm: confirmDialog, withBusy, form,
    params: () => new URLSearchParams(location.search),
  };
})();
