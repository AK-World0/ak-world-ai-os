/** Bound native/media waits; release a microphone that arrives after timeout. */
export function startupDeadline(promise, milliseconds, label, releaseLate = () => {}) {
  let expired = false;
  let timer;
  const pending = Promise.resolve(promise).then(value => {
    if (expired) releaseLate(value);
    return value;
  });
  return Promise.race([pending, new Promise((_, reject) => {
    timer = setTimeout(() => {
      expired = true;
      const error = new Error(label);
      error.name = "MediaStartupTimeout";
      reject(error);
    }, milliseconds);
  })]).finally(() => clearTimeout(timer));
}

export function connectCaptureAnalyser(context, source, analyser) {
  // Keep the analyser in a pulled audio graph even when cloud streaming is unavailable.
  const silent = context.createGain();
  silent.gain.value = 0;
  source.connect(analyser);
  analyser.connect(silent);
  silent.connect(context.destination);
  return silent;
}
