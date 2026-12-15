// Standalone HA custom panel. All readings come from the user's HA session.
const day = 86400000;
const months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
  );
const number = (s) =>
  (typeof s === 'number' || (typeof s === 'string' && s.trim())) && Number.isFinite(+s) ? +s : null;
const delta = (a, b, u, v) => (Number.isFinite(a) && Number.isFinite(b) && u && u === v ? a - b : null);
const valid = (arr) => arr.filter(Number.isFinite);
const mean = (arr) => (arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null);
const dates = (zone) =>
  new Intl.DateTimeFormat('sv-SE', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });

// Apply one current rate to all periods. Never substitute zero for a missing price.
function electricityPrice(unit, states, currency) {
  if (!currency) return null;
  if (unit.price_source === 'fixed') return number(unit.price);
  if (unit.price_source !== 'entity' || !unit.price_entity) return null;
  const entity = states[unit.price_entity];
  const u = entity?.attributes.unit_of_measurement?.trim();
  if (u && u !== currency + '/kWh' && !(currency === 'EUR' && u === '€/kWh')) return null;
  return number(entity?.state);
}

function energyKwh(entity) {
  const value = number(entity?.state);
  if (value == null) return null;
  switch (entity.attributes.unit_of_measurement) {
    case 'Wh': return value / 1000;
    case 'kWh': return value;
    case 'MWh': return value * 1000;
    default: return null;
  }
}

// Each statistic represents a daily meter. Never add it to the same calendar slot.
function totals(now, zone, current, report, stats) {
  const date = dates(zone).format,
    today = date(now);
  const [year, month, d] = today.split('-').map(Number);
  const values = new Map();
  for (const item of stats) {
    const stamp = date(item.start);
    if (stamp < today && number(item.state) > 0) values.set(stamp, +item.state);
  }
  const fresh =
    !report || (Number.isFinite(Date.parse(report.received)) && date(Date.parse(report.received)) === today);
  if (report && fresh) {
    months.forEach((name, m) => {
      const slots = report.fields['Ele' + name];
      if (!Array.isArray(slots)) return;
      slots.forEach((raw, i) => {
        const key = new Date(Date.UTC(year, m, i + 1)).toISOString().slice(0, 10);
        if (+key.slice(5, 7) === m + 1 && key < today && raw > 0) values.set(key, raw / 10);
      });
    });
  }
  if (fresh && current != null && current >= 0) values.set(today, current);
  const back = (n) =>
    values.get(new Date(Date.UTC(year, month - 1, d - n)).toISOString().slice(0, 10)) ?? null;
  const monthly = months
    .slice(0, month)
    .map((_, i) => ({
      sum: 0,
      count: 0,
      days: i === month - 1 ? d : new Date(Date.UTC(year, i + 1, 0)).getUTCDate(),
    }));
  for (const [key, v] of values) {
    const row = monthly[+key.slice(5, 7) - 1];
    if (row && key.startsWith(year + '-')) {
      row.sum += v;
      row.count++;
    }
  }
  return {
    months: monthly,
    year,
    daily: Array.from({ length: d }, (_, i) => back(d - i - 1)),
    yesterday: back(1),
    today: back(0),
    baseline: valid(Array.from({ length: 30 }, (_, i) => back(i + 2))),
  };
}

function runtime(rows, start, end) {
  let t = start,
    prev = null,
    on = 0,
    known = 0,
    starts = 0;
  for (const row of [...rows, { lu: end / 1000 }]) {
    const next = Math.max(start, Math.min(end, row.lu * 1000));
    if (prev === 'on') on += next - t;
    if (prev === 'on' || prev === 'off') known += next - t;
    if (next >= end) break;
    if (next > start && prev === 'off' && row.s === 'on') starts++;
    t = next;
    prev = row.s;
  }
  return { on, known, starts };
}

function curve(rows, start, end) {
  let i = 0,
    v = null;
  return Array.from({ length: 289 }, (_, j) => {
    const at = start + ((end - start) * j) / 288;
    while (i < rows.length && rows[i].lu * 1000 <= at) v = number(rows[i++].s);
    return v;
  });
}

const style = `
:host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color);font:400 15px/1.45 system-ui,sans-serif;--paper:var(--card-background-color);--line:var(--divider-color);--muted:var(--secondary-text-color);--a:var(--primary-color);--wash:color-mix(in srgb,var(--a) 9%,var(--paper));font-variant-numeric:tabular-nums}
*{box-sizing:border-box;min-width:0}nav{background:var(--paper);display:flex;align-items:center;gap:8px;position:sticky;top:0;z-index:1;border-bottom:1px solid var(--line);padding:0 12px}
nav ha-menu-button{flex:none}nav div{display:flex;overflow:auto;scrollbar-width:none;max-width:1160px;margin:auto}
button,select,input{font:inherit;color:inherit;cursor:pointer;background:var(--paper);padding:10px 12px;border:1px solid var(--line);border-radius:10px;max-width:100%}
button{flex:none;border:none;border-radius:0;font-size:14px;white-space:nowrap;padding:17px 14px;border-bottom:3px solid transparent}button[aria-current]{border-color:var(--a);font-weight:600}
input{cursor:text;width:100%;margin-bottom:8px}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;max-width:1180px;padding:20px 20px 70px;margin:auto}
header,section,.metric{border-radius:17px;border:1px solid var(--line);background:var(--paper);overflow-wrap:anywhere;padding:18px 22px}
header,.wide,.metrics{grid-column:1/-1}header{background:linear-gradient(112deg,#12344b,#00645f);color:#fff;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;padding:22px}
header small{color:#aeebe6;letter-spacing:1px;font-weight:600}select{color:var(--primary-text-color)}
h1,h2,p{margin:0}h1{font-size:clamp(23px,3vw,30px);letter-spacing:-.7px}h2{font-size:18px;font-weight:600;margin-bottom:12px}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:12px}.metric b{display:block;font-size:clamp(22px,2.4vw,27px);letter-spacing:-.5px;margin:5px 0}
small,.axis{color:var(--muted);font-size:13px;display:block}.row{display:flex;gap:12px;justify-content:space-between;align-items:baseline;border-bottom:1px solid var(--line);padding:10px 0}.row:last-child{border:0}.row b{text-align:right;font-weight:560}
article{border-top:1px solid var(--line);padding:10px 0}article .row{border:0;padding:0;flex-wrap:wrap}
code{font:14px monospace}details{margin-top:10px}summary{cursor:pointer;font-weight:600;padding:6px 0}
.warning{background:color-mix(in srgb,#e99723 15%,var(--paper));border:1px solid #e9972380}
.axis{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:8px 0}
svg{width:100%;height:160px;background:linear-gradient(var(--line) 1px, transparent 1px) 0 0/100% 25%}
.bar{background:var(--wash);height:6px;border-radius:8px;overflow:hidden}.bar i{display:block;height:100%;background:#159f94}
@media(max-width:820px){main{grid-template-columns:1fr;padding:12px 10px 64px;gap:12px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.metric{padding:12px}.metric:last-child:nth-child(odd){grid-column:1/-1}section,header{padding:16px}nav{padding:0 4px}small,.axis{font-size:12px}.row{font-size:14px}button{padding:15px 11px}}
`;
const titles = {
  overview: ['Overview', 'Σύνοψη'],
  telemetry: ['Telemetry', 'Τηλεμετρία'],
  heating: ['Heating', 'Θέρμανση'],
  water: ['Hot water', 'Ζεστό νερό'],
  energy: ['Energy', 'Ενέργεια'],
  performance: ['Performance', 'Απόδοση'],
  diagnostics: ['Diagnostics', 'Διαγνωστικά'],
  insights: ['Insights', 'Συμπεράσματα'],
};
const names = {
  water_outlet_temperature: ['Water outlet', 'Προσαγωγή'],
  water_inlet_temperature: ['Water inlet', 'Επιστροφή'],
  HeWatOutTemSet: ['Heating target', 'Στόχος θέρμανσης'],
  HeHomTemSet: ['Room target', 'Στόχος χώρου'],
  dhw_temperature: ['Tank', 'Δοχείο'],
  WatBoxTemSet: ['Tank target', 'Στόχος δοχείου'],
  room_temperature: ['Room', 'Χώρος'],
  heat_pump_outlet_temperature: ['Optional water sensor', 'Προαιρετικός αισθητήρας νερού'],
  WDTemSet: ['Weather target', 'Στόχος αντιστάθμισης'],
  weather_dependent: ['Weather compensation', 'Αντιστάθμιση'],
  power: ['Unit enabled', 'Ενεργοποίηση μονάδας'],
  defrosting: ['Defrost', 'Απόψυξη'],
  tank_heater: ['Tank heater', 'Αντίσταση δοχείου'],
  electric_heater_1: ['Electric heater 1', 'Αντίσταση 1'],
  electric_heater_2: ['Electric heater 2', 'Αντίσταση 2'],
  error: ['Fault', 'Σφάλμα'],
  quiet: ['Quiet', 'Αθόρυβη λειτουργία'],
  fast_hot_water: ['Rapid hot water', 'Ταχεία θέρμανση'],
  disinfection: ['Disinfection setting', 'Ρύθμιση απολύμανσης'],
  energy_today: ['Energy today', 'Ενέργεια σήμερα'],
  realtime_cop: ['COP', 'COP'],
  mode_control: ['Selected mode', 'Επιλεγμένη λειτουργία'],
  heat: ['Heating', 'Θέρμανση'],
  cool: ['Cooling', 'Ψύξη'],
  hot_water: ['Hot water', 'ΖΝΧ'],
  heat_hot_water: ['Heating + DHW', 'Θέρμανση + ΖΝΧ'],
  cool_hot_water: ['Cooling + DHW', 'Ψύξη + ΖΝΧ'],
  on: ['On', 'Ενεργό'],
  off: ['Off', 'Ανενεργό'],
};
const rawNames = {
  Pow: 'power',
  Mod: 'mode_control',
  AllErr: 'error',
  Quiet: 'quiet',
  SvSt: 'weather_dependent',
  SwDisFct: 'disinfection',
  FastHtWter: 'fast_hot_water',
  SyAnFroRunSta: 'defrosting',
  ElcHe1RunSta: 'electric_heater_1',
  ElcHe2RunSta: 'electric_heater_2',
  WatBoxElcHeRunSta: 'tank_heater',
  AllInWatTem: 'water_inlet_temperature',
  AllOutWatTem: 'water_outlet_temperature',
  WatBoxTem: 'dhw_temperature',
  HepOutWatTem: 'heat_pump_outlet_temperature',
  RmoHomTem: 'room_temperature',
};
const runKeys = ['defrosting', 'tank_heater', 'electric_heater_1', 'electric_heater_2'];
const out = 'water_outlet_temperature',
  inlet = 'water_inlet_temperature',
  tank = 'dhw_temperature';
const row = (label, value) => '<div class="row"><span>' + label + '</span><b>' + value + '</b></div>';
const note = (s) => '<small>' + s + '</small>';
const box = (title, body, wide = false) =>
  body ? '<section class="' + (wide ? 'wide' : '') + '"><h2>' + title + '</h2>' + body + '</section>' : '';
const warn = (s) => '<section class="warning wide">' + s + '</section>';
const metric = (title, val, sub = '') =>
  '<div class="metric">' + note(title) + '<b>' + val + '</b>' + note(sub) + '</div>';
const metrics = (items) => (items.some(Boolean) ? '<div class="metrics">' + items.join('') + '</div>' : '');

// One authenticated mapping per session, periodically refreshed for renames and late discovery.
class VersatiPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.tab = 'overview';
    this.sequence = 0;
    this.shadowRoot.addEventListener('click', (event) => {
      const tab = event.target.closest('button')?.dataset.tab;
      if (tab) {
        this.tab = tab;
        this.query = '';
        this.draw();
        this.scrollTop = 0;
      }
    });
    this.shadowRoot.addEventListener('change', (event) => {
      if (event.target.id === 'unit') {
        this.selection = event.target.value;
        this.query = '';
        this.load();
      }
    });
    this.shadowRoot.addEventListener('input', (event) => {
      if (event.target.id === 'filter') {
        this.query = event.target.value;
        this.filter();
      }
    });
  }
  set hass(v) {
    const changed = this.ha?.connection !== v.connection || this.ha?.user?.id !== v.user?.id;
    const prev = this.ha;
    this.ha = v;
    if (!this.isConnected) return;
    if (changed || !prev) {
      this.reset();
      this.load();
      return;
    }
    if (this.unit && (prev.language !== v.language || prev.config.currency !== v.config.currency || this.ids.some((k) => prev.states[k] !== v.states[k])))
      this.draw();
  }
  set narrow(n) {
    this.small = n;
    this.menu();
  }
  menu() {
    const b = this.shadowRoot.querySelector('ha-menu-button');
    if (b) {
      b.hass = this.ha;
      b.narrow = this.small;
    }
  }
  connectedCallback() {
    if (this.ha) this.load();
    this.timer = setInterval(() => this.load(), 60000);
  }
  disconnectedCallback() {
    clearInterval(this.timer);
    this.reset();
  }
  reset() {
    this.sequence++;
    this.unit = null;
    this.history = {};
    this.stats = [];
    this.ids = [];
    this.last = 0;
    this.devices = [];
    this.shadowRoot.replaceChildren();
  }
  async load() {
    const seq = ++this.sequence;
    try {
      const list = await this.ha.callWS({ type: 'gree_cloud/versati_devices' });
      if (seq !== this.sequence) return;
      this.devices = list;
      const pump = list.find((p) => p.id === this.selection) || list[0];
      if (!pump) {
        this.reset();
        this.draw();
        return;
      }
      if (JSON.stringify(pump) !== JSON.stringify(this.unit)) {
        this.last = 0;
        this.history = {};
        this.stats = [];
        this.failed = false;
      }
      this.selection = pump.id;
      this.unit = pump;
      const ids = pump.entities;
      this.ids = [...Object.values(ids), ...pump.indoor, pump.outdoor, pump.price_entity].filter(Boolean);
      const now = Date.now();
      this.draw();
      if (now - this.last < 180000) return;
      const targets = [out, inlet, tank, 'HeWatOutTemSet', 'WatBoxTemSet', ...runKeys]
        .map((k) => ids[k])
        .filter(Boolean);
      const jobs = [];
      if (targets.length)
        jobs.push(
          this.ha
            .callWS({
              type: 'history/history_during_period',
              start_time: new Date(now - day).toISOString(),
              entity_ids: targets,
              no_attributes: true,
              minimal_response: true,
              significant_changes_only: false,
            })
            .then((data) => {
              if (seq === this.sequence) {
                this.history = data;
                this.end = now;
              }
            })
        );
      if (ids.energy_today)
        jobs.push(
          this.ha
            .callWS({
              type: 'recorder/statistics_during_period',
              start_time: new Date(now - 370 * day).toISOString(),
              period: 'day',
              units: { energy: 'kWh' },
              statistic_ids: [ids.energy_today],
              types: ['state'],
            })
            .then((data) => {
              if (seq === this.sequence) this.stats = data[ids.energy_today] || [];
            })
        );
      const results = await Promise.allSettled(jobs);
      if (seq !== this.sequence) return;
      this.failed = results.some((r) => r.status === 'rejected');
      this.last = now;
      this.draw();
    } catch (error) {
      if (seq !== this.sequence) return;
      this.reset();
      this.draw(true);
    }
  }
  filter() {
    const normalize = (s) =>
      s
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .trim();
    const term = normalize(this.query || '');
    for (const a of this.shadowRoot.querySelectorAll('article'))
      a.hidden = !normalize(a.textContent).includes(term);
  }
  draw(error = false) {
    const root = this.shadowRoot,
      unit = this.unit;
    const locale = unit?.language && unit.language !== 'auto' ? unit.language : this.ha.language || 'en';
    const tr = (en, el) => (locale.startsWith('el') ? el : en);
    const label = (k) => (names[k] ? tr(...names[k]) : esc(k));
    const zone = this.ha.config.time_zone;
    const time = (t) =>
      Number.isFinite(Date.parse(t))
        ? new Date(t).toLocaleString(locale, {
            timeZone: zone,
            day: 'numeric',
            month: 'short',
            hour: '2-digit',
            minute: '2-digit',
          })
        : '—';
    const fmt = (n, u = '', p = 1) =>
      Number.isFinite(n)
        ? n.toLocaleString(locale, { minimumFractionDigits: p, maximumFractionDigits: p }) +
          (u ? ' ' + esc(u) : '')
        : '—';
    const styleTag = '<style>' + style + '</style>';
    if (!unit) {
      const msg = error
        ? tr('Could not load devices.', 'Αδυναμία φόρτωσης συσκευών.')
        : tr('No accessible Versati unit.', 'Δεν υπάρχει διαθέσιμη αντλία Versati.');
      root.innerHTML =
        styleTag + '<nav><ha-menu-button></ha-menu-button>Gree Versati</nav><main>' + warn(msg) + '</main>';
      this.menu();
      return;
    }
    const ids = unit.entities,
      states = this.ha.states;
    const state = (k) => states[ids[k]],
      val = (k) => number(state(k)?.state),
      u = (k) => state(k)?.attributes.unit_of_measurement;
    const reading = (s) => {
      const v = s?.state;
      if (v == null || ['unknown', 'unavailable'].includes(v)) return '—';
      return number(v) != null ? fmt(+v, s.attributes.unit_of_measurement) : label(v);
    };
    const show = (k) => (k === 'realtime_cop' ? fmt(val(k), '', 2) : reading(state(k)));
    const rows = (keys) =>
      keys
        .filter((k) => ids[k])
        .map((k) => row(label(k), show(k)))
        .join('');
    const today = state('energy_today'),
      report = today?.attributes.versati_report;
    const now = Date.now(),
      end = this.end || now;
    const calendar = totals(now, zone, energyKwh(today), report, this.stats);
    const month = calendar.months.at(-1);
    const kwh = (v) => fmt(v, 'kWh');
    const price = electricityPrice(unit, this.ha.states, this.ha.config.currency);
    const cost = (v) =>
      price != null && v != null ? fmt(v * price, this.ha.config.currency, 2) : '';
    const dateLabel = (i) =>
      new Date(Date.UTC(calendar.year, i, 1)).toLocaleString(locale, { month: 'long', timeZone: 'UTC' });
    const available = Object.keys(titles).filter(
      (t) =>
        !(
          (t === 'telemetry' && !unit.advanced) ||
          (t === 'water' && !ids[tank] && !ids.WatBoxTemSet) ||
          (t === 'energy' && !ids.energy_today) ||
          (t === 'performance' && !ids.realtime_cop && !runKeys.some((k) => ids[k]) && !ids[out])
        )
    );
    if (!available.includes(this.tab)) this.tab = 'overview';
    const nav = available
      .map(
        (t) =>
          '<button data-tab="' +
          t +
          '" ' +
          (t === this.tab ? 'aria-current="page"' : '') +
          '>' +
          tr(...titles[t]) +
          '</button>'
      )
      .join('');
    const picker =
      this.devices.length > 1
        ? '<select id="unit" aria-label="Versati">' +
          this.devices
            .map(
              (d) =>
                '<option value="' +
                esc(d.id) +
                '" ' +
                (d.id === unit.id ? 'selected' : '') +
                '>' +
                esc(d.name) +
                '</option>'
            )
            .join('') +
          '</select>'
        : '';
    const head =
      '<header><div>' +
      note('GREE · ' + esc(unit.name)) +
      '<h1>' +
      tr(...titles[this.tab]) +
      '</h1></div>' +
      picker +
      '<div>' +
      (ids.mode_control ? show('mode_control') : '') +
      (report ? note('MQTT · ' + time(report.received)) : '') +
      '</div></header>';
    const diff = delta(val(out), val(inlet), u(out), u(inlet));
    const dt =
      diff === null ? '' : metric('ΔT', fmt(diff, u(out)), tr('Outlet − inlet', 'Προσαγωγή − επιστροφή'));
    const flagRows = rows(['power', 'weather_dependent', 'defrosting', 'tank_heater', 'quiet', 'error']);
    const rooms = [...unit.indoor, unit.outdoor]
      .filter(Boolean)
      .map((id) => {
        const s = states[id];
        return row(
          esc(s?.attributes.friendly_name || id) +
            note(
              id === unit.outdoor ? tr('External sensor', 'Εξωτερικός αισθητήρας') : time(s?.last_updated)
            ),
          reading(s)
        );
      })
      .join('');
    const stat = (k) => (ids[k] ? metric(label(k), show(k)) : '');
    const energy = ids.energy_today
      ? metric(label('energy_today'), kwh(calendar.today), cost(calendar.today))
      : '';
    const h = (k) => this.history[ids[k]] || [];
    const graph = (keys) => {
      const lines = keys
        .filter((k) => ids[k] && u(k) === u(keys[0]))
        .map((k) => [k, curve(h(k), end - day, end)]);
      const vals = valid(lines.flatMap((l) => l[1]));
      if (!vals.length) return '';
      const lo = Math.floor(Math.min(...vals)),
        hi = Math.max(lo + 1, Math.ceil(Math.max(...vals)));
      const colors = ['#149d92', '#eb9343', '#8983dd'];
      const plot = lines
        .map(([, points], i) => {
          let d = '',
            verb = 'M';
          points.forEach((v, j) => {
            if (v == null) {
              verb = 'M';
              return;
            }
            d += verb + ((j * 600) / 288).toFixed(1) + ' ' + (155 - (150 * (v - lo)) / (hi - lo)).toFixed(1);
            verb = 'L';
          });
          return (
            '<path vector-effect="non-scaling-stroke" d="' +
            d +
            '" stroke="' +
            colors[i] +
            '" stroke-width="2.3" fill="none"/>'
          );
        })
        .join('');
      const axis = [24, 12, 0]
        .map(
          (hr) =>
            '<span>' +
            new Date(end - hr * 3600000).toLocaleTimeString(locale, {
              timeZone: zone,
              hour: '2-digit',
              minute: '2-digit',
            }) +
            '</span>'
        )
        .join('');
      return box(
        tr('Last 24 hours', 'Τελευταίες 24 ώρες'),
        '<div class="axis">' +
          lines
            .map(([k], i) => '<span><b style="color:' + colors[i] + '">●</b> ' + label(k) + '</span>')
            .join('') +
          '</div>' +
          note(fmt(hi, u(keys[0]))) +
          '<svg role="img" aria-label="24h" viewBox="0 0 600 160" preserveAspectRatio="none">' +
          plot +
          '</svg>' +
          note(fmt(lo, u(keys[0]))) +
          '<div class="axis">' +
          axis +
          '</div>'
      );
    };
    const circuit = () => graph([out, inlet, 'HeWatOutTemSet']);
    const coverage = (entry) => entry.count + '/' + entry.days + ' ' + tr('days', 'ημέρες');
    const duration = (k) => runtime(h(k), end - day, end);
    const minutes = (ms) => fmt(ms / 60000, tr('min', 'λεπτά'), 0);
    const timing = (k) => {
      const d = duration(k);
      return d.known
        ? row(
            label(k) + note(tr('Coverage', 'Κάλυψη') + ' · ' + fmt((100 * d.known) / day, '%', 0)),
            minutes(d.on) + note(tr('Starts', 'Εκκινήσεις') + ' · ' + d.starts)
          )
        : '';
    };
    let body = '';
    switch (this.tab) {
      case 'overview':
        body =
          metrics([energy, stat(out), stat(tank), stat('realtime_cop'), stat(inlet)]) +
          circuit() +
          box(tr('Unit status', 'Κατάσταση μονάδας'), flagRows) +
          box(tr('Temperature sensors', 'Αισθητήρες θερμοκρασίας'), rows(['room_temperature']) + rooms) +
          box(tr('Targets', 'Στόχοι'), rows(['HeWatOutTemSet', 'WatBoxTemSet', 'HeHomTemSet', 'WDTemSet']));
        break;
      case 'telemetry': {
        const fields = report?.fields || {};
        const lookup = (k) => rawNames[k] || rawNames[k.replace(/(Hi|Lo)$/, '')] || k;
        const raw = Object.entries(fields)
          .map(([k, v]) => {
            const name = lookup(k);
            const desc = names[name]
              ? label(name)
              : months.includes(k.slice(3)) && k.startsWith('Ele')
              ? dateLabel(months.indexOf(k.slice(3))) + ' · 0.1 kWh'
              : tr('Protocol field', 'Πεδίο πρωτοκόλλου');
            const value = Array.isArray(v) ? esc('[' + v.join(', ') + ']') : esc(v);
            return (
              '<article>' +
              row('<code>' + esc(k) + '</code>', value) +
              desc +
              (report.changed?.[k] ? note(tr('Changed', 'Αλλαγή') + ' · ' + time(report.changed[k])) : '') +
              '</article>'
            );
          })
          .join('');
        const sensors = Object.keys(ids)
          .map((k) => '<article>' + row(label(k), show(k)) + note(esc(ids[k])) + '</article>')
          .join('');
        body = box(
          raw ? 'MQTT · ' + Object.keys(fields).length : tr('HA entities', 'Οντότητες HA'),
          '<input id="filter" type="search" placeholder="' +
            tr('Search fields', 'Αναζήτηση πεδίων') +
            '" value="' +
            esc(this.query || '') +
            '">' +
            (raw
              ? note(
                  tr(
                    'Changes since setup. Identifiers masked.',
                    'Αλλαγές από την εκκίνηση. Απόκρυψη αναγνωριστικών.'
                  )
                ) + raw
              : sensors),
          true
        );
        break;
      }
      case 'heating':
        body =
          metrics([stat(out), stat(inlet), dt, stat('HeWatOutTemSet')]) +
          circuit() +
          box(
            tr('Water circuit', 'Κύκλωμα νερού'),
            rows(['weather_dependent', 'WDTemSet', 'heat_pump_outlet_temperature', 'HeHomTemSet']) +
              note(
                tr(
                  'Water temperatures may also reflect hot water production.',
                  'Η παραγωγή ζεστού νερού επηρεάζει επίσης τις θερμοκρασίες.'
                )
              )
          ) +
          box(tr('Temperature sensors', 'Αισθητήρες θερμοκρασίας'), rows(['room_temperature']) + rooms, true);
        break;
      case 'water': {
        const values = valid(curve(h(tank), end - day, end));
        body =
          metrics([stat(tank), stat('WatBoxTemSet'), stat('tank_heater')]) +
          graph([tank, 'WatBoxTemSet']) +
          box(
            tr('Tank · 24 h', 'Δοχείο · 24 ώρες'),
            (values.length
              ? row(
                  'Min / Max',
                  fmt(Math.min(...values), u(tank)) + ' / ' + fmt(Math.max(...values), u(tank))
                )
              : '') +
              timing('tank_heater') +
              rows(['fast_hot_water', 'disinfection'])
          );
        break;
      }
      case 'energy': {
        const max = Math.max(1, ...valid(calendar.daily));
        body =
          metrics([
            energy,
            metric(tr('Yesterday', 'Χθες'), kwh(calendar.yesterday), cost(calendar.yesterday)),
            metric(
              tr('Month to date', 'Τρέχων μήνας'),
              kwh(month.count ? month.sum : null),
              coverage(month) + (month.count && price != null ? ' · ' + cost(month.sum) : '')
            ),
          ]) +
          box(
            tr('Daily electricity', 'Ημερήσια κατανάλωση'),
            calendar.daily
              .map(
                (v, i) =>
                  row(String(i + 1), kwh(v) + note(cost(v))) +
                  (v == null ? '' : '<div class="bar"><i style="width:' + (100 * v) / max + '%"></i></div>')
              )
              .reverse()
              .join('')
          ) +
          box(
            tr('Monthly totals', 'Μηνιαία σύνολα') + ' · ' + calendar.year,
            calendar.months
              .map((m, i) =>
                m.count ? row(dateLabel(i) + note(coverage(m)), kwh(m.sum) + note(cost(m.sum))) : ''
              )
              .join('') +
              note(
                tr(
                  "Only available days. Today's running total is included.",
                  'Μόνο διαθέσιμες ημέρες. Περιλαμβάνεται η σημερινή μερική κατανάλωση.'
                )
              ) +
              (price != null
                ? note(
                    tr('All estimates use the current rate', 'Όλες οι εκτιμήσεις χρησιμοποιούν την τρέχουσα τιμή') +
                      ' · ' +
                      fmt(price, this.ha.config.currency + '/kWh', 3)
                  )
                : unit.price_source === 'entity'
                  ? note(tr('Price unavailable or incompatible unit', 'Μη διαθέσιμη τιμή ή ασύμβατη μονάδα'))
                  : '')
          );
        break;
      }
      case 'performance':
        body =
          metrics([dt, stat('realtime_cop')]) +
          box(tr('Run time · 24 h', 'Χρόνοι λειτουργίας · 24 ώρες'), runKeys.map(timing).join('')) +
          box(
            tr('Reported states', 'Ενδείξεις μονάδας'),
            rows(runKeys) +
              note(
                tr(
                  'Unit power does not establish compressor activity.',
                  'Η ενεργοποίηση της μονάδας δεν επιβεβαιώνει λειτουργία συμπιεστή.'
                )
              )
          );
        break;
      case 'diagnostics':
        body =
          box(
            tr('Communication', 'Επικοινωνία'),
            (report
              ? row('MQTT', time(report.received)) +
                row(tr('Fields', 'Πεδία'), Object.keys(report.fields).length)
              : '') +
              rows(['error']) +
              (state('error')?.attributes.AllErr != null
                ? row('AllErr', esc(state('error').attributes.AllErr))
                : '') +
              row(
                tr('Unavailable', 'Μη διαθέσιμες'),
                Object.values(ids).filter(
                  (id) => !states[id] || ['unavailable', 'unknown'].includes(states[id].state)
                ).length
              )
          ) +
          box(
            tr('Last HA update', 'Τελευταία ενημέρωση HA'),
            Object.entries(ids)
              .map(([k, id]) => row(label(k), time(states[id]?.last_updated)))
              .join('')
          );
        break;
      case 'insights': {
        const base = mean(calendar.baseline);
        const change =
          base > 0 && calendar.yesterday != null && calendar.baseline.length >= 14
            ? 100 * (calendar.yesterday / base - 1)
            : null;
        const roomStates = unit.indoor.map((id) => states[id]).filter((s) => number(s?.state) != null);
        const roomValues = roomStates.map((s) => +s.state);
        const tankSeries = valid(curve(h(tank), end - day, end));
        const values = valid(curve(h(out), end - day, end));
        body =
          (ids.energy_today
            ? box(
                tr('Yesterday vs baseline', 'Χθες και μέσος όρος'),
                row(tr('Days available', 'Διαθέσιμες ημέρες'), calendar.baseline.length + '/30') +
                  (change == null
                    ? note(
                        tr(
                          'Requires yesterday and at least 14 earlier days.',
                          'Χρειάζεται η χθεσινή τιμή και τουλάχιστον 14 προηγούμενες ημέρες.'
                        )
                      )
                    : row(kwh(calendar.yesterday) + ' / ' + kwh(base), fmt(change, '%')))
              )
            : '') +
          (roomStates.length > 1 &&
          roomStates.every(
            (s) => s.attributes.unit_of_measurement === roomStates[0].attributes.unit_of_measurement
          )
            ? box(
                tr('Indoor spread', 'Διαφορά χώρων'),
                row(
                  tr('Warmest − coolest', 'Θερμότερο − ψυχρότερο'),
                  fmt(
                    Math.max(...roomValues) - Math.min(...roomValues),
                    roomStates[0].attributes.unit_of_measurement
                  )
                )
              )
            : '') +
          box(
            tr('Temperature range · 24 h', 'Εύρος θερμοκρασίας · 24 ώρες'),
            [
              [out, values],
              [tank, tankSeries],
            ]
              .map(([k, arr]) =>
                arr.length
                  ? row(label(k), fmt(Math.min(...arr), u(k)) + ' – ' + fmt(Math.max(...arr), u(k)))
                  : ''
              )
              .join('')
          ) +
          box(
            tr('Auxiliary heat · 24 h', 'Ηλεκτρική υποβοήθηση · 24 ώρες'),
            runKeys.slice(1).map(timing).join('')
          );
        break;
      }
    }
    const alerts = [
      report && now - Date.parse(report.received) > 300000
        ? warn(tr('Calendar report older than five minutes.', 'Αναφορά MQTT παλαιότερη των πέντε λεπτών.'))
        : '',
      state('error')?.state === 'on'
        ? warn(tr('Fault reported. Check the controller.', 'Σφάλμα μονάδας. Έλεγξε το χειριστήριο.'))
        : '',
      this.failed ? warn(tr('Some history is unavailable.', 'Μέρος του ιστορικού δεν είναι διαθέσιμο.')) : '',
    ].join('');
    const focus = root.activeElement?.id === 'filter' ? root.activeElement.selectionStart : null;
    const top = this.scrollTop;
    root.innerHTML =
      styleTag +
      '<nav><ha-menu-button></ha-menu-button><div>' +
      nav +
      '</div></nav><main>' +
      head +
      alerts +
      (body || box(tr('History', 'Ιστορικό'), tr('Waiting for data.', 'Αναμονή δεδομένων.'), true)) +
      '</main>';
    this.menu();
    this.filter();
    const input = root.querySelector('#filter');
    if (input && focus != null) {
      input.focus({ preventScroll: true });
      input.setSelectionRange(focus, focus);
    }
    const active = root.querySelector('[aria-current]');
    active.parentNode.scrollLeft = active.offsetLeft - active.parentNode.offsetLeft - 30;
    this.scrollTop = top;
  }
}
if (!customElements.get('gree-versati-panel')) customElements.define('gree-versati-panel', VersatiPanel);
