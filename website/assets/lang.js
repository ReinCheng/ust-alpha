// Keep the reader on the same page when switching between English and 中文.
// English lives at <base>/, Chinese at <base>/zh/; every page exists in both editions.
(function () {
  function relink() {
    var en = document.querySelector('a[hreflang="en"]');
    var zh = document.querySelector('a[hreflang="zh"]');
    if (!en || !zh) return;
    var enBase = new URL(en.getAttribute("href"), location.href).pathname;
    var zhBase = new URL(zh.getAttribute("href"), location.href).pathname;
    var path = location.pathname;
    var rel = path.indexOf(zhBase) === 0 ? path.slice(zhBase.length)
            : path.indexOf(enBase) === 0 ? path.slice(enBase.length) : "";
    en.setAttribute("href", enBase + rel + location.hash);
    zh.setAttribute("href", zhBase + rel + location.hash);
  }
  if (typeof document$ !== "undefined") { document$.subscribe(relink); }
  else { document.addEventListener("DOMContentLoaded", relink); }
})();
