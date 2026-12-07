/* Doctor card and doctor detail panel, shared by the landing page and "Find a doctor" (FR-06). */
(function () {
  const { html, icon, avatar, fmt, t, api, modal } = CS;

  const bookUrl = (doctor, slot) => `/book/${doctor.id}/${slot ? `?slot=${slot}` : ""}`;

  CS.doctorCard = (d) => html`<article class="doctor-card">
    <div class="cover">${d.rating ? html`<span class="badge plain follow" style="background:#fff;border-color:#fff;color:var(--ink)"><span class="stars">★</span> ${d.rating}</span>` : ""}</div>
    <div class="body">
      ${avatar(d.name, d.photo, "xl")}
      <h3 class="name">${d.name}</h3>
      <div><span class="tag">${d.specialization}</span></div>
      <p class="about">${d.bio || `${d.qualification} · ${d.department.name}`}</p>
    </div>
    <div class="stats">
      <div class="stat"><span class="ico" style="background:var(--violet-50);color:var(--violet)">${icon("briefcase", "sm")}</span><b>${d.experience_years ? `${d.experience_years} ${t("y")}` : "–"}</b><small>${t("Experience")}</small></div>
      <div class="stat"><span class="ico" style="background:#FFF6E0;color:#D39A06">${icon("star", "sm")}</span><b>${d.rating || "–"}</b><small>${d.rating_count ? `${d.rating_count} ${t("reviews")}` : t("Rating")}</small></div>
      <div class="stat"><span class="ico" style="background:var(--success-50);color:var(--success)">${icon("calendar", "sm")}</span><b>${d.next_available ? fmt.shortDate(d.next_available) : "–"}</b><small>${t("Next free")}</small></div>
    </div>
    <div class="foot">
      <div class="fee">${fmt.money(d.consultation_fee)}<small>${t("per visit")}</small></div>
      <div class="row">
        <button class="btn secondary small" type="button" data-detail="${d.id}">${t("Details")}</button>
        <a class="btn small" href="${bookUrl(d)}">${t("Book")}</a>
      </div>
    </div>
  </article>`;

  CS.doctorDetail = async (doctorId) => {
    const d = await api.get(`/api/doctors/${doctorId}/`);
    const dlg = modal(html`<div class="doctor-detail">
      <div class="dd-cover"></div>
      <div class="dd-head">${avatar(d.name, d.photo, "xl")}
        <div><h2 style="margin:0">${d.name}</h2><div class="muted">${d.specialization} · ${d.department.name}</div></div>
        <button class="icon-btn" data-close aria-label="${t("Close")}" style="margin-left:auto">${icon("x", "sm")}</button></div>
      <div class="dd-stats">
        <div><small>${t("Experience")}</small><b>${d.experience_years ? `${d.experience_years} ${t("years")}` : "–"}</b></div>
        <div><small>${t("Rating")}</small><b>${d.rating ? html`<span class="stars">★</span> ${d.rating} (${d.rating_count})` : t("No ratings yet")}</b></div>
        <div><small>${t("Fee")}</small><b>${fmt.money(d.consultation_fee)}</b></div>
        <div><small>${t("Average visit")}</small><b>${Math.round(d.avg_consult_minutes)} ${t("min")}</b></div>
      </div>
      ${d.qualification ? html`<p><b>${t("Qualification")}:</b> ${d.qualification}</p>` : ""}
      ${d.bio ? html`<p class="muted">${d.bio}</p>` : ""}
      <h3 style="margin-top:8px">${t("Next free times")}</h3>
      <div class="chip-row" id="dd-slots"><span class="muted">${t("Loading…")}</span></div>
      <div class="row end" style="margin-top:20px"><a class="btn" href="${bookUrl(d)}">${t("See all times and book")}</a></div>
    </div>`);
    try {
      const slots = (await api.get(`/api/doctors/${d.id}/slots/`)).slice(0, 8);
      CS.setHTML(dlg.el.querySelector("#dd-slots"), slots.length
        ? slots.map((s) => html`<a class="time-chip" style="display:inline-flex;align-items:center" href="${bookUrl(d, s.id)}">${fmt.shortDate(s.slot_date)} · ${fmt.time(s.start_time)}</a>`)
        : html`<span class="muted">${t("No free times in the next four weeks.")}</span>`);
    } catch (err) { CS.setHTML(dlg.el.querySelector("#dd-slots"), html`<span class="muted">${err.message}</span>`); }
  };

  document.addEventListener("click", (e) => {
    const button = e.target.closest("[data-detail]");
    if (button) CS.doctorDetail(button.dataset.detail).catch((err) => CS.toast(err.message, "error"));
  });
})();
