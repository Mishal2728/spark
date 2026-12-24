// Django's split datetime widget prints two captions as text inside one field.
document.querySelectorAll('.datetime input:is(.vDateField,.vTimeField)').forEach(input => {
  const group = input.closest('.form-row')?.querySelector('label')?.textContent.trim();
  const caption = input.previousSibling;
  if (group && caption?.nodeType === Node.TEXT_NODE && !input.labels.length) {
    const label = document.createElement('label');
    label.htmlFor = input.id;
    label.className = 'date-part';
    label.textContent = caption.textContent;
    input.setAttribute('aria-label', group + ' ' + label.textContent.trim());
    caption.replaceWith(label);
  }
});

// Preserve the translated accessible name when Django builds permission filters.
window.addEventListener('load', () => {
  for (const icon of document.querySelectorAll('label > .search-label-icon[aria-label]')) {
    const input = icon.parentElement.control;
    if (!input) continue;
    input.setAttribute('aria-label', icon.getAttribute('aria-label'));
    icon.removeAttribute('aria-label');
    icon.setAttribute('aria-hidden', 'true');
  }
});
