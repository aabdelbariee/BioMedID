/**
 * Petits composants DOM sans HTML dynamique.
 * Toute donnée provenant de l'API passe par textContent, jamais par innerHTML.
 */

export function el(tag, options = {}, children = []) {
  const node = document.createElement(tag);
  if (options.className) node.className = options.className;
  if (options.id) node.id = options.id;
  if (options.text !== undefined && options.text !== null) node.textContent = String(options.text);
  const attrs = options.attrs || {};
  Object.entries(attrs).forEach(([name, value]) => {
    if (value !== undefined && value !== null) node.setAttribute(name, String(value));
  });
  Object.entries(options.on || {}).forEach(([event, listener]) => node.addEventListener(event, listener));
  if (options.value !== undefined) node.value = options.value;
  if (options.checked !== undefined) node.checked = options.checked;
  if (options.disabled !== undefined) node.disabled = options.disabled;
  const list = Array.isArray(children) ? children : [children];
  list.filter((child) => child !== null && child !== undefined && child !== false).forEach((child) => {
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  });
  return node;
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
  return node;
}

export function icon(symbol, label = '') {
  return el('span', { className: 'nav-icon', text: symbol, attrs: { 'aria-hidden': label ? 'false' : 'true', title: label || undefined } });
}

export function button(label, options = {}) {
  const { variant = 'secondary', type = 'button', icon: symbol, ...rest } = options;
  const children = symbol ? [icon(symbol), el('span', { text: label })] : [label];
  return el('button', {
    className: `button button-${variant} ${rest.className || ''}`.trim(),
    attrs: { type, ...(rest.attrs || {}) },
    on: rest.on,
    disabled: rest.disabled,
  }, children);
}

export function field({ id, label, type = 'text', hint, required = false, placeholder, value = '', autocomplete, accept, pattern, minLength, maxLength, options, name = id }) {
  const controlOptions = {
    id,
    name,
    className: type === 'file' ? 'file-control' : '',
    attrs: {
      type,
      ...(required ? { required: 'required' } : {}),
      ...(placeholder ? { placeholder } : {}),
      ...(autocomplete ? { autocomplete } : {}),
      ...(accept ? { accept } : {}),
      ...(pattern ? { pattern } : {}),
      ...(minLength ? { minlength: minLength } : {}),
      ...(maxLength ? { maxlength: maxLength } : {}),
    },
  };
  let control;
  if (type === 'textarea') {
    control = el('textarea', controlOptions);
    if (value) control.value = value;
  } else if (type === 'select') {
    control = el('select', controlOptions);
    (options || []).forEach((option) => {
      const item = el('option', { text: option.label, attrs: { value: option.value } });
      if (option.value === value) item.selected = true;
      control.append(item);
    });
  } else {
    control = el('input', controlOptions);
    if (type !== 'file') control.value = value;
  }
  const children = [el('label', { text: `${label}${required ? ' *' : ''}`, attrs: { for: id } }), control];
  if (hint) children.push(el('span', { className: 'field-hint', text: hint }));
  return el('div', { className: 'field' }, children);
}

export function checkbox({ id, label, checked = false, hint }) {
  const input = el('input', { id, checked, attrs: { type: 'checkbox', name: id } });
  const text = el('span', {}, [el('label', { text: label, attrs: { for: id } }), ...(hint ? [el('small', { className: 'field-hint', text: hint })] : [])]);
  return el('div', { className: 'checkbox-field' }, [input, text]);
}

export function card(title, subtitle, body, options = {}) {
  const heading = el('div', { className: 'card-title' }, [el('h2', { text: title }), ...(subtitle ? [el('p', { className: 'card-subtitle', text: subtitle })] : [])]);
  const headerChildren = [heading];
  if (options.icon) headerChildren.push(el('div', { className: 'card-icon', text: options.icon, attrs: { 'aria-hidden': 'true' } }));
  return el('section', { className: `card ${options.className || ''}`.trim(), attrs: options.attrs }, [
    el('div', { className: 'card-header' }, headerChildren),
    el('div', { className: 'card-body' }, [body]),
  ]);
}

export function notice(message, type = 'info', title = '') {
  const symbol = type === 'success' ? '✓' : type === 'error' ? '!' : type === 'warning' ? '!' : 'i';
  const content = title ? [el('strong', { text: title }), el('span', { text: message })] : [message];
  return el('div', { className: `notice notice-${type}`, attrs: { role: type === 'error' ? 'alert' : 'status' } }, [
    el('span', { className: 'notice-icon', text: symbol, attrs: { 'aria-hidden': 'true' } }),
    el('div', { className: 'stack-sm' }, content),
  ]);
}

export function academicBanner() {
  return el('aside', { className: 'academic-banner', attrs: { role: 'note' } }, [
    el('span', { className: 'banner-icon', text: '◆', attrs: { 'aria-hidden': 'true' } }),
    el('span', {}, [el('strong', { text: 'Simulation académique. ' }), 'BioMed-ID est un prototype universitaire fictif, non validé cliniquement et impropre à une opération médicale réelle.']),
  ]);
}

export function statusPill(label, tone = 'info') {
  return el('span', { className: `status-pill status-${tone}`, text: label });
}

export function loading(label = 'Chargement en cours…') {
  return el('span', { className: 'loading' }, [el('span', { className: 'spinner', attrs: { 'aria-hidden': 'true' } }), label]);
}

export function emptyState(message, symbol = '⌁') {
  return el('div', { className: 'empty-state' }, [el('div', { className: 'empty-icon', text: symbol, attrs: { 'aria-hidden': 'true' } }), el('p', { text: message })]);
}

export function table(headers, rows, emptyMessage = 'Aucun élément à afficher.') {
  if (!rows.length) return emptyState(emptyMessage);
  const head = el('thead', {}, [el('tr', {}, headers.map((header) => el('th', { text: header, attrs: { scope: 'col' } })))]);
  const body = el('tbody', {}, rows.map((row) => el('tr', {}, row.map((cell) => {
    if (cell instanceof Node) return el('td', {}, [cell]);
    return el('td', { text: cell === null || cell === undefined ? '—' : String(cell) });
  }))));
  return el('div', { className: 'table-wrap' }, [el('table', {}, [head, body])]);
}

export function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

export function setBusy(submitButton, busy, label = 'Traitement…') {
  if (!submitButton) return;
  if (busy) {
    submitButton.dataset.previousLabel = submitButton.textContent;
    submitButton.textContent = label;
    submitButton.disabled = true;
  } else {
    submitButton.textContent = submitButton.dataset.previousLabel || submitButton.textContent;
    delete submitButton.dataset.previousLabel;
    submitButton.disabled = false;
  }
}

export function pageHeading(eyebrow, title, description, actions = []) {
  const left = el('div', {}, [el('p', { className: 'eyebrow', text: eyebrow }), el('h1', { text: title }), ...(description ? [el('p', { className: 'lead', text: description })] : [])]);
  return el('div', { className: 'page-heading' }, [left, ...(actions.length ? [el('div', { className: 'heading-actions' }, actions)] : [])]);
}

export function safeCode(value) {
  return el('code', { text: value || '—' });
}
