// The server's window. S = state sent by the program; V = what is being looked at
import * as ui from './common.js';
const { $, ask, counter, field, h, photo, plural, put, question, segments, select, t, toast } = ui;

const PAGES = ['live', 'maps', 'settings', 'bans'];
const CHEVRONS = { live: 'battlepass', maps: 'home', settings: 'loadout', bans: 'profile', prepare: 'factions' };
const IN_GAME = 11;
const PHASES = { 10: 'warmup', [IN_GAME]: 'in_game', 15: 'over', 17: 'results' };
const EVERYBODY = '0.0.0.0';
let S = null;
const V = { page: 'maps', who: null };

const current = () => (S.open && S.live.arena ? S.live : S.settings);
const map = (id = current().arena) => S.maps.find((m) => m.id === id) || S.maps[0];
const picture = (id) => (S.pictures ? map(id).picture : '');
const modeName = (id = current().mode) => t('mode.' + id);
const clock = (s) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.max(0, s) % 60).padStart(2, '0')}`;
const pressed = (on) => ({ on, 'aria-pressed': String(on) });
const set = (changes) => ask('host_settings', changes);
const order = (name, data) => ask('host_order', { order: name, ...data });
const players = () => S.live.players || [];

ui.follow((state) => {
  const wasOpen = S?.open;
  S = state.host || state;
  ui.usePictures(S.pictures);
  if (!S.ready) V.page = 'prepare';
  else if (V.page === 'prepare') V.page = 'maps';
  if (S.open && !wasOpen) V.page = 'live';
  if (!S.open && V.page === 'live') V.page = 'maps';
  draw();
});

function look(changes) {
  Object.assign(V, changes);
  draw();
}

function draw() {
  drawTop();
  ui.backdrop(S.ready ? picture() : '', S.pictures && CHEVRONS[V.page], ['settings', 'bans'].includes(V.page));
  drawBottom();
  const place = $('#page');
  if (place.dataset.page !== V.page) {
    place.dataset.page = V.page;
    place.replaceChildren();
  }
  ({ live, maps, settings, bans, prepare })[V.page](place);
}

function drawTop() {
  const n = players().length;
  const banned = Object.keys(S.bans || {}).length;
  const pages = S.ready ? PAGES.filter((page) => page !== 'live' || S.open) : [];
  const title = (page) => t('host.page.' + page) + (page === 'bans' && banned ? ` (${banned})` : '');
  put($('#top'), [V.page, S.ready, S.open, S.opening, n, S.live.seats, banned], () => [
    ui.brand(t('host.brand')),
    h(
      'nav',
      {},
      pages.map((page) => h('button', { on: V.page === page, onclick: () => look({ page }) }, title(page))),
    ),
    h(
      'div.lights',
      { on: S.open },
      h('i'),
      h(
        'div',
        { role: 'status' },
        t(S.open ? 'host.open' : S.opening ? 'host.opening' : 'host.closed_now'),
        h('span', {}, S.open ? t('host.players_of', { n, seats: S.live.seats }) : t('host.nobody_can_join')),
      ),
    ),
  ]);
}

function drawBottom() {
  const a = S.settings;
  put($('#bottom'), S.ready ? [current().mode, current().arena, a, S.open, S.opening, S.text, S.error, players().length] : 0, () => {
    if (!S.ready) return [];
    const onlyHere = a.listen === S.only_here;
    const open = async () => {
      const text = t('host.open_without_password_about');
      if (onlyHere || a.password || (await question(t('host.open_without_password'), text, { yes: t('host.open_anyway') }))) ask('host_open');
    };
    const close = async () => {
      const n = players().length;
      if (!n || (await question(t('host.close_server'), plural('host.close_about', n), { yes: t('host.close_server') }))) ask('host_close');
    };
    const who = `${onlyHere ? t('host.only_here') : a.listen}, ${t(a.password ? 'host.with_password' : 'host.without_password')}`;
    const bad = { style: { color: 'var(--bad)', 'white-space': 'normal' } };
    const turns = a.rotation.length;
    return [
      h(
        'div.summary',
        {},
        photo(picture(), 400, 'map'),
        h(
          'div',
          {},
          h('b', {}, t('play.mode_on_map', { mode: modeName(), map: map().name })),
          h('span', {}, turns ? plural('host.rotation_of', turns) : t('host.same_map')),
        ),
      ),
      h(
        'div.summary',
        {},
        h('div', {}, h('b', {}, S.error ? t('ui.failed') : a.title), h('span', S.error ? bad : {}, S.error ? S.text : S.open ? t('host.stays_open') : who)),
      ),
      S.open
        ? h('button.play.closes', { onclick: close }, t('host.close_server'))
        : h('button.play.opens', { disabled: S.opening, onclick: open }, t(S.opening ? 'host.opening' : 'host.open_server')),
    ];
  });
}

// ---------- the match
function live(place) {
  if (!place.children.length) place.append(h('section.p-live', {}, h('div.score'), h('div.sides'), h('div.controls')));
  const e = S.live;
  const phase = PHASES[e.stage];
  const people = players();
  const chosen = people.find((p) => p.u === V.who);
  if (!chosen) V.who = null;

  const now = phase ? t('host.phase_left', { phase: t('host.phase.' + phase), time: clock(e.remains || 0) }) : t('host.waiting');
  put($('.score', place), [e.points, e.remains, e.stage, e.mode, e.arena], () => [
    h('div.pts', {}, phase ? e.points[0] : 0),
    h('div.middle', {}, h('h1', {}, map().name), h('p', {}, `${modeName()}. ${now}`)),
    h('div.pts', {}, phase ? e.points[1] : 0),
  ]);
  put($('.sides', place), [people, e.bots, V.who], () => [0, 1].map((team) => side(team, people, e.bots || [])));
  const who = chosen && [chosen.u, chosen.title, chosen.team, chosen.inside];
  put($('.controls', place), [who, people.length, S.settings, e.stage, S.addresses, e.master], () => [
    chosen ? playerControls(chosen) : howToJoin(),
    matchControls(people),
    h('div.box', {}, h('h3', {}, t('host.bots')), bots()),
  ]);
}

function side(team, people, everyBot) {
  const mine = people.filter((p) => p.team === team).sort((x, y) => y.points - x.points);
  const teamBots = everyBot.filter((b) => b.team === team);
  const cells = (x) => [x.points, x.kills, x.deaths].map((v) => h('span', {}, v));
  const player = (p) =>
    h(
      'button.who',
      { ...pressed(p.u === V.who), onclick: () => look({ who: p.u === V.who ? null : p.u }) },
      h('span', {}, p.title, h('small', {}, p.inside ? p.ip : t('host.joining'))),
      cells(p),
    );
  const titles = ['name', 'points', 'kills', 'deaths'].map((key) => h('span', {}, t('score.' + key)));
  const counts = `${plural('host.players', mine.length)}, ${plural('host.bots_count', teamBots.length)}`;
  return h(
    'div.side' + (team ? '.red' : ''),
    {},
    h('header', {}, t(team ? 'host.red_team' : 'host.blue_team'), h('span', {}, counts)),
    h('div.who.title', {}, titles),
    h(
      'div.scroll',
      { 'data-scroll': 'side' + team },
      mine.map(player),
      teamBots.map((b) => h('div.who.bot', {}, h('span', {}, b.title), cells(b))),
      !mine.length && !teamBots.length && h('p.nobody', {}, t('host.nobody_yet')),
    ),
  );
}

async function notice(u, title) {
  const text = await question(title, '', { write: t('host.notice_hint'), yes: t('ui.send') });
  if (text && !(await order('warn', { u, text })).error) toast(t('host.notice_sent'));
}

function playerControls(p) {
  const name = p.title;
  const expel = async () => {
    const text = await question(t('host.expel_name', { name }), t('host.expel_about'), { write: t('host.reason_hint'), yes: t('host.expel') });
    if (text != null) order('expel', { u: p.u, text });
  };
  const ban = async () => {
    if (await question(t('host.ban_name', { name }), t('host.ban_about'), { yes: t('host.ban') })) order('ban', { u: p.u });
  };
  const move = () => order('team', { u: p.u, team: 1 - p.team });
  return h(
    'div.box',
    {},
    h('h2', {}, name),
    h('button.secondary', { disabled: !p.inside, onclick: move }, t(p.team ? 'host.move_to_blue' : 'host.move_to_red')),
    h('button.secondary', { onclick: () => notice(p.u, t('host.notice_to', { name })) }, t('host.send_notice')),
    h('button.secondary.danger', { onclick: expel }, t('host.expel')),
    h('button.secondary.danger', { onclick: ban }, t('host.ban')),
  );
}

function howToJoin() {
  const a = S.settings;
  const copy = (text) =>
    navigator.clipboard.writeText(text).then(
      () => toast(t('host.copied')),
      () => toast(t('host.not_copied'), true),
    );
  const text = a.listen === S.only_here ? 'host.join_only_here' : a.password ? 'host.join_address_password' : 'host.join_address';
  const listed = a.listen === EVERYBODY ? S.addresses : [a.listen];
  const news = S.live.master;
  return h(
    'div.box',
    {},
    h('h3', {}, t('host.to_join')),
    h('p', {}, t(text)),
    h(
      'div.addresses',
      {},
      listed.map((x) => h('button', { onclick: () => copy(x) }, x, h('span', {}, t('host.copy')))),
    ),
    news && h('p', {}, t('host.master_says', { what: t('master.' + news) })),
  );
}

function matchControls(people) {
  const restart = async () => {
    if (await question(t('host.restart'), t('host.restart_about'), { yes: t('host.restart') })) order('match_state');
  };
  return h(
    'div.box',
    {},
    h('h3', {}, t('host.the_match')),
    h('button.secondary', { disabled: S.live.stage !== IN_GAME, onclick: () => order('extend', { minutes: 5 }) }, t('host.five_more')),
    h('button.secondary', { disabled: !people.length, onclick: () => notice(null, t('host.notice_all')) }, t('host.notice_all')),
    h('button.secondary', { disabled: !people.length, onclick: restart }, t('host.restart')),
  );
}

function bots() {
  const a = S.settings;
  const blue = counter(a.allies, 0, 5, (allies) => set({ allies }), { show: (v) => v + 1 });
  const red = counter(a.rivals, 0, 6, (rivals) => set({ rivals }), { show: (v) => v || t('host.no_bots') });
  const level = ui.difficulty(a.level, (v) => set({ level: v }));
  return [field(t('host.blue_size'), blue), field(t('host.red_size'), red), field(t('options.difficulty'), level)];
}

// ---------- maps
function maps(place) {
  if (!place.children.length) place.append(h('section.p-maps', {}, h('div.column.left'), h('div.mosaic'), h('div.column.right')));
  const a = S.settings;
  const c = current();
  const rotation = a.rotation;
  const isCurrent = ([mode, arena]) => mode === c.mode && arena === c.arena;
  const rotate = (rows) => () => set({ rotation: rows });

  const mode = (m) =>
    h(
      'button',
      { ...pressed(m.id === c.mode), onclick: () => set({ mode: m.id, arena: c.arena }) },
      h('b', {}, modeName(m.id)),
      h('small', {}, t('unit.minutes', { n: m.minutes })),
      h('p', {}, t(`mode.${m.id}.about`)),
    );
  put($('.left', place), [c.mode, c.arena, S.open, a.minutes, a.warmup], () => [
    h('h2', {}, t('host.mode')),
    h('div.modes', {}, S.modes.map(mode)),
    h(
      'div.box.options',
      {},
      ui.warmup(a.warmup, (warmup) => set({ warmup }), S.open),
      ui.duration(a.minutes, (minutes) => set({ minutes }), S.open),
    ),
    S.open && h('p', {}, `${t('host.changes_at_once')} ${t('host.will_reopen')}`),
  ]);
  const card = (m) =>
    h('button.card', { ...pressed(m.id === c.arena), onclick: () => set({ arena: m.id, mode: c.mode }) }, photo(picture(m.id), 900), h('b', {}, m.name));
  const fitting = S.maps.filter((m) => m.modes.includes(c.mode));
  put($('.mosaic', place), [c.arena, c.mode, S.pictures], () => h('div.scroll', { 'data-scroll': 'maps' }, h('div.tiles', {}, fitting.map(card))));
  const turn = (x, i) =>
    h(
      'div.turn',
      { on: isCurrent(x) },
      photo(picture(x[1]), 200),
      h('div', {}, h('b', {}, map(x[1]).name), h('span', {}, modeName(x[0]))),
      h('button', { 'aria-label': t('host.take_out'), onclick: rotate(rotation.filter((_, j) => j !== i)) }, '×'),
    );
  put($('.right', place), [rotation, c.mode, c.arena, S.pictures], () => [
    h('h2', {}, t('host.rotation')),
    h('p', {}, t(rotation.length ? 'host.rotation_about' : 'host.rotation_empty')),
    h('div.scroll', { 'data-scroll': 'rotation' }, h('div.turns', {}, rotation.map(turn))),
    h('button.secondary', { disabled: rotation.some(isCurrent), onclick: rotate([...rotation, [c.mode, c.arena]]) }, t('host.add_this')),
    h('button.secondary', { onclick: rotate(fitting.map((m) => [c.mode, m.id])) }, t('host.all_maps')),
    rotation.length > 0 && h('button.secondary', { onclick: rotate([]) }, t('host.empty')),
  ]);
}

// ---------- settings
function settings(place) {
  if (!place.children.length) place.append(h('section', { style: { display: 'grid' } }, h('div.p-settings')));
  const a = S.settings;
  const off = S.open || S.opening;
  const from = [
    [S.only_here, t('host.only_here')],
    ...S.addresses.map((x) => [x, t('host.whoever_reaches', { address: x })]),
    [EVERYBODY, t('host.whole_network')],
  ];
  if (!from.some(([address]) => address === a.listen)) from.push([a.listen, a.listen]);
  const text = (key, options = {}) =>
    h('input', { type: 'text', value: a[key], disabled: off, 'data-focus': key, onchange: (e) => set({ [key]: e.target.value }), ...options });
  const teams = ['share_out', 'together'].map((key) => [key, t('host.teams.' + key)]);
  const masterAddress = () => (a.listen === S.only_here ? '127.0.0.1' : a.listen === EVERYBODY ? S.addresses[0] : a.listen);

  put($('.p-settings', place), [a, off, S.addresses, S.master], () => [
    h(
      'div.box',
      {},
      h('h2', {}, t('host.who_joins')),
      field(t('host.server_name'), text('title', { maxLength: 40 })),
      field(t('servers.password'), text('password', { placeholder: t('host.password_hint') })),
      field(
        t('host.join_from'),
        select(from, a.listen, (listen) => set({ listen }), { off, label: t('host.join_from') }),
      ),
      field(
        t('host.seats'),
        counter(a.seats, 1, 12, (seats) => set({ seats }), { off }),
      ),
      h('p', {}, t(off ? 'host.settings_locked' : 'host.internet')),
    ),
    h(
      'div.box',
      {},
      h('h2', {}, t('host.teams')),
      field(
        t('host.the_players'),
        segments(teams, a.teams, (v) => set({ teams: v }), { off, label: t('host.the_players') }),
      ),
      bots(),
      h('p', {}, t('host.bots_about')),
      field(t('ui.language'), ui.languages()),
    ),
    h(
      'div.box',
      {},
      h('h2', {}, t('host.public_list')),
      h('p', {}, t('host.public_list_about')),
      field(t('host.announce_on'), text('master', { placeholder: t('host.announce_hint') })),
      h('h3', { style: { 'margin-top': '10px' } }, t('host.master_here')),
      h('p', {}, t(S.master ? 'host.master_open' : 'host.master_about')),
      h('button.secondary', { onclick: () => ask('host_master', { listen: masterAddress() }) }, t(S.master ? 'host.close_master' : 'host.open_master')),
    ),
  ]);
}

function bans(place) {
  if (!place.children.length) place.append(h('section', { style: { display: 'grid' } }, h('div.p-bans')));
  const rows = Object.entries(S.bans);
  const row = ([ip, name]) =>
    h('div.banned', {}, h('b', {}, name), h('span', {}, ip), h('button.secondary', { onclick: () => ask('host_pardon', { ip }) }, t('host.pardon')));
  put($('.p-bans', place), rows, () => [h('h1', {}, t('host.page.bans')), h('p', {}, t(rows.length ? 'host.bans_about' : 'host.no_bans')), ...rows.map(row)]);
}

function prepare(place) {
  if (!place.children.length) place.append(h('section', { style: { display: 'grid' } }, h('div.p-bans')));
  put($('.p-bans', place), [S.missing, S.tables, S.preparing, S.text, S.error], () => [
    h('h1', {}, t('host.prepare')),
    h('p', { style: { 'font-size': '18px' } }, t(S.tables ? 'host.prepare_about' : 'host.needs_game')),
    S.missing.length > 0 && h('p', {}, t('step.components.pending', { names: S.missing.join(', ') })),
    h(
      'div.buttons',
      {},
      h('button.primary', { disabled: S.preparing, onclick: () => ask('host_prepare') }, t(S.preparing ? 'host.preparing' : 'host.prepare_button')),
    ),
    h('p' + (S.error ? '.down' : ''), { role: 'status' }, S.text),
    h('div', { style: { width: '240px' } }, field(t('ui.language'), ui.languages())),
  ]);
}
