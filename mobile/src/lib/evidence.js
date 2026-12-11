/**
 * Evidence files picked or recorded on the phone.
 *
 * A Django upload names the file, and the server decides the evidence kind
 * from the extension. A phone gallery item often has no usable filename, so
 * the name is rebuilt here with an extension that matches its MIME type —
 * otherwise the upload came back as "unsupported file type".
 *
 * The 100 MB limit is the same one the backend enforces, checked before the
 * upload so the student gets an answer at once instead of after a long upload.
 * It is generous enough for a five-minute phone video.
 *
 * The file is handed to the request as an expo-file-system `File` object. The
 * standard browser `fetch` cannot send a picked file on Android and fails with
 * "Network request failed" before anything leaves the phone; Expo's own fetch
 * (see lib/api.js) reads a `File` directly.
 */
import { File } from 'expo-file-system';
import { cacheDirectory, copyAsync } from 'expo-file-system/legacy';

export const MAX_EVIDENCE_BYTES = 100 * 1024 * 1024;
export const MAX_EVIDENCE_MB = MAX_EVIDENCE_BYTES / 1024 / 1024;

const EXTENSION_BY_MIME = {
  'image/jpeg': '.jpg',
  'image/jpg': '.jpg',
  'image/png': '.png',
  'image/webp': '.webp',
  'image/gif': '.gif',
  'video/mp4': '.mp4',
  'video/quicktime': '.mov',
  'video/webm': '.webm',
  'audio/mp4': '.m4a',
  'audio/m4a': '.m4a',
  'audio/x-m4a': '.m4a',
  'audio/mpeg': '.mp3',
  'audio/wav': '.wav',
  'audio/x-wav': '.wav',
  'audio/aac': '.aac',
  'audio/ogg': '.ogg',
  'application/pdf': '.pdf',
};

const DEFAULT_MIME = {
  image: 'image/jpeg',
  video: 'video/mp4',
  audio: 'audio/m4a',
};

const DEFAULT_EXTENSION = {
  image: '.jpg',
  video: '.mp4',
  audio: '.m4a',
};

function extensionOf(name = '') {
  const match = /\.[a-z0-9]{2,5}$/i.exec(name);
  return match ? match[0].toLowerCase() : '';
}

function extensionFor(asset) {
  const kind = asset.kind || 'image';
  return (
    extensionOf(asset.name) ||
    EXTENSION_BY_MIME[asset.type] ||
    DEFAULT_EXTENSION[kind]
  );
}

/* A plain filename the server can store, built from the student's own name. */
function baseNameFor(asset) {
  const raw = (asset.name || asset.kind || 'evidence').replace(/\.[a-z0-9]{2,5}$/i, '');
  const cleaned = raw
    .replace(/[^a-zA-Z0-9 _-]/g, ' ')
    .replace(/\s+/g, '-')
    .replace(/^-+|-+$/g, '');
  return (cleaned || 'evidence').slice(0, 48);
}

function tooLarge(asset) {
  return Number.isFinite(asset.size) && asset.size > MAX_EVIDENCE_BYTES;
}

/**
 * Turn one picked asset into something the upload can send.
 *
 * Returns `{ part, cleanup }`. `part` goes into the form data; `cleanup()`
 * removes the cached copy after the request.
 *
 * The file is copied into the app cache under a clean name first. Android
 * pickers can hand back a `content://` address that the uploader cannot read,
 * so the copy gives it a plain file path that always works.
 */
export async function prepareUpload(asset) {
  if (!asset?.uri) {
    throw new Error('That file could not be read. Please choose it again.');
  }
  if (tooLarge(asset)) {
    throw new Error(
      `"${asset.name || 'That file'}" is larger than ${MAX_EVIDENCE_MB} MB. ` +
        'Choose a smaller file.',
    );
  }

  const extension = extensionFor(asset);
  const kind = asset.kind || 'image';

  // A browser has no app cache; the picked blob address is sent as it is.
  if (!cacheDirectory) {
    return {
      part: { uri: asset.uri, name: `${baseNameFor(asset)}${extension}`, type: asset.type || DEFAULT_MIME[kind] },
      cleanup: () => {},
    };
  }

  const target = `${cacheDirectory}${baseNameFor(asset)}-${Date.now().toString(36)}${extension}`;
  try {
    await copyAsync({ from: asset.uri, to: target });
  } catch {
    throw new Error('That file could not be read. Please choose it again.');
  }

  let file;
  try {
    file = new File(target);
  } catch {
    throw new Error('That file could not be read. Please choose it again.');
  }
  if (!file.exists || file.size === 0) {
    throw new Error('That file could not be read. Please choose it again.');
  }

  return {
    part: file,
    cleanup: () => {
      try {
        file.delete();
      } catch {
        // Already gone, or the cache was cleared: nothing to tidy up.
      }
    },
  };
}
