const SHAPES = {
  A: { aa: 0 }, B: { ih: .55 }, C: { aa: .55, ee: .25 }, D: { aa: .95 },
  E: { oh: .8 }, F: { ou: .85 }, G: { ih: .25 }, H: { aa: .2 }, X: {},
};
export function mouthTrack(alignment) {
  if (alignment?.available !== true || alignment?.source !== "rhubarb_phonetic_audio" ||
      !Array.isArray(alignment.mouth_cues) || alignment.mouth_cues.length > 4096) return null;
  let previous = 0;
  const cues = alignment.mouth_cues;
  for (const cue of cues) {
    if (!Number.isFinite(cue.start) || !Number.isFinite(cue.end) || cue.start < previous ||
        cue.end <= cue.start || cue.end > 120 || !Object.hasOwn(SHAPES, cue.value)) return null;
    previous = cue.end;
  }
  return (time) => {
    if (!Number.isFinite(time) || time < 0) return {};
    // Playback clock drives synchronization, including pause/seek/interruption.
    const cue = cues.find((cue) => time >= cue.start && time < cue.end);
    return cue ? SHAPES[cue.value] : {};
  };
}
