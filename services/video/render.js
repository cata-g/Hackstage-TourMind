// Render logic of the video service (11 §10): props -> presigned URLs -> Remotion -> metadata-free file in MinIO.
import { execFile } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { Client } from "minio";

const run = promisify(execFile);
const here = path.dirname(fileURLToPath(import.meta.url));
const ENTRY = path.join(here, "src", "index.jsx");
const OUTPUT_BUCKET = "renders";
const URL_TTL_S = 3600;

export class RequestError extends Error {
  name = "RequestError";
  status = 400;
}

let minioClient;
const minio = () => {
  if (!minioClient) {
    const url = new URL(process.env.MINIO_ENDPOINT || "http://localhost:9000");
    minioClient = new Client({
      endPoint: url.hostname,
      port: Number(url.port || (url.protocol === "https:" ? 443 : 80)),
      useSSL: url.protocol === "https:",
      accessKey: process.env.MINIO_ROOT_USER || "tourmind",
      secretKey: process.env.MINIO_ROOT_PASSWORD || "tourmind-secret",
      region: "us-east-1", // fixed: no bucket-location lookup, URLs are signed offline
    });
  }
  return minioClient;
};

// `<bucket>/<object key>`, the convention of the props (see worker/montage/props.py)
const splitKey = (value, what) => {
  const i = typeof value === "string" ? value.indexOf("/") : -1;
  if (i <= 0 || i === value.length - 1) throw new RequestError(`${what}: expected "<bucket>/<key>", got ${JSON.stringify(value)}`);
  return [value.slice(0, i), value.slice(i + 1)];
};

const presign = async (value, what) => {
  const [bucket, key] = splitKey(value, what);
  return minio().presignedGetObject(bucket, key, URL_TTL_S);
};

// Remotion's bundle is built once and reused (11 §10: props change, the project does not). Built lazily so that
// /health stays instant and the service starts without touching webpack.
let bundlePromise;
const getBundle = async () => {
  if (!bundlePromise) {
    bundlePromise = import("@remotion/bundler").then(({ bundle }) => bundle({ entryPoint: ENTRY })).catch((err) => {
      bundlePromise = undefined;
      throw err;
    });
  }
  return bundlePromise;
};

// REMOTION_BROWSER_EXECUTABLE points at an existing Chrome Headless Shell. Without it Remotion downloads one on the
// first render (not at image build time, to keep `docker compose up --build` fast and reliable).
const browserOptions = () =>
  process.env.REMOTION_BROWSER_EXECUTABLE
    ? { browserExecutable: process.env.REMOTION_BROWSER_EXECUTABLE }
    : {};

const chromium = { enableMultiProcessOnLinux: true, gl: "swangle" };

const ffmpegBin = () => process.env.FFMPEG_BIN || "ffmpeg";
const ffprobeBin = () => process.env.FFPROBE_BIN || "ffprobe";

// No date, location or tool tags in anything we publish (01 §5, 11 §10.8).
const stripMetadata = async (input, output) => {
  await run(ffmpegBin(), [
    "-hide_banner", "-nostdin", "-y", "-i", input,
    "-map", "0", "-map_metadata", "-1", "-map_chapters", "-1",
    "-c", "copy", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
    "-movflags", "+faststart", output,
  ]);
};

const probe = async (file) => {
  const { stdout } = await run(ffprobeBin(), ["-v", "error", "-print_format", "json", "-show_format", "-show_streams", file]);
  const info = JSON.parse(stdout);
  const video = info.streams.find((s) => s.codec_type === "video");
  return { duration_s: Number(info.format.duration), width: video.width, height: video.height };
};

const upload = async (file, bucketAndKey, contentType) => {
  const [bucket, key] = splitKey(bucketAndKey, "output_key");
  if (bucket !== OUTPUT_BUCKET) throw new RequestError(`output_key must be in the "${OUTPUT_BUCKET}" bucket`);
  await minio().fPutObject(bucket, key, file, { "Content-Type": contentType });
  return key;
};

const requireProps = (props) => {
  if (!props || typeof props !== "object") throw new RequestError("props are required");
  for (const k of ["fps", "width", "height", "audio", "shots"]) {
    if (props[k] === undefined) throw new RequestError(`props.${k} is required`);
  }
  if (!Array.isArray(props.shots) || props.shots.length === 0) throw new RequestError("props.shots must not be empty");
};

const renderVideo = async ({ props, output_key }, work) => {
  requireProps(props);
  const { renderMedia, selectComposition } = await import("@remotion/renderer");
  const serveUrl = await getBundle();

  const inputProps = {
    ...props,
    audio: { ...props.audio, src: await presign(props.audio.key, "audio.key") },
    shots: await Promise.all(props.shots.map(async (s, i) => ({ ...s, src: await presign(s.src_key, `shots[${i}].src_key`) }))),
    overlay: props.overlay ? { ...props.overlay, src: await presign(props.overlay.key, "overlay.key") } : null,
  };
  const options = { serveUrl, inputProps, ...browserOptions() };
  const composition = await selectComposition({ ...options, id: "Montage" });
  const raw = path.join(work, "raw.mp4");
  await renderMedia({
    composition,
    serveUrl,
    inputProps,
    codec: "h264",
    audioCodec: "aac",
    crf: 18,
    outputLocation: raw,
    chromiumOptions: chromium,
    ...browserOptions(),
  });
  const clean = path.join(work, "clean.mp4");
  await stripMetadata(raw, clean);
  const info = await probe(clean);
  const key = await upload(clean, output_key, "video/mp4");
  return { key, ...info };
};

const renderPoster = async ({ props, output_key }, work) => {
  if (!props || !props.image || !props.image.key) throw new RequestError("props.image.key is required");
  const { renderStill, selectComposition } = await import("@remotion/renderer");
  const serveUrl = await getBundle();
  const inputProps = {
    image: { ...props.image, src: await presign(props.image.key, "image.key") },
    lines: props.lines || [],
    template: props.template ? { ...props.template, src: await presign(props.template.key, "template.key") } : null,
  };
  const options = { serveUrl, inputProps, ...browserOptions() };
  const composition = await selectComposition({ ...options, id: "Poster" });
  const out = path.join(work, "poster.jpg");
  await renderStill({ composition, serveUrl, inputProps, output: out, imageFormat: "jpeg", jpegQuality: 92, chromiumOptions: chromium, ...browserOptions() });
  const key = await upload(out, output_key, "image/jpeg");
  return { key, width: composition.width, height: composition.height };
};

// One render at a time: Chrome plus FFmpeg already use every core, and the laptop also runs the rest of the stack.
let queue = Promise.resolve();

export const render = (request) => {
  const job = queue.then(async () => {
    if (!request || (request.kind !== "video" && request.kind !== "poster")) {
      throw new RequestError('kind must be "video" or "poster"');
    }
    const work = await mkdtemp(path.join(tmpdir(), "tm-render-"));
    try {
      return request.kind === "video" ? await renderVideo(request, work) : await renderPoster(request, work);
    } finally {
      await rm(work, { recursive: true, force: true });
    }
  });
  queue = job.catch(() => {});
  return job;
};
