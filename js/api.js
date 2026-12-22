/* Clean Fetch helper for Prateekkevlog REST API.
   GETs retry with a timeout: Render kabhi slow/cold hota hai, ek failed
   fetch se site blank/static nahi honi chahiye. */
window.PKV_API = {
  async request(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const attempts = method === "GET" ? 4 : 1;
    let lastErr = null;
    for (let i = 0; i < attempts; i++) {
      const ctrl = "AbortController" in window ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), 20000) : null;
      try {
        const opts = {
          credentials: "same-origin",
          cache: method === "GET" ? "no-store" : "default",
          headers: { "Content-Type": "application/json", ...(options.headers || {}) },
          ...options,
          ...(ctrl ? { signal: ctrl.signal } : {})
        };
        const res = await fetch(path, opts);
        const isJson = (res.headers.get("content-type") || "").includes("application/json");
        const data = isJson ? await res.json() : await res.text();
        if (!res.ok) {
          const err = new Error((data && data.error) || `Request failed (${res.status})`);
          err.status = res.status;
          err.data = data;
          throw err;
        }
        return data;
      } catch (err) {
        lastErr = err;
        if (i < attempts - 1) await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
      } finally {
        if (timer) clearTimeout(timer);
      }
    }
    throw lastErr;
  },
  get(path) { return this.request(path, { method: "GET" }); },
  post(path, body) { return this.request(path, { method: "POST", body: JSON.stringify(body || {}) }); },
  put(path, body) { return this.request(path, { method: "PUT", body: JSON.stringify(body || {}) }); },
  patch(path, body) { return this.request(path, { method: "PATCH", body: JSON.stringify(body || {}) }); },
  del(path) { return this.request(path, { method: "DELETE" }); }
};
