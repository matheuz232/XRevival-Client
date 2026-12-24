// What both windows share: talking to the program, building elements, texts and notices
export const KEY = location.hash.slice(1);
history.replaceState(null, '', location.pathname);
const TEXTS = await (await fetch('/strings.json')).json();
document.documentElement.lang = TEXTS.language;

/** The text of that key in the language of the window; values fill the {gaps} */
export function t(key, values = {}) {
  return (TEXTS.strings[key] ?? key).replace(/\{(\w+)\}/g, (gap, name) => values[name] ?? gap);
}
/** key.one or key.many according to n, which also fills {n} */
export const plural = (key, n, values = {}) => t(`${key}.${n === 1 ? 'one' : 'many'}`, { n, ...values });
export const has = (key) => key in TEXTS.strings;
export const decimal = (n) => n.toLocaleString(TEXTS.language);

export const $ = (selector, from = document) => from.querySelector(selector);

/** h('div.class', { onclick, style: {...}, on: true }, children) */
export function h(what, props, ...children) {
  const [tag, ...classes] = what.split('.');
  const e = document.createElement(tag || 'div');
  if (classes.length) e.className = classes.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'on') e.classList.add('on');
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') for (const [name, value] of Object.entries(v)) e.style.setProperty(name, value);
    else if (k in e && typeof v !== 'string') e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...children.flat(9).filter((x) => x != null && x !== false));
  return e;
}

let pictures = false;
/** Whether there are pictures of the game to show. When that changes everything is drawn again; -> true then */
export function usePictures(on) {
  if (on === pictures) return false;
  pictures = on;
  for (const place of ['#top', '#page', '#backdrop', '#bottom'].map((x) => $(x))) {
    place.replaceChildren();
    delete place.shown;
    for (const key of Object.keys(place.dataset)) delete place.dataset[key];
  }
  return true;
}

export const url = (name, longest) => (name ? `/img?n=${encodeURIComponent(name)}${longest ? '&l=' + longest : ''}` : '');
export function photo(name, longest, className = '') {
  const image = h('img' + (className && '.' + className), {
    alt: '',
    draggable: false,
    decoding: 'async',
    onload: (e) => e.target.classList.add('ready'),
    onerror: (e) => e.target.classList.add('missing'),
  });
  if (name && pictures) image.src = url(name, longest);
  if (!pictures) image.hidden = true;
  return image;
}
/** the photo or, without pictures, the initials of what it shows */
export function face(name, longest, text) {
  const words = text.toUpperCase().match(/[\p{L}\d]+/gu) || [];
  const initials = words.length > 1 ? words[0][0] + words.at(-1)[0] : (words[0] || '').slice(0, 2);
  return pictures ? photo(name, longest) : h('b.initials', { 'aria-hidden': 'true' }, initials);
}

const post = (action, type, body) => fetch('/' + action, { method: 'POST', headers: { 'X-Key': KEY, 'Content-Type': type }, body });
/** Asks the program for something. The answer has .error when it could not be done, and it has already been shown */
export async function ask(action, data = {}) {
  let answer;
  try {
    answer = await (await post(action, 'application/json', JSON.stringify(data))).json();
  } catch {
    answer = { error: t('error.program_closed') };
  }
  if (answer.error) toast(answer.error, true);
  return answer;
}
export const upload = (action, blob) => post(action, 'image/webp', blob);

let toasts;
export function toast(text, bad) {
  toasts ||= document.body.appendChild(h('div.toasts'));
  [...toasts.children].filter((x) => x.textContent === text).forEach((x) => x.remove());
  const e = h('div.toast' + (bad ? '.bad' : ''), { role: 'status', onclick: () => e.remove() }, text);
  toasts.append(e);
  setTimeout(() => e.remove(), bad ? 8000 : 3500);
}

/** f(state) every time the program changes */
export function follow(f) {
  const events = new EventSource('/events?k=' + KEY);
  let version;
  document.body.dataset.cut = t('error.program_closed');
  events.onmessage = (m) => {
    document.body.classList.remove('cut');
    const state = JSON.parse(m.data);
    version ??= state.version;
    if (state.leaving) {
      document.body.dataset.cut = state.leaving;
      setTimeout(() => (document.body.dataset.cut = t('error.program_closed')), 20000);
    }
    if (state.language !== TEXTS.language || state.version !== version) reload();
    else f(state);
  };
  events.onerror = () => document.body.classList.add('cut');
}
function reload() {
  location.hash = KEY;
  location.reload();
}

/** Redraws a place only when what it shows has changed, keeping scroll positions and focus */
export function put(place, shown, draw) {
  const key = JSON.stringify(shown);
  if (place.shown === key) return;
  place.shown = key;
  const scrolls = [...place.querySelectorAll('[data-scroll]')].map((x) => [x.dataset.scroll, x.scrollTop, x.scrollLeft]);
  const focus = document.activeElement?.dataset?.focus;
  place.replaceChildren(...[draw()].flat(9).filter(Boolean));
  for (const [name, top, left] of scrolls) {
    const x = place.querySelector(`[data-scroll="${name}"]`);
    if (x) Object.assign(x, { scrollTop: top, scrollLeft: left });
  }
  if (focus) place.querySelector(`[data-focus="${focus}"]`)?.focus();
}

// controls. Options: off = disabled, label = for screen readers, show = how a value is written
export const segments = (options, value, change, { off, label } = {}) =>
  h(
    'div.segments',
    { role: 'radiogroup', 'aria-label': label },
    options.map(([k, text]) =>
      h('button', { role: 'radio', 'aria-checked': String(k === value), on: k === value, disabled: off, onclick: () => k !== value && change(k) }, text),
    ),
  );
export const counter = (value, least, most, change, { off, show = (v) => v } = {}) =>
  h(
    'div.counter',
    {},
    h('button', { 'aria-label': t('ui.less'), disabled: off || value <= least, onclick: () => change(value - 1) }, '−'),
    h('output', {}, show(value)),
    h('button', { 'aria-label': t('ui.more'), disabled: off || value >= most, onclick: () => change(value + 1) }, '+'),
  );
export const select = (options, value, change, { off, label } = {}) =>
  h(
    'select',
    { disabled: off, 'aria-label': label, onchange: (e) => change(options[e.target.selectedIndex][0]) },
    options.map(([k, text]) => h('option', { selected: k === value }, text)),
  );
export const field = (title, control, className = '') => h('div.field' + (className && '.' + className), {}, h('span', {}, title), control);

/** The two selects of a match that both windows have */
export const warmup = (value, change, off) =>
  field(
    t('options.warmup'),
    select([[0, t('options.none')], ...[10, 20, 30, 45].map((s) => [s, t('unit.seconds', { n: s })])], value, change, { off, label: t('options.warmup') }),
  );
export const duration = (value, change, off) =>
  field(
    t('options.duration'),
    select([[null, t('options.of_the_mode')], ...[3, 5, 10, 15, 20].map((m) => [m, t('unit.minutes', { n: m })])], value, change, {
      off,
      label: t('options.duration'),
    }),
  );
export const difficulty = (value, change, off) =>
  segments(
    [1, 2, 3].map((n) => [n, t('options.level.' + n)]),
    value,
    change,
    { off, label: t('options.difficulty') },
  );

export const languages = () =>
  select([['', t('ui.language_of_windows')], ...Object.entries(TEXTS.languages)], TEXTS.chosen, (code) => ask('language', { code }).then(reload), {
    label: t('ui.language'),
  });

/** -> true or false; with `write` (the hint of a text box), what was written or null */
export function question(title, text, { yes = t('ui.accept'), write } = {}) {
  return new Promise((resolve) => {
    const input = h('input', { type: 'text', maxLength: 120, placeholder: write || '' });
    const close = () => {
      dialog.remove();
      const accepted = dialog.returnValue === 'yes';
      resolve(write == null ? accepted : accepted ? input.value.trim() : null);
    };
    const dialog = h(
      'dialog',
      { onclose: close },
      h(
        'form',
        { method: 'dialog' },
        h('h2', {}, title),
        text && h('p', {}, text),
        write != null && input,
        h(
          'div.buttons',
          {},
          h('button.secondary', { value: 'no', formNoValidate: true }, t('ui.cancel')),
          h('button.primary', { value: 'yes', autofocus: write == null }, yes),
        ),
      ),
    );
    document.body.append(dialog);
    dialog.showModal();
    if (write != null) input.focus();
  });
}

export function brand(text) {
  const e = h('div.brand');
  e.innerHTML =
    '<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="12" fill="#0b0d12"/><path fill="#ffd000" d="M8 9h12l13 18L47 9h12L39 32l20 23H46L32 39 20 55H8l18-23z"/><path fill="#ffd000" d="M4 4h13L4 17zM4 60h13L4 47z"/></svg>';
  e.append(text);
  return e;
}

const CHEVRONS = 'battlecat/baked/ui/loose images/frontend background/bc_ui_s2_bg_';
/** The photo behind everything and the chevrons of the game over it, both from the player's own copy, if they asked for them */
export function backdrop(picture, chevrons, calm) {
  const e = $('#backdrop');
  if (!pictures) return;
  e.classList.toggle('calm', calm);
  if (e.dataset.picture !== picture) {
    e.dataset.picture = picture;
    const old = [...e.querySelectorAll('img')];
    if (picture) e.prepend(photo(picture, 1920));
    setTimeout(() => old.forEach((x) => x.remove()), picture ? 800 : 0);
  }
  if (chevrons && e.dataset.chevrons !== chevrons) {
    e.dataset.chevrons = chevrons;
    e.querySelectorAll('i').forEach((x) => x.remove());
    e.append(h('i', { style: { 'mask-image': `url("${url(CHEVRONS + chevrons + '.dds', 1600)}")` } }));
  }
}
