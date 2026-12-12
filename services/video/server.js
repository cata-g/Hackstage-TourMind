// Video service: /health, and POST /render (Remotion compositions, 11 §10). The render code is loaded on the first
// request, so the service answers /health at once and starts without webpack or Chrome.
import { createServer } from "node:http";

const port = Number(process.env.PORT ?? 3100);
const MAX_BODY = 4 * 1024 * 1024;

const send = (res, status, body) => {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
};

const readJson = (req) =>
  new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(Object.assign(new Error("body too large"), { status: 413 }));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch {
        reject(Object.assign(new Error("body is not valid JSON"), { status: 400 }));
      }
    });
    req.on("error", reject);
  });

createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    send(res, 200, { status: "ok", service: "video" });
    return;
  }
  if (req.method === "POST" && req.url === "/render") {
    try {
      const body = await readJson(req);
      const { render } = await import("./render.js");
      send(res, 200, await render(body));
    } catch (err) {
      const status = err.status ?? (err.name === "RequestError" ? 400 : 500);
      console.error(JSON.stringify({ event: "render_failed", status, error: String(err.message ?? err).slice(0, 500) }));
      send(res, status, { error: String(err.message ?? err) });
    }
    return;
  }
  res.writeHead(404).end();
}).listen(port, () => {
  console.log(JSON.stringify({ event: "video_started", port }));
});
