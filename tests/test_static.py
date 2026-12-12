"""Dependency-free browser asset checks; optional Node exercises DOM behavior."""

import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "spiritboard" / "static"


BROWSER_HARNESS = r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync(process.argv[1], 'utf8');
const flatten = el => el.children.filter(c => typeof c !== 'string').flatMap(c => [c, ...flatten(c)]);
const tick = () => new Promise(resolve => setImmediate(resolve));
const stored = {};
const now = new Date().toISOString();
const later = seconds => new Date(Date.parse(now) + seconds * 1000).toISOString();
const run = (id, state, extra = {}) => ({run_id:id, parent_run_id:null, name:id, mode:'observation',
  session_id:'synthetic:observed', source:'codex', account:'synthetic', state, live:true,
  health:'observed', inferred:true, task:'Synthetic task', activity:'Synthetic reply',
  last_seen:now, started_at:now, operations:[], ...extra});
const snapshot = runs => ({stream_id:'attention-test', cursor:1, server_time:now, runs,
  profiles:[], source_errors:{}, ai:{enabled:false}, stale_after_seconds:15,
  activity:{bucket_seconds:10, buckets:60, end:now, runs:{busy:new Array(60).fill(1)}}});
function browser(initial, past) {
  let document, stream;
  class Element {
    constructor(tag) {
      this.tagName = tag; this.children = []; this.dataset = {}; this.listeners = {}; this.attrs = {};
      this.value = ''; this.hidden = false; this._text = ''; this.options = [];
      this.style = {setProperty(k,v) {this[k] = v;}, removeProperty(k) {delete this[k];}};
      this.classList = {toggle:(name, force) => {
        const classes = new Set((this.className || '').split(' ').filter(Boolean));
        const enabled = force ?? !classes.has(name);
        if (enabled) classes.add(name); else classes.delete(name);
        this.className = [...classes].join(' ');
      }};
    }
    set textContent(value) {this._text = String(value); this.children = [];}
    get textContent() {return this._text + this.children.map(c => typeof c === 'string' ? c : c.textContent).join('');}
    append(...items) {this.children.push(...items);}
    insertBefore(item, reference) {this.children.splice(reference ? this.children.indexOf(reference) : this.children.length, 0, item);}
    replaceChildren(...items) {this.children = items; this._text = ''; this.options = [...items];}
    setAttribute(key, value) {this.attrs[key] = value;}
    getAttribute(key) {return this.attrs[key];}
    addEventListener(key, fn) {this.listeners[key] = fn;}
    focus() {document.activeElement = this;}
    blur() {}
    scrollIntoView() {}
    querySelectorAll(selector) {
      const key = (selector.match(/^\[data-([a-z-]+)\]$/) || [])[1];
      const prop = key ? key.replace(/-([a-z])/g, (_, c) => c.toUpperCase()) : 'focusKey';
      return flatten(this).filter(el => el.dataset[prop] !== undefined);
    }
  }
  const ids = {};
  const element = id => ids[id] ||= new Element(id.endsWith('filter') ? 'select' : 'div');
  ['active','waiting','all'].forEach(view => {
    const button = new Element('button'); button.dataset.view = view; element('views').append(button);
  });
  element('window-filter').value = '604800000';
  const headers = Object.fromEntries(['agent','status','seen','rate','doing'].map(key => {
    const button = new Element('button'); button.dataset.sort = key; button.textContent = key; return [key, button];
  }));
  const listeners = {};
  document = {getElementById:element, createElement:tag => new Element(tag), querySelectorAll:selector => selector === '[data-sort]' ? Object.values(headers) : [],
    activeElement:null, addEventListener:(key, fn) => {listeners[key] = fn;}};
  class Option extends Element {constructor(text,value) {super('option'); this.textContent = text; this.value = value;}}
  class EventSource {constructor() {stream = this; this.listeners = {};} addEventListener(key, fn) {this.listeners[key] = fn;}}
  const requests = [], posts = [];
  let focusStatus = 200, focusHold = null;
  const context = {document, Option, EventSource, console, setInterval:() => {}, setTimeout:() => {},
    localStorage:{getItem:key => stored[key] ?? null, setItem:(key,value) => {stored[key] = value;}},
    fetch:async (url, options = {}) => {
      requests.push(url);
      if (options.method === 'POST') {
        posts.push({url, headers:options.headers});
        if (focusHold) await focusHold;
        return {ok:focusStatus === 200, status:focusStatus};
      }
      const data = url.startsWith('/api/snapshot?at=') ? past : url.endsWith('/focus') ? {available:true, kind:'focus', label:'Synthetic terminal'} :
        url.startsWith('/api/runs/') ? {events:[], next_cursor:0, has_more:false} : initial;
      return {ok:true, json:async () => data};
    }};
  vm.runInNewContext(source, context);
  return {ids, headers, requests, posts, focusResult:status => {focusStatus = status;}, holdFocus:promise => {focusHold = promise;},
    send:(runs, extra = {}) => stream.listeners.snapshot({data:JSON.stringify({...snapshot(runs), ...extra})}),
    escape:() => listeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}})};
}
const rows = board => board.ids.runs.children.filter(el => el.dataset.runId);
const row = (board, id) => rows(board).find(el => el.dataset.runId === id);
const isNew = el => el && flatten(el).some(child => (child.className || '').split(' ').includes('new-badge'));
const inspect = async (board, id) => {
  assert.ok(row(board, id), `session ${id} stays available in its existing row`);
  if (row(board, id).attrs['aria-expanded'] === 'true') {
    row(board, id).listeners.click(); await tick();
  }
  row(board, id).listeners.click(); await tick();
};
const toggleChildren = async (board, id) => {
  const control = flatten(row(board, id)).find(el => el.className === 'fold');
  assert.ok(control, `session ${id} offers its subagent count`);
  control.listeners.click({stopPropagation(){}}); await tick();
};
"""


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.references = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "script" and attrs.get("src"):
            self.references.append(attrs["src"])
        if tag == "link":
            self.references.append(attrs.get("href"))


class StaticTests(unittest.TestCase):
    def test_assets_are_local_and_required_controls_exist(self):
        parser = Assets()
        parser.feed((STATIC / "index.html").read_text())
        self.assertEqual(
            set(parser.references),
            {
                "/favicon.svg",
                "/style.css",
                "/app.js",
                "/summary-settings.css",
                "/summary-settings.js",
                "/select-menu.js",
            },
        )
        self.assertTrue(
            {
                "runs",
                "harnesses",
                "flux",
                "counts",
                "ai-status",
                "views",
                "harness-filter",
                "search",
                "connection",
                "demo-banner",
                "refresh",
                "source-errors",
                "error",
                "hidden-note",
                "overview",
                "past-bar",
                "zoom",
                "axis",
                "more",
                "top-actions",
                "keys-toggle",
            }
            <= parser.ids
        )
        self.assertTrue(
            parser.ids.isdisjoint(
                {"attention", "attention-title", "attention-items", "attention-toggle"}
            )
        )
        css = (STATIC / "style.css").read_text()
        self.assertNotIn(".attention-card", css)
        self.assertNotIn(".waiting-group-row", css)
        script = (STATIC / "app.js").read_text()
        for forbidden in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "document.write(",
            "eval(",
        ):
            self.assertNotIn(forbidden, script)

    def test_rename_button_is_wide_enough_for_the_whole_title(self):
        # The button shifts left by its negative margin; without that much extra width
        # the session title in the opened panel always ends in an ellipsis.
        css = (STATIC / "style.css").read_text()
        rule = re.search(r"\.agent-name\.rename \{([^}]*)\}", css).group(1)
        shift = re.search(r"margin-left: -(\d+)px", rule).group(1)
        self.assertIn(f"max-width: calc(100% + {shift}px)", rule)

    def test_appearance_is_chosen_by_the_user_and_survives_a_reload(self):
        html = (STATIC / "index.html").read_text()
        self.assertIn('id="theme-toggle"', html)
        self.assertIn('localStorage.getItem("spiritboard.theme")', html)
        self.assertNotIn('media="(prefers-color-scheme: dark)"', html)
        css = (STATIC / "style.css").read_text()
        self.assertIn(':root[data-theme="dark"]', css)
        self.assertNotIn("@media (prefers-color-scheme: dark)", css)
        script = (STATIC / "app.js").read_text()
        self.assertIn('const THEME_KEY = "spiritboard.theme"', script)
        self.assertIn('["auto", "light", "dark"]', script)
        self.assertIn("prefersDark.matches", script)

    def test_row_open_mark_waits_for_a_pointer_or_focus_and_skips_narrow_rows(self):
        css = (STATIC / "style.css").read_text()
        self.assertRegex(css, r"\.row-open \{[^}]*opacity: 0;")
        self.assertIn(".run-row:hover .row-open, .run-row:focus-visible .row-open", css)
        narrow = re.search(r"@container \(max-width: 880px\) \{\n(.*?)\n\}", css, re.S).group(1)
        self.assertIn(".row-open { display: none; }", narrow)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser syntax/DOM check skipped")
    def test_subagents_only_expand_by_their_count_and_never_show_a_status(self):
        script = (
            BROWSER_HARNESS
            + r"""
const order = board => rows(board).map(el => el.dataset.runId);
const detail = board => flatten(board.ids.runs).find(el => el.id === 'detail');
const statusCell = (board, id) => flatten(row(board, id)).find(el => (el.className || '').startsWith('cell status'));
const assertNoChildStatus = (board, id) => {
  const cell = statusCell(board, id);
  assert.equal(cell.textContent, '', 'subagent status cells have no status label or glyph');
  assert.equal(cell.attrs['aria-hidden'], 'true');
  assert.ok(!cell.title && !cell.attrs['aria-label'], 'subagents expose no status tooltip or accessible label');
};
(async () => {
  const parent = run('parent', 'working', {name:'Parent'});
  const child = run('child', 'unknown', {parent_run_id:'parent', name:'Child'});
  const grandchild = run('grandchild', 'working', {parent_run_id:'child', name:'Nested worker'});
  let current = [parent, child, grandchild];
  let board = browser(snapshot(current)); await tick();
  assert.deepEqual(order(board), ['parent'], 'running descendants start folded');
  await inspect(board, 'parent');
  assert.deepEqual(order(board), ['parent'], 'opening parent details never expands its children');
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent','child'], 'the count opens only its own child list');
  assert.ok(detail(board) && row(board, 'parent').attrs['aria-expanded'] === 'true', 'toggling children keeps parent details open');
  assertNoChildStatus(board, 'child');
  await inspect(board, 'child');
  assert.ok(!flatten(detail(board)).some(el => (el.className || '').startsWith('state-line')));
  assert.deepEqual(order(board), ['parent','child'], 'opening child details leaves its nested list folded');
  await toggleChildren(board, 'child');
  assert.deepEqual(order(board), ['parent','child','grandchild']);
  assert.equal(row(board, 'child').attrs['aria-expanded'], 'true');
  assertNoChildStatus(board, 'grandchild');
  await inspect(board, 'grandchild');
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent'], 'folding an ancestor hides its whole subtree');
  assert.equal(detail(board), undefined, 'folding away the selected descendant closes its hidden detail');
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent','child','grandchild'], 'an explicit nested expansion survives folding its ancestor');
  await inspect(board, 'parent'); board.escape(); await tick();
  assert.deepEqual(order(board), ['parent','child','grandchild'], 'opening and closing details preserves explicit child-list choices');
  await toggleChildren(board, 'child');
  assert.deepEqual(order(board), ['parent','child']);
  for (const state of ['working','waiting_user','idle','completed','failed','unknown']) {
    current = [parent, {...child, state, last_seen:later(1)}, grandchild];
    board.send(current); await tick();
    assert.deepEqual(order(board), ['parent','child'], 'live status changes preserve explicit folds');
    assertNoChildStatus(board, 'child');
    await inspect(board, 'child');
    assert.ok(!flatten(detail(board)).some(el => (el.className || '').startsWith('state-line')),
      `a ${state} subagent has no detail status line`);
    board.escape(); await tick();
  }
  board = browser(snapshot([parent, child])); await tick();
  assert.deepEqual(order(board), ['parent'], 'a reload starts with child lists folded again');
  board.send([parent, child, run('new-worker', 'working', {parent_run_id:'parent'})]); await tick();
  assert.deepEqual(order(board), ['parent'], 'a newly running child never opens a folded list');
  board.send([parent, {...child, state:'waiting_user'}]); await tick();
  assert.deepEqual(order(board), ['parent'], 'a newly pending child never opens a folded list');
  assert.ok(board.ids.counts.textContent.includes('1 needs you'), 'hidden child statuses still contribute to counts');
  await toggleChildren(board, 'parent');
  await inspect(board, 'child');
  const pin = flatten(detail(board)).find(el => el.dataset.focusKey === 'pin');
  pin.listeners.click(); await tick();
  const ordinary = run('ordinary', 'waiting_user');
  board = browser(snapshot([ordinary, parent, child])); await tick();
  assert.deepEqual(order(board), ['parent','ordinary'], 'a pinned child promotes its family without automatically expanding it');
  await toggleChildren(board, 'parent');
  assert.ok(flatten(row(board, 'child')).some(el => el.className === 'pin-mark'));
  board = browser(snapshot([parent, child, grandchild])); await tick();
  board.ids.search.value = 'Nested worker'; board.ids.search.listeners.input(); await tick();
  assert.deepEqual(order(board), ['parent'], 'search keeps matching descendants folded until requested');
  await inspect(board, 'parent');
  assert.deepEqual(order(board), ['parent']);
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent','child']);
  await toggleChildren(board, 'child');
  assert.deepEqual(order(board), ['parent','child','grandchild']);
  const idleParent = {...parent, state:'idle'};
  board = browser(snapshot([idleParent, {...child, state:'working'}])); await tick();
  assert.equal(statusCell(board, 'parent').textContent, '● running', 'hidden worker status still propagates to the parent');
  assert.deepEqual(order(board), ['parent']);
  const live = {...snapshot([parent, child]), activity:{...snapshot([]).activity, runs:{parent:new Array(60).fill(1)}}};
  const past = {...live, at:later(-290), server_time:later(-290)};
  board = browser(live, past); await tick();
  board.ids.flux.children.filter(el => el.className === 'col')[30].listeners.click(); await tick();
  assert.deepEqual(order(board), ['parent'], 'historical child lists also start folded');
  await inspect(board, 'parent');
  assert.deepEqual(order(board), ['parent']);
  await toggleChildren(board, 'parent');
  await inspect(board, 'child');
  assertNoChildStatus(board, 'child');
  assert.ok(!flatten(detail(board)).some(el => (el.className || '').startsWith('state-line')));
  const orphan = run('orphan', 'unknown', {parent_run_id:'absent'});
  board = browser(snapshot([orphan])); await tick();
  assertNoChildStatus(board, 'orphan');
  await inspect(board, 'orphan');
  assert.ok(!flatten(detail(board)).some(el => (el.className || '').startsWith('state-line')));
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
        )
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(STATIC / "app.js")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser syntax/DOM check skipped")
    def test_new_flags_track_turns_in_existing_rows_without_changing_the_board_layout(self):
        script = (
            BROWSER_HARNESS
            + r"""
(async () => {
  const idle = run('longstanding', 'idle');
  const busy = run('busy', 'working');
  const reading = run('reading', 'working');
  const approval = run('approval', 'waiting_user');
  let current = [idle, busy, reading, approval];
  let board = browser(snapshot(current)); await tick();
  assert.ok(row(board, 'longstanding'), 'existing idle windows stay visible');
  assert.ok(!isNew(row(board, 'longstanding')), 'existing idle windows establish a quiet baseline');
  assert.ok(!isNew(row(board, 'approval')), 'startup questions are pending, not newly finished');
  assert.deepEqual(rows(board).map(el => el.dataset.runId), ['approval','busy','reading','longstanding'],
    'pending questions lead, running sessions follow, and baseline turns stay below them');
  assert.ok(!flatten(board.ids.runs).some(el => el.dataset.group === 'already-waiting'), 'no new waiting group changes the layout');
  await inspect(board, 'reading');
  const frozen = rows(board).map(el => el.dataset.runId);
  const finished = {...busy, state:'idle', last_seen:later(1)};
  current = [idle, finished, reading, approval]; board.send(current); await tick();
  assert.deepEqual(rows(board).map(el => el.dataset.runId), frozen, 'reading keeps table rows still');
  assert.ok(isNew(row(board, 'busy')), 'a newly finished reply gets a flag on its existing row');
  board.ids.search.value = 'reading'; board.ids.search.listeners.input(); await tick();
  board.ids.search.value = ''; board.ids.search.listeners.input(); await tick();
  assert.ok(isNew(row(board, 'busy')), 'filtering never acknowledges an unread reply');
  await inspect(board, 'busy');
  assert.ok(!isNew(row(board, 'busy')), 'opening the reply clears its new flag');
  assert.ok(row(board, 'busy').textContent.includes('your turn'), 'viewing never puts a turn at rest');
  assert.ok(!row(board, 'busy').textContent.includes('at rest'));
  board.escape(); await tick();
  assert.ok(row(board, 'busy'), 'checked replies keep their existing visible row');
  await inspect(board, 'approval');
  assert.ok(row(board, 'approval').textContent.includes('needs you'), 'viewing an unresolved question keeps it pending');
  assert.ok(!isNew(row(board, 'approval')));
  board.send([idle, finished, reading, {...approval, last_seen:later(1)}]); await tick();
  assert.ok(!isNew(row(board, 'approval')), 'a heartbeat never rearms an unchanged question');
  board.escape(); await tick();
  board = browser(snapshot(current)); await tick();
  assert.ok(row(board, 'busy') && !isNew(row(board, 'busy')), 'checked replies stay visible and checked after reload');
  const resumed = {...busy, last_seen:later(2)};
  board.send([idle, resumed, reading, approval]); await tick();
  assert.ok(!isNew(row(board, 'busy')), 'running sessions have no new flag');
  const finishedAgain = {...finished, last_seen:later(3)};
  current = [idle, finishedAgain, reading, approval]; board.send(current); await tick();
  assert.ok(isNew(row(board, 'busy')), 'the next finished turn rearms its flag');
  board = browser(snapshot(current)); await tick();
  assert.ok(isNew(row(board, 'busy')), 'an unviewed reply survives reload');
  const historical = {...snapshot([run('busy', 'waiting_user', {last_seen:later(-290)})]), at:later(-290), server_time:later(-290)};
  board = browser(snapshot(current), historical); await tick();
  const beforeHistory = JSON.stringify(stored);
  board.ids.flux.children.filter(el => el.className === 'col')[30].listeners.click(); await tick();
  await inspect(board, 'busy');
  assert.ok(!isNew(row(board, 'busy')), 'historical rows do not display live unread flags');
  assert.equal(JSON.stringify(stored), beforeHistory, 'viewing history never changes checked turns');
  flatten(board.ids['past-bar']).find(el => el.tagName === 'button').listeners.click(); await tick();
  assert.ok(isNew(row(board, 'busy')), 'returning live preserves pending new replies');
  const parent = run('parent', 'working');
  const worker = run('worker', 'working', {parent_run_id:'parent'});
  board = browser(snapshot([parent, worker])); await tick();
  board.send([{...parent, state:'idle', last_seen:later(1)}, worker]); await tick();
  assert.ok(!isNew(row(board, 'parent')), 'an idle parent with a running child still counts as working');
  board.send([{...parent, state:'idle', last_seen:later(1)}, {...worker, health:'stale'}]); await tick();
  assert.ok(!isNew(row(board, 'parent')), 'loss of a running child signal never announces an old parent reply');
  board.send([{...parent, state:'idle', last_seen:later(1)}, {...worker, state:'idle'}]); await tick();
  assert.ok(isNew(row(board, 'parent')), 'an actual child turn end flags its parent');
  const selected = run('selected', 'working');
  board = browser(snapshot([selected])); await tick();
  await inspect(board, 'selected');
  const selectedReply = {...selected, state:'idle', last_seen:later(1)};
  board.send([selectedReply]); await tick();
  assert.ok(isNew(row(board, 'selected')), 'a new turn in the open panel still needs acknowledgment');
  board.send([selectedReply], {server_time:later(13 * 3600)}); await tick();
  assert.ok(isNew(row(board, 'selected')), 'unread turns keep their flag after twelve hours');
  assert.ok(row(board, 'selected').textContent.includes('your turn'));
  assert.ok(board.ids.counts.textContent.includes('1 needs you'));
  await inspect(board, 'selected');
  assert.ok(!isNew(row(board, 'selected')));
  assert.ok(board.ids.counts.textContent.includes('1 idle'), 'checking an aged turn refreshes header counts');
  assert.ok(!board.ids.counts.textContent.includes('needs you'));
  const sdkQuestion = run('sdk-question', 'waiting_user', {mode:'sdk', inferred:false, health:'fresh'});
  board = browser(snapshot([sdkQuestion])); await tick();
  await inspect(board, 'sdk-question');
  board.send([{...sdkQuestion, last_seen:later(1)}]); await tick();
  assert.ok(row(board, 'sdk-question').textContent.includes('needs you'), 'SDK questions remain unresolved after viewing');
  assert.ok(!isNew(row(board, 'sdk-question')), 'SDK heartbeat timestamps never create a new question');
  board.send([{...sdkQuestion, activity:'A different synthetic question', last_seen:later(2)}]); await tick();
  assert.ok(isNew(row(board, 'sdk-question')), 'a new SDK question rearms its flag');
  board = browser(snapshot([busy]), historical); await tick();
  board.ids.flux.children.filter(el => el.className === 'col')[30].listeners.click(); await tick();
  board.send([finishedAgain]); await tick();
  await inspect(board, 'busy');
  assert.ok(!isNew(row(board, 'busy')), 'past rows never display new flags from live updates');
  flatten(board.ids['past-bar']).find(el => el.tagName === 'button').listeners.click(); await tick();
  assert.ok(isNew(row(board, 'busy')), 'turns arriving during history remain unread on return');
  board = browser(snapshot([busy])); await tick();
  board.send([finished]); await tick();
  row(board, 'busy').listeners.pointerenter(); await tick();
  const openMark = () => flatten(row(board, 'busy')).find(el => el.dataset.openRun === 'busy');
  assert.ok(openMark(), 'a native session offers a direct app open control');
  board.focusResult(409);
  openMark().listeners.click({stopPropagation(){}}); await tick();
  assert.ok(isNew(row(board, 'busy')), 'a failed app open leaves the reply unread');
  assert.equal(row(board, 'busy').attrs['aria-expanded'], 'false');
  board.focusResult(200);
  openMark().listeners.click({stopPropagation(){}}); await tick();
  assert.ok(row(board, 'busy') && !isNew(row(board, 'busy')), 'successful app opening clears the flag and keeps the row');
  assert.deepEqual(board.posts, [
    {url:'/api/runs/busy/focus', headers:{'X-Spiritboard':'focus'}},
    {url:'/api/runs/busy/focus', headers:{'X-Spiritboard':'focus'}}
  ]);
  board = browser(snapshot([busy])); await tick();
  board.send([finished]); await tick();
  row(board, 'busy').listeners.pointerenter(); await tick();
  let releaseFocus;
  board.holdFocus(new Promise(resolve => {releaseFocus = resolve;}));
  openMark().listeners.click({stopPropagation(){}}); await tick();
  board.send([{...busy, last_seen:later(2)}]); await tick();
  board.send([finishedAgain]); await tick();
  releaseFocus(); await tick();
  assert.ok(isNew(row(board, 'busy')), 'a slow app open never acknowledges a later finished turn');
  const nativeWorking = run('native-handoff', 'working', {state_observed_at:now, last_seen:later(-30)});
  board = browser(snapshot([nativeWorking])); await tick();
  const nativeReply = {...nativeWorking, state:'idle', state_observed_at:later(1)};
  board.send([nativeReply]); await tick();
  assert.ok(isNew(row(board, 'native-handoff')));
  await inspect(board, 'native-handoff');
  board.send([{...nativeReply, state_observed_at:undefined, last_seen:later(2)}]); await tick();
  assert.ok(!isNew(row(board, 'native-handoff')), 'transcript catch-up never rearms the native turn already checked');
  const newerChecked = run('checked-later', 'idle', {last_seen:later(100)});
  const rankingBusy = run('ranking-busy', 'working');
  board = browser(snapshot([newerChecked, rankingBusy, reading])); await tick();
  await inspect(board, 'checked-later'); board.escape(); await tick();
  assert.deepEqual(rows(board).map(el => el.dataset.runId), ['ranking-busy','reading','checked-later']);
  board.send([newerChecked, {...rankingBusy, state:'idle', last_seen:later(1)}, reading]); await tick();
  assert.deepEqual(rows(board).map(el => el.dataset.runId), ['ranking-busy','reading','checked-later'],
    'a new reply outranks a checked reply with a newer timestamp, while running outranks checked turns');
  await inspect(board, 'ranking-busy'); board.escape(); await tick();
  assert.deepEqual(rows(board).map(el => el.dataset.runId), ['reading','checked-later','ranking-busy'],
    'checking a reply restores running priority without hiding any row');
  const contextParent = run('context-parent', 'working');
  const inputChild = run('input-child', 'working', {parent_run_id:'context-parent'});
  board = browser(snapshot([newerChecked, contextParent, inputChild, reading])); await tick();
  await toggleChildren(board, 'context-parent');
  board.send([newerChecked, contextParent, {...inputChild, state:'waiting_user', last_seen:later(1)}, reading]); await tick();
  assert.deepEqual(rows(board).map(el => el.dataset.runId), ['context-parent','input-child','reading','checked-later'],
    'a newly pending child raises its whole subtree ahead of ordinary work');
  assert.ok(isNew(row(board, 'input-child')) && !isNew(row(board, 'context-parent')));
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
        )
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(STATIC / "app.js")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser syntax/DOM check skipped")
    def test_pins_persist_and_override_sorting_without_changing_turn_attention(self):
        script = (
            BROWSER_HARNESS
            + r"""
const order = board => rows(board).map(el => el.dataset.runId);
const pinAction = board => flatten(board.ids.runs).find(el => el.dataset.focusKey === 'pin');
const pinned = (board, id) => flatten(row(board, id)).find(el => (el.className || '').split(' ').includes('pin-mark'));
const togglePin = async board => {
  assert.ok(pinAction(board), 'the existing detail panel offers a pin action');
  pinAction(board).listeners.click({stopPropagation(){}}); await tick();
};
(async () => {
  const alpha = run('alpha', 'working', {last_seen:later(3)});
  const beta = run('beta', 'working', {last_seen:later(2)});
  const zebra = run('zebra', 'working', {last_seen:later(1)});
  let current = [alpha, beta, zebra];
  let board = browser(snapshot(current)); await tick();
  assert.deepEqual(order(board), ['alpha','beta','zebra']);
  await inspect(board, 'zebra');
  assert.ok(pinAction(board), 'the existing detail panel offers a pin action');
  assert.equal(pinAction(board).textContent, 'Pin to top');
  assert.equal(pinAction(board).attrs['aria-pressed'], 'false');
  await togglePin(board);
  assert.deepEqual(order(board), ['zebra','alpha','beta'], 'pinning moves the selected row immediately');
  assert.equal(pinAction(board).textContent, 'Unpin');
  assert.equal(pinAction(board).attrs['aria-pressed'], 'true');
  assert.equal(pinned(board, 'zebra').attrs['aria-label'], 'Pinned');
  await togglePin(board);
  assert.deepEqual(order(board), ['alpha','beta','zebra'], 'unpinning immediately restores ordinary ordering');
  assert.ok(!pinned(board, 'zebra'));
  await togglePin(board);
  current = [alpha, {...beta, last_seen:later(10)}, zebra];
  board.send(current); await tick();
  assert.deepEqual(order(board), ['zebra','alpha','beta'], 'live updates freeze the order established by pinning while reading');
  board.escape(); await tick();
  assert.deepEqual(order(board), ['zebra','beta','alpha'], 'closing details resumes normal ordering within the unpinned tier');
  board = browser(snapshot(current)); await tick();
  assert.deepEqual(order(board), ['zebra','beta','alpha'], 'pins survive a full page reload');
  assert.ok(pinned(board, 'zebra'));
  for (const sort of ['agent','status','seen','rate']) {
    board.headers[sort].listeners.click(); await tick();
    assert.equal(order(board)[0], 'zebra', `a pin outranks ${sort} sorting`);
    board.headers[sort].listeners.click(); await tick();
    assert.equal(order(board)[0], 'zebra', `a pin outranks reversed ${sort} sorting`);
    board.headers[sort].listeners.click(); await tick();
  }
  await inspect(board, 'alpha'); await togglePin(board);
  board.escape(); await tick();
  assert.deepEqual(order(board), ['alpha','zebra','beta'], 'multiple pins retain ordinary ordering within their tier');
  board.headers.agent.listeners.click(); board.headers.agent.listeners.click(); await tick();
  assert.deepEqual(order(board), ['zebra','alpha','beta'], 'descending name order also applies within the pin tier');
  board.headers.agent.listeners.click(); await tick();
  await inspect(board, 'alpha'); await togglePin(board); board.escape(); await tick();
  board.ids.search.value = 'beta'; board.ids.search.listeners.input(); await tick();
  assert.deepEqual(order(board), ['beta'], 'pins respect the search filter');
  board.ids.search.value = ''; board.ids.search.listeners.input(); await tick();
  assert.equal(order(board)[0], 'zebra');
  await inspect(board, 'zebra');
  const replied = {...zebra, state:'idle', last_seen:later(11)};
  current = [alpha, beta, replied]; board.send(current); await tick();
  assert.ok(isNew(row(board, 'zebra')), 'a pinned agent still flags its next completed turn');
  await togglePin(board);
  assert.ok(isNew(row(board, 'zebra')), 'unpinning never checks a newly arrived reply');
  await togglePin(board);
  assert.ok(isNew(row(board, 'zebra')), 'pinning never checks a newly arrived reply');
  assert.ok(row(board, 'zebra').textContent.includes('your turn'));
  assert.ok(!row(board, 'zebra').textContent.includes('at rest'));
  assert.deepEqual(board.posts, [], 'pinning is local and never opens or changes an agent');
  board = browser(snapshot(current)); await tick();
  assert.equal(order(board)[0], 'zebra', 'pins survive state transitions and reload');
  assert.ok(isNew(row(board, 'zebra')));
  await inspect(board, 'zebra');
  assert.ok(!isNew(row(board, 'zebra')), 'opening a pinned reply still acknowledges it normally');
  await togglePin(board);
  assert.deepEqual(order(board), ['alpha','beta','zebra'], 'unpinning an open checked reply restores its ordinary work tier');
  board = browser(snapshot(current)); await tick();
  assert.ok(!pinned(board, 'zebra'), 'unpinning survives reload');
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
        )
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(STATIC / "app.js")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser syntax/DOM check skipped")
    def test_pins_preserve_trees_idle_visibility_and_live_journal_boundaries(self):
        script = (
            BROWSER_HARNESS
            + r"""
const order = board => rows(board).map(el => el.dataset.runId);
const pinAction = board => flatten(board.ids.runs).find(el => el.dataset.focusKey === 'pin');
const pinned = (board, id) => flatten(row(board, id)).some(el => (el.className || '').split(' ').includes('pin-mark'));
const togglePin = async board => {
  assert.ok(pinAction(board), 'the detail panel offers a pin action');
  pinAction(board).listeners.click({stopPropagation(){}}); await tick();
};
const idleGroup = board => flatten(board.ids.runs).find(el => el.className === 'group-row');
(async () => {
  const ordinary = run('ordinary', 'waiting_user', {name:'A ordinary'});
  const parent = run('parent', 'working', {name:'Z parent'});
  const child = run('child', 'working', {parent_run_id:'parent'});
  let current = [ordinary, parent, child];
  let board = browser(snapshot(current)); await tick();
  assert.deepEqual(order(board), ['ordinary','parent']);
  await toggleChildren(board, 'parent');
  await inspect(board, 'child'); await togglePin(board);
  assert.deepEqual(order(board), ['parent','child','ordinary'], 'pinning a child raises its intact parent tree');
  assert.ok(pinned(board, 'child') && !pinned(board, 'parent'), 'only the explicitly pinned child has a marker');
  board.escape(); await tick();
  board.headers.agent.listeners.click(); await tick();
  assert.deepEqual(order(board), ['parent','child','ordinary'], 'column sorting preserves pinned descendant trees');
  board.ids.search.value = 'ordinary'; board.ids.search.listeners.input(); await tick();
  assert.deepEqual(order(board), ['ordinary'], 'pinning does not expose trees excluded by filters');
  board.ids.search.value = ''; board.ids.search.listeners.input(); await tick();
  board = browser(snapshot(current)); await tick();
  assert.deepEqual(order(board), ['parent','ordinary'], 'a pinned child promotes its folded tree after reload');
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent','child','ordinary']);
  const settled = [ordinary, {...parent, state:'idle', last_seen:later(-13 * 3600)},
    {...child, state:'idle', last_seen:later(-13 * 3600)}];
  board.send(settled); await tick();
  board = browser(snapshot(settled)); await tick();
  assert.deepEqual(order(board), ['parent','ordinary'], 'a settled pinned child keeps its family high without opening it');
  await toggleChildren(board, 'parent');
  assert.deepEqual(order(board), ['parent','child','ordinary']);
  assert.ok(pinned(board, 'child') && !pinned(board, 'parent'));
  const liveForHistory = {...snapshot(current), activity:{...snapshot(current).activity, runs:{parent:new Array(60).fill(1)}}};
  const historical = {...liveForHistory, at:later(-290), server_time:later(-290)};
  board = browser(liveForHistory, historical); await tick();
  const beforeHistory = JSON.stringify(stored);
  board.ids.flux.children.filter(el => el.className === 'col')[30].listeners.click(); await tick();
  assert.deepEqual(order(board), ['ordinary','parent'], 'pins do not reorder historical snapshots');
  await toggleChildren(board, 'parent');
  assert.ok(!pinned(board, 'child'), 'history hides live pin markers');
  await inspect(board, 'child');
  assert.equal(pinAction(board), undefined, 'history cannot edit live pins');
  assert.equal(JSON.stringify(stored), beforeHistory, 'viewing history never mutates saved pins or turn checks');
  flatten(board.ids['past-bar']).find(el => el.tagName === 'button').listeners.click(); await tick();
  assert.deepEqual(order(board), ['parent','child','ordinary']);
  assert.ok(pinned(board, 'child'), 'returning live restores the pin');
  const idle = run('idle', 'idle', {last_seen:later(-13 * 3600)});
  current = [ordinary, idle]; board = browser(snapshot(current)); await tick();
  assert.ok(!row(board, 'idle') && idleGroup(board), 'old open sessions normally remain folded');
  idleGroup(board).listeners.click(); await tick();
  await inspect(board, 'idle'); await togglePin(board); board.escape(); await tick();
  board = browser(snapshot(current)); await tick();
  assert.equal(order(board)[0], 'idle', 'a pinned idle root stays above work outside the folded idle group');
  assert.ok(pinned(board, 'idle') && !idleGroup(board));
  const many = Array.from({length:305}, (_, i) => run(`busy-${i}`, 'working'));
  board.send([...many, idle]); await tick();
  assert.equal(order(board)[0], 'idle', 'the 300-row display cap keeps pinned agents at the front');
  assert.equal(rows(board).length, 300);
  board = browser(snapshot([ordinary, idle])); await tick();
  await inspect(board, 'idle'); await togglePin(board); board.escape(); await tick();
  board = browser(snapshot([ordinary, idle])); await tick();
  assert.ok(!row(board, 'idle') && idleGroup(board), 'unpinning restores the folded idle group');
  await inspect(board, 'ordinary'); await togglePin(board); board.escape(); await tick();
  board.send([ordinary, idle], {stream_id:'replacement-journal'}); await tick();
  assert.ok(!pinned(board, 'ordinary'), 'a replacement journal never inherits pins from reused run identifiers');
  board = browser({...snapshot([ordinary, idle]), stream_id:'replacement-journal'}); await tick();
  assert.ok(!pinned(board, 'ordinary'), 'journal isolation also survives a reload');
})().catch(error => {console.error(error); process.exitCode = 1;});
"""
        )
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(STATIC / "app.js")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser syntax/DOM check skipped")
    def test_browser_renders_table_harnesses_and_private_text_safely(self):
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert');
let document;
class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.dataset = {}; this.listeners = {}; this.value = ''; this.hidden = false; this._text = ''; this.options = []; this.style = { setProperty(k, v) { this[k] = v; }, removeProperty(k) { delete this[k]; } }; this.attrs = {};
    this.classList = { toggle: (c, force) => { const on = force ?? !(this.className || '').includes(c); this.className = on ? c : ''; } }; }
  getAttribute(key) { return this.attrs[key]; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(c => typeof c === 'string' ? c : c.textContent).join(''); }
  append(...items) { this.children.push(...items); }
  insertBefore(item, reference) { this.children.splice(reference ? this.children.indexOf(reference) : this.children.length, 0, item); }
  replaceChildren(...items) { this.children = items; this._text = ''; if (this.tagName === 'select') this.options = [...items]; }
  setAttribute(key, value) { this.attrs[key] = value; }
  addEventListener(key, fn) { this.listeners[key] = fn; }
  focus() { document.activeElement = this; }
  blur() {}
  querySelectorAll(selector) { const key = (selector.match(/^\[data-([a-z-]+)\]$/) || [])[1]; const prop = key ? key.replace(/-([a-z])/g, (_, c) => c.toUpperCase()) : 'focusKey'; return flatten(this).filter(x => x.dataset[prop] !== undefined); }
}
function flatten(el) { return el.children.filter(c => typeof c !== 'string').flatMap(c => [c, ...flatten(c)]); }
const ids = Object.fromEntries(['connection','refresh','demo-banner','error','source-errors','counts','ai-status','harnesses','flux','overview','views','harness-filter','window-filter','window-label','search','hidden-note','runs','past-bar','zoom','flux-window','flux-note','axis','more','top-actions','keys-toggle','keys','summary-settings-open'].map(id => [id, new Element(id.endsWith('filter') ? 'select' : 'div')]));
const headers = Object.fromEntries(['status','agent','doing','rate','seen'].map(key => { const button = new Element('button'); button.dataset.sort = key; button.textContent = key; return [key, button]; }));
ids['window-filter'].value = '604800000';
['active','waiting','all'].forEach(v => { const b = new Element('button'); b.dataset.view = v; ids.views.children.push(b); });
['600','3600'].forEach(v => { const b = new Element('button'); b.dataset.zoom = v; ids.zoom.children.push(b); });
const docListeners = {};
const columnTable = new Element('div');
const resizers = ['status','agent'].map(key => { const handle = new Element('span'); handle.dataset.resize = key; handle.closest = () => columnTable;
  handle.parentElement = {getBoundingClientRect: () => ({width:200}), nextElementSibling: {getBoundingClientRect: () => ({width:500})}};
  handle.setPointerCapture = () => {}; handle.removeEventListener = (k) => { delete handle.listeners[k]; }; return handle; });
const stored = {'spiritboard.columns': JSON.stringify({agent:300})};
const localStorage = {getItem: k => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; }};
document = { getElementById: id => ids[id], createElement: tag => new Element(tag), querySelectorAll: selector => selector === '[data-sort]' ? Object.values(headers) : selector === '[data-resize]' ? resizers : [], activeElement: null, addEventListener: (k, fn) => { docListeners[k] = fn; } };
const now = new Date().toISOString();
const old = '2020-01-01T00:00:00Z';
const run = (id, parent, name, extra = {}) => ({run_id:id,parent_run_id:parent,name,mode:'observation',session_id:'codex-work:observed',source:'codex',account:'work',state:'working',health:'observed',inferred:true,task:'Original task',activity:'<img src=x onerror=alert(1)>',last_seen:now,started_at:now,demo:true,operations:[],...extra});
const runs = [run('child','root','Child'), run('root',null,'Root'), run('ask','root','Asker',{state:'waiting_user',ai_summary:{text:'Tuning retry limits',title:'Retry tuning',origin:'claude-recap',stale:false}}),
  run('orphan','missing','Orphan',{session_id:'claude-personal:observed',source:'claude',account:'personal'}),
  run('done',null,'Finished',{state:'completed',summary:'All good',health:'unknown'}), run('ancient',null,'Ancient',{last_seen:old,health:'stale'}),
  {...run('sdk-run',null,'SDK worker'),mode:'sdk',session_id:'s1',source:'sdk',account:'demo',inferred:false,health:'fresh'}];
const snapshot = { stream_id:'journal-a', cursor:1, runs, server_time:now, stale_after_seconds:15,
  profiles:[{id:'codex-work',kind:'codex',label:'work'},{id:'claude-personal',kind:'claude',label:'personal'},{id:'codex-empty',kind:'codex',label:'Empty profile'},{id:'grokbot-mac',kind:'grokbot',label:'Grok Bot'},{id:'dsh-home',kind:'dsh',label:'DeepSeek Harness'},{id:'hermes-home',kind:'hermes',label:'Hermes'}],
  source_errors:{unavailable:'Source unavailable'}, ai:{enabled:true,status:'ready',calls:2,actual_cost_usd:.0021,known_cost_usd:.0021,unknown_cost_calls:0,summaries:[]},
  activity:{bucket_seconds:10,buckets:60,end:now,runs:{root:[...new Array(59).fill(0),40],'sdk-run':[...new Array(54).fill(0),1,1,1,1,1,2]}} };
const pastIso = new Date(Date.parse(now) - 290000).toISOString();
const past = {...snapshot, at:pastIso, server_time:pastIso, runs:[run('orphan','missing','Orphan',{session_id:'claude-personal:observed',source:'claude',account:'personal',last_seen:pastIso,live:null,activity:'Earlier step'})]};
let stream;
class EventSource { constructor() { this.listeners = {}; stream = this; } addEventListener(name, fn) { this.listeners[name] = fn; } }
class Option extends Element { constructor(text,value) { super('option'); this.textContent = text; this.value = value; } }
const requests = [], posts = [], copied = [];
let renameStatus = 200, focusStatus = 200, focusHold = null;
const targets = {orphan:{available:true,kind:'focus',label:'cmux'}, ask:{available:true,kind:'resume',label:'resume',command:'claude --resume invented-0000'}};
const navigator = {clipboard:{writeText:async text => { copied.push(text); }}};
const timers = [];
const context = {document,localStorage,Option,EventSource,navigator,setInterval:() => {},setTimeout:(fn) => timers.push(fn),console,fetch:async (url, options = {}) => {
  if (options.method === 'POST') {
    posts.push(options.body ? {url, headers:options.headers, body:JSON.parse(options.body)} : {url, headers:options.headers});
    if (url.endsWith('/focus') && focusStatus !== 200) return {ok:false,status:focusStatus};
    if (url.endsWith('/name')) return renameStatus === 200 ? {ok:true,json:async()=>({ok:true,local_name:JSON.parse(options.body).name.trim() || null})} : {ok:false,status:renameStatus};
    return {ok:true,json:async()=>({ok:true})};
  }
  requests.push(url);
  if (url.endsWith('/focus')) {
    if (focusHold) await focusHold;
    if (focusStatus !== 200) return {ok:false,status:focusStatus};
    return {ok:true,json:async()=>targets[decodeURIComponent(url.split('/')[3])] || {available:false,kind:'unsupported',label:''}};
  }
  if (url.startsWith('/api/snapshot?at=')) return {ok:true,json:async()=>past};
  if (url.startsWith('/api/activity?window=')) return {ok:true,json:async()=>({bucket_seconds:60,buckets:60,end:now,runs:{root:[...new Array(59).fill(0),5]}})};
  return {ok:true,json:async()=>url.startsWith('/api/runs/') ? {events:[{type:'run.heartbeat',payload:{},received_at:now},{type:'run.activity',payload:{text:'<script>not executable</script>'},received_at:now}],next_cursor:2,has_more:false} : snapshot}; }};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),context);
const tick = () => new Promise(resolve => setImmediate(resolve));
const rows = () => ids.runs.children.filter(x => typeof x !== 'string' && x.dataset.runId);
const nameButton = (r) => flatten(r).find(x => (x.className || '').includes('rename'));
const editor = () => flatten(ids.runs).find(x => x.className === 'name-edit');
(async()=>{
 await tick();
 assert.equal(ids['demo-banner'].hidden,false);
 // Active view: child lists start folded; their statuses still rank their parent first.
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','orphan','sdk-run']);
 const foldOf = (id) => flatten(rows().find(r => r.dataset.runId === id)).find(x => x.className === 'fold');
 foldOf('root').listeners.click(); await tick();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child','orphan','sdk-run']);
 assert.equal(ids['hidden-note'].textContent, '2 finished or older · show all');
 // The note opens everything it hides; elsewhere it only counts.
 ids['hidden-note'].listeners.click();
 assert.equal(ids.views.children[2].attrs['aria-pressed'], 'true');
 assert.equal(ids['hidden-note'].attrs['aria-disabled'], 'true');
 ids['hidden-note'].listeners.click();
 assert.equal(ids.views.children[2].attrs['aria-pressed'], 'true');
 ids.views.children[0].listeners.click();
 assert.equal(ids['hidden-note'].attrs['aria-disabled'], 'false');
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:runs.filter(r => !['done','ancient'].includes(r.run_id))})});
 assert.equal(ids['hidden-note'].hidden, true);
 stream.listeners.snapshot({data:JSON.stringify(snapshot)});
 assert.equal(ids['hidden-note'].hidden, false);
 assert.ok(ids.runs.textContent.includes('<img src=x onerror=alert(1)>'));
 assert.ok(!flatten(ids.runs).some(x => x.tagName === 'img'));
 assert.ok(ids.runs.textContent.includes('parent not yet available'));
 assert.equal(rows().find(r => r.dataset.runId === 'child').style['--depth'], '1');
 const asker = rows().find(r => r.dataset.runId === 'ask');
 const askerStatus = flatten(asker).find(x => (x.className || '').includes('status'));
 assert.equal(askerStatus.textContent, '');
 assert.equal(askerStatus.attrs['aria-hidden'], 'true');
 assert.equal(askerStatus.title, undefined);
 assert.ok(asker.textContent.includes('Retry tuning'));
 assert.ok(asker.textContent.includes('Tuning retry limits') && !asker.textContent.includes('✦'));
 assert.ok(flatten(asker).some(x => (x.className || '').includes('doing needs')));
 assert.ok(rows().find(r => r.dataset.runId === 'root').textContent.includes('40'));
 // A zero rate is left blank.
 assert.equal(flatten(asker).find(x => x.className === 'rate-cell').children.length, 0);
 // Harnesses: only those with something running; idle ones are counted, and no rate is flagged.
 const harnessButtons = ids.harnesses.children.filter(x => x.tagName === 'button');
 assert.equal(harnessButtons.length, 3);
 assert.ok(!ids.harnesses.textContent.includes('Empty profile'));
 // Labels that already name the tool are not prefixed with its kind.
 assert.ok([...ids['harness-filter'].children].some(o => o.textContent === 'Grok Bot'));
 assert.ok([...ids['harness-filter'].children].some(o => o.textContent === 'Hermes'));
 assert.ok(![...ids['harness-filter'].children].some(o => /grokbot ·|dsh ·|hermes ·/i.test(o.textContent)));
 assert.ok(ids.harnesses.textContent.includes('+ 4 idle, in the harness filter'));
 assert.ok(!ids.harnesses.textContent.includes('noisy'));
 assert.ok(ids.flux.children.some(x => x.className === 'col'));
 // The latest events spray up to 15 dots above each of the last 12 bars.
 const dots = ids.flux.children.filter(x => x.className === 'dot');
 assert.equal(dots.length, 20);
 assert.ok(dots.every(d => parseFloat(d.style.left) >= 80));
 assert.equal(ids['flux-note'].textContent, 'events/min · dots = latest events');
 // An open session asks once, on first point or focus, and then shows ↗ after its name.
 const rowOf = (id) => rows().find(r => r.dataset.runId === id);
 const markOf = (id) => flatten(rowOf(id)).find(x => (x.className || '').startsWith('row-open'));
 const focusAsks = (id) => requests.filter(x => x === `/api/runs/${id}/focus`).length;
 assert.ok(!flatten(ids.runs).some(x => (x.className || '').startsWith('row-open')));
 targets.root = {available:true,kind:'focus',label:'Ghostty'};
 rowOf('root').listeners.pointerenter(); await tick();
 const agentCell = rowOf('root').children.find(x => x.className === 'cell agent');
 assert.equal(agentCell.children[0].className, 'agent-name');
 assert.equal(agentCell.children[1], markOf('root'));
 assert.equal(markOf('root').title, 'Open in Ghostty · o');
 assert.equal(markOf('root').attrs['aria-hidden'], 'true');
 assert.equal(rowOf('root').attrs['aria-keyshortcuts'], 'o');
 rowOf('root').listeners.focus(); await tick();
 assert.equal(focusAsks('root'), 1);
 // Its click raises the window without opening the row, and the ✓ survives a live redraw.
 let stopped = false;
 markOf('root').listeners.click({stopPropagation() { stopped = true; }}); await tick();
 assert.ok(stopped);
 assert.deepEqual(posts, [{url:'/api/runs/root/focus', headers:{'X-Spiritboard':'focus'}}]);
 assert.equal(rowOf('root').attrs['aria-expanded'], 'false');
 assert.equal(markOf('root').textContent, '✓');
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:runs.map(r => r.run_id === 'root' ? {...r, activity:'Redrawn'} : r)})});
 assert.equal(markOf('root').textContent, '✓');
 timers.splice(0).forEach(fn => fn());
 assert.equal(markOf('root').textContent, '↗');
 stream.listeners.snapshot({data:JSON.stringify(snapshot)});
 // A failed open says so, then the session is asked about again.
 focusStatus = 409;
 markOf('root').listeners.click({stopPropagation() {}}); await tick();
 assert.equal(markOf('root').textContent, 'could not open');
 timers.splice(0).forEach(fn => fn());
 focusStatus = 200;
 rowOf('root').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('root'), 2);
 // o raises the focused row's window the same way, and skips a row the server cannot open.
 rowOf('root').focus(); posts.splice(0);
 docListeners.keydown({key:'o', target:rowOf('root'), preventDefault() {}}); await tick();
 assert.deepEqual(posts, [{url:'/api/runs/root/focus', headers:{'X-Spiritboard':'focus'}}]);
 timers.splice(0).forEach(fn => fn()); posts.splice(0);
 // SDK runs and closed sessions never ask; a session the server cannot open shows nothing.
 rowOf('sdk-run').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('sdk-run'), 0);
 rowOf('child').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('child'), 1);
 assert.equal(markOf('child'), undefined);
 rowOf('child').focus();
 docListeners.keydown({key:'o', target:rowOf('child'), preventDefault() {}}); await tick();
 assert.deepEqual(posts, []);
 const extra = [run('shut', null, 'Shut', {state:'idle', live:false}), run('later', null, 'Later'), run('twin', null, 'Twin'), run('slow', null, 'Slow')];
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...runs, ...extra]})});
 rowOf('shut').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('shut'), 0);
 // A server that could not answer is not asked again on every redraw.
 targets.later = {available:true,kind:'focus',label:'iTerm'};
 focusStatus = 503;
 rowOf('later').listeners.pointerenter(); await tick();
 focusStatus = 200;
 rowOf('later').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('later'), 1);
 assert.equal(markOf('later'), undefined);
 // An answer that arrives after the session closed adds nothing.
 targets.slow = {available:true,kind:'focus',label:'iTerm'};
 let answer; focusHold = new Promise(resolve => { answer = resolve; });
 rowOf('slow').listeners.pointerenter(); await tick();
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...runs, ...extra.map(r => r.run_id === 'slow' ? {...r, state:'idle', live:false} : r)]})});
 focusHold = null; answer(); await tick(); await tick();
 assert.equal(markOf('slow'), undefined);
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...runs, ...extra]})});
 // Rows opened back to back each show, then clear, their own result.
 targets.twin = {available:true,kind:'focus',label:'iTerm'};
 rowOf('twin').listeners.pointerenter(); await tick();
 focusStatus = 502;
 markOf('root').listeners.click({stopPropagation() {}}); await tick();
 focusStatus = 200;
 markOf('twin').listeners.click({stopPropagation() {}}); await tick();
 assert.equal(markOf('root').textContent, 'could not open');
 assert.equal(markOf('twin').textContent, '✓');
 timers.splice(0).forEach(fn => fn());
 assert.equal(markOf('root').textContent, '↗');
 assert.equal(markOf('twin').textContent, '↗');
 rowOf('root').listeners.pointerenter(); await tick();
 assert.equal(focusAsks('root'), 3);
 posts.splice(0);
 ['later', 'slow', 'twin', 'root'].forEach(id => delete targets[id]);
 stream.listeners.snapshot({data:JSON.stringify(snapshot)});
 assert.ok(ids.flux.attrs['aria-label'].includes('Codex · work'));
 // Spend stays in the tooltip; the header only says summaries are on.
 assert.equal(ids['ai-status'].textContent, 'AI settings');
 assert.equal(ids['summary-settings-open'].dataset.state, 'on');
 assert.ok(ids['summary-settings-open'].title.includes('$0.0021 spent · 2 API calls'));
 assert.ok(ids.counts.textContent.includes('1 needs you'));
 // Status and agent columns resize by drag or arrow keys, clamped and remembered; double-click resets.
 assert.equal(columnTable.style['--agent-w'], '300px');
 const [statusHandle, agentHandle] = resizers;
 statusHandle.listeners.pointerdown({clientX:1000, pointerId:1, preventDefault() {}});
 statusHandle.listeners.pointermove({clientX:1100});
 assert.equal(columnTable.style['--status-w'], '300px');
 statusHandle.listeners.pointermove({clientX:600});
 assert.equal(columnTable.style['--status-w'], '64px');
 statusHandle.listeners.lostpointercapture();
 assert.equal(statusHandle.listeners.pointermove, undefined);
 agentHandle.listeners.keydown({key:'ArrowRight', preventDefault() {}});
 assert.equal(columnTable.style['--agent-w'], '216px');
 agentHandle.listeners.pointerdown({clientX:0, pointerId:1, preventDefault() {}});
 agentHandle.listeners.pointermove({clientX:5000});
 assert.equal(columnTable.style['--agent-w'], '580px');
 assert.deepEqual(JSON.parse(stored['spiritboard.columns']), {agent:580, status:64});
 agentHandle.listeners.dblclick();
 assert.equal(columnTable.style['--agent-w'], undefined);
 assert.deepEqual(JSON.parse(stored['spiritboard.columns']), {status:64});
 // Header sorting reverses on a second click and keeps children with their parent.
 headers.agent.listeners.click();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['orphan','root','child','ask','sdk-run']);
 assert.equal(headers.agent.attrs['aria-pressed'], 'true');
 assert.equal(headers.agent.dataset.arrow, '▲');
 headers.agent.listeners.click();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['sdk-run','root','ask','child','orphan']);
 assert.equal(headers.agent.dataset.arrow, '▼');
 headers.rate.listeners.click();
 assert.equal(rows()[0].dataset.runId, 'root');
 headers.seen.listeners.click();
 assert.equal(headers.seen.dataset.arrow, '▼');
 headers.doing.listeners.click();
 assert.equal(headers.doing.attrs['aria-pressed'], 'true');
 headers.status.listeners.click();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child','orphan','sdk-run']);
 headers.status.listeners.click();
 headers.status.listeners.click();
 assert.equal(headers.status.attrs['aria-pressed'], 'false');
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child','orphan','sdk-run']);
 // Harness filter.
 harnessButtons.find(b => b.textContent.includes('Claude · personal')).listeners.click();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['orphan']);
 ids['harness-filter'].value = ''; ids['harness-filter'].listeners.change();
 // Views.
 ids.views.children[1].listeners.click();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child']);
 assert.ok(rows()[0].className.includes('context'));
 ids.views.children[2].listeners.click();
 assert.equal(ids['window-label'].hidden, false);
 assert.equal(rows().length, 6);
 ids['window-filter'].value = ''; ids['window-filter'].listeners.change();
 assert.equal(rows().length, 7);
 ids['window-filter'].value = '604800000';
 ids.views.children[0].listeners.click();
 // Search keeps ancestors as context without opening their folded child list.
 foldOf('root').listeners.click(); await tick();
 ids.search.value = 'child'; ids.search.listeners.input();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root']);
 foldOf('root').listeners.click(); await tick();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child']);
 ids.search.value = ''; ids.search.listeners.input();
 // Re-render keeps focus on the same row.
 rows()[1].focus();
 stream.listeners.snapshot({data:JSON.stringify(snapshot)});
 assert.equal(document.activeElement, rows()[1]);
 // An identical snapshot keeps the same row elements, so clicks survive live ticks.
 const stableRow = rows()[0];
 stream.listeners.snapshot({data:JSON.stringify(snapshot)});
 assert.equal(rows()[0], stableRow);
 // Clicking a row opens its details inline, directly under it.
 const detail = () => flatten(ids.runs).find(x => x.id === 'detail');
 const expanded = () => rows().find(r => r.attrs['aria-expanded'] === 'true')?.dataset.runId;
 rows().find(r => r.dataset.runId === 'orphan').listeners.click(); await tick();
 assert.equal(expanded(), 'orphan');
 const after = ids.runs.children.indexOf(rows().find(r => r.dataset.runId === 'orphan')) + 1;
 assert.equal(ids.runs.children[after], detail());
 assert.ok(detail().textContent.includes('Original task'));
 assert.ok(detail().textContent.includes('Claude · personal'));
 assert.ok(detail().textContent.includes('not yet available'));
 assert.ok(requests.includes('/api/runs/orphan/events?after=0&limit=100'));
 // A live session offers to open its app; the POST carries the custom header.
 const control = (key) => flatten(detail()).find(x => x.dataset.focusKey === key);
 assert.equal(control('open-app').textContent, '↗ open in cmux');
 // The open button sits in the title row, beside the session name.
 const head = flatten(detail()).find(x => x.className === 'detail-head');
 assert.ok(flatten(head).includes(control('open-app')));
 assert.ok(flatten(head).some(x => x.tagName === 'h3'));
 control('open-app').listeners.click(); await tick();
 assert.deepEqual(posts, [{url:'/api/runs/orphan/focus', headers:{'X-Spiritboard':'focus'}}]);
 assert.ok(detail().textContent.includes('opened'));
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 assert.equal(requests.filter(x => x === '/api/runs/orphan/focus').length, 1);
 // History is collapsed until asked for; it renders event text safely.
 assert.ok(!detail().textContent.includes('<script>not executable</script>'));
 flatten(detail()).find(x => x.dataset.focusKey === 'history').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('<script>not executable</script>'));
 assert.ok(!flatten(detail()).some(x => x.tagName === 'script'));
 // An event without a detail names its type instead of leaving a bare time.
 assert.ok(flatten(detail()).some(x => x.tagName === 'li' && x.textContent === 'just nowrun heartbeat'));
 // A subagent opens from its own row; the parent link moves the open row back up.
 rows().find(r => r.dataset.runId === 'ask').listeners.click(); await tick();
 assert.equal(expanded(), 'ask');
 assert.ok(rows().find(r => r.dataset.runId === 'ask').className.includes(' sub'));
 assert.ok(!detail().textContent.includes('goal from'));
 rows().find(r => r.dataset.runId === 'child').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Original task'));
 assert.ok(!detail().textContent.includes('you asked'));
 rows().find(r => r.dataset.runId === 'ask').listeners.click(); await tick();
 assert.ok(!flatten(detail()).some(x => (x.className || '').startsWith('state-line')));
 assert.ok(!detail().textContent.includes('Needs you · asked just now'));
 assert.ok(detail().textContent.includes('Tuning retry limits'));
 // A stopped session offers a resume command to copy, never to run.
 assert.equal(control('open-app'), undefined);
 assert.equal(control('copy-resume').textContent, '⧉ copy resume command');
 assert.equal(control('copy-resume').title, 'claude --resume invented-0000');
 control('copy-resume').listeners.click(); await tick();
 assert.deepEqual(copied, ['claude --resume invented-0000']);
 assert.ok(detail().textContent.includes('copied'));
 navigator.clipboard.writeText = async () => { throw new Error('denied'); };
 control('copy-resume').listeners.click(); await tick();
 assert.equal(control('resume-command').value, 'claude --resume invented-0000');
 assert.equal(document.activeElement, control('resume-command'));
 // The target is re-checked before copying; a session that went live is never resumed.
 targets.ask = {available:true,kind:'focus',label:'iTerm'};
 control('copy-resume').listeners.click(); await tick();
 assert.equal(copied.length, 1);
 assert.equal(control('open-app').textContent, '↗ open in iTerm');
 assert.ok(detail().textContent.includes('session is live'));
 assert.equal(posts.length, 1);
 flatten(detail()).find(x => x.dataset.focusKey === 'parent:root').listeners.click(); await tick();
 assert.equal(expanded(), 'root');
 assert.equal(control('open-app'), undefined);
 assert.equal(control('copy-resume'), undefined);
 // Clicking the open row again closes it; keyboard navigation and Escape.
 rows().find(r => r.dataset.runId === 'root').listeners.click(); await tick();
 assert.equal(detail(), undefined);
 docListeners.keydown({key:'j', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(expanded(), 'root');
 // j/k skip subagents and step between top-level agents.
 docListeners.keydown({key:'j', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(expanded(), 'orphan');
 rows().find(r => r.dataset.runId === 'ask').listeners.click(); await tick();
 docListeners.keydown({key:'k', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(expanded(), 'root');
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(detail(), undefined);
 // The header menu closes on Escape without closing the open agent, and focus returns to its button.
 rows().find(r => r.dataset.runId === 'root').listeners.click(); await tick();
 ids.more.listeners.click();
 assert.equal(ids.more.getAttribute('aria-expanded'), 'true');
 docListeners.keydown({key:'Escape', target:ids.refresh, preventDefault(){}});
 assert.equal(ids.more.getAttribute('aria-expanded'), 'false');
 assert.equal(document.activeElement, ids.more);
 assert.equal(expanded(), 'root');
 // Choosing an action closes the menu without stranding focus on a hidden button.
 ids.more.listeners.click();
 ids['top-actions'].listeners.click({target:{closest: () => ids.refresh}});
 assert.equal(ids.more.getAttribute('aria-expanded'), 'false');
 assert.equal(document.activeElement, ids.more);
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(detail(), undefined);
 // An open session keeps the list order still; closing it restores live sorting.
 const order = rows().map(r => r.dataset.runId);
 rows().find(r => r.dataset.runId === 'sdk-run').listeners.click(); await tick();
 const later = new Date(Date.parse(now) + 1000).toISOString();
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:runs.map(r => r.run_id === 'sdk-run' ? {...r, state:'waiting_user', last_seen:later} : r)})}); await tick();
 assert.deepEqual(rows().map(r => r.dataset.runId), order);
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(rows()[0].dataset.runId, 'sdk-run');
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 // Connection status and history reset.
 rows()[0].listeners.click(); await tick();
 const rootLoads = () => requests.filter(x => x === '/api/runs/root/events?after=0&limit=100').length;
 const before = rootLoads();
 stream.onerror(); assert.ok(ids.connection.textContent.includes('disconnected'));
 assert.equal(ids.connection.className, 'down');
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); assert.equal(ids.connection.textContent,'live');
 assert.equal(ids.connection.className, 'connected');
 stream.listeners.reset({data:JSON.stringify({...snapshot,cursor:0})}); await tick();
 assert.ok(ids.connection.textContent.includes('history reset'));
 assert.equal(rootLoads(), before + 1);
 // A top-level session that finished its turn counts as needing you.
 const turn = run('turn', null, 'Turn ended', {state:'idle', activity:'Turn ended · session may resume'});
 const replied = run('replied', null, 'Replied', {state:'idle', activity:'Fixed it; the suite passes.'});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, turn, replied]})}); await tick();
 assert.ok(rows().find(r => r.dataset.runId === 'replied').textContent.includes('Fixed it; the suite passes.'));
 const turnRow = rows().find(r => r.dataset.runId === 'turn');
 assert.ok(turnRow.textContent.includes('◐ your turn'));
 assert.ok(turnRow.textContent.includes('Original task'));
 assert.ok(ids.counts.textContent.includes('3 need you'));
 turnRow.listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Your turn · finished'));
 // Letting a turn rest calms it until the agent acts again.
 assert.equal(control('rest').textContent, '☾ let it rest');
 control('rest').listeners.click(); await tick();
 assert.ok(rows().find(r => r.dataset.runId === 'turn').textContent.includes('☾ at rest'));
 assert.ok(detail().textContent.includes('you checked this turn'));
 assert.equal(control('rest').textContent, '◐ back to your turn');
 assert.ok(ids.counts.textContent.includes('2 need you') && ids.counts.textContent.includes('1 at rest'));
 docListeners.keydown({key:'w', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.ok(!rows().some(r => r.dataset.runId === 'turn'));
 docListeners.keydown({key:'a', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 docListeners.keydown({key:'r', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.ok(rows().find(r => r.dataset.runId === 'turn').textContent.includes('◐ your turn'));
 docListeners.keydown({key:'r', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 const stirred = {...turn, last_seen:new Date(Date.parse(now) + 1000).toISOString()};
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, stirred, replied]})}); await tick();
 assert.ok(rows().find(r => r.dataset.runId === 'turn').textContent.includes('◐ your turn'));
 // Checked liveness: no owning process means closed, never "your turn"; an open idle session stays visible.
 const gone = run('gone', null, 'Gone', {state:'idle', live:false, activity:'Wrapped up the release'});
 const hours = new Date(Date.now() - 13 * 3600000).toISOString();
 const twoHours = new Date(Date.now() - 2 * 3600000).toISOString();
 const open = run('open', null, 'Open', {state:'idle', live:true, last_seen:hours});
 const helper = run('helper', 'open', 'Helper', {state:'idle', live:true, last_seen:hours});
 const pending = run('pending', null, 'Pending', {state:'idle', live:true, last_seen:twoHours});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, pending]})}); await tick();
 // An unanswered turn in an open session stays yours for 12 hours.
 assert.ok(rows().find(r => r.dataset.runId === 'pending').textContent.includes('◐ your turn'));
 const goneRow = rows().find(r => r.dataset.runId === 'gone');
 assert.ok(goneRow.textContent.includes('■ closed'));
 assert.ok(goneRow.textContent.includes('Wrapped up the release') && !goneRow.textContent.includes('last said'));
 assert.ok(ids.counts.textContent.includes('2 need you'));
 // An open idle session is counted as idle, never as running.
 const runningBefore = Number(/(\d+) running/.exec(ids.counts.textContent)[1]);
 assert.ok(ids.counts.textContent.includes('2 idle'));
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, pending]})}); await tick();
 assert.equal(Number(/(\d+) running/.exec(ids.counts.textContent)[1]), runningBefore);
 // A count of zero is left out.
 assert.ok(!ids.counts.textContent.includes('idle'));
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, pending]})}); await tick();
 // Open idle sessions gather under one folded line; its settled subagents fold until it is opened.
 const group = () => flatten(ids.runs).find(x => x.className === 'group-row');
 assert.equal(rows().find(r => r.dataset.runId === 'open'), undefined);
 assert.equal(group().textContent, '▸ 1 open · idle');
 // The group stays at the bottom, below recently closed sessions, also while one of them is open.
 assert.equal(ids.runs.children.at(-1), group());
 rows().find(r => r.dataset.runId === 'gone').listeners.click(); await tick();
 assert.equal(ids.runs.children.at(-1), group());
 rows().find(r => r.dataset.runId === 'gone').listeners.click(); await tick();
 // A session that turns open · idle while it is open keeps its place until it closes.
 rows().find(r => r.dataset.runId === 'pending').listeners.click(); await tick();
 const pendingAt = rows().findIndex(r => r.dataset.runId === 'pending');
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, {...pending, last_seen:hours}]})}); await tick();
 assert.equal(rows().findIndex(r => r.dataset.runId === 'pending'), pendingAt);
 assert.ok(rows()[pendingAt].textContent.includes('open · idle'));
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(group().textContent, '▸ 2 open · idle');
 // An open idle session whose subagent needs you stays in the list; its children remain folded.
 const asking = run('asking', 'open', 'Asking', {state:'waiting_user'});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, asking, pending]})}); await tick();
 assert.ok(rows().some(r => r.dataset.runId === 'open'));
 assert.equal(rows().find(r => r.dataset.runId === 'asking'), undefined);
 assert.equal(group(), undefined);
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, pending]})}); await tick();
 group().listeners.click(); await tick();
 assert.equal(group().textContent, '▾ 1 open · idle');
 const openRow = rows().find(r => r.dataset.runId === 'open');
 assert.ok(openRow.textContent.includes('open · idle') && openRow.textContent.includes('1 subagent'));
 assert.equal(rows().find(r => r.dataset.runId === 'helper'), undefined);
 // Opening and closing details leaves child-list choices unchanged.
 openRow.listeners.click(); await tick();
 assert.ok(detail());
 assert.equal(rows().find(r => r.dataset.runId === 'helper'), undefined);
 foldOf('open').listeners.click(); await tick();
 assert.ok(detail() && expanded() === 'open');
 assert.ok(rows().some(r => r.dataset.runId === 'helper'));
 rows().find(r => r.dataset.runId === 'helper').listeners.click(); await tick();
 assert.ok(rows().some(r => r.dataset.runId === 'helper'));
 rows().find(r => r.dataset.runId === 'open').listeners.click(); await tick();
 rows().find(r => r.dataset.runId === 'open').listeners.click(); await tick();
 assert.equal(detail(), undefined);
 assert.ok(rows().some(r => r.dataset.runId === 'helper'));
 // Folding children keeps the parent's detail panel open.
 rows().find(r => r.dataset.runId === 'open').listeners.click(); await tick();
 foldOf('open').listeners.click(); await tick();
 assert.ok(detail() && expanded() === 'open');
 assert.equal(rows().find(r => r.dataset.runId === 'helper'), undefined);
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 // With the panel closed, the toggle and the s key change children without opening details.
 assert.equal(foldOf('open').textContent, '▸ 1 subagent');
 foldOf('open').listeners.click(); await tick();
 assert.equal(detail(), undefined);
 assert.ok(rows().some(r => r.dataset.runId === 'helper'));
 assert.equal(foldOf('open').textContent, '▾ 1 subagent');
 document.activeElement = rows().find(r => r.dataset.runId === 'open');
 docListeners.keydown({key:'s', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 document.activeElement = null;
 assert.equal(rows().find(r => r.dataset.runId === 'helper'), undefined);
 // A column sort still lists busy agents before open idle ones.
 headers.agent.listeners.click();
 const sortedIds = rows().map(r => r.dataset.runId);
 assert.ok(sortedIds.indexOf('open') > sortedIds.indexOf('sdk-run'));
 headers.agent.listeners.click(); headers.agent.listeners.click();
 assert.equal(headers.agent.attrs['aria-pressed'], 'false');
 // The idle group keeps its own row budget, so a long history never hides it.
 const many = Array.from({length: 300}, (_, i) => run(`closed-${i}`, null, `Closed ${i}`, {state:'idle', live:false}));
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, ...many, gone, open, helper]})}); await tick();
 const capNote = ids.runs.children.findIndex(x => x.className === 'empty' && x.textContent.startsWith('Showing the first 300'));
 assert.ok(capNote > -1 && capNote < ids.runs.children.indexOf(group()));
 assert.ok(rows().some(r => r.dataset.runId === 'open'));
 // A parent shown as context still requires its count to reveal a matching subagent.
 const longAgo = new Date(Date.now() - 13 * 3600000).toISOString();
 const elder = run('elder', null, 'Elder', {state:'idle', health:'stale', last_seen:longAgo});
 const kid = run('kid', 'elder', 'Kid', {state:'idle'});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper, elder, kid]})}); await tick();
 assert.ok(rows().find(r => r.dataset.runId === 'elder').textContent.includes('context'));
 assert.equal(rows().find(r => r.dataset.runId === 'kid'), undefined);
 foldOf('elder').listeners.click(); await tick();
 assert.ok(rows().some(r => r.dataset.runId === 'kid'));
 // The toggle counts subagents outside the view too; showing all reveals them without a context tag.
 const lone = run('lone', null, 'Lone', {health:'fresh'});
 const old = run('old', 'lone', 'Old', {state:'idle', health:'stale', last_seen:longAgo});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, lone, old]})}); await tick();

 const loneFold = () => flatten(rows().find(r => r.dataset.runId === 'lone')).find(x => x.className === 'fold');
 assert.equal(loneFold().textContent, '▸ 1 subagent');
 assert.equal(rows().find(r => r.dataset.runId === 'old'), undefined);
 loneFold().listeners.click(); await tick();
 assert.equal(loneFold().textContent, '▾ 1 subagent');
 assert.ok(!rows().find(r => r.dataset.runId === 'old').textContent.includes('context'));
 loneFold().listeners.click(); await tick();
 assert.equal(rows().find(r => r.dataset.runId === 'old'), undefined);
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, gone, open, helper]})}); await tick();
 rows().find(r => r.dataset.runId === 'gone').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('no running process owns this session'));
 // A user-named Claude desktop session is tagged; an archived one is never active; resume says terminal.
 const mine = {session_id:'claude-personal:observed',source:'claude',account:'personal',app:'Claude desktop'};
 const desk = run('desk', null, 'Desktop title', {...mine,title_source:'user',ai_summary:{title:'Old generated title',text:'Investigating retries'}});
 const shelved = run('shelved', null, 'Shelved', {...mine, archived:true, state:'idle'});
 const evolved = run('evolved', null, 'native-slug', {ai_summary:{title:'Ship retry budget',previous_title:'Tune retry limits',titled_at:now,text:'Shipping it'}});
 targets.desk = {available:true,kind:'resume',label:'resume',command:'claude --resume invented-1111'};
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, desk, shelved, evolved]})}); await tick();
 const deskRow = rows().find(r => r.dataset.runId === 'desk');
 assert.ok(deskRow.textContent.includes('Desktop title'));
 assert.ok(!deskRow.textContent.includes('Old generated title'));
 const nameOfRow = (r) => flatten(r).find(x => x.className === 'agent-name');
 assert.equal(nameOfRow(deskRow).title, 'Claude · personal · Claude desktop');
 assert.ok(flatten(deskRow).some(x => x.className === 'sr-only' && x.textContent === 'Claude · personal · Claude desktop'));
 // An evolving AI title wins over the native name and keeps the title it replaced findable.
 const evolvedRow = rows().find(r => r.dataset.runId === 'evolved');
 assert.ok(evolvedRow.textContent.includes('Ship retry budget'));
 assert.equal(nameOfRow(evolvedRow).title, 'Codex · work · AI title · native: native-slug · Renamed from “Tune retry limits”');
 ids.search.value = 'tune retry'; ids.search.listeners.input(); await tick();
 assert.ok(rows().some(r => r.dataset.runId === 'evolved'));
 ids.search.value = ''; ids.search.listeners.input(); await tick();
 rows().find(r => r.dataset.runId === 'evolved').listeners.click(); await tick();
 assert.ok(flatten(detail()).some(x => x.className === 'was' && x.textContent === 'was: Tune retry limits'));
 rows().find(r => r.dataset.runId === 'evolved').listeners.click(); await tick();
 assert.ok(flatten(deskRow).some(x => x.className === 'note app-note' && x.textContent === 'Claude desktop'));
 assert.equal(flatten(deskRow).find(x => x.className === 'cell agent').title, 'Claude · personal · Claude desktop · Input detection: Transcript only · unrecorded questions or approvals may be missed');
 assert.equal(rows().find(r => r.dataset.runId === 'shelved'), undefined);
 assert.ok(ids.counts.textContent.includes('1 needs you'));
 deskRow.listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Claude desktop'));
 assert.ok(detail().textContent.includes('Desktop title'));
 assert.equal(control('copy-resume').textContent, '⧉ copy terminal resume command');
 assert.ok(control('copy-resume').title.startsWith('Resumes in a terminal, not in Claude desktop'));
 ids.views.children[2].listeners.click();
 const shelvedRow = rows().find(r => r.dataset.runId === 'shelved');
 assert.ok(shelvedRow.textContent.includes('■ archived'));
 shelvedRow.listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Archived in Claude desktop'));
 ids.views.children[0].listeners.click();
 // Zoom asks the server for a wider window; the chart keeps its place.
 ids.zoom.children[1].listeners.click(); await tick();
 assert.ok(requests.includes('/api/activity?window=3600'));
 assert.equal(ids['flux-window'].textContent, 'last hour');
 assert.equal(ids.zoom.children[1].attrs['aria-pressed'], 'true');
 assert.ok(ids.axis.textContent.includes('-1h'));
 ids.zoom.children[0].listeners.click(); await tick();
 assert.equal(ids['flux-window'].textContent, 'last 10 min');
 // Clicking a bar shows the board at that moment, paused, with open buttons disabled.
 rows().find(r => r.dataset.runId === 'orphan').listeners.click(); await tick();
 assert.equal(control('open-app').disabled, undefined);
 assert.equal(ids['past-bar'].hidden, true);
 const cols = () => ids.flux.children.filter(x => x.className === 'col');
 cols()[30].listeners.click(); await tick();
 const asked = requests.find(x => x.startsWith('/api/snapshot?at='));
 assert.ok(Math.abs(Number(asked.split('=')[1]) * 1000 - (Date.parse(now) - 290000)) < 1000);
 assert.equal(ids['past-bar'].hidden, false);
 assert.ok(ids['past-bar'].textContent.startsWith('Viewing '));
 assert.ok(ids['past-bar'].textContent.includes('4m ago'));
 assert.ok(ids['past-bar'].textContent.includes('⟲ back to live'));
 assert.equal(ids.connection.textContent, 'past · not live');
 assert.ok(ids.counts.children.some(c => c.className === 'counts-at'));
 assert.deepEqual(rows().map(r => r.dataset.runId), ['orphan']);
 assert.ok(rows()[0].textContent.includes('Earlier step'));
 assert.equal(control('open-app').disabled, true);
 // The past board never offers to open what is running now.
 rows()[0].listeners.pointerenter(); await tick();
 assert.ok(!flatten(rows()[0]).some(x => (x.className || '').startsWith('row-open')));
 assert.ok(ids.flux.children.some(x => x.className === 'marker'));
 // The past board still lists every harness the live chart draws.
 assert.ok(ids.harnesses.children.some(x => x.tagName === 'button' && x.textContent.includes('Codex · work')));
 control('open-app').listeners.click(); await tick();
 assert.equal(posts.length, 1);
 // Live updates keep the chart current but leave the past table alone.
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['orphan']);
 assert.equal(ids['past-bar'].hidden, false);
 flatten(ids['past-bar']).find(x => x.tagName === 'button').listeners.click(); await tick();
 assert.equal(ids['past-bar'].hidden, true);
 assert.ok(rows().length > 1);
 assert.equal(ids.connection.textContent, 'live');
 assert.ok(!ids.counts.children.some(c => c.className === 'counts-at'));
 assert.equal(control('open-app').disabled, undefined);
 // L returns to live, and so does the newest bar.
 cols()[10].listeners.click(); await tick();
 assert.equal(ids['past-bar'].hidden, false);
 docListeners.keydown({key:'L', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(ids['past-bar'].hidden, true);
 cols()[10].listeners.click(); await tick();
 cols()[59].listeners.click(); await tick();
 assert.equal(ids['past-bar'].hidden, true);
 assert.ok(rows().length > 1);
 // Renaming lives in the opened session: in the table a click on the name just opens it.
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}});
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 const rootRow = () => rows().find(r => r.dataset.runId === 'root');
 assert.equal(rootRow().tagName, 'button');
 assert.equal(nameButton(rootRow()), undefined);
 assert.ok(flatten(rootRow()).some(x => x.className === 'agent-name' && x.textContent === 'Root'));
 rootRow().listeners.click(); await tick();
 assert.equal(expanded(), 'root');
 const headingOf = () => flatten(detail()).find(x => x.tagName === 'h3');
 assert.equal(nameButton(headingOf()).textContent, 'Root');
 assert.equal(nameButton(headingOf()).title, 'Click to rename');
 // Clicking the heading edits it in place, selected.
 nameButton(headingOf()).listeners.click({stopPropagation(){}});
 assert.equal(editor().value, 'Root');
 assert.equal(editor().maxLength, 120);
 assert.equal(editor().attrs['aria-label'], 'Agent name');
 assert.equal(document.activeElement, editor());
 // Shortcuts stay quiet while typing, and a live tick keeps the draft in the same input.
 const field = editor();
 field.value = 'Release train'; field.listeners.input();
 docListeners.keydown({key:'j', target:field, preventDefault(){ throw new Error('shortcut fired while typing'); }});
 assert.equal(expanded(), 'root');
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:runs.map(r => r.run_id === 'root' ? {...r, activity:'Still going'} : r)})}); await tick();
 assert.equal(editor(), field);
 assert.equal(field.value, 'Release train');
 // Enter saves: one POST with the custom header; the new name shows at once, with a marker in the row.
 const renamesBefore = posts.length;
 field.listeners.keydown({key:'Enter', preventDefault(){}, stopPropagation(){}});
 assert.deepEqual(posts.slice(renamesBefore), [{url:'/api/runs/root/name', headers:{'X-Spiritboard':'rename','Content-Type':'application/json'}, body:{name:'Release train'}}]);
 assert.equal(editor(), undefined);
 assert.equal(nameButton(headingOf()).textContent, 'Release train');
 assert.equal(document.activeElement, nameButton(headingOf()));
 assert.equal(nameButton(headingOf()).title, 'Your name · automatic: Root');
 assert.ok(flatten(rootRow()).some(x => x.className === 'agent-name' && x.textContent === 'Release train'));
 assert.ok(flatten(rootRow()).some(x => x.className === 'renamed-mark'));
 await tick();
 // The saved name arrives with the next snapshot; search finds it.
 const renamedRuns = runs.map(r => r.run_id === 'root' ? {...r, local_name:'Release train'} : r);
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:renamedRuns})}); await tick();
 ids.search.value = 'release train'; ids.search.listeners.input();
 // The explicitly opened root child list stays open through renaming and search.
 assert.deepEqual(rows().map(r => r.dataset.runId), ['root','ask','child']);
 ids.search.value = ''; ids.search.listeners.input();
 // The heading says it was renamed here; Escape cancels an edit without saving.
 assert.ok(flatten(detail()).find(x => (x.className || '').includes('renamed-note')).textContent.startsWith('Renamed by you in Spiritboard · automatic title: Root'));
 assert.ok(!flatten(detail()).some(x => x.className === 'was'));
 nameButton(headingOf()).listeners.click({stopPropagation(){}});
 assert.equal(editor().dataset.focusKey, 'name-edit');
 editor().value = 'Something else';
 editor().listeners.keydown({key:'Escape', preventDefault(){}, stopPropagation(){}});
 assert.equal(posts.length, renamesBefore + 1);
 assert.equal(headingOf().textContent, 'Release train');
 assert.equal(document.activeElement, nameButton(headingOf()));
 // "Use automatic title" clears the local name.
 control('auto-name').listeners.click(); await tick();
 assert.deepEqual(posts.at(-1).body, {name:''});
 assert.equal(nameButton(headingOf()).textContent, 'Root');
 assert.ok(!flatten(rootRow()).some(x => x.className === 'renamed-mark'));
 assert.equal(control('auto-name'), undefined);
 // Saving an empty name clears it too; saving the unchanged automatic name sends nothing.
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:renamedRuns})}); await tick();
 nameButton(headingOf()).listeners.click({stopPropagation(){}});
 editor().value = '   '; editor().listeners.blur(); await tick();
 assert.equal(posts.length, renamesBefore + 3);
 assert.deepEqual(posts.at(-1).body, {name:''});
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 nameButton(headingOf()).listeners.click({stopPropagation(){}});
 editor().listeners.keydown({key:'Enter', preventDefault(){}, stopPropagation(){}}); await tick();
 assert.equal(posts.length, renamesBefore + 3);
 // A refused rename restores the previous name and says why.
 renameStatus = 400;
 nameButton(headingOf()).listeners.click({stopPropagation(){}});
 editor().value = 'Bad name'; editor().listeners.keydown({key:'Enter', preventDefault(){}, stopPropagation(){}});
 assert.equal(nameButton(headingOf()).textContent, 'Bad name');
 await tick();
 assert.equal(nameButton(headingOf()).textContent, 'Root');
 assert.equal(ids.error.hidden, false);
 assert.ok(ids.error.textContent.includes('that name is not allowed'));
 renameStatus = 200;
 // The past board is read-only: the heading is plain text there.
 cols()[10].listeners.click(); await tick();
 assert.equal(ids['past-bar'].hidden, false);
 if (!expanded()) { rows()[0].listeners.click(); await tick(); }
 assert.equal(nameButton(headingOf()), undefined);
 assert.ok(flatten(headingOf()).some(x => x.className === 'agent-name' && x.tagName === 'span'));
 docListeners.keydown({key:'L', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 if (expanded() !== 'root') { rootRow().listeners.click(); await tick(); }
 assert.ok(nameButton(headingOf()));
 // Every harness the chart draws gets a row, even when nothing of it runs now.
 const deep = run('deep', null, 'Deep', {session_id:'dsh-home:observed', source:'dsh', account:'home', state:'idle', live:false});
 const earlier = [...new Array(30).fill(0), 4, ...new Array(29).fill(0)];
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:[...snapshot.runs, deep], activity:{...snapshot.activity, runs:{...snapshot.activity.runs, deep:earlier}}})}); await tick();
 assert.ok(ids.harnesses.children.some(x => x.tagName === 'button' && x.textContent.includes('DeepSeek Harness')));
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 assert.ok(!ids.harnesses.children.some(x => x.tagName === 'button' && x.textContent.includes('DeepSeek Harness')));
 const hermesRun = run('hermes', null, 'Invented Hermes session', {session_id:'hermes-home:observed', source:'hermes', account:'Hermes'});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,runs:[...snapshot.runs,hermesRun]})}); await tick();
 assert.ok(ids.harnesses.children.some(x => x.tagName === 'button' && x.textContent.includes('Hermes')));
 assert.ok(rows().some(x => x.dataset.runId === 'hermes'));
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 const sdkButton = () => ids.harnesses.children.find(x => x.tagName === 'button' && x.dataset.focusKey.includes('sdk'));
 stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:runs.map(r => r.run_id === 'sdk-run' ? {...r, live:false} : r)})}); await tick();
 assert.ok(sdkButton() && !sdkButton().textContent.includes('idle'));
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 // A running descendant keeps its main agent running, even between the main agent's turns.
 const delegator = run('delegator', null, 'Delegator', {state:'idle', live:true});
 const worker = run('worker', 'delegator', 'Worker');
 const delegation = (agents) => stream.listeners.snapshot({data:JSON.stringify({...snapshot, runs:agents})});
 const statusText = (id) => flatten(rowOf(id)).find(x => (x.className || '').startsWith('cell status')).textContent;
 delegation([delegator, worker]);
 assert.equal(statusText('delegator'), '● running');
 assert.ok(ids.counts.textContent.includes('2 running') && !ids.counts.textContent.includes('need'));
 assert.ok(ids.harnesses.textContent.includes('2 running') && !ids.harnesses.textContent.includes('need'));
 ids.search.value = 'Delegator'; ids.search.listeners.input();
 assert.deepEqual(rows().map(r => r.dataset.runId), ['delegator']);
 assert.equal(statusText('delegator'), '● running');
 ids.search.value = ''; ids.search.listeners.input();
 docListeners.keydown({key:'w', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(rows().length, 0);
 docListeners.keydown({key:'a', target:{tagName:'BODY'}, preventDefault(){}});
 // When the worker settles or disappears, the main agent's own turn/rest status returns.
 delegation([delegator, {...worker, state:'idle'}]);
 assert.equal(statusText('delegator'), '◐ your turn');
 // Unopened child lists stay folded when a worker settles.
 assert.equal(rowOf('worker'), undefined);
 assert.equal(detail(), undefined);
 const delegationFold = () => flatten(rowOf('delegator')).find(x => x.className === 'fold');
 assert.equal(delegationFold().textContent, '▸ 1 subagent');
 delegationFold().listeners.click(); await tick();
 assert.ok(rowOf('worker'));
 assert.equal(detail(), undefined);
 delegation([delegator, {...worker, state:'completed'}]);
 assert.ok(rowOf('worker'));
 assert.equal(delegationFold().textContent, '▾ 1 subagent');
 delegationFold().listeners.click(); await tick();
 assert.equal(rowOf('worker'), undefined);
 // Opening then closing parent details keeps the existing folded choice.
 rowOf('delegator').listeners.click(); await tick();
 assert.equal(rowOf('worker'), undefined);
 rowOf('delegator').listeners.click(); await tick();
 assert.equal(rowOf('worker'), undefined);
 // A subagent asking for input never expands its parent's list.
 delegation([delegator, {...worker, state:'waiting_user'}]);
 assert.equal(statusText('delegator'), '◐ your turn');
 assert.equal(rowOf('worker'), undefined);
 delegation([delegator, {...worker, state:'idle'}]);
 assert.equal(rowOf('worker'), undefined);
 rowOf('delegator').listeners.click(); await tick();
 control('rest').listeners.click(); await tick();
 assert.equal(statusText('delegator'), '☾ at rest');
 delegation([delegator, worker]);
 assert.equal(statusText('delegator'), '● running');
 assert.equal(control('rest'), undefined);
 delegation([delegator]);
 assert.equal(statusText('delegator'), '☾ at rest');
 docListeners.keydown({key:'Escape', target:{tagName:'BODY'}, preventDefault(){}});
 // Running grandchildren propagate through quiet or idle intermediates in either arrival order.
 const ancestor = {...delegator, last_seen:hours, health:'stale'};
 const middle = run('middle', 'delegator', 'Middle', {state:'idle', last_seen:hours, health:'stale'});
 const grandchild = {...worker, parent_run_id:'middle', state:'waiting_tool'};
 delegation([grandchild, middle, ancestor]);
 assert.equal(statusText('delegator'), '● running');
 assert.equal(rowOf('middle'), undefined);
 delegationFold().listeners.click(); await tick();
 assert.equal(statusText('middle'), '');
 assert.equal(flatten(rowOf('middle')).find(x => (x.className || '').startsWith('cell status')).attrs['aria-hidden'], 'true');
 assert.equal(group(), undefined);
 assert.ok(ids.counts.textContent.includes('3 running'));
 delegation([ancestor, middle, {...grandchild, state:'waiting_child'}]);
 assert.equal(statusText('delegator'), '● running');
 delegation([{...ancestor, live:null}, worker]);
 assert.equal(statusText('delegator'), '● running');
 assert.ok(!rowOf('delegator').className.includes('context'));
 assert.equal(flatten(rowOf('delegator')).find(x => (x.className || '').startsWith('cell status')).title, 'A subagent is running');
 // Settled, stale, stopped or unknown workers do not imply ongoing work.
 for (const extra of [{state:'idle'}, {state:'waiting_user'}, {state:'completed'}, {health:'stale'}, {live:false}, {archived:true}, {state:'unknown'}]) {
   delegation([delegator, {...worker, ...extra}]);
   assert.equal(statusText('delegator'), '☾ at rest');
 }
 // Explicit approvals and finished/closed parent states retain their meaning.
 for (const [extra, expected] of [[{state:'waiting_user'}, '◐ needs you'], [{state:'completed'}, '✓ done'], [{state:'failed'}, '✗ failed'], [{state:'cancelled'}, '– cancelled'], [{archived:true}, '■ archived'], [{live:false}, '■ closed']]) {
   delegation([{...delegator, ...extra}, worker]);
   assert.equal(statusText('delegator'), expected);
 }
 // Historical statuses follow that moment's descendants, even while live work changes.
 const pastRuns = past.runs;
 past.runs = [{...delegator, last_seen:pastIso, live:null}, {...worker, last_seen:pastIso}];
 delegation([...snapshot.runs, delegator]);
 cols()[30].listeners.click(); await tick();
 assert.equal(statusText('delegator'), '● running');
 delegation([delegator]);
 assert.equal(statusText('delegator'), '● running');
 docListeners.keydown({key:'L', target:{tagName:'BODY'}, preventDefault(){}}); await tick();
 assert.equal(statusText('delegator'), '☾ at rest');
 past.runs = pastRuns;
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 // Silence cannot establish that no question or approval is waiting in another interface.
 const uncertain = run('uncertain', null, 'Uncertain', {state:'waiting_tool', health:'stale', live:true, last_seen:twoHours});
 const coverageSnapshot = (coverage, agents) => ({...snapshot, runs:agents, profiles:snapshot.profiles.map(p => p.id === 'codex-work' ? {...p, input_detection:coverage} : p)});
 stream.listeners.snapshot({data:JSON.stringify(coverageSnapshot('configured', [uncertain]))}); await tick();
 docListeners.keydown({key:'a', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(rowOf('uncertain'), undefined);
 docListeners.keydown({key:'e', target:{tagName:'BODY'}, preventDefault(){}});
 assert.equal(statusText('uncertain'), '? status unknown');
 assert.ok(!rowOf('uncertain').textContent.includes('quiet'));
 assert.ok(flatten(rowOf('uncertain')).find(x => (x.className || '').startsWith('cell status')).title.includes('may be pending'));
 assert.ok(flatten(rowOf('uncertain')).find(x => x.className === 'cell agent').title.includes('waiting for first event'));
 rowOf('uncertain').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('input detection'));
 assert.ok(detail().textContent.includes('Configured · waiting for first event'));
 // Coverage remains visible without adding a global warning for every source.
 assert.ok(!ids['source-errors'].textContent.includes('input detection'));
 const codexOption = () => ids['harness-filter'].children.find(o => o.value === 'profile:codex-work');
 assert.ok(codexOption().title.includes('waiting for first event'));
 stream.listeners.snapshot({data:JSON.stringify(coverageSnapshot('transcript only', [uncertain]))}); await tick();
 assert.ok(detail().textContent.includes('unrecorded questions or approvals may be missed'));
 assert.ok(codexOption().title.includes('Transcript only'));
 stream.listeners.snapshot({data:JSON.stringify(coverageSnapshot('transcript only', [{...uncertain,last_seen:now}]))}); await tick();
 assert.ok(ids.counts.textContent.includes('1 status unknown'));
 assert.ok(!ids.counts.textContent.includes('running') && !ids.counts.textContent.includes('quiet'));
 // Pending input remains actionable regardless of transcript age and liveness discovery support.
 const oldInput = run('old-input', null, 'Old input', {state:'waiting_user', health:'stale', last_seen:new Date(Date.parse(now) - 2 * 3600000).toISOString(), input_status:{observed_at:now,pending:1}});
 stream.listeners.snapshot({data:JSON.stringify(coverageSnapshot('events observed', [oldInput]))}); await tick();
 docListeners.keydown({key:'w', target:{tagName:'BODY'}, preventDefault(){}});
 assert.deepEqual(rows().map(r => r.dataset.runId), ['old-input']);
 assert.equal(statusText('old-input'), '◐ needs you');
 assert.equal(flatten(rowOf('old-input')).find(x => (x.className || '').startsWith('cell status')).title, 'Pending input reported by the harness');
 rowOf('old-input').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Needs you · reported just now'));
 assert.ok(detail().textContent.includes('Events observed'));
 assert.ok(flatten(rowOf('old-input')).find(x => x.className === 'cell seen').textContent.includes('2h'));
 docListeners.keydown({key:'a', target:{tagName:'BODY'}, preventDefault(){}});
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 // A native lifecycle update wakes an old transcript immediately, including filtered views.
 const nativeWorking = run('native-active', null, 'Native active', {last_seen:old, state_observed_at:now, health:'observed', live:true});
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,runs:[nativeWorking]})}); await tick();
 assert.equal(statusText('native-active'), '● running');
 assert.equal(flatten(rowOf('native-active')).find(x => x.className === 'cell seen').textContent, 'now');
 docListeners.keydown({key:'e', target:{tagName:'BODY'}, preventDefault(){}});
 assert.ok(rowOf('native-active'), 'new lifecycle evidence must survive the history window');
 const nativeIdle = {...nativeWorking,state:'idle'};
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,runs:[nativeIdle]})}); await tick();
 assert.equal(statusText('native-active'), '◐ your turn');
 rowOf('native-active').listeners.click(); await tick();
 assert.ok(detail().textContent.includes('Your turn · finished just now'));
 const restNative = () => flatten(detail()).find(x => x.className === 'link rest-link');
 restNative().listeners.click();
 assert.equal(statusText('native-active'), '☾ at rest');
 const laterNative = new Date(Date.parse(now) + 1000).toISOString();
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,server_time:laterNative,runs:[{...nativeIdle,state_observed_at:laterNative}]})}); await tick();
 assert.equal(statusText('native-active'), '◐ your turn', 'a new native turn clears the rest mark');
 docListeners.keydown({key:'a', target:{tagName:'BODY'}, preventDefault(){}});
 stream.listeners.snapshot({data:JSON.stringify(snapshot)}); await tick();
 // Direct API usage has no dollar receipt; never call it free or ChatGPT plan usage.
 for (const provider of ['openai', 'anthropic']) {
   stream.listeners.snapshot({data:JSON.stringify({...snapshot,ai:{enabled:true,status:'ready',provider,api_calls:1,subscription_calls:0,known_cost_usd:0,actual_cost_usd:null,unknown_cost_calls:1}})});
   assert.equal(ids['ai-status'].textContent, 'AI settings');
   assert.ok(ids['summary-settings-open'].title.includes(provider === 'openai' ? 'OpenAI API' : 'Anthropic'));
   assert.ok(ids['summary-settings-open'].title.includes('cost unavailable'));
   assert.ok(!ids['summary-settings-open'].title.includes('$0.0000 spent'));
   assert.ok(!ids['summary-settings-open'].title.includes('plan calls'));
 }
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,ai:{enabled:true,status:'error',error:'Invented quota error',provider:'openrouter',api_calls:3,known_cost_usd:.01,actual_cost_usd:.01,unknown_cost_calls:0}})});
 assert.equal(ids['ai-status'].textContent, 'AI settings');
 assert.equal(ids['summary-settings-open'].dataset.state, 'error');
 assert.equal(ids['summary-settings-open'].attrs['aria-label'], 'AI settings: connection needs attention');
 assert.ok(ids['summary-settings-open'].title.startsWith('Invented quota error · $0.0100 spent · 3 API calls'));
 // Summaries off and empty chart.
 stream.listeners.snapshot({data:JSON.stringify({...snapshot,ai:{enabled:false},activity:{bucket_seconds:10,buckets:60,end:now,runs:{}}})});
 assert.equal(ids['ai-status'].textContent, 'AI settings');
 assert.equal(ids['summary-settings-open'].dataset.state, 'off');
 assert.ok(ids['summary-settings-open'].title.includes('add an API key'));
 assert.ok(ids.flux.textContent.includes('No events in the last 10 minutes'));
})().catch(error => { console.error(error);process.exitCode=1; });
"""
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(STATIC / "app.js")],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
