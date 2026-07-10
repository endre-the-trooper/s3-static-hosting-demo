// Simple, dependency-free enhancements for the static site.
// Runs entirely in the browser — no build step, no backend.

(function () {
  "use strict";

  var STORAGE_KEY = "s3-demo-theme";
  var root = document.documentElement;
  var toggle = document.querySelector(".theme-toggle");

  // --- Theme handling -------------------------------------------------
  function applyTheme(theme) {
    if (theme === "light") {
      root.setAttribute("data-theme", "light");
      if (toggle) toggle.textContent = "☀️";
    } else {
      root.removeAttribute("data-theme");
      if (toggle) toggle.textContent = "🌙";
    }
  }

  var saved = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
  } catch (e) {
    // localStorage may be unavailable (private mode / disabled) — ignore.
  }
  applyTheme(saved || "dark");

  if (toggle) {
    toggle.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      applyTheme(next);
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch (e) {
        // Persisting the preference is best-effort only.
      }
    });
  }

  // --- Live clock -----------------------------------------------------
  var clock = document.getElementById("clock");
  if (clock) {
    var tick = function () {
      clock.textContent = "It is " + new Date().toLocaleString();
    };
    tick();
    setInterval(tick, 1000);
  }
})();
