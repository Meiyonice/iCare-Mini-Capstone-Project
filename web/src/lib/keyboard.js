/*
 * Enter-to-advance for web forms.
 *
 * Browsers submit a form when Enter is pressed in any text field, which in a
 * long form means a half-filled save. iCare wants Enter to move to the next
 * field while the current one is valid, and to submit only from the last field
 * (or its button). This is installed once, at the app root, and declines to act
 * wherever Enter already has another job: textareas, buttons, checkboxes,
 * radios, dates and any modified key press.
 */

const TEXT_TYPES = new Set([
  'text',
  'email',
  'password',
  'tel',
  'number',
  'search',
  'url',
]);

const SKIP_TYPES = new Set(['checkbox', 'radio', 'file', 'submit', 'reset', 'button', 'range']);

function isEditableTarget(target) {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === 'TEXTAREA' || tag === 'SELECT') return false;
  if (tag !== 'INPUT') return false;
  const type = (target.getAttribute('type') || 'text').toLowerCase();
  if (SKIP_TYPES.has(type)) return false;
  // Date and time inputs open a picker on Enter; leave them alone.
  if (!TEXT_TYPES.has(type)) return false;
  return !target.disabled && !target.readOnly;
}

function focusableFields(form) {
  return Array.from(
    form.querySelectorAll('input, select, textarea, button[type="submit"], button:not([type])'),
  ).filter((element) => {
    if (element.disabled) return false;
    if (element.type === 'hidden') return false;
    if (element.getAttribute('tabindex') === '-1') return false;
    // offsetParent is null for display:none ancestors; a hidden export block or
    // an inactive tab must not receive focus.
    return element.offsetParent !== null || element === document.activeElement;
  });
}

function onKeyDown(event) {
  if (event.key !== 'Enter') return;
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.isComposing) return;

  const target = event.target;
  // A read-only field is excluded from the advance chain, so the browser would
  // fall back to submitting the whole form. Pressing Enter in (say) the locked
  // Account ID of the edit dialog must not save anything.
  if (
    target instanceof HTMLElement &&
    target.tagName === 'INPUT' &&
    (target.readOnly || target.disabled)
  ) {
    event.preventDefault();
    return;
  }
  if (!isEditableTarget(target)) return;
  if (target.checkValidity && !target.checkValidity()) {
    // Let the browser keep focus and surface its own message.
    return;
  }

  const form = target.form;
  if (!form) return;

  // Only real fields are destinations. A button (the show-password toggle, the
  // submit button) is not a field: Enter on the last field must submit, and
  // Enter must never land on a control that does something unexpected.
  const fields = focusableFields(form).filter((element) => element.tagName !== 'BUTTON');
  const index = fields.indexOf(target);
  if (index === -1) return;

  const next = fields[index + 1];
  // The last field: nothing to advance to, so let Enter submit the form.
  if (!next) return;
  // A checkbox or radio after the field should not swallow the key press.
  if (next.tagName === 'INPUT' && SKIP_TYPES.has(next.type)) return;

  event.preventDefault();
  next.focus();
  if (next.select && next.tagName === 'INPUT') next.select();
}

export function installEnterToAdvance() {
  document.addEventListener('keydown', onKeyDown, true);
  return () => document.removeEventListener('keydown', onKeyDown, true);
}

export default installEnterToAdvance;
