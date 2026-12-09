/**
 * Geometry for the square profile-picture crop.
 *
 * The editor shows the photo at "cover" size: scaled so the shorter side fills
 * the square stage exactly, then zoomed and panned. Everything here works in
 * the stage's own CSS pixels, so a 280px stage on a phone and a 320px stage on
 * a laptop use the same maths, and the saved pixels match what is on screen.
 */

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 4;

/** Scale that makes the shorter side of the photo fill the stage. */
export function coverScale(stage, natural) {
  if (!stage || !natural?.w || !natural?.h) return 1;
  return Math.max(stage / natural.w, stage / natural.h);
}

/** How far the photo may be panned at this zoom before an edge shows. */
export function panLimit(stage, natural, zoom) {
  const scale = coverScale(stage, natural) * zoom;
  return {
    scale,
    x: Math.max(0, (natural.w * scale - stage) / 2),
    y: Math.max(0, (natural.h * scale - stage) / 2),
  };
}

export function clampOffset(offset, stage, natural, zoom) {
  const limit = panLimit(stage, natural, zoom);
  return {
    x: Math.min(limit.x, Math.max(-limit.x, offset.x)),
    y: Math.min(limit.y, Math.max(-limit.y, offset.y)),
  };
}

export function clampZoom(zoom) {
  if (!Number.isFinite(zoom)) return MIN_ZOOM;
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

/**
 * The part of the natural image inside the stage, as source pixels.
 *
 * The stage centre holds the image centre plus the pan offset, so the crop
 * rectangle is the stage square moved back into image space.
 */
export function cropRect({ stage, natural, zoom, offset }) {
  const { scale } = panLimit(stage, natural, zoom);
  const size = Math.min(stage / scale, Math.min(natural.w, natural.h));
  const centreX = natural.w / 2 - offset.x / scale;
  const centreY = natural.h / 2 - offset.y / scale;
  return {
    sx: Math.min(Math.max(0, centreX - size / 2), Math.max(0, natural.w - size)),
    sy: Math.min(Math.max(0, centreY - size / 2), Math.max(0, natural.h - size)),
    size,
  };
}
