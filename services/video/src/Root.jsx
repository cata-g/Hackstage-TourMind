import React from "react";
import { Composition, Still } from "remotion";
import { Montage, montageMetadata } from "./Montage.jsx";
import { Poster, POSTER_HEIGHT, POSTER_WIDTH } from "./Poster.jsx";

// Placeholder props: the render service always passes the real ones (selectComposition + renderMedia inputProps).
const montageDefaults = {
  fps: 30,
  width: 1080,
  height: 1920,
  audio: { src: null, start_s: 0, duration_s: 1, gain_db: 0 },
  shots: [],
  overlay: null,
  cards: {},
};

export const Root = () => (
  <>
    <Composition
      id="Montage"
      component={Montage}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={montageDefaults}
      calculateMetadata={montageMetadata}
    />
    <Still
      id="Poster"
      component={Poster}
      width={POSTER_WIDTH}
      height={POSTER_HEIGHT}
      defaultProps={{ image: null, lines: [], template: null }}
    />
  </>
);
