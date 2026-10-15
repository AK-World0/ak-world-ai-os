export function cameraDistanceForBounds(width, height, depth, fovDegrees, aspect) {
  const valid = [width, height, depth, fovDegrees, aspect].every(Number.isFinite);
  if (!valid || fovDegrees <= 0 || fovDegrees >= 179 || aspect <= 0) return 5;
  const tangent = Math.tan(fovDegrees * Math.PI / 360);
  return Math.max(5, Math.max(Math.max(0, height) / 2 / tangent,
    Math.max(0, width) / 2 / tangent / aspect) * 1.18 + Math.max(0, depth) / 2);
}
