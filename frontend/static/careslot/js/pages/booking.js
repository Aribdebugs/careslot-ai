/* Booking page (FR-06.03, FR-07, FR-08.03): calendar and time chips | doctor list | doctor detail.
 *
 *   /book/<doctor>/                      book a new appointment
 *   /book/<doctor>/?slot=<id>            same, with a time already chosen (from the doctor panel)
 *   /book/<doctor>/?reschedule=<appt>    move an existing appointment to another time
 */
(async function () {
  const { api, html, setHTML, $, fmt, toast, modal, withBusy, t, icon, avatar } = CS;
  const script = document.currentScript || $("script[data-doctor-id]");
  const signedIn = script.dataset.signedIn === "1";
  const role = script.dataset.role;
  const params = CS.params();
  const rescheduleId = params.get("reschedule");

  const state = {
    doctorId: Number(script.dataset.doctorId),
    doctor: null,
    doctors: [],
    byDate: {},
    month: null,          // first day of the month shown
    date: null,           // selected ISO date
    slot: null,           // selected slot object
    moving: null,         // appointment being rescheduled
    wantedSlot: Number(params.get("slot")) || null,
  };

  // ------------------------------------------------------------ steps
  function renderSteps() {
    const steps = [t("Doctor"), t("Date"), t("Time"), t("Confirm")];
    const reached = state.slot ? 3 : state.date ? 2 : 1;
    setHTML("#steps", steps.map((name, i) => html`<span class="${i < reached ? "done" : i === reached ? "now" : ""}">${i + 1} · ${name}</span>`));
  }

  // ------------------------------------------------------------ doctor detail (right)
  function renderDetail() {
    const d = state.doctor;
    setHTML("#doctor-detail", html`
      <div class="card-head" style="margin-bottom:4px"><h2>${t("Doctor detail")}</h2></div>
      <div class="dd-photo">${avatar(d.name, d.photo)}</div>
      <div style="text-align:center"><h2 style="margin:0">${d.name}</h2><span class="tag" style="margin-top:6px">${d.specialization}</span>
        <p class="muted" style="margin-top:6px">${d.department.name}</p></div>
      <div class="detail-block"><h3>${icon("briefcase", "sm")} ${t("Experience")}</h3>
        <p class="muted">${d.experience_years ? `${d.experience_years} ${t("years in practice")}` : t("Experience not listed")}${d.qualification ? ` · ${d.qualification}` : ""}</p></div>
      ${d.bio ? html`<div class="detail-block"><h3>${icon("stethoscope", "sm")} ${t("Speciality")}</h3><p class="muted">${d.bio}</p></div>` : ""}
      <div class="detail-block"><h3>${icon("star", "sm")} ${t("Reviews")}</h3>
        <p>${d.rating ? html`<span class="stars">${fmt.stars(d.rating)}</span> <b>${d.rating}</b> <small>(${d.rating_count})</small>` : html`<span class="muted">${t("No ratings yet")}</span>`}</p>
        ${(d.recent_reviews || []).slice(0, 2).map((r) => html`<div class="review"><span class="stars">${fmt.stars(r.stars)}</span> ${r.comment || ""}</div>`)}</div>
      <div class="detail-block row between"><span class="muted">${t("Fee per visit")}</span><b style="font-size:1.15rem">${fmt.money(d.consultation_fee)}</b></div>`);
  }

  // ------------------------------------------------------------ doctor list (center)
  function renderDoctorList() {
    if (state.moving) { $("#center").classList.add("hidden"); return; }
    const text = $("#doc-search").value.trim().toLowerCase();
    const list = state.doctors.filter((d) => !text || `${d.name} ${d.specialization} ${d.department.name}`.toLowerCase().includes(text));
    setHTML("#doctor-list", list.length ? list.map((d) => html`<div class="doc-mini ${d.id === state.doctorId ? "selected" : ""}">
        <div class="top">${avatar(d.name, d.photo, "lg")}<div><b>${d.name}</b><small>${d.specialization}</small></div></div>
        <div class="meta"><span><b>${fmt.money(d.consultation_fee)}</b> / ${t("visit")}</span><span>${d.rating ? html`<span class="stars">★</span> ${d.rating}` : ""}</span></div>
        <div class="meta"><span>${d.next_available ? `${t("Next free")}: ${fmt.shortDate(d.next_available)}` : t("No free times")}</span></div>
        <button class="btn ${d.id === state.doctorId ? "soft" : "secondary"} small block" type="button" data-pick="${d.id}">${d.id === state.doctorId ? t("Selected") : t("Choose")}</button>
      </div>`) : html`<div class="empty">${t("No doctors match.")}</div>`);
  }

  // ------------------------------------------------------------ calendar (left)
  function renderCalendar() {
    const m = state.month;
    const first = new Date(m.getFullYear(), m.getMonth(), 1);
    const daysInMonth = new Date(m.getFullYear(), m.getMonth() + 1, 0).getDate();
    const lead = (first.getDay() + 6) % 7; // weeks start on Monday
    const today = fmt.today();
    const dates = Object.keys(state.byDate).sort();
    const minMonth = new Date(); minMonth.setDate(1);
    const last = dates.length ? fmt.parse(dates[dates.length - 1]) : new Date();
    const canPrev = first > new Date(minMonth.getFullYear(), minMonth.getMonth(), 1);
    const canNext = new Date(m.getFullYear(), m.getMonth() + 1, 1) <= last;
    const cells = [];
    for (let i = 0; i < lead; i++) cells.push(html`<span></span>`);
    for (let day = 1; day <= daysInMonth; day++) {
      const iso = fmt.iso(new Date(m.getFullYear(), m.getMonth(), day));
      const has = Boolean(state.byDate[iso]);
      const cls = [has ? "has" : "", iso === state.date ? "sel" : "", iso === today ? "today" : ""].join(" ");
      cells.push(html`<button type="button" class="${cls}" ${has ? CS.raw(`data-date="${iso}"`) : CS.raw("disabled")}
        aria-label="${fmt.date(iso)}${has ? ` · ${state.byDate[iso].length} ${t("free")}` : ""}">${day}</button>`);
    }
    setHTML("#calendar", html`
      <div class="cal-head">
        <button class="icon-btn" type="button" data-month="-1" ${canPrev ? "" : CS.raw("disabled")} aria-label="${t("Previous month")}">${icon("chevron-left", "sm")}</button>
        <b>${fmt.monthYear(m)}</b>
        <button class="icon-btn" type="button" data-month="1" ${canNext ? "" : CS.raw("disabled")} aria-label="${t("Next month")}">${icon("chevron-right", "sm")}</button>
      </div>
      <div class="cal-grid">${["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map((w) => html`<span class="dow">${t(w)}</span>`)}${cells}</div>`);
  }

  function renderTimes() {
    if (!state.date) {
      setHTML("#day-title", "");
      setHTML("#times", html`<div class="empty">${icon("calendar-off")}${t("No free times in the next four weeks. Try another doctor.")}</div>`);
      return;
    }
    setHTML("#day-title", fmt.date(state.date));
    const groups = { Morning: [], Afternoon: [], Evening: [] };
    state.byDate[state.date].forEach((s) => {
      const hour = Number(s.start_time.slice(0, 2));
      groups[hour < 12 ? "Morning" : hour < 17 ? "Afternoon" : "Evening"].push(s);
    });
    setHTML("#times", Object.entries(groups).filter(([, list]) => list.length).map(([name, list]) => html`
      <div class="time-group"><small class="muted">${t(name)}</small>
        <div class="chip-row">${list.map((s) => html`<button type="button" class="time-chip ${state.slot && state.slot.id === s.id ? "selected" : ""}" data-slot="${s.id}">${fmt.time(s.start_time)}</button>`)}</div></div>`));
  }

  function renderConfirm() {
    const button = $("#confirm");
    button.disabled = !state.slot;
    button.textContent = state.slot
      ? `${state.moving ? t("Move to") : t("Book")} ${fmt.shortDate(state.slot.slot_date)} · ${fmt.time(state.slot.start_time)}`
      : t("Choose a time");
  }

  function renderAll() { renderSteps(); renderCalendar(); renderTimes(); renderConfirm(); }

  // ------------------------------------------------------------ loading
  async function loadDoctor(id) {
    state.doctorId = id;
    state.slot = null;
    state.doctor = await api.get(`/api/doctors/${id}/`);
    document.title = `${state.doctor.name} · CareSlot AI`;
    renderDetail();
    renderDoctorList();
    const slots = await api.get(`/api/doctors/${id}/slots/`);
    state.byDate = {};
    slots.forEach((s) => { (state.byDate[s.slot_date] = state.byDate[s.slot_date] || []).push(s); });
    const wanted = state.wantedSlot && slots.find((s) => s.id === state.wantedSlot);
    state.wantedSlot = null;
    state.date = wanted ? wanted.slot_date : (Object.keys(state.byDate).sort()[0] || null);
    state.slot = wanted || null;
    state.month = state.date ? fmt.parse(state.date) : new Date();
    state.month.setDate(1);
    renderAll();
  }

  try {
    if (rescheduleId) {
      state.moving = await api.get(`/api/appointments/${rescheduleId}/`);
      $("#reschedule-note").classList.remove("hidden");
      setHTML("#reschedule-note", html`${icon("calendar")}<span>${t("Moving appointment")} <b>${state.moving.code}</b> ${t("from")}
        ${fmt.date(state.moving.slot.slot_date)}, ${fmt.time(state.moving.slot.start_time)}. ${t("Choose a new time.")}
        <a href="/patient/">${t("Keep the current time")}</a></span>`);
      $("#concerns-field").classList.add("hidden");
    }
    const doctorsPromise = api.get("/api/doctors/");
    await loadDoctor(state.doctorId);
    const all = await doctorsPromise;
    const dept = state.doctor.department.id;
    state.doctors = all.sort((a, b) => (b.department.id === dept) - (a.department.id === dept) || a.name.localeCompare(b.name));
    renderDoctorList();
  } catch (err) {
    setHTML("#doctor-detail", html`<div class="alert error">${t("This doctor is not available for booking.")}</div><a class="btn secondary" href="/doctors/">${t("Back to search")}</a>`);
    return;
  }

  // ------------------------------------------------------------ events
  $("#calendar").addEventListener("click", (e) => {
    const month = e.target.closest("[data-month]");
    if (month) { state.month = new Date(state.month.getFullYear(), state.month.getMonth() + Number(month.dataset.month), 1); renderCalendar(); return; }
    const day = e.target.closest("[data-date]");
    if (day) { state.date = day.dataset.date; state.slot = null; renderAll(); }
  });
  $("#times").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-slot]");
    if (!chip) return;
    state.slot = state.byDate[state.date].find((s) => String(s.id) === chip.dataset.slot);
    renderSteps(); renderTimes(); renderConfirm();
  });
  $("#doctor-list").addEventListener("click", async (e) => {
    const pick = e.target.closest("[data-pick]");
    if (!pick || Number(pick.dataset.pick) === state.doctorId) return;
    history.replaceState(null, "", `/book/${pick.dataset.pick}/`);
    try { await loadDoctor(Number(pick.dataset.pick)); } catch (err) { toast(err.message, "error"); }
  });
  $("#doc-search").addEventListener("input", renderDoctorList);
  $("#concerns").addEventListener("input", (e) => { $("#count").textContent = e.target.value.length; });

  $("#confirm").addEventListener("click", () => {
    if (!state.slot) return;
    if (!signedIn) { window.location.href = "/login/?next=" + encodeURIComponent(location.pathname + `?slot=${state.slot.id}`); return; }
    if (role !== "patient") { toast(t("Only patient accounts can book appointments."), "error"); return; }
    const d = state.doctor, s = state.slot;
    const dlg = modal(html`<h2>${state.moving ? t("Confirm the new time") : t("Confirm your appointment")}</h2>
      <div class="row" style="gap:12px;margin-bottom:14px">${avatar(d.name, d.photo, "lg")}<div><b>${d.name}</b><br><small class="muted">${d.specialization} · ${d.department.name}</small></div></div>
      <div class="summary">
        <div><span>${t("Date")}</span><b>${fmt.date(s.slot_date)}</b></div>
        <div><span>${t("Time")}</span><b>${fmt.time(s.start_time)} – ${fmt.time(s.end_time)}</b></div>
        <div><span>${t("Fee")}</span><b>${fmt.money(d.consultation_fee)}</b></div>
        ${state.moving ? "" : html`<div><span>${t("Concern")}</span><span>${$("#concerns").value.trim() || "–"}</span></div>`}
      </div>
      <div class="row end"><button class="btn secondary" data-close>${t("Back")}</button><button class="btn" data-ok>${state.moving ? t("Move appointment") : t("Confirm booking")}</button></div>`);
    const ok = dlg.el.querySelector("[data-ok]");
    ok.addEventListener("click", () => withBusy(ok, async () => {
      try {
        const result = state.moving
          ? await api.post(`/api/appointments/${state.moving.id}/reschedule/`, { slot: s.id })
          : await api.post("/api/appointments/", { slot: s.id, concerns: $("#concerns").value });
        dlg.close();
        done(result);
      } catch (err) {
        toast(err.message, "error");
        if (err.status === 409) { dlg.close(); await loadDoctor(state.doctorId); }
      }
    }));
  });

  function done(a) {
    const dlg = modal(html`<div style="text-align:center">
      <span class="avatar lg" style="background:var(--success);margin:0 auto 10px">${icon("check", "lg")}</span>
      <h2>${state.moving ? t("Appointment moved") : t("You're booked!")}</h2>
      <p class="muted">${t("Your appointment code")}</p><p style="font-size:1.4rem;font-weight:800;letter-spacing:.04em">${a.code}</p></div>
      <div class="summary"><div><span>${t("Doctor")}</span><b>${a.doctor.name}</b></div>
        <div><span>${t("When")}</span><b>${fmt.date(a.slot.slot_date)}, ${fmt.time(a.slot.start_time)}</b></div>
        <div><span>${t("Fee")}</span><b>${fmt.money(a.fee)}</b></div></div>
      <p class="muted">${t("On the day, My appointments shows your estimated waiting time.")}</p>
      <a class="btn block" href="/patient/">${t("Go to my appointments")}</a>`);
    dlg.el.closest(".modal-backdrop").addEventListener("click", () => { window.location.href = "/patient/"; });
  }
})();
