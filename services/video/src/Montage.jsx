import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

// Props follow contracts/json/remotion_props.schema.json; the render service adds a `src` URL next to every key.
// Dimensions and duration come from the props, so one composition serves 9:16 clips and 16:9 aftermovies.

export const montageMetadata = ({ props }) => ({
  fps: props.fps,
  width: props.width,
  height: props.height,
  durationInFrames: Math.max(1, Math.round(props.audio.duration_s * props.fps)),
});

const KEN_BURNS_END = 1.12; // 11 §10.4: zoom from 1.00 to 1.12 over the shot
const VIDEO_ZOOM = 1.08;
const FLASH_FRAMES = 6;
const CARD_FADE_FRAMES = 8;

const dbToGain = (db) => Math.pow(10, (db || 0) / 20);

const scaleFor = (effect, kind, progress) => {
  if (kind === "photo") {
    if (effect === "photo_dump") return interpolate(progress, [0, 1], [1.0, 1.04]);
    return interpolate(progress, [0, 1], [1.0, KEN_BURNS_END]); // ken_burns, and the default for a photo
  }
  if (effect === "zoom_in") return interpolate(progress, [0, 1], [1.0, VIDEO_ZOOM]);
  if (effect === "zoom_out") return interpolate(progress, [0, 1], [VIDEO_ZOOM, 1.0]);
  return 1.0; // none, flash, and the P2 effects (speed_ramp, parallax) are plain here
};

const Shot = ({ shot }) => {
  const frame = useCurrentFrame(); // relative to the Sequence
  const progress = shot.duration_frames > 1 ? frame / (shot.duration_frames - 1) : 0;
  const scale = scaleFor(shot.effect, shot.kind, progress);
  const fill = { width: "100%", height: "100%", objectFit: "cover" };
  const flash = shot.effect === "flash" ? interpolate(frame, [0, FLASH_FRAMES], [0.85, 0], { extrapolateRight: "clamp" }) : 0;
  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "#000" }}>
      <AbsoluteFill style={{ transform: `scale(${scale})` }}>
        {shot.kind === "video" ? (
          <OffthreadVideo src={shot.src} muted style={fill} />
        ) : (
          <Img src={shot.src} style={fill} />
        )}
      </AbsoluteFill>
      {flash > 0 ? <AbsoluteFill style={{ backgroundColor: "#fff", opacity: flash }} /> : null}
    </AbsoluteFill>
  );
};

const Card = ({ card, from, total }) => {
  const { fps } = useVideoConfig();
  const frames = Math.max(1, Math.round(card.duration_s * fps));
  const start = from ?? total - frames; // the outro sits on the last frames, the intro on the first
  return (
    <Sequence from={Math.max(0, start)} durationInFrames={frames} layout="none">
      <CardBody lines={card.lines} />
    </Sequence>
  );
};

const CardBody = ({ lines }) => {
  const frame = useCurrentFrame();
  const { width } = useVideoConfig();
  const opacity = interpolate(frame, [0, CARD_FADE_FRAMES], [0, 1], { extrapolateRight: "clamp" });
  const big = Math.round(width * 0.07);
  return (
    <AbsoluteFill
      style={{
        opacity,
        backgroundColor: "rgba(8, 8, 12, 0.72)",
        alignItems: "center",
        justifyContent: "center",
        textAlign: "center",
        padding: "0 8%",
        fontFamily: "Helvetica, Arial, sans-serif",
        color: "#fff",
      }}
    >
      {lines.map((line, i) => (
        <div key={i} style={{ fontSize: i === 0 ? big : Math.round(big * 0.55), fontWeight: i === 0 ? 800 : 500, lineHeight: 1.25, marginTop: i ? 14 : 0 }}>
          {line}
        </div>
      ))}
    </AbsoluteFill>
  );
};

export const Montage = ({ shots, audio, overlay, cards, fps }) => {
  const total = Math.max(1, Math.round(audio.duration_s * fps));
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {shots.map((shot, i) => (
        <Sequence key={i} from={shot.start_frame} durationInFrames={shot.duration_frames}>
          <Shot shot={shot} />
        </Sequence>
      ))}
      {overlay && overlay.src ? <Img src={overlay.src} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} /> : null}
      {cards?.intro ? <Card card={cards.intro} from={0} total={total} /> : null}
      {cards?.outro ? <Card card={cards.outro} total={total} /> : null}
      {audio.src ? (
        <Audio src={audio.src} startFrom={Math.round((audio.start_s || 0) * fps)} volume={dbToGain(audio.gain_db)} />
      ) : null}
    </AbsoluteFill>
  );
};
