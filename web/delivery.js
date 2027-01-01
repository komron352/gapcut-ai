/* Getting the finished video to the user. Telegram's in-app browser ignores blob
   downloads, so the file goes to the chat or through Telegram's own downloader. */
window.GapcutDelivery = (function () {
  const app = window.Telegram && Telegram.WebApp;

  async function call(api, path, options) {
    const response = await fetch(api + path, Object.assign({
      headers: { "X-Init-Data": (app && app.initData) || "" }
    }, options || {}));
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Ошибка сервера (" + response.status + ")");
    return data;
  }
  const getJob = (api, id) => call(api, "/api/jobs/" + encodeURIComponent(id));

  // Wait until the server reports whether the chat message was delivered.
  async function waitSent(api, id) {
    const end = Date.now() + 10 * 60 * 1000;
    while (Date.now() < end) {
      const job = await getJob(api, id);
      if (job.delivery === "sent") return;
      if (job.delivery === "failed") throw new Error(job.delivery_error || "Видео ба чат нарафт.");
      await new Promise(resolve => setTimeout(resolve, 2500));
    }
    throw new Error("Telegram ҷавоб надод. Боз кӯшиш кунед.");
  }
  async function sendToChat(api, id) {
    await call(api, "/api/jobs/" + encodeURIComponent(id) + "/send", { method: "POST" });
    await waitSent(api, id);
  }
  async function download(api, id) {
    const job = await getJob(api, id);
    if (!job.file_url) throw new Error("Видео дигар дар сервер нест.");
    const url = api + job.file_url;
    if (app && app.downloadFile && app.isVersionAtLeast && app.isVersionAtLeast("8.0")) {
      app.downloadFile({ url: url, file_name: "OSONI_MONTAGE.mp4" });
    } else if (app && app.openLink) {
      app.openLink(url);
    } else {
      window.open(url, "_blank");
    }
  }
  return { sendToChat, waitSent, download };
})();
