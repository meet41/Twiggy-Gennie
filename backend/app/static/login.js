(() => {
  const TOKEN_KEY = "twiggy_access_token";

  const authForm = document.querySelector("#auth-form");
  const authError = document.querySelector("#auth-error");
  const authSubmit = document.querySelector("#auth-submit");
  const loginTitle = document.querySelector("#login-title");
  const loginSubtitle = document.querySelector("#login-subtitle");
  const tabSignin = document.querySelector("#tab-signin");
  const tabSignup = document.querySelector("#tab-signup");
  const signupNameWrap = document.querySelector("#signup-name-wrap");
  const signupFields = document.querySelector("#signup-fields");
  const passwordHint = document.querySelector("#password-hint");
  const passwordInput = document.querySelector("#auth-password");
  const togglePassword = document.querySelector("#toggle-password");
  const eyeIcon = document.querySelector("#eye-icon");
  const eyeOffIcon = document.querySelector("#eye-off-icon");
  const allergensInput = document.querySelector("#profile-allergens");
  const allergenChips = document.querySelectorAll(".allergen-chip");

  let signupMode = false;

  if (sessionStorage.getItem(TOKEN_KEY)) {
    window.location.replace("/genie");
    return;
  }

  function showError(message) {
    authError.textContent = message;
    authError.hidden = !message;
  }

  function setMode(isSignup) {
    signupMode = isSignup;
    tabSignin.classList.toggle("active", !isSignup);
    tabSignup.classList.toggle("active", isSignup);
    tabSignin.setAttribute("aria-selected", String(!isSignup));
    tabSignup.setAttribute("aria-selected", String(isSignup));
    signupNameWrap.hidden = !isSignup;
    signupFields.hidden = !isSignup;
    if (passwordHint) passwordHint.hidden = !isSignup;
    loginTitle.textContent = isSignup ? "Create your account" : "Welcome back";
    loginSubtitle.textContent = isSignup
      ? "Set your diet, allergens, and default budget once."
      : "Sign in to continue ordering with Genie.";
    authSubmit.textContent = isSignup ? "Create account" : "Sign in";
    passwordInput.autocomplete = isSignup ? "new-password" : "current-password";
    showError("");
  }

  tabSignin.addEventListener("click", () => setMode(false));
  tabSignup.addEventListener("click", () => setMode(true));

  togglePassword.addEventListener("click", () => {
    const showing = passwordInput.type === "text";
    passwordInput.type = showing ? "password" : "text";
    const nowShowing = !showing;
    eyeIcon.style.display = nowShowing ? "none" : "block";
    eyeOffIcon.style.display = nowShowing ? "block" : "none";
    togglePassword.setAttribute("aria-pressed", String(nowShowing));
    togglePassword.setAttribute(
      "aria-label",
      nowShowing ? "Hide password" : "Show password",
    );
    togglePassword.title = nowShowing ? "Hide password" : "Show password";
  });

  function syncAllergenChips() {
    const selected = new Set(
      String(allergensInput.value || "")
        .split(",")
        .map((item) => item.trim().toLowerCase())
        .filter(Boolean),
    );
    for (const chip of allergenChips) {
      const active = selected.has(chip.dataset.allergen.toLowerCase());
      chip.classList.toggle("selected", active);
      chip.setAttribute("aria-pressed", String(active));
    }
  }

  for (const chip of allergenChips) {
    chip.addEventListener("click", () => {
      const target = chip.dataset.allergen;
      const items = String(allergensInput.value || "")
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean);
      const exists = items.some(
        (item) => item.toLowerCase() === target.toLowerCase(),
      );
      const updated = exists
        ? items.filter((item) => item.toLowerCase() !== target.toLowerCase())
        : [...items, target];
      allergensInput.value = updated.join(", ");
      syncAllergenChips();
    });
  }

  allergensInput.addEventListener("input", syncAllergenChips);

  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    showError("");
    authSubmit.disabled = true;

    const formData = new FormData(authForm);
    const email = String(formData.get("email")).trim();
    const password = String(formData.get("password"));
    let path = "/api/auth/login";
    let body = { email, password };

    if (signupMode) {
      const hasLetter = /[A-Za-z]/.test(password);
      const hasNumber = /\d/.test(password);
      const hasSpecial = /[^A-Za-z0-9\s]/.test(password);
      if (password.length < 8 || !hasLetter || !hasNumber || !hasSpecial) {
        showError(
          "Password must be 8+ characters and include letters, a number, and a special character.",
        );
        authSubmit.disabled = false;
        return;
      }

      path = "/api/auth/signup";
      body = {
        ...body,
        name: String(formData.get("name") || "").trim() || null,
        diet: String(formData.get("diet")),
        city: String(formData.get("city")).trim(),
        allergens: String(formData.get("allergens"))
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        budget: Number(formData.get("budget")),
        address: String(formData.get("address")).trim() || null,
      };
    }

    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || "Authentication failed.");
      }
      sessionStorage.setItem(TOKEN_KEY, result.token);
      window.location.href = "/genie";
    } catch (error) {
      showError(error.message);
      authSubmit.disabled = false;
    }
  });
})();
