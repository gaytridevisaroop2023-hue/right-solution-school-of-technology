const menuButton = document.querySelector(".menu-toggle");
const navigation = document.querySelector(".main-nav");

const closeMobileNav = () => {
  if (!navigation || !navigation.classList.contains("nav-open")) return;
  navigation.classList.remove("nav-open");
  menuButton?.setAttribute("aria-expanded", "false");
};

menuButton?.addEventListener("click", () => {
  const isOpen = navigation.classList.toggle("nav-open");
  menuButton.setAttribute("aria-expanded", String(isOpen));
});

navigation?.querySelectorAll("a").forEach((link) => {
  link.addEventListener("click", closeMobileNav);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeMobileNav();
});

document.addEventListener("click", (event) => {
  if (!navigation || !navigation.classList.contains("nav-open")) return;
  if (!event.target.closest(".site-header")) closeMobileNav();
});

// Password visibility toggle on auth forms
document.querySelectorAll("[data-toggle-password]").forEach((toggle) => {
  toggle.addEventListener("click", () => {
    const field = toggle.closest(".password-field");
    const input = field?.querySelector("input");
    if (!input) return;
    const isHidden = input.type === "password";
    input.type = isHidden ? "text" : "password";
    toggle.textContent = isHidden ? "Hide" : "Show";
    toggle.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
  });
});

// Dismiss flash notifications
document.querySelectorAll(".flash-close").forEach((btn) => {
  btn.addEventListener("click", () => {
    btn.closest(".flash")?.remove();
  });
});

// Homepage course category filters
const filterButtons = document.querySelectorAll("[data-course-filter]");
const courseCards = document.querySelectorAll("[data-course-category]");
if (filterButtons.length && courseCards.length) {
  filterButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const category = button.dataset.courseFilter;
      filterButtons.forEach((b) => {
        b.classList.remove("is-active");
        b.setAttribute("aria-pressed", "false");
      });
      button.classList.add("is-active");
      button.setAttribute("aria-pressed", "true");
      courseCards.forEach((card) => {
        const show = category === "all" || card.dataset.courseCategory === category;
        card.style.display = show ? "" : "none";
      });
    });
  });
}

// Dashboard section tabs
const tabGroups = document.querySelectorAll("[data-tab-group]");
tabGroups.forEach((group) => {
  const buttons = group.querySelectorAll("[data-tab-target]");
  const panels = group.querySelectorAll("[data-tab-panel]");
  const activateTab = (target) => {
    buttons.forEach((btn) => {
      const active = btn.dataset.tabTarget === target;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    panels.forEach((panel) => {
      const categories = (panel.dataset.tabPanel || "").split(" ");
      panel.style.display = target === "all" || categories.includes(target) ? "" : "none";
    });
  };
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => activateTab(btn.dataset.tabTarget));
  });
  if (window.location.hash === "#profile") {
    const profileBtn = group.querySelector('[data-tab-target="profile"]');
    if (profileBtn) activateTab("profile");
  }
});

// Live search filter for dashboard lists
document.querySelectorAll("[data-filter-input]").forEach((input) => {
  const targetId = input.dataset.filterInput;
  const container = document.getElementById(targetId);
  if (!container) return;
  const items = container.querySelectorAll("[data-filter-item]");
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    items.forEach((item) => {
      const text = (item.textContent || "").toLowerCase();
      item.style.display = !q || text.includes(q) ? "" : "none";
    });
  });
});

// Form validation feedback & loading indicators
const MAX_UPLOAD_BYTES = 80 * 1024 * 1024;
document.querySelectorAll("form").forEach((form) => {
  form.addEventListener("submit", (event) => {
    const existingErr = form.querySelector(".form-client-error");
    if (existingErr) existingErr.remove();

    const fileInputs = form.querySelectorAll('input[type="file"]');
    for (const fileInput of fileInputs) {
      const file = fileInput.files && fileInput.files[0];
      if (file && file.size > MAX_UPLOAD_BYTES) {
        event.preventDefault();
        const err = document.createElement("div");
        err.className = "form-client-error";
        err.setAttribute("role", "alert");
        err.textContent = "Selected file exceeds the 80 MB upload limit. Please choose a smaller file.";
        form.appendChild(err);
        return;
      }
    }

    const submitBtn = form.querySelector('button[type="submit"], button:not([type])');
    if (submitBtn && !submitBtn.classList.contains("is-loading")) {
      submitBtn.classList.add("is-loading");
      submitBtn.setAttribute("aria-busy", "true");
      submitBtn.disabled = true;
      const isMultipart = form.enctype === "multipart/form-data";
      if ((submitBtn.textContent || "").trim().length > 2) {
        submitBtn.dataset.originalLabel = submitBtn.textContent;
        submitBtn.textContent = isMultipart ? "Uploading..." : "Saving...";
      }
    }
  });
});

// Restore button state when navigating back via bfcache
window.addEventListener("pageshow", (event) => {
  if (!event.persisted) return;
  document.querySelectorAll("button.is-loading").forEach((btn) => {
    btn.classList.remove("is-loading");
    btn.removeAttribute("aria-busy");
    btn.disabled = false;
    if (btn.dataset.originalLabel) {
      btn.textContent = btn.dataset.originalLabel;
    }
  });
});
