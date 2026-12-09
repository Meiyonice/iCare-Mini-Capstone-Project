import { attachmentUrl, getSession } from './client';

/** Evidence files require the Bearer token, so fetch then hand the blob to the browser. */
export async function fetchAttachment(path) {
  const { access } = getSession();
  let response;
  try {
    response = await fetch(attachmentUrl(path), {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
  } catch {
    return { ok: false, status: 0 };
  }
  if (!response.ok) return { ok: false, status: response.status };
  const blob = await response.blob();
  return { ok: true, blob, url: URL.createObjectURL(blob) };
}

export async function downloadAttachment(path, filename) {
  const result = await fetchAttachment(path);
  if (!result.ok) return false;

  const link = document.createElement('a');
  link.href = result.url;
  link.download = filename || 'attachment';
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(result.url);
  return true;
}
