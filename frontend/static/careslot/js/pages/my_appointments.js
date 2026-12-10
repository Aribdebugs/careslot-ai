/* Patient: "My appointments" (FR-08, FR-09, FR-13, FR-16).
 * Tabs with counts, the next visit with its live wait estimate, cancel, reschedule,
 * and (from Day 9) payment status and rating. */
(function () {
  const { api, html, setHTML, $, $$, fmt, badge, toast, modal, withBusy, t, icon, avatar } = CS;
  let tab = CS.params().get("tab") || "upcoming";
  let waitTimer = null;

  const dateBox = (iso) => { const d = fmt.parse(iso); return html`<div class="date-box"><b>${d.getDate()}</b><small>${fmt.shortDate(iso).split(" ")[1]}</small></div>`; };

  const row = (a) => html`<div class="appt-row">
    ${dateBox(a.slot.slot_date)}
    <div class="person">${avatar(a.doctor.name, a.doctor.photo)}<div style="min-width:0"><b>${a.doctor.name}</b><span class="sub muted">${a.doctor.specialization} · ${a.doctor.department}</span></div></div>
    <div class="when-col"><b>${fmt.weekday(a.slot.slot_date)}, ${fmt.time(a.slot.start_time)}</b>
      <div class="row" style="gap:6px;margin-top:4px">${badge.status(a)}${a.paid ? html`<span class="badge ok">${t("Paid")}</span>` : ""}</div>
      <div class="code">${a.code} · ${fmt.money(a.fee)}</div>
      ${a.my_review ? html`<div><span class="stars">${fmt.stars(a.my_review.stars)}</span> <small class="muted">${t("Your rating")}</small></div>` : ""}</div>
    <div class="actions">
      ${a.can_change ? html`<a class="btn secondary small" href="/book/${a.doctor.id}/?reschedule=${a.id}">${t("Reschedule")}</a>
        <button class="btn ghost small" style="color:var(--danger)" data-cancel="${a.id}">${t("Cancel")}</button>` : ""}
      ${a.can_review ? html`<button class="btn soft small" data-review="${a.id}">${icon("star", "sm")} ${t("Rate visit")}</button>` : ""}
    </div>
  </div>`;

  function renderNext(a) {
    if (!a) { setHTML("#next", ""); return; }
    setHTML("#next", html`<div class="next-card">
      <div class="date-box"><b>${fmt.parse(a.slot.slot_date).getDate()}</b><small>${fmt.shortDate(a.slot.slot_date).split(" ")[1]}</small></div>
      <div><small style="opacity:.85">${t("Your next visit")}</small><h2>${a.doctor.name}</h2>
        <div>${fmt.date(a.slot.slot_date)} · ${fmt.time(a.slot.start_time)} · ${a.code}</div></div>
      <div class="wait-pill" id="wait-pill" data-id="${a.id}"><small class="muted">${t("Estimated wait")}</small><br><b>${t("Shown on the day")}</b></div>
    </div>`);
    refreshWait(a);
  }

  // Same-day wait estimate (FR-13): refreshed every minute while the page is open.
  async function refreshWait(a) {
    clearTimeout(waitTimer);
    const pill = $("#wait-pill");
    if (!pill) return;
    try {
      const w = await api.get(`/api/appointments/${a.id}/wait-time/`);
      if (w.available) {
        setHTML(pill, html`<small class="muted">${t("Estimated wait")} · ${t("updated")} ${fmt.time(w.calculated_at)}</small><br>
          <b>${t("about")} ${w.wait_minutes} ${t("min")}</b> <small>(${t("around")} ${fmt.time(w.estimated_start)})</small><br>
          <small class="muted">${w.patients_ahead} ${t("ahead")} × ~${Math.round(w.avg_consult_minutes)} ${t("min each")}</small>`);
      } else if (w.message) {
        setHTML(pill, html`<small class="muted">${t("Estimated wait")}</small><br><b style="font-size:.95rem">${t(w.message)}</b>`);
      }
      waitTimer = setTimeout(() => refreshWait(a), 60000);
    } catch (err) { /* the wait estimate is optional */ }
  }

  async function load() {
    $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    try {
      const data = await api.get(`/api/appointments/?tab=${tab}`);
      Object.entries(data.counts).forEach(([name, n]) => { $(`#c-${name}`).textContent = n; });
      if (tab === "upcoming") renderNext(data.results[0]);
      const empty = { upcoming: t("No upcoming appointments."), completed: t("No past visits yet."), cancelled: t("No cancelled appointments.") };
      setHTML("#list", data.results.length ? data.results.map(row)
        : html`<div class="empty">${icon("calendar")}${empty[tab]} ${tab === "upcoming" ? html`<a href="/doctors/">${t("Find a doctor")}</a>` : ""}</div>`);
    } catch (err) {
      setHTML("#list", html`<div class="alert error">${err.message}</div>`);
    }
  }

  $(".tabs").addEventListener("click", (e) => {
    const button = e.target.closest("[data-tab]");
    if (!button) return;
    tab = button.dataset.tab;
    history.replaceState(null, "", `?tab=${tab}`);
    if (tab !== "upcoming") { clearTimeout(waitTimer); setHTML("#next", ""); }
    load();
  });

  $("#list").addEventListener("click", async (e) => {
    const cancel = e.target.closest("[data-cancel]");
    const review = e.target.closest("[data-review]");
    if (cancel) {
      const ok = await CS.confirm({ title: t("Cancel this appointment?"), body: t("The time is released for other patients. This cannot be undone."),
        ok: t("Cancel appointment"), danger: true });
      if (!ok) return;
      try { await api.post(`/api/appointments/${cancel.dataset.cancel}/cancel/`); toast(t("Appointment cancelled."), "ok"); load(); }
      catch (err) { toast(err.message, "error"); }
    }
    if (review) rate(review.dataset.review);
  });

  function rate(id) {
    const dlg = modal(html`<h2>${t("Rate your visit")}</h2>
      <div class="field"><label>${t("Stars")}</label><div class="row" id="star-row">
        ${[1, 2, 3, 4, 5].map((n) => html`<button type="button" class="btn secondary small" data-star="${n}" aria-label="${n}">${n} ★</button>`)}</div></div>
      <div class="field"><label for="comment">${t("Comment")} <small>(${t("optional")})</small></label><textarea id="comment" maxlength="500"></textarea></div>
      <div class="row end"><button class="btn secondary" data-close>${t("Back")}</button><button class="btn" data-ok disabled>${t("Submit rating")}</button></div>`);
    let stars = 0;
    const ok = dlg.el.querySelector("[data-ok]");
    dlg.el.querySelector("#star-row").addEventListener("click", (e) => {
      const b = e.target.closest("[data-star]");
      if (!b) return;
      stars = Number(b.dataset.star);
      dlg.el.querySelectorAll("[data-star]").forEach((x) => x.classList.toggle("secondary", Number(x.dataset.star) > stars));
      ok.disabled = false;
    });
    ok.addEventListener("click", () => withBusy(ok, async () => {
      try {
        await api.post(`/api/appointments/${id}/review/`, { stars, comment: dlg.el.querySelector("#comment").value });
        dlg.close(); toast(t("Thank you for your rating."), "ok"); load();
      } catch (err) { toast(err.message, "error"); }
    }));
  }

  load();
})();
