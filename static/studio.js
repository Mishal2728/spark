(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const theme = document.querySelector('.theme-form');
  theme?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = theme.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    const field = theme.elements.appearance;
    const error = theme.querySelector('[role=alert]');
    error.textContent = '';
    try {
      const response = await fetch(theme.action, {
        method: 'POST', headers: {'X-Requested-With': 'fetch'}, body: new FormData(theme)
      });
      if (response.status !== 204) throw new Error();
      document.documentElement.dataset.appearance = field.value;
      document.querySelector('meta[name="theme-color"]').content = field.value === 'dark' ? '#000000' : '#ffffff';
      button.setAttribute('aria-pressed', field.value === 'dark');
      const preview = document.querySelector('.preferences input[name=appearance][value=' + field.value + ']');
      if (preview) preview.checked = true;
      field.value = field.value === 'dark' ? 'light' : 'dark';
      if (!reduce.matches) button.querySelector('svg').animate(
        [{transform:'rotate(-70deg) scale(.6)'}, {transform:'none'}], {duration:280});
    } catch {
      error.textContent = 'Could not save your theme. Please try again.';
    } finally {
      button.disabled = false;
      button.removeAttribute('aria-busy');
    }
  });
  const scene = document.querySelector('.scouts');
  if (scene) {
    const sampler = document.querySelector('.sampler');
    const choices = sampler.querySelectorAll('button');
    const status = sampler.querySelector('[role=status]');
    for (const button of choices) {
      button.setAttribute('aria-pressed', 'false');
      button.addEventListener('click', () => {
        for (const choice of choices) choice.setAttribute('aria-pressed', choice === button);
        status.textContent = button.dataset.reply;
        if (!reduce.matches) {
          status.animate([{opacity:.2,transform:'translateY(-4px)'}, {opacity:1,transform:'none'}], {duration:210});
          scene.querySelector('.buddy').animate([{transform:'none'}, {transform:'translateY(-15px) rotate(-9deg)'}, {transform:'none'}], {duration:420});
        }
      });
    }
    let frame;
    window.addEventListener('pointermove', event => {
      if (reduce.matches || event.pointerType !== 'mouse' || frame) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        const rect = scene.getBoundingClientRect();
        if (rect.bottom < 0) return;
        const x = event.clientX - rect.x - rect.width * .47;
        const y = event.clientY - rect.y - rect.height * .37;
        const length = Math.max(100, Math.hypot(x, y));
        scene.style.setProperty('--dx', (8 * x / length - 6) + 'px');
        scene.style.setProperty('--dy', (8 * y / length) + 'px');
      });
    }, {passive:true});
  }
  const menu = document.querySelector('.account-menu');
  if (menu) {
    document.addEventListener('click', event => {
      if (!menu.contains(event.target)) menu.open = false;
    });
    menu.addEventListener('focusout', event => {
      if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
  }
  const firstError = document.querySelector('.site-main .errorlist');
  if (firstError) {
    const focusTarget = firstError.parentElement.querySelector('[aria-invalid=true],input:not([type=hidden]),textarea,select') || firstError;
    if (focusTarget === firstError) firstError.tabIndex = -1;
    focusTarget.focus();
  }
  for (const input of document.querySelectorAll('input[name=username]')) {
    input.autocomplete = 'username';
    input.spellcheck = false;
    input.autocapitalize = 'none';
  }

  // Keep named submitters in the form data. Native disabled would drop their values.
  const pending = new Map();
  function complete(form) {
    const entry = pending.get(form);
    if (!entry) return;
    clearTimeout(entry.timer);
    entry.button.removeAttribute('aria-busy');
    pending.delete(form);
  }
  document.addEventListener('click', event => {
    if (event.target.closest('[aria-disabled=true]')) event.preventDefault();
  });
  document.addEventListener('submit', event => {
    const form = event.target;
    const button = event.submitter;
    if (form.method === 'dialog' || event.defaultPrevented || form.target === '_blank') return;
    if (pending.has(form) || button?.matches('[aria-disabled=true]')) return event.preventDefault();
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) return event.preventDefault();
    if (!button) return;
    button.setAttribute('aria-busy', 'true');
    pending.set(form, {button, timer:setTimeout(() => complete(form), 15000)});
  });
  window.addEventListener('pageshow', () => pending.forEach((_, form) => complete(form)));

  // Register the navigation warning only after a draft has changed.
  for (const form of document.querySelectorAll('.product-editor,.compose form:has(textarea),.feedback-layout form,.discussion-page #reply-form')) {
    const warn = event => {
      if (pending.has(form)) return;
      event.preventDefault();
      event.returnValue = true;
    };
    form.addEventListener('input', () => window.addEventListener('beforeunload', warn));
    form.addEventListener('reset', () => window.removeEventListener('beforeunload', warn));
  }
})();
