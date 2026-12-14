import { allowedFile } from '../api.js';
import { button, el, field, icon, iconButton, notice, setBusy, statusPill } from '../components.js';

export const stack = (...children) => el('div', { className: 'stack' }, children);
export const row = (...children) => el('div', { className: 'row' }, children);
export const control = (wrapper) => wrapper.querySelector('input, select, textarea');
export const value = (wrapper) => control(wrapper).value.trim();
export const submit = (label) => button(label, { type: 'submit', variant: 'primary' });

export function identifier(id, label, placeholder, extra = {}) {
  return field({
    id, label, placeholder, required: true, autocomplete: 'off', maxLength: 128,
    pattern: '[A-Za-z0-9][A-Za-z0-9_.:\\-]{0,127}', ...extra,
  });
}

export function status(value) {
  const states = {
    open: ['Ouvert', 'success'], cancelled: ['Annulé', 'danger'], closed: ['Clos', 'warning'],
    active: ['Actif', 'success'], suspended: ['Suspendu', 'warning'],
    revoked: ['Révoqué', 'danger'], deleted: ['Supprimé', 'danger'],
  };
  return statusPill(...(states[value] || ['État inconnu', 'warning']));
}

export function details(entries) {
  return el('div', { className: 'result-grid' }, entries.map(([label, content]) =>
    el('div', { className: 'result-item' }, [
      el('span', { className: 'result-item-label', text: label }),
      el('span', { className: 'result-item-value' }, [content || '—']),
    ])));
}

// Figer la cible et les choix jusqu’au retour du serveur, y compris après un double clic.
export async function runAction(root, trigger, output, pending, task) {
  if (root.hasAttribute('aria-busy')) return;
  const controls = [...root.querySelectorAll('button:enabled, input:enabled, textarea:enabled, select:enabled')];
  const focused = document.activeElement;
  root.setAttribute('aria-busy', 'true');
  output.replaceChildren();
  controls.forEach((item) => { item.disabled = true; });
  setBusy(trigger, true, pending);
  try {
    await task();
  } catch (error) {
    output.replaceChildren(notice(error.message, 'error'));
  } finally {
    root.removeAttribute('aria-busy');
    controls.forEach((item) => { item.disabled = false; });
    setBusy(trigger, false);
    if (focused?.isConnected && controls.includes(focused) && document.activeElement === document.body) {
      focused.focus({ preventScroll: true });
    }
  }
}

export function actionForm(root, fields, trigger, output, pending, task) {
  const form = el('form', { className: 'stack', attrs: { autocomplete: 'off' } }, [
    ...fields, row(trigger), output,
  ]);
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    for (const input of form.querySelectorAll('textarea:required, input[type="text"]:required')) {
      if (!input.value.trim()) {
        input.value = '';
        input.reportValidity();
        return;
      }
    }
    runAction(root, trigger, output, pending, task);
  });
  return form;
}

// Les formulaires de création et de lecture restent séparés. Seule une réponse
// du serveur peut activer le panneau suivant.
export function recordPicker(root, { labels, creation, lookup, selection, mode, onChange, onModeChange }) {
  const choices = el('div', {
    className: 'row workflow-choices',
    attrs: { role: 'group', 'aria-label': 'Mode de sélection' },
  });
  const body = stack();
  function choose(existing) {
    const form = existing ? lookup : creation;
    if (body.contains(form)) return;
    [...choices.children].forEach((item, i) => item.setAttribute('aria-pressed', String(i === Number(existing))));
    body.replaceChildren(form);
    onChange();
  }
  labels.forEach((label, i) => choices.append(button(label, {
    className: 'button-small',
    on: { click: () => {
      const existing = Boolean(i);
      choose(existing);
      onModeChange(existing);
    } },
  })));
  [creation, lookup].forEach((form) => form.addEventListener('input', onChange));
  choose(Boolean(selection) || mode === 'existing');
  if (selection) queueMicrotask(() => { if (root.isConnected) lookup.requestSubmit(); });
  return stack(choices, body);
}

export function captures(prefix) {
  const inputs = [
    ['face', 'Capture faciale', ['image/jpeg', 'image/png', 'image/webp'], 'JPEG, PNG ou WebP'],
    ['fingerprint', 'Empreinte digitale', ['image/tiff', 'image/png', 'image/jpeg'], 'TIFF, PNG ou JPEG'],
  ].map(([name, label, types, formats]) => {
    const wrapper = field({
      id: prefix + '-' + name, label, type: 'file', accept: types.join(','),
      hint: formats + ' · 10 Mo max.',
    });
    const input = control(wrapper);
    const description = el('span', { attrs: { 'aria-hidden': true } });
    const zone = el('div', { className: 'upload-zone' }, [
      icon(name === 'face' ? 'scan-face' : 'fingerprint', 21), description,
    ]);
    input.replaceWith(zone);
    const remove = iconButton('Retirer la capture de ' + (name === 'face' ? 'visage' : 'doigt'), 'x', () => {
      reset();
      input.focus();
    });
    zone.append(input, remove);
    const feedback = el('div', { attrs: { 'aria-live': 'polite' } });
    function reset() {
      input.value = '';
      feedback.replaceChildren();
      description.textContent = 'Choisir ou déposer un fichier';
      remove.hidden = true;
    }
    reset();
    const check = () => {
      const file = input.files[0];
      const result = allowedFile(file, types);
      if (!file || !result.ok) reset();
      if (!result.ok) {
        feedback.append(notice(result.message, 'error'));
      } else if (file) {
        feedback.replaceChildren();
        description.textContent = file.type.split('/')[1].toUpperCase() + ' · '
          + Math.ceil(file.size / 1024).toLocaleString('fr-FR') + ' Ko · Remplacer';
        remove.hidden = false;
      }
      return result.ok;
    };
    input.addEventListener('change', check);
    wrapper.append(feedback);
    return { name, wrapper, input, check, reset };
  });
  return {
    view: stack(...inputs.map((entry) => entry.wrapper)),
    read() {
      const files = {};
      for (const entry of inputs) {
        if (!entry.check()) throw new Error('Vérifiez le format et la taille des fichiers.');
        files[entry.name] = entry.input.files[0];
      }
      if (!files.face && !files.fingerprint) throw new Error('Choisissez au moins une capture.');
      return files;
    },
    clear() { inputs.forEach(({ reset }) => reset()); },
  };
}
