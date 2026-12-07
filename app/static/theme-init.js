/* Runs before first paint to apply persisted theme & language without FOUC (strict CSP-compatible, no inline script). */
(function () {
  try {
    if (localStorage.getItem("stonkarr_theme") === "light") {
      document.documentElement.setAttribute("data-theme", "light");
    }
    var lang = localStorage.getItem("stonkarr_lang");
    if (lang === "de" || lang === "en") {
      document.documentElement.lang = lang;
    }
  } catch (e) {}
})();
