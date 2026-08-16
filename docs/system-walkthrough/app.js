// MES Flow Visualizer — vanilla JS renderer.
// Reads data.json, renders left scenario tree + right detail panel.
// Hash routing: #scenario=happy-cutter&step=2

const state = {
  data: null,
  scenarioId: null,
  stepIdx: 0,
  tab: 'sequence',
};

function el(tag, attrs, children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') node.className = v;
      else if (k === 'onclick') node.onclick = v;
      else if (k === 'style') node.style.cssText = v;
      else node.setAttribute(k, v);
    }
  }
  if (children) {
    for (const c of [].concat(children)) {
      if (c == null) continue;
      node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    }
  }
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

async function boot() {
  // Data is embedded via data.js (window.MES_WALKTHROUGH_DATA) so the page
  // works opened from disk via file://. Fall back to fetch() for cases where
  // somebody serves the dir via http.
  if (window.MES_WALKTHROUGH_DATA) {
    state.data = window.MES_WALKTHROUGH_DATA;
  } else {
    const res = await fetch('data.json');
    state.data = await res.json();
  }
  document.getElementById('git-commit').textContent = state.data.git_commit || '—';
  document.getElementById('generated-at').textContent = new Date(state.data.generated_at).toLocaleString('uk-UA');
  parseHash();
  if (!state.scenarioId && state.data.scenarios.length) {
    state.scenarioId = state.data.scenarios[0].id;
  }
  renderPicker();
  renderDetail();
}

window.addEventListener('hashchange', () => {
  parseHash();
  renderPicker();
  renderDetail();
});

function parseHash() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (params.get('scenario')) state.scenarioId = params.get('scenario');
  if (params.get('step')) state.stepIdx = parseInt(params.get('step'), 10) || 0;
  if (params.get('tab')) state.tab = params.get('tab');
}

function setHash() {
  location.hash = `scenario=${state.scenarioId}&step=${state.stepIdx}&tab=${state.tab}`;
}

function activeScenario() {
  return state.data.scenarios.find(s => s.id === state.scenarioId);
}

function renderPicker() {
  const container = document.getElementById('scenario-picker-content');
  clear(container);
  for (const sc of state.data.scenarios) {
    const card = el('div', { class: 'scenario' });
    const title = el('div', {
      class: 'scenario-title' + (sc.id === state.scenarioId ? ' active' : ''),
      onclick: () => {
        state.scenarioId = sc.id;
        state.stepIdx = 0;
        setHash();
      },
    }, sc.title);
    card.appendChild(title);

    if (sc.description) {
      card.appendChild(el('div', { class: 'scenario-desc' }, sc.description));
    }

    if (sc.id === state.scenarioId) {
      const list = el('ol', { class: 'steps' });
      sc.steps.forEach((step, idx) => {
        const li = el('li', {
          class: 'step-link' + (idx === state.stepIdx ? ' active' : ''),
          onclick: () => {
            state.stepIdx = idx;
            setHash();
          },
        }, `${idx + 1}. ${step.title}`);
        list.appendChild(li);
      });
      card.appendChild(list);
    }
    container.appendChild(card);
  }
}

function renderDetail() {
  const sc = activeScenario();
  if (!sc) return;
  const step = sc.steps[state.stepIdx];
  if (!step) return;

  renderSwimLane(sc, state.stepIdx);

  document.getElementById('step-title').textContent = `${state.stepIdx + 1}. ${step.title}`;
  const meta = document.getElementById('step-meta');
  clear(meta);
  meta.appendChild(el('span', null, `setup: ${step.setup} · action: ${step.action}`));
  if (step.step_actor) {
    meta.appendChild(el('span', { style: 'margin-left: 12px; color: var(--accent)' },
      `· ${step.step_actor}`));
  }
  if (step.error) {
    meta.appendChild(el('span', { style: 'color: var(--delete-fg); margin-left: 12px' },
      `⚠ ${step.error.type}: ${step.error.message}`));
  }

  renderTabs();
  renderTabContent(step);
  renderSideEffects(step);
}

const ACTOR_ORDER = ['Admin', 'Storekeeper', 'Worker', 'Foreman'];

function renderSwimLane(scenario, currentIdx) {
  const host = document.getElementById('swim-lane');
  if (!host) return;
  clear(host);

  // Collect actors that appear in this scenario (preserve canonical order).
  const seen = new Set();
  for (const s of scenario.steps) {
    if (s.step_actor) seen.add(s.step_actor);
  }
  const actors = ACTOR_ORDER.filter(a => seen.has(a))
    .concat([...seen].filter(a => !ACTOR_ORDER.includes(a)));
  if (!actors.length) return;

  const title = el('div', { class: 'swim-title' }, [
    el('span', null, 'Процес: '),
    el('strong', null, scenario.title),
  ]);
  host.appendChild(title);

  const table = el('table', { class: 'swim-lane' });
  // Header row: empty corner + step numbers
  const thead = el('thead');
  const headRow = el('tr');
  headRow.appendChild(el('th', { class: 'swim-corner' }, ''));
  scenario.steps.forEach((s, idx) => {
    const th = el('th', {
      class: 'swim-step-head' + (idx === currentIdx ? ' active' : ''),
      onclick: () => {
        state.stepIdx = idx;
        setHash();
      },
    }, `${idx + 1}`);
    headRow.appendChild(th);
  });
  thead.appendChild(headRow);
  table.appendChild(thead);

  // Body rows: one per actor
  const tbody = el('tbody');
  for (const actor of actors) {
    const tr = el('tr');
    tr.appendChild(el('th', { class: 'swim-actor' }, actor));
    scenario.steps.forEach((s, idx) => {
      const isThisActor = s.step_actor === actor;
      const cell = el('td', {
        class: [
          'swim-cell',
          isThisActor ? 'filled' : 'empty',
          idx === currentIdx ? 'current' : '',
        ].filter(Boolean).join(' '),
        onclick: isThisActor ? () => {
          state.stepIdx = idx;
          setHash();
        } : null,
        title: isThisActor ? s.title : '',
      });
      if (isThisActor) {
        cell.appendChild(el('div', { class: 'swim-cell-label' },
          truncate(s.title, 28)));
      }
      tr.appendChild(cell);
    });
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  host.appendChild(table);
}

function truncate(s, n) {
  return s.length > n ? s.slice(0, n - 1) + '…' : s;
}

function renderTabs() {
  const tabBar = document.getElementById('tab-bar');
  clear(tabBar);
  const tabs = ['sequence', 'db_diff', 'sql', 'invariants'];
  const labels = { sequence: 'Sequence', db_diff: 'DB diff', sql: 'SQL', invariants: 'Invariants' };
  for (const t of tabs) {
    const btn = el('div', {
      class: 'tab' + (t === state.tab ? ' active' : ''),
      onclick: () => {
        state.tab = t;
        setHash();
      },
    }, labels[t]);
    tabBar.appendChild(btn);
  }
}

function renderTabContent(step) {
  const c = document.getElementById('tab-content');
  clear(c);
  if (state.tab === 'sequence') renderSequence(c, step);
  else if (state.tab === 'db_diff') renderDbDiff(c, step);
  else if (state.tab === 'sql') renderSql(c, step);
  else if (state.tab === 'invariants') renderInvariants(c, step);
}

let _mermaidSeq = 0;

function renderSequence(container, step) {
  const source = step.mermaid_source;
  if (!source) {
    container.appendChild(el('div', { class: 'empty-hint' },
      "Немає mermaid-діаграми для цього кроку."));
    return;
  }
  const box = el('div', { class: 'mermaid-host' });
  container.appendChild(box);
  // Mermaid 11 API: render(id, source) returns a Promise<{svg}>. Each call
  // needs a unique id so a step revisit doesn't reuse cached SVG.
  const id = `mermaid-step-${++_mermaidSeq}`;
  if (window.mermaid && window.mermaid.render) {
    window.mermaid.render(id, source).then(({ svg }) => {
      box.innerHTML = svg;  // mermaid output is trusted (skill-local source)
    }).catch(err => {
      box.appendChild(el('pre', { style: 'color:var(--delete-fg)' },
        `Mermaid render error: ${err.message || err}`));
      box.appendChild(el('pre', { class: 'mono', style: 'font-size:11px' }, source));
    });
  } else {
    box.appendChild(el('pre', { class: 'mono', style: 'font-size:11px' }, source));
  }
  if (step.mermaid_file) {
    container.appendChild(el('div', { style: 'margin-top: 12px; font-size: 11px; color: var(--text-dim)' },
      `Source: .claude/skills/mes-flow-visualizer/mermaid/${step.mermaid_file}`));
  }
}

function renderDbDiff(container, step) {
  const diff = step.diff || {};
  const labels = Object.keys(diff);
  if (!labels.length) {
    container.appendChild(el('div', { class: 'empty-hint' }, 'Без змін БД на цьому кроці.'));
    return;
  }
  for (const label of labels) {
    const entries = diff[label];
    if (!entries.length) continue;
    const tbl = el('div', { class: 'diff-table' }, [el('h4', null, label)]);
    const t = el('table');
    const thead = el('thead', null, [
      el('tr', null, [el('th', null, 'op'), el('th', null, 'id'), el('th', null, 'fields')]),
    ]);
    t.appendChild(thead);
    const tbody = el('tbody');
    for (const e of entries) {
      const tr = el('tr', { class: `op-${e.op}` });
      tr.appendChild(el('td', { class: 'op-cell' }, e.op));
      tr.appendChild(el('td', { class: 'mono' }, String(e.id)));

      const tdFields = el('td');
      if (e.op === 'update' && e.changed) {
        const ul = el('ul', { style: 'margin: 0; padding-left: 14px' });
        for (const [k, pair] of Object.entries(e.changed)) {
          const [oldV, newV] = pair;
          const fmt = (v) => v === null ? 'null' : String(v);
          ul.appendChild(el('li', { class: 'changed-field' }, [
            el('b', null, k),
            ': ',
            el('span', { class: 'old' }, fmt(oldV)),
            ' → ',
            el('span', { class: 'new' }, fmt(newV)),
          ]));
        }
        tdFields.appendChild(ul);
      } else if (e.row) {
        const fields = Object.entries(e.row)
          .filter(([k]) => k !== 'id')
          .map(([k, v]) => `${k}=${v === null ? 'null' : String(v).slice(0, 40)}`)
          .join(', ');
        tdFields.appendChild(el('span', { class: 'mono', style: 'font-size:11px' }, fields));
      }
      tr.appendChild(tdFields);
      tbody.appendChild(tr);
    }
    t.appendChild(tbody);
    tbl.appendChild(t);
    container.appendChild(tbl);
  }
}

function renderSql(container, step) {
  const sql = step.sql || [];
  if (!sql.length) {
    container.appendChild(el('div', { class: 'empty-hint' }, 'Не зафіксовано SQL для цього кроку.'));
    return;
  }
  const ol = el('ol', { class: 'sql-list' });
  for (const q of sql) {
    const li = el('li', { class: q.locks ? 'lock' : '' }, [
      el('span', { class: `kind ${q.kind}` }, q.kind),
      el('pre', null, q.sql),
    ]);
    ol.appendChild(li);
  }
  container.appendChild(ol);
}

function renderInvariants(container, step) {
  const stepId = step.invariants_step_id;
  const mapping = (state.data.invariants_mapping || {})[stepId] || [];
  const validators = state.data.validators || {};
  const all = validators.functions || [];

  if (!mapping.length) {
    container.appendChild(el('div', { class: 'empty-hint' },
      'Для цього кроку не записано invariants mapping.'));
    return;
  }

  const wrap = el('div', { class: 'invariants-list' });
  for (const entry of mapping) {
    let matches = all.filter(fn => fn.module === entry.module);
    if (entry.function) matches = matches.filter(fn => fn.name === entry.function);
    else if (entry.pattern) {
      const pat = entry.pattern.replace('*', '.*');
      const re = new RegExp('^' + pat + '$');
      matches = matches.filter(fn => re.test(fn.name));
    }
    for (const fn of matches) {
      const v = el('div', { class: 'validator' });
      v.appendChild(el('div', null, [
        el('span', { class: 'validator-name' }, fn.name),
        el('span', { class: 'validator-source' }, `${fn.module}:${fn.line}`),
      ]));
      if (fn.docstring) {
        v.appendChild(el('div', { class: 'validator-doc' }, fn.docstring.split('\n')[0]));
      }
      if (fn.raises && fn.raises.length) {
        const ul = el('ul', { class: 'raises' });
        for (const r of fn.raises) {
          ul.appendChild(el('li', null, [
            el('span', { class: 'raise-line' }, `${fn.module}:${r.line}`),
            r.exception,
            r.hint ? `: ${r.hint}` : '',
          ]));
        }
        v.appendChild(ul);
      }
      wrap.appendChild(v);
    }
  }
  container.appendChild(wrap);
}

function renderSideEffects(step) {
  const list = document.getElementById('side-effects-list');
  clear(list);
  for (const eff of step.side_effects || []) {
    list.appendChild(el('li', null, eff));
  }
}

boot().catch(err => {
  const pre = document.createElement('pre');
  pre.style.cssText = 'color:red;padding:24px';
  pre.textContent = (err.stack || err.toString());
  document.body.appendChild(pre);
});
