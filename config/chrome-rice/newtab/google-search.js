// Syncs the "Google Search theme" toggle and catches Google's rotating dark-grey surface classes.
(function () {
  const ROOT = document.documentElement;
  const GOOGLE_DARK_BG = new Set([
    "rgb(31, 31, 31)",
    "rgb(32, 33, 36)",
    "rgb(25, 25, 25)",
    "rgb(16, 18, 24)"
  ]);
  const GOOGLE_DARK_CARD = new Set([
    "rgb(40, 41, 42)",
    "rgb(41, 42, 45)",
    "rgb(48, 49, 52)",
    "rgb(45, 46, 48)",
    "rgb(36, 37, 40)",
    "rgb(39, 40, 43)"
  ]);

  let enabled = true;

  function applyToggle(isEnabled) {
    enabled = isEnabled;
    ROOT.classList.toggle("rice-gsearch-off", !enabled);
    if (enabled) {
      recolorSurfaces();
    } else {
      document.querySelectorAll("[data-rice-styled]").forEach((el) => {
        el.style.removeProperty("background-color");
        el.style.removeProperty("border-color");
        delete el.dataset.riceStyled;
      });
    }
  }

  function recolorSurfaces() {
    if (!enabled || !document.body) return;
    const nodes = document.querySelectorAll("div, section, nav, aside, header, footer, form");
    for (let i = 0; i < nodes.length; i++) {
      const el = nodes[i];
      if (el.dataset.riceStyled) continue;
      const bg = getComputedStyle(el).backgroundColor;
      if (GOOGLE_DARK_BG.has(bg)) {
        el.style.setProperty("background-color", "#0e0f11", "important");
        el.dataset.riceStyled = "bg";
      } else if (GOOGLE_DARK_CARD.has(bg)) {
        el.style.setProperty("background-color", "#151619", "important");
        el.style.setProperty("border-color", "rgba(208, 210, 207, 0.11)", "important");
        el.dataset.riceStyled = "card";
      }
    }
  }

  if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
    chrome.storage.local.get({ googleSearchTheme: true }, (res) => {
      applyToggle(res.googleSearchTheme !== false);
    });
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local" && changes.googleSearchTheme) {
        applyToggle(changes.googleSearchTheme.newValue !== false);
      }
    });
  }

  const startObserver = () => {
    recolorSurfaces();
    let timer = null;
    const obs = new MutationObserver(() => {
      if (!enabled) return;
      clearTimeout(timer);
      timer = setTimeout(recolorSurfaces, 120);
    });
    obs.observe(document.body, { childList: true, subtree: true });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startObserver, { once: true });
  } else {
    startObserver();
  }
})();
