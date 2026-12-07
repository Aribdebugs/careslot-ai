/* Sign in, registration and profile pages (FR-01, FR-02). */
(function () {
  const { api, $, $$, form, toast, withBusy, t } = CS;

  // ------------------------------------------------------------ sign in
  const loginForm = $("#login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      form.clear(loginForm);
      const data = form.values(loginForm);
      await withBusy(loginForm.querySelector("button"), async () => {
        try {
          const result = await api.post("/api/auth/login/", data);
          const next = CS.params().get("next");
          const safeNext = next && next.startsWith("/") && !next.startsWith("//") ? next : null;
          window.location.href = result.user.must_change_password ? result.redirect_to : (safeNext || result.redirect_to);
        } catch (err) { form.errors(loginForm, err); }
      });
    });
  }

  // ------------------------------------------------------------ register
  const registerForm = $("#register-form");
  if (registerForm) {
    $("#date_of_birth").max = CS.fmt.today();
    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      form.clear(registerForm);
      const data = form.values(registerForm);
      await withBusy(registerForm.querySelector("button"), async () => {
        try {
          await api.post("/api/auth/register/", data);
          const result = await api.post("/api/auth/login/", { email: data.email, password: data.password });
          toast(t("Welcome! Your account is ready."), "ok");
          window.location.href = result.redirect_to;
        } catch (err) { form.errors(registerForm, err); }
      });
    });
  }

  // ------------------------------------------------------------ profile
  const profileForm = $("#profile-form");
  if (profileForm) {
    const mustChange = CS.params().get("change_password");
    api.get("/api/auth/me/").then((me) => {
      CS.setHTML("#me-avatar", CS.avatar(me.name, me.profile && me.profile.photo, "lg"));
      $("#me-name").textContent = me.name;
      $("#me-role").textContent = t({ patient: "Patient", doctor: "Doctor", admin: "Admin" }[me.role]);
      $("#p-email").value = me.email;
      $("#p-name").value = me.name;
      $("#p-phone").value = me.phone || "";
      if (me.role === "patient") {
        $$(".patient-only").forEach((el) => el.classList.remove("hidden"));
        $("#p-address").value = (me.profile && me.profile.address) || "";
      }
      if (me.role === "doctor" && me.profile) {
        $$(".doctor-only").forEach((el) => el.classList.remove("hidden"));
        $("#p-spec").value = me.profile.specialization || "";
        $("#p-qual").value = me.profile.qualification || "";
        $("#doctor-locked").textContent =
          `${t("Department and fee are set by the clinic admin")}: ${me.profile.department}, ${CS.fmt.money(me.profile.consultation_fee)}.`;
      }
      if (me.must_change_password || mustChange) { $("#must-change").classList.remove("hidden"); $("#old_password").focus(); }
    });

    profileForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      form.clear(profileForm);
      const data = {};
      $$("input[name]", profileForm).forEach((input) => {
        if (!input.closest(".hidden")) data[input.name] = input.value.trim();
      });
      await withBusy(profileForm.querySelector("button"), async () => {
        try { await api.patch("/api/auth/me/", data); toast(t("Details saved."), "ok"); }
        catch (err) { form.errors(profileForm, err); }
      });
    });

    const passwordForm = $("#password-form");
    passwordForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      form.clear(passwordForm);
      await withBusy(passwordForm.querySelector("button"), async () => {
        try {
          const result = await api.post("/api/auth/change-password/", form.values(passwordForm));
          toast(t("Password changed."), "ok");
          passwordForm.reset();
          if (!$("#must-change").classList.contains("hidden")) window.location.href = result.redirect_to;
        } catch (err) { form.errors(passwordForm, err); }
      });
    });
  }
})();
