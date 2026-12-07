/* Landing page: departments and the top-rated doctors. */
(async function () {
  const { api, html, setHTML, icon, t } = CS;
  try {
    const [departments, doctors] = await Promise.all([api.get("/api/departments/"), api.get("/api/doctors/")]);
    setHTML("#departments", departments.map((d) => html`<a class="card dept-card" href="/doctors/?department=${d.id}">
        <span class="ico">${icon("building")}</span><div><b>${d.name}</b><br><small>${d.doctor_count} ${d.doctor_count === 1 ? t("doctor") : t("doctors")}</small></div></a>`));
    const top = [...doctors].sort((a, b) => (b.rating || 0) - (a.rating || 0) || b.experience_years - a.experience_years).slice(0, 3);
    setHTML("#top-doctors", top.map(CS.doctorCard));
  } catch (err) {
    setHTML("#departments", html`<p class="muted">${err.message}</p>`);
  }
})();
