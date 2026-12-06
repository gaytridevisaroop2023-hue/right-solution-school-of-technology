const menuButton = document.querySelector(".menu-toggle");
const navigation = document.querySelector(".main-nav");

menuButton?.addEventListener("click", () => {
  const isOpen = navigation.classList.toggle("nav-open");
  menuButton.setAttribute("aria-expanded", String(isOpen));
});

// Close mobile menu when a nav link is clicked
navigation?.querySelectorAll("a").forEach((link) => {
  link.addEventListener("click", () => {
    navigation.classList.remove("nav-open");
    menuButton?.setAttribute("aria-expanded", "false");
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
      filterButtons.forEach((b) => b.classList.remove("is-active"));
      button.classList.add("is-active");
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
