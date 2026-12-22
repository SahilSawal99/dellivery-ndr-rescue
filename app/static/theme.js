// Loaded in the <head> before anything is drawn, so a dark page never flashes white.
// The first visit follows the device; after that, the visitor's own choice is kept.
function setTheme(name) {
  document.documentElement.dataset.theme = name;
  document.querySelector('meta[name="theme-color"]').content = name === "dark" ? "#121212" : "#ffffff";
  document.querySelectorAll("[data-theme-switch]").forEach((button) => button.setAttribute("aria-pressed", String(name === "dark")));
}
const savedTheme = () => { try { return localStorage.getItem("theme"); } catch { return null; } }; // storage can be blocked
const deviceDark = matchMedia("(prefers-color-scheme: dark)");
const wantedTheme = () => savedTheme() || (deviceDark.matches ? "dark" : "light");

setTheme(wantedTheme());
deviceDark.addEventListener("change", () => setTheme(wantedTheme()));
window.addEventListener("storage", () => setTheme(wantedTheme())); // another tab changed it
document.addEventListener("DOMContentLoaded", () => {
  setTheme(wantedTheme());
  document.querySelectorAll("[data-theme-switch]").forEach((button) => button.addEventListener("click", () => {
    const name = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("theme", name); } catch { /* it still changes for this visit */ }
    setTheme(name);
  }));
});
