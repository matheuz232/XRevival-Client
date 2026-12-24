// The player's window. S = state sent by the program; C = the catalogue, which does not change; V = what is being looked at
import * as ui from './common.js';
import { Viewer, freeMemory, thumbnail } from './viewer.js';
const { $, ask, face, field, h, photo, put, segments, select, t, toast } = ui;

const PAGES = ['play', 'armory', 'factions', 'profile', 'install', 'host'];
const CHEVRONS = { play: 'home', armory: 'loadout', factions: 'factions', profile: 'profile', install: 'battlepass', host: 'battlepass' };
const SOCKETS = {
  UI_Optic: 'Optics',
  UI_Muzzle: 'Muzzle',
  UI_Barrel: 'Barrel',
  UI_Underbarrel: 'Underbarrel',
  UI_Magazine: 'Magazine',
  UI_TriggerGrip: 'TriggerGrip',
  UI_Buttstock: 'ButtStock',
};
let S = null;
let C = null;
let viewer = null;
const V = { page: 'install', cell: 0, tab: 'skins', slot: null, own: null, password: '', servers: null, searching: '', online: null, idle: 0 };
const introDialog = $('#xrevival-welcome');
const introContinue = $('#xrevival-welcome-continue');

if (introDialog && introContinue) {
  introDialog.addEventListener('cancel', (event) => event.preventDefault());
  introContinue.addEventListener('click', async () => {
    introContinue.disabled = true;
    const answer = await ask('dismiss_welcome');
    if (answer.error) {
      introContinue.disabled = false;
      return;
    }
    introDialog.close();
  });
}

const faction = () => C.factions.find((f) => f.id === S.choice.faction);
const loadout = () => S.loadouts.find((l) => l.number === S.choice.loadout) || S.loadouts[0];
const map = () => C.maps.find((m) => m.id === S.map);
/** whether the chosen map is in a part of the game that is only loaded on entering a match */
const needsReopening = () => S.match.map && C.maps.find((m) => m.id === S.match.map).world !== map().world;
const modeName = (id = S.mode) => t('mode.' + id);
const someoneElses = () => !['', '127.0.0.1', 'localhost'].includes(S.settings.server.toLowerCase());
const opened = () => S.match.phase !== 'stopped';
const effect = ([key, amount]) => (amount ? `${amount} ${t('effect.' + key)}` : t('effect.' + key));
const pressed = (on) => ({ on, 'aria-pressed': String(on) });
function small(weapon, className = '') {
  const image = photo(null, 0, className);
  if (S.pictures) thumbnail(image, weapon.uid, weapon.attachments, weapon.skin);
  return image;
}

ui.follow(async (state) => {
  S = state;
  if (S.welcome_pending && introDialog && !introDialog.open) introDialog.showModal();
  if (S.looked && ui.usePictures(S.pictures)) {
    C = null; // which picture shows each thing depends on them
    V.avatars = null;
    dropViewer();
  }
  if (S.ready && S.looked && !C) {
    const answer = await ask('catalogue');
    if (!answer.missing && !answer.error) C ||= answer;
  }
  if ((!S.ready || S.task.busy || !C) && V.page !== 'host') {
    V.page = 'install';
    V.enter = true;
  } else if (S.ready && !S.task.busy && C && (V.enter ?? true) && V.page !== 'host') {
    V.enter = false;
    V.page = S.task.error ? 'install' : 'play';
  }
  draw();
  if (C && S.pictures && !V.drawn) {
    V.drawn = true; // so that the armory is ready on entering
    setTimeout(() => S.loadouts.forEach((l) => l.weapons.forEach((w) => small(w))), 1500);
  }
});

function look(changes) {
  Object.assign(V, changes);
  draw();
}

// --- while playing, with the window unused, it lets go of the graphics card: it empties itself and is drawn again on coming back
let asleep = false;
document.body.dataset.asleep = t('ui.asleep');
setInterval(() => {
  if (asleep || !S || !C || !opened() || document.hasFocus()) {
    V.idle = 0;
    return;
  }
  if (++V.idle < 3) return;
  asleep = true;
  document.body.classList.add('asleep');
  dropViewer();
  for (const place of [$('#page'), $('#backdrop')]) {
    place.replaceChildren();
    for (const key of Object.keys(place.dataset)) delete place.dataset[key];
  }
  freeMemory();
}, 1000);
function wake() {
  if (!asleep) return;
  asleep = false;
  document.body.classList.remove('asleep');
  draw();
}
addEventListener('focus', wake);
addEventListener('pointerdown', wake);
function dropViewer() {
  viewer?.remove();
  viewer = null;
}

function draw() {
  if (asleep) {
    if (opened()) return;
    asleep = false;
    document.body.classList.remove('asleep');
  }
  if (C) document.body.style.setProperty('--accent', faction().color);
  drawTop();
  const picture = V.page === 'factions' ? faction().backdrop : C && V.page !== 'armory' ? map().picture : '';
  ui.backdrop(picture, S.pictures && CHEVRONS[V.page], ['install', 'profile'].includes(V.page));
  drawBottom();
  const place = $('#page');
  if (place.dataset.page !== V.page) {
    place.dataset.page = V.page;
    place.replaceChildren();
    dropViewer();
  }
  ({ play, armory, factions, profile, install, host })[V.page](place);
}

function drawTop() {
  const { name, avatar } = S.settings;
  const pages = PAGES.filter((page) => (C && S.ready) || page === 'install' || page === 'host');
  put($('#top'), [V.page, !!C, S.ready, C && [name, avatar, faction().id], S.newer, S.task.busy], () => [
    ui.brand('XREVIVAL'),
    h(
      'nav',
      {},
      pages.map((page) => h('button', { on: V.page === page, onclick: () => look({ page }) }, page === 'host' ? 'HOSPEDAGEM' : t('page.' + page))),
    ),
    S.newer && !S.task.busy && h('button.newer', { onclick: update }, t('update.available', { version: S.newer.version })),
    C &&
      h(
        'button.badge',
        { onclick: () => look({ page: 'profile' }) },
        h('div', { style: { 'text-align': 'right' } }, name, h('span', {}, faction().name)),
        h('div.diamond' + (avatar ? '' : '.logo'), {}, face(avatar || faction().emblem, 256, name)),
      ),
  ]);
}

async function update() {
  const { version, notes } = S.newer;
  const text = [notes, t('update.about')].filter(Boolean).join('\n\n');
  if (await ui.question(t('update.available', { version }), text, { yes: t('update.install') })) ask('update');
}

function bottomTexts(addressMissing) {
  const m = S.match;
  const inside = m.phase === 'inside';
  const heavy = !inside && m.heavy.length > 0;
  let title = map().name;
  let below = t('play.mode_here', { mode: modeName() });
  if (someoneElses()) [title, below] = [S.settings.server, t('play.other_computer')];
  if (addressMissing) [title, below] = [t('play.choose_server'), t('play.address_missing')];
  if (opened()) title = m.text;
  if (m.phase === 'entering') below = t('play.takes_a_minute');
  if (inside && !someoneElses()) below = t(needsReopening() ? 'play.will_reopen' : 'play.mode_on_map', { mode: modeName(), map: map().name });
  if (heavy) below = [...m.heavy.map(([name, gb]) => t('play.heavy', { name, gb: ui.decimal(gb) })), t('play.heavy_advice')].join(' ');
  if (m.error) [title, below] = [t('ui.failed'), m.text];
  return { title, below, color: m.error ? 'var(--bad)' : heavy ? '#ffcf5c' : null };
}

function drawBottom() {
  if (V.page === 'host') {
    const bottom = $('#bottom');
    bottom.replaceChildren();
    delete bottom.shown;
    return;
  }
  const m = S.match;
  const addressMissing = V.online && !someoneElses();
  const shown = C && S.ready && !S.task.busy;
  put($('#bottom'), shown ? [S.mode, S.map, S.settings.server, loadout(), faction().id, m, addressMissing] : 0, () => {
    if (!shown) return [];
    const l = loadout();
    const inside = m.phase === 'inside';
    const entering = m.phase === 'entering';
    const canChange = inside && !someoneElses();
    const { title, below, color } = bottomTexts(addressMissing);
    const press = async () => {
      const answer = await ask('play', { password: V.password });
      if (!answer.error && canChange) toast(t('play.changing_to', { mode: modeName(), map: map().name }));
    };
    const playButton = h(
      'button.play' + (canChange ? '.small' : ''),
      { 'data-focus': 'play', disabled: addressMissing, onclick: press },
      t(canChange ? 'play.change_match' : 'play.play'),
    );
    return [
      entering && h('div.progress', {}, h('i', { style: { width: m.percent + '%' } })),
      h(
        'div.summary' + (entering ? '.loading' : ''),
        {},
        photo(map().picture, 400, 'map'),
        h('div', { role: 'status' }, h('b', {}, title), h('span', color ? { style: { color, 'white-space': 'normal' } } : {}, below)),
      ),
      h(
        'button.summary',
        { onclick: () => look({ page: 'armory' }) },
        small(l.weapons[0], 'gun'),
        h('div', {}, h('b', {}, l.name), h('span', {}, l.weapons.map((w) => C.weapons[w.uid].name).join(' + '))),
      ),
      h(
        'div',
        { style: { display: 'flex' } },
        opened() && h('button.play.stop', { onclick: () => ask('stop') }, t('play.close_game')),
        (!opened() || canChange) && playButton,
      ),
    ];
  });
}

// ---------- hosting, embedded inside the player window
function host(place) {
  if (place.children.length) return;
  place.append(
    h('iframe.host-frame', {
      title: 'XRevival server hosting',
      src: '/host.html#' + encodeURIComponent(ui.KEY),
      allow: 'clipboard-read; clipboard-write',
    }),
  );
}

// ---------- play
function play(place) {
  if (!place.children.length) place.append(h('section.p-play', {}, h('div.hero'), h('div.left'), h('div.headline'), h('div.cards')));
  const settings = S.settings;
  const off = opened();
  const character = faction().people[S.choice.character];
  const online = V.online ?? someoneElses();
  const set = (changes) => ask('settings', changes);

  put($('.hero', place), character.picture, () => photo(character.picture, 1024));
  put($('.headline', place), [S.map, S.mode, online, settings.server], () =>
    online
      ? [h('h1', {}, t('play.online')), h('p', {}, someoneElses() ? t('play.will_join', { server: settings.server }) : t('play.how_to_join'))]
      : [h('h1', {}, map().name), h('p', {}, `${modeName()}. ${t(`mode.${S.mode}.about`)}`)],
  );
  const card = (m) => h('button.card', { ...pressed(m.id === S.map), onclick: () => ask('map', { map: m.id }) }, photo(m.picture, 600), h('b', {}, m.name));
  const fitting = C.maps.filter((m) => m.modes.includes(S.mode));
  const randomCard = h('button.card.random-map', { onclick: () => ask('random_map') }, h('span', {}, 'RANDOM'), h('b', {}, 'MAPA ALEATÓRIO'));
  const sideways = (e) => (e.currentTarget.scrollLeft += e.deltaY);
  const cards = $('.cards', place);
  put(cards, [S.map, S.mode, online], () => !online && h('div.shelf', { 'data-scroll': 'maps', onwheel: sideways }, randomCard, fitting.map(card)));
  if (cards.listed !== S.mode + online) $('.card.on', cards)?.scrollIntoView({ inline: 'center', block: 'nearest' });
  cards.listed = S.mode + online;
  put($('.left', place), [S.mode, settings, off, V.servers, V.searching, V.online], () => {
    const where = (elsewhere) => {
      V.online = elsewhere;
      if (!elsewhere) set({ server: '' });
      else if (settings.servers[0]) set({ server: settings.servers[0] });
      draw();
    };
    const places = [
      [false, t('play.this_computer')],
      [true, t('play.another_server')],
    ];
    return [segments(places, online, where, { label: t('play.where'), off }), online ? serverPicker(settings, set, off) : matchOptions(settings, set, off)];
  });
}

function matchOptions(settings, set, off) {
  const people = (key, most) =>
    field(
      t('options.' + key),
      ui.counter(settings[key], 0, most, (v) => set({ [key]: v }), { off, show: (v) => v || t('options.none') }),
    );
  const rivals = [[-1, t('options.mixed')], ...C.factions.map((f) => [f.id, f.name])];
  const rivalFaction = select(rivals, settings.rival_faction, (v) => set({ rival_faction: v }), { off, label: t('options.rival_faction') });
  const mode = (m) =>
    h(
      'button',
      { ...pressed(m.id === S.mode), onclick: () => ask('map', { mode: m.id }) },
      h('b', {}, modeName(m.id)),
      h('small', {}, t('unit.minutes', { n: m.minutes })),
      h('p', {}, t(`mode.${m.id}.about`)),
    );
  return [
    h('div.box.modes', {}, C.modes.map(mode)),
    h(
      'div.box.options',
      {},
      people('rivals', 6),
      people('allies', 5),
      field(
        t('options.difficulty'),
        ui.difficulty(settings.level, (level) => set({ level }), off),
        'wide',
      ),
      ui.warmup(settings.warmup, (warmup) => set({ warmup }), off),
      ui.duration(settings.minutes, (minutes) => set({ minutes }), off),
      field(t('options.rival_faction'), rivalFaction, 'wide'),
    ),
  ];
}

function serverPicker(settings, set, off) {
  const search = async () => {
    const address = master.value;
    look({ searching: t('servers.searching') });
    const answer = await ask('servers', { master: address });
    const found = answer.servers || [];
    const notes = [answer.error || (found.length ? '' : t('servers.none')), answer.left_out ? t('servers.left_out', { n: answer.left_out }) : ''];
    look({ servers: found, searching: notes.filter(Boolean).join(' ') });
  };
  const master = h('input', {
    type: 'text',
    value: settings.master,
    placeholder: t('servers.master_hint'),
    'data-focus': 'master',
    onkeydown: (e) => e.key === 'Enter' && search(),
  });
  const address = h('input', {
    type: 'text',
    value: settings.server,
    placeholder: t('servers.address_hint'),
    disabled: off,
    list: 'seen',
    'data-focus': 'address',
    onchange: (e) => set({ server: e.target.value }),
  });
  const password = h('input', {
    type: 'password',
    value: V.password,
    placeholder: t('servers.password_hint'),
    disabled: off,
    'data-focus': 'password',
    oninput: (e) => (V.password = e.target.value),
  });
  const pick = (server) => {
    set({ server: server.address });
    toast(server.password ? t('servers.write_password') : t('servers.chosen', { name: server.title }));
  };
  const row = (server) => {
    const arena = C.maps.find((m) => m.id === server.arena);
    const mode = ui.has('mode.' + server.mode) ? modeName(server.mode) : server.mode;
    const about = t('play.mode_on_map', { mode, map: arena?.name || server.arena });
    return h(
      'button.row',
      { disabled: off, onclick: () => pick(server) },
      photo(arena?.picture, 300),
      h('div', {}, h('b', {}, server.title), h('span', {}, about + (server.password ? `, ${t('servers.with_password')}` : ''))),
      h('em', {}, `${server.players}/${server.seats}`, h('span', { style: { display: 'block' } }, server.ms + ' ms')),
    );
  };
  const seen = settings.servers.map((x) => h('option', { value: x }));
  return [
    h(
      'div.box',
      { style: { display: 'grid', gap: '12px' } },
      field(t('servers.address'), address),
      h('datalist', { id: 'seen' }, seen),
      field(t('servers.password'), password),
    ),
    h(
      'div.box.lobby',
      {},
      h('h3', {}, t('servers.search_title')),
      field(t('servers.master'), master),
      h('button.secondary', { disabled: off, onclick: search }, t('servers.search')),
      V.searching && h('p', {}, V.searching),
      (V.servers || []).map(row),
    ),
  ];
}

async function wantPictures(on) {
  const [title, about, yes] = on ? ['pictures.title', 'pictures.about', 'pictures.get'] : ['pictures.erase', 'pictures.erase_about', 'pictures.erase'];
  if (!S.ready || (await ui.question(t(title), t(about), { yes: t(yes) }))) return ask('pictures', { on });
  const intro = $('.intro');
  if (intro) delete intro.shown; // the choice goes back to what it was
  draw();
}
/** what is missing without the pictures of the game, and where to get them */
const offer = (text) => h('div.offer', {}, h('p', {}, t(text)), h('button.secondary', { onclick: () => wantPictures(true) }, t('pictures.get')));

// ---------- armory
function armory(place) {
  const l = loadout();
  const weapon = l.weapons[V.cell];
  const about = C.weapons[weapon.uid];
  V.own ??= l.own;
  if (!l.own && ['weapon', 'grenade'].includes(V.tab)) V.tab = 'skins';
  if (V.tab === 'attachments' && !about.slots.some((s) => s.kind === V.slot)) V.slot = about.slots[0]?.kind ?? null;
  if (!place.children.length) {
    const bench = h('div.bench', {}, h('div', { id: 'viewer' }), h('div.dots'), h('div.title'), h('div.figures'));
    place.append(h('section.p-armory', {}, h('div.column.left'), bench, h('div.column.right')));
    if (S.pictures) viewer = new Viewer($('#viewer'), $('.dots'));
    else $('#viewer').append(offer('armory.no_viewer'));
  }
  viewer?.color(faction().color);
  viewer?.show(weapon.uid, weapon.attachments, weapon.skin);

  const loadoutButton = (x) => {
    const first = C.weapons[x.weapons[0].uid];
    return h(
      'button.loadout',
      { ...pressed(x.number === l.number), onclick: () => ask('choose', { loadout: x.number }) },
      h('b', {}, x.name),
      h('span', {}, x.own ? first.name : t('group.' + first.group)),
      small(x.weapons[0]),
    );
  };
  const kinds = [
    [false, t('armory.official')],
    [true, t('armory.yours')],
  ];
  put($('.left', place), [V.own, S.choice.loadout, S.loadouts, opened()], () => [
    tabs(kinds, V.own, (own) => look({ own })),
    h('div.scroll', { 'data-scroll': 'loadouts' + V.own }, h('div.loadouts', {}, S.loadouts.filter((x) => x.own === V.own).map(loadoutButton))),
    opened() && h('p', {}, t('armory.when_it_applies')),
  ]);
  put($('.title', place), [weapon.uid, V.cell, weapon.skin], () => {
    const skin = C.skins[weapon.uid].find((d) => d.uid === weapon.skin);
    const cells = [
      [0, t('armory.primary')],
      [1, t('armory.secondary')],
    ];
    return [
      h('div', {}, h('h1', {}, about.name), h('p', {}, t('group.' + about.group) + (skin ? `. ${skin.name}` : ''))),
      h(
        'div',
        { style: { width: '250px' } },
        segments(cells, V.cell, (cell) => look({ cell, slot: null }), { label: t('armory.weapon') }),
      ),
    ];
  });
  const figures = [
    ['damage', weapon.damage, weapon.damage / 110],
    ['head', weapon.head, weapon.head / 160],
    ['rpm', weapon.rpm, weapon.rpm / 1200],
    ['range', t('unit.metres', { n: weapon.range }), weapon.range / 90],
    ['bullets', `${weapon.bullets} / ${weapon.reserve}`, weapon.bullets / 100],
  ];
  put($('.figures', place), weapon, () =>
    figures.map(([key, value, share]) =>
      h('div.figure', {}, h('span', {}, t('figure.' + key)), h('b', {}, value), h('i', { style: { '--value': Math.min(1, Math.max(0.02, share)) } })),
    ),
  );
  put($('.dots', place), [weapon.uid, V.tab, V.slot], () =>
    about.slots.map((slot) => {
      const name = t('slot.' + slot.kind);
      const on = V.tab === 'attachments' && V.slot === slot.kind;
      const open = () => look({ tab: 'attachments', slot: slot.kind });
      return h('button', { 'data-socket': SOCKETS[slot.kind], hidden: true, on, 'aria-label': name, onclick: open }, h('span', {}, name));
    }),
  );
  const listed = ['skins', 'attachments', ...(l.own ? ['weapon', 'grenade'] : [])].map((key) => [key, t('armory.' + key)]);
  put($('.right', place), [V.tab, V.slot, weapon, l.number, l.grenade, V.cell], () => [
    tabs(listed, V.tab, (tab) => look({ tab })),
    ...{ skins: skinList, attachments: attachmentList, weapon: weaponList, grenade: grenadeList }[V.tab](l, weapon, about),
  ]);
}
const tabs = (options, value, change) =>
  h(
    'div.tabs',
    {},
    options.map(([key, text]) => h('button', { on: key === value, onclick: () => change(key) }, text)),
  );
const rarity = (d) => '.r-' + (d.rarity || 'none');

function skinList(l, weapon) {
  const wear = (skin) => ask('skin', { weapon: weapon.uid, skin });
  const button = (d) =>
    h(
      'button.skin' + rarity(d),
      { on: d.uid === weapon.skin, title: d.about || d.name, onclick: () => wear(d.uid) },
      photo(d.picture, 200),
      h('b', {}, d.name),
    );
  const standard = h('button.skin.none', { on: !weapon.skin, onclick: () => wear(null) }, t('armory.standard'));
  return [h('div.scroll', { 'data-scroll': 'skins' + weapon.uid }, h('div.skins', {}, standard, C.skins[weapon.uid].map(button)))];
}

function attachmentList(l, weapon, about) {
  const slot = about.slots.find((s) => s.kind === V.slot);
  if (!slot) return [h('p', {}, t('armory.no_attachments'))];
  const fit = (attachment) => ask('attachment', { loadout: l.number, weapon: weapon.uid, kind: slot.kind, attachment });
  const nothing = !slot.attachments.some((a) => weapon.attachments.includes(a.uid));
  const effects = (a) =>
    h(
      'small',
      {},
      a.effects.map((e) => h('span.' + (e[2] ? 'up' : 'down'), {}, effect(e))),
    );
  const button = (a) =>
    h(
      'button.part',
      { on: weapon.attachments.includes(a.uid), onclick: () => fit(a.uid) },
      photo(a.picture, 200),
      h('div', {}, h('b', {}, a.name), effects(a)),
    );
  const standard = h('button.part', { on: nothing, onclick: () => fit(null) }, h('span'), h('b', {}, t('armory.standard')));
  return [
    h(
      'div.slots',
      {},
      about.slots.map((s) => h('button', { on: s === slot, onclick: () => look({ slot: s.kind }) }, t('slot.' + s.kind))),
    ),
    h('div.scroll', { 'data-scroll': 'parts' + weapon.uid + slot.kind }, h('div.parts', {}, standard, slot.attachments.map(button))),
    !l.own && h('button.secondary', { onclick: () => ask('official', { weapon: weapon.uid }) }, t('armory.back_to_official')),
  ];
}

function weaponList(l, weapon) {
  const swap = (uid) => ask('swap', { loadout: l.number, cell: V.cell, uid });
  const groups = C.groups.filter((group) => (group === 'Pistol') === (V.cell === 1));
  const ofGroup = (group) => Object.entries(C.weapons).filter(([, w]) => w.group === group);
  const row = ([uid, w]) =>
    h(
      'button.gun-row',
      { on: uid === weapon.uid, onclick: () => swap(uid) },
      h('b', {}, w.name),
      small({ uid, attachments: [], skin: S.choice.skins[uid] || null }),
    );
  const rows = groups.flatMap((group) => [h('h3', {}, t('group.' + group)), ...ofGroup(group).map(row)]);
  return [h('div.scroll', { 'data-scroll': 'guns' + V.cell }, h('div.guns', {}, rows))];
}

function grenadeList(l) {
  const swap = (uid) => ask('swap', { loadout: l.number, cell: 2, uid });
  const button = (g) => h('button.part', { on: g.uid === l.grenade, onclick: () => swap(g.uid) }, photo(g.picture, 200), h('b', {}, g.name));
  return [h('div.parts', {}, C.grenades.map(button))];
}

// ---------- factions
function factions(place) {
  if (!place.children.length) {
    const person = h('div.person', {}, h('div.hero'), h('div.text'), h('div.wardrobe'));
    place.append(h('section.p-factions', {}, h('div.emblems'), person, h('div.abilities')));
  }
  const f = faction();
  const n = S.choice.character;
  const character = f.people[n];
  const worn = S.choice.outfits[`${f.id}/${n}`];
  const outfit = character.outfits.find((x) => x.uid === worn);
  const chosen = S.choice.ability;

  const emblem = (x) =>
    h(
      'button',
      { ...pressed(x.id === f.id), title: x.name, 'aria-label': x.name, style: { '--emblem': x.color }, onclick: () => ask('choose', { faction: x.id }) },
      face(x.emblem, 128, x.name),
    );
  put($('.emblems', place), f.id, () => C.factions.map(emblem));
  put($('.hero', place), [character.picture, outfit?.picture], () => photo(outfit?.picture || character.picture, 1024));
  const person = (x, i) => h('button', { ...pressed(i === n), onclick: () => ask('choose', { character: i }) }, photo(x.picture, 128), x.name);
  put($('.text', place), [f.id, n], () => [h('h1', {}, f.name), h('p', {}, t('faction.' + f.id)), h('div.people', {}, f.people.map(person))]);

  const wear = (uid) => ask('outfit', { faction: f.id, character: n, outfit: uid });
  const garment = (x) =>
    h('button.outfit' + rarity(x), { on: x.uid === worn, title: x.about || x.name, onclick: () => wear(x.uid) }, photo(x.picture, 256), h('b', {}, x.name));
  put($('.wardrobe', place), [f.id, n, worn], () => [
    h('h3', {}, t('factions.outfits_of', { name: character.name })),
    h(
      'div.outfits',
      { 'data-scroll': `outfits${f.id}/${n}`, onwheel: (e) => (e.currentTarget.scrollLeft += e.deltaY) },
      h('button.outfit', { on: !worn, onclick: () => wear(null) }, photo(character.picture, 256), h('b', {}, t('armory.standard'))),
      character.outfits.map(garment),
    ),
  ]);
  put($('.abilities', place), [f.id, chosen], () => abilityList(f, chosen));
}

function abilityList(f, chosen) {
  const pick = (ability) => ({ ...pressed(chosen === ability), onclick: () => ask('choose', { ability }) });
  const icon = (a) => {
    const image = photo(a.picture, 256);
    image.style.width = '52px';
    return image;
  };
  const one = (a, i) =>
    h('button.ability', pick(i), photo(a.picture, 256), h('div', {}, h('b', {}, chosen === i && h('kbd', {}, 'E'), a.name), h('p', {}, a.about)));
  const keys = chosen === 2 && [h('kbd', {}, 'E'), h('kbd', {}, 'G')];
  const both = h(
    'button.ability',
    { ...pick(2), style: { 'max-height': '112px' } },
    h('div', { style: { display: 'flex' } }, f.abilities.map(icon)),
    h('div', {}, h('b', {}, keys, t('factions.both')), h('p', {}, t('factions.both_about'))),
  );
  const ultra = h(
    'div.ability',
    {},
    h('div.diamond.logo.large', {}, face(f.emblem, 128, f.name)),
    h('div', {}, h('b', {}, f.ultra.name), h('p', {}, `${t('factions.ultra')}. ${f.ultra.about}`)),
  );
  return [f.abilities.map(one), f.abilities.length > 1 && both, ultra];
}

// ---------- profile
function profile(place) {
  if (!place.children.length) {
    place.append(h('section.p-profile', {}, h('div.me'), h('div.column')));
    if (!V.avatars && S.pictures)
      ask('avatars').then((answer) => {
        V.avatars = answer.pictures || [];
        if (V.page === 'profile') draw();
      });
  }
  const { avatar, name } = S.settings;
  put($('.me', place), [avatar, name, faction().id, opened()], () => {
    const rename = (e) => ask('settings', { name: e.target.value });
    return [
      h('div.diamond' + (avatar ? '' : '.logo'), {}, face(avatar || faction().emblem, 512, name)),
      field(t('profile.name'), h('input', { type: 'text', maxLength: 20, value: name, disabled: opened(), 'data-focus': 'name', onchange: rename })),
      h('p', {}, t(opened() ? 'profile.name_locked' : 'profile.name_about')),
      field(t('ui.language'), ui.languages()),
      h(
        'div.profile-actions',
        {},
        h('button.secondary', { onclick: () => ask('export_settings') }, t('settings.export_button')),
        h(
          'button.secondary',
          {
            onclick: async () => {
              if (await ui.question(t('settings.import_title'), t('settings.import_confirm'), { yes: t('settings.import_button') })) {
                ask('import_settings');
              }
            },
          },
          t('settings.import_button'),
        ),
      ),
    ];
  });
  const button = (picture) => {
    const image = photo(null, 0);
    image.loading = 'lazy';
    image.src = ui.url(picture, 192);
    const pick = () => ask('settings', { avatar: picture === avatar ? '' : picture });
    return h('button', { ...pressed(picture === avatar), 'aria-label': t('profile.avatar'), onclick: pick }, image);
  };
  put($('.column', place), [V.avatars, avatar], () => [
    h('h2', {}, t('profile.avatar')),
    S.pictures ? h('div.scroll', { 'data-scroll': 'avatars' }, h('div.avatars', {}, (V.avatars || []).map(button))) : offer('profile.no_avatars'),
  ]);
}

// ---------- installation
function install(place) {
  if (!place.children.length) {
    place.append(h('section', { style: { display: 'grid' } }, h('div.p-install', {}, h('div.intro'), h('div.right'))));
  }
  const { task, steps, ready, problem } = S;
  const found = steps[0].ok;
  const off = task.busy || opened();
  $('.p-install', place).classList.toggle('working', task.busy);
  const restore = async () => {
    if (await ui.question(t('install.remove'), t('install.remove_about'), { yes: t('install.remove_yes') })) ask('restore');
  };
  const button = (kind, action, text, disabled = off) => h('button.' + kind, { disabled, onclick: action }, t(text));

  const { updates, pictures } = S.settings;
  const withPictures = [
    [false, t('pictures.without')],
    [true, t('pictures.with')],
  ];
  const whenToLook = [
    [true, t('update.on_opening')],
    [false, t('update.never')],
  ];
  put($('.intro', place), [ready, task, found, off, !!C, problem, updates, pictures], () => [
    h('h1', {}, t(ready ? 'install.title_ready' : 'install.title')),
    h('p', {}, t(ready ? 'install.about_ready' : found ? 'install.about_found' : 'install.about')),
    h(
      'div.buttons',
      {},
      !ready && button('primary', () => ask('install'), task.busy ? 'install.installing' : 'install.install', !found || off),
      ready && C && button('primary', () => look({ page: 'play' }), 'install.play', task.busy),
      !found && button('secondary', () => ask('search'), 'install.search'),
      button('secondary', () => ask('folder'), 'install.choose_folder'),
      ready && button('secondary', restore, 'install.remove'),
    ),
    h('p.says' + (task.error || problem ? '.bad' : ''), { role: 'status' }, task.text || problem || (ready && !C ? t('install.reading') : '')),
    h(
      'div.options',
      {},
      field(t('ui.language'), ui.languages()),
      field(t('pictures.title'), select(withPictures, pictures, wantPictures, { off, label: t('pictures.title') })),
      S.version &&
        field(
          t('update.look'),
          select(whenToLook, updates, (v) => ask('settings', { updates: v }), { off: task.busy, label: t('update.look') }),
        ),
    ),
    h('p.version', {}, [S.version && t('update.version', { version: S.version }) + '. ', t('install.unofficial')]),
  ]);
  const step = (x) =>
    h(
      'div.step' + (x.ok ? '.ok' : ''),
      {},
      h('div.light', { role: 'img', 'aria-label': t(x.ok ? 'ui.done' : 'ui.pending') }),
      h('div', {}, h('b', {}, x.title), h('p', {}, x.text)),
    );
  put($('.right', place), steps, () => h('div.steps', {}, steps.map(step)));
}
