// Disable Hazy's album-art background layer so Hyprland blurs your live wallpaper instead.
(function noHazyAlbumBg() {
  const STYLE_ID = "no-hazy-album-bg-override";
  const CSS = `
    html body .Root__top-container::before,
    html body #main .Root__top-container::before {
      display: none !important;
      content: none !important;
      background-image: none !important;
      background: transparent !important;
      opacity: 0 !important;
    }

    html,
    body,
    .Root__top-container {
      background-color: #0e0f11 !important;
      background-image: none !important;
    }
  `;

  function inject() {
    let el = document.getElementById(STYLE_ID);
    if (!el) {
      el = document.createElement("style");
      el.id = STYLE_ID;
      el.textContent = CSS;
      document.head.appendChild(el);
    } else if (document.head.lastElementChild !== el) {
      document.head.appendChild(el);
    }
  }

  inject();
  const observer = new MutationObserver(() => inject());
  observer.observe(document.head, { childList: true });
})();
