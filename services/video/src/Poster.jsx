import React from "react";
import { AbsoluteFill, Img } from "remotion";

export const POSTER_WIDTH = 1080;
export const POSTER_HEIGHT = 1350;

// The tour's poster template (11 §11) is an optional PNG laid over the photo. Without it a neutral template is drawn:
// the photo, a dark gradient at the bottom and the text lines (tour name, city, date).
export const Poster = ({ image, lines, template }) => {
  const [title, ...rest] = lines || [];
  return (
    <AbsoluteFill style={{ backgroundColor: "#0b0b10", fontFamily: "Helvetica, Arial, sans-serif", color: "#fff" }}>
      {image && image.src ? <Img src={image.src} style={{ width: "100%", height: "100%", objectFit: "cover" }} /> : null}
      <AbsoluteFill style={{ background: "linear-gradient(to top, rgba(0,0,0,0.88) 0%, rgba(0,0,0,0.55) 24%, rgba(0,0,0,0) 52%)" }} />
      {template && template.src ? <Img src={template.src} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} /> : null}
      <AbsoluteFill style={{ justifyContent: "flex-end", padding: "0 8% 9%" }}>
        {title ? <div style={{ fontSize: 112, fontWeight: 800, lineHeight: 1.05, letterSpacing: -1 }}>{title}</div> : null}
        {rest.map((line, i) => (
          <div key={i} style={{ fontSize: 48, fontWeight: 500, marginTop: 14, opacity: 0.92 }}>
            {line}
          </div>
        ))}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
