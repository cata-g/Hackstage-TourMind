// Skeleton only: Remotion compositions and the render job loop come in #28.
import { createServer } from "node:http";

const port = Number(process.env.PORT ?? 3100);

createServer((req, res) => {
  if (req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: "video" }));
    return;
  }
  res.writeHead(404).end();
}).listen(port, () => {
  console.log(JSON.stringify({ event: "video_started", port }));
});
