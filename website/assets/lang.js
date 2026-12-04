// Keep the reader on the same page when switching between English and 中文.
// English lives at <base>/, Chinese at <base>/zh/; every page exists in both editions.
// The header gets a one-click switch (the other language's name); Material's dropdown is hidden.
(function () {
  function relink() {
    var en = document.querySelector('a[hreflang="en"]');
    var zh = document.querySelector('a[hreflang="zh"]');
    if (!en || !zh) return;
    var enBase = new URL(en.getAttribute("href"), location.href).pathname;
    var zhBase = new URL(zh.getAttribute("href"), location.href).pathname;
    var path = location.pathname;
    var inZh = path.indexOf(zhBase) === 0;
    var rel = inZh ? path.slice(zhBase.length)
            : path.indexOf(enBase) === 0 ? path.slice(enBase.length) : "";
    en.setAttribute("href", enBase + rel + location.hash);
    zh.setAttribute("href", zhBase + rel + location.hash);

    var target = inZh ? en : zh;
    var toggle = document.querySelector(".lang-toggle");
    if (!toggle) {
      var anchor = document.querySelector(".md-header__inner .md-search")
                || document.querySelector(".md-header__inner .md-header__source");
      if (!anchor) return;
      toggle = document.createElement("a");
      toggle.className = "lang-toggle";
      // the other edition is a separate site: load it fully, outside instant navigation
      toggle.addEventListener("click", function (e) { e.stopPropagation(); });
      anchor.parentNode.insertBefore(toggle, anchor);
    }
    toggle.textContent = inZh ? "English" : "中文";
    toggle.setAttribute("lang", inZh ? "en" : "zh");
    toggle.setAttribute("title", inZh ? "Read this page in English" : "阅读本页中文版");
    toggle.href = target.getAttribute("href");
  }
  if (typeof document$ !== "undefined") { document$.subscribe(relink); }
  else { document.addEventListener("DOMContentLoaded", relink); }
  window.addEventListener("hashchange", relink);
})();
