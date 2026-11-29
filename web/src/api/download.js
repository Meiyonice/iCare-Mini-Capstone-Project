import { attachmentUrl, getSession } from './client';

/** Evidence files require the Bearer token, so fetch then hand the blob to the browser. */
export async function downloadAttachment(path, filename) {
  const { access } = getSession();
  const response = await fetch(attachmentUrl(path), {
    headers: access ? { Authorization: `Bearer ${access}` } : {},
  });
  if (!response.ok) return false;

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename || 'attachment';
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return true;
}
