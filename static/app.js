const menuButton = document.querySelector(".menu-toggle");
const navigation = document.querySelector(".main-nav");

menuButton?.addEventListener("click", () => {
  const isOpen = navigation.classList.toggle("nav-open");
  menuButton.setAttribute("aria-expanded", String(isOpen));
});
