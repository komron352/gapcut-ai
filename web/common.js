/* Shared by all pages: the menu at the bottom and the token balance. */
window.Osoni = (function () {
  const app = window.Telegram && Telegram.WebApp, API = "https://gapcut-ai.onrender.com";
  const names = { ru: ["Монтаж", "Обложка", "Токены"], tg: ["Монтаж", "Обложка", "Токенҳо"] };
  const icons = [
    '<path d="M4 6h16v12H4zM8 6v12M16 6v12M4 10h4M4 14h4M16 10h4M16 14h4"/>',
    '<path d="M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4"/><circle cx="15.5" cy="9" r="1.4"/>',
    '<path d="M12 3l8 6-8 12L4 9zM4 9h16"/>'
  ];
  const pages = ["index.html", "cover.html", "tokens.html"];
  function menu(active, lang) {
    let nav = document.querySelector("nav.menu");
    if (!nav) {
      nav = document.createElement("nav"); nav.className = "menu";
      pages.forEach((page, i) => {
        const a = document.createElement("a"); a.href = page;
        a.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + icons[i] + "</svg><span></span>";
        if (i === active) a.setAttribute("aria-current", "page");
        nav.append(a);
      });
      document.body.append(nav); document.body.classList.add("has-menu");
    }
    nav.querySelectorAll("span").forEach((s, i) => { s.textContent = names[lang][i]; });
  }
  async function call(path, options) {
    let r;
    try { r = await fetch(API + path, Object.assign({ headers: { "X-Init-Data": (app && app.initData) || "" } }, options || {})); }
    catch (e) { throw new Error("Сервер не ответил. / Сервер ҷавоб надод."); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) {
      const error = new Error(typeof data.detail === "string" ? data.detail : "Ошибка (" + r.status + ")");
      error.status = r.status; throw error;
    }
    return data;
  }
  const wallet = () => app && app.initData ? call("/api/wallet") : Promise.resolve(null);
  return { app, API, menu, call, wallet };
})();
