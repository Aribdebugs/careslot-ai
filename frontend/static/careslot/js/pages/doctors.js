/* Find a doctor (FR-06.01, FR-06.02): department, date and text filters, sorting, cards. */
(async function () {
  const { api, html, setHTML, $, fmt, qs, t, icon } = CS;
  const filters = $("#filters");
  const params = CS.params();
  let doctors = [];
  $("#date").min = fmt.today();

  try {
    const departments = await api.get("/api/departments/");
    $("#department").insertAdjacentHTML("beforeend", departments.map((d) => String(html`<option value="${d.id}">${d.name}</option>`)).join(""));
  } catch (err) { /* the search still works without the list */ }
  ["q", "department", "date", "sort"].forEach((name) => { if (params.get(name)) filters.elements[name].value = params.get(name); });

  const SORTS = {
    name: (a, b) => a.name.localeCompare(b.name),
    rating: (a, b) => (b.rating || 0) - (a.rating || 0),
    experience: (a, b) => b.experience_years - a.experience_years,
    fee: (a, b) => a.consultation_fee - b.consultation_fee,
    soonest: (a, b) => (a.next_available || "9999").localeCompare(b.next_available || "9999"),
  };

  function render() {
    const sorted = [...doctors].sort(SORTS[filters.elements.sort.value] || SORTS.name);
    $("#count").textContent = `${sorted.length} ${sorted.length === 1 ? t("doctor") : t("doctors")}`;
    setHTML("#results", sorted.length ? sorted.map(CS.doctorCard)
      : html`<div class="card empty" style="grid-column:1/-1">${icon("search")}${t("No doctors match. Try another date or department.")}</div>`);
  }

  async function search() {
    const f = { q: filters.elements.q.value.trim(), department: filters.elements.department.value, date: filters.elements.date.value };
    history.replaceState(null, "", "/doctors/" + qs({ ...f, sort: filters.elements.sort.value === "name" ? "" : filters.elements.sort.value }));
    setHTML("#results", [1, 2, 3].map(() => html`<div class="card"><div class="skeleton" style="height:240px"></div></div>`));
    try {
      doctors = await api.get("/api/doctors/" + qs(f));
      render();
    } catch (err) {
      setHTML("#results", html`<div class="alert error">${err.message}</div>`);
    }
  }

  let timer;
  filters.addEventListener("input", (e) => {
    if (e.target.name === "sort") return render();
    clearTimeout(timer);
    timer = setTimeout(search, e.target.name === "q" ? 300 : 0);
  });
  filters.addEventListener("submit", (e) => { e.preventDefault(); search(); });
  search();
})();
