"""Most used tools, history, and the browser's Back button.

History lives in the visitor's own browser (localStorage). It holds the tool, the time and the result
message. File names and files are never part of it, and the server keeps no copy.
"""
from __future__ import annotations

from collections.abc import Callable

import streamlit as st

_STORE_JS = """
const KEY = 'pdf-toolkit-history';
const load = () => { try { const h = JSON.parse(localStorage.getItem(KEY)); return Array.isArray(h) ? h : []; } catch { return []; } };
const save = h => { try { localStorage.setItem(KEY, JSON.stringify(h)); } catch {} };
"""

# On Streamlit Cloud the app runs in a frame, so the address people see belongs to the parent window.
_TRACK_JS = _STORE_JS + """
export default function ({ data, setTriggerValue }) {
  let W = window;
  try { if (window.parent.location.origin === location.origin) W = window.parent; } catch {}
  const P = window.__pdfToolkit ||= {};
  const shown = () => { const t = new URL(W.location.href).searchParams.get('tool'); return data.tools.includes(t) ? t : ''; };
  const open = t => { P.want = t; P.until = Date.now() + 4000; setTriggerValue('nav', t || 'home'); };

  const newSession = P.sid !== data.sid;  // first load, or the server lost the old session
  P.sid = data.sid;
  if (newSession) P.want = undefined;
  if (P.want === data.tool || Date.now() > (P.until || 0)) P.want = undefined;
  if (P.want === undefined && shown() !== data.tool) {
    if (newSession && shown()) open(shown());
    else {
      const u = new URL(W.location.href);
      if (data.tool) u.searchParams.set('tool', data.tool); else u.searchParams.delete('tool');
      W.history.pushState(W.history.state, '', u);
    }
  }
  if (P.stop) P.stop();
  const back = () => { if (shown() !== data.tool) open(shown()); };
  W.addEventListener('popstate', back);
  P.stop = () => W.removeEventListener('popstate', back);

  const h = load();
  if (data.done && !h.some(e => e.id === data.done.id)) save([{ ...data.done, at: Date.now() }, ...h].slice(0, 200));
}
"""

_DASH_CSS = """
.dash { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem; }
.dash section { background: #fff; border: 1px solid #D9DAE3; border-radius: .9rem; padding: 1.2rem; min-width: 0; }
.dash header { display: flex; justify-content: space-between; align-items: center; min-height: 2rem; margin-bottom: .7rem; }
.dash h2 { font-size: 1.15rem; font-weight: 700; margin: 0; padding: 0; color: #2B2C38; }
.dash button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; text-align: left; border-radius: .6rem; }
.dash button:focus-visible { outline: 3px solid #D92D20; outline-offset: 1px; }
.dash .clear { color: #5B5D6E; font-size: .85rem; padding: .3rem .5rem; text-decoration: underline; }
.dash .top { display: grid; grid-template-columns: 1fr 1fr; gap: .7rem; }
.dash .top button { display: flex; align-items: center; gap: .8rem; border: 1px solid #D9DAE3; padding: .9rem; min-height: 5rem; }
.dash button:not(.clear):hover { background: #F6F6F9; }
.dash b { display: block; font-weight: 600; color: #2B2C38; }
.dash small { display: block; font-size: .82rem; color: #5B5D6E; overflow-wrap: anywhere; }
.dash .tool-icon { flex: none; }
.dash .list { max-height: 11.5rem; overflow-y: auto; }
.dash .list button { display: grid; grid-template-columns: auto 1fr auto; gap: .7rem; align-items: center; width: 100%; padding: .4rem; }
.dash .list .tool-icon { width: 2rem; height: 2rem; font-size: 1.2rem; }
.dash .list .tool-icon.long { font-size: .6rem; }
.dash .note { color: #5B5D6E; font-size: .82rem; margin: .6rem 0 0; }
@media (max-width: 820px) { .dash { grid-template-columns: 1fr; } }
@media (max-width: 480px) { .dash .top button { flex-direction: column; align-items: flex-start; gap: .4rem; } }
"""
_DASH_HTML = """
<div class="dash">
  <section aria-label="Most used"><header><h2>Most used</h2></header><div class="top"></div></section>
  <section aria-label="History"><header><h2>History</h2><button type="button" class="clear">Clear history</button></header>
    <div class="list"></div><p class="note"></p></section>
</div>
"""
_DASH_JS = _STORE_JS + """
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
const when = at => {
  const d = new Date(at), day = x => new Date(x).setHours(0, 0, 0, 0), time = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  const ago = Math.round((day(Date.now()) - day(at)) / 864e5);
  return (ago === 0 ? 'Today' : ago === 1 ? 'Yesterday' : d.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })) + ', ' + time;
};
export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.dash'), top = root.querySelector('.top'), list = root.querySelector('.list');
  const row = (slug, small, extra) => {
    const t = data.tools[slug], b = el('button'), text = el('span'), icon = el('span', t.css, t.icon);
    b.type = 'button'; b.dataset.tool = slug; icon.setAttribute('aria-hidden', 'true');
    text.append(el('b', '', t.name), el('small', '', small)); b.append(icon, text);
    if (extra) b.append(el('small', '', extra));
    b.onclick = () => setTriggerValue('open', slug);
    return b;
  };
  const draw = () => {
    const h = load().filter(e => e && data.tools[e.tool]), n = {};
    h.forEach(e => n[e.tool] = (n[e.tool] || 0) + 1);
    const used = Object.keys(n).sort((a, b) => n[b] - n[a]);
    const best = [...new Set([...data.pinned, ...used, ...data.defaults])].filter(s => data.tools[s]).slice(0, 4);
    top.replaceChildren(...best.map(s => row(s, n[s] ? `Used ${n[s]} time${n[s] > 1 ? 's' : ''}` : data.tools[s].text)));
    list.replaceChildren(...h.map(e => row(e.tool, String(e.note || ''), when(e.at))));
    root.querySelector('.clear').hidden = !h.length;
    root.querySelector('.note').textContent = (h.length ? '' : 'Nothing here yet. Finished jobs show up with their date and time. ')
      + 'Saved only in this browser. Your files and their names are never saved.';
  };
  root.querySelector('.clear').onclick = () => { save([]); draw(); };
  draw();
}
"""
_track = st.components.v2.component("activity_track", js=_TRACK_JS, html="<span></span>")
_dash = st.components.v2.component("activity_dashboard", css=_DASH_CSS, js=_DASH_JS, html=_DASH_HTML, isolate_styles=False)


def track(tool: str, tools: list[str], session: str, done: dict[str, str] | None,
          on_open: Callable[[str], None]) -> None:
    """Keep the address in step with the open tool, follow Back/Forward, and record a finished job."""
    _track(key="track", data={"tool": tool, "tools": tools, "sid": session, "done": done}, height=1,
           on_nav_change=lambda: on_open(str(st.session_state["track"].nav)))


def dashboard(tools: dict[str, dict[str, str]], pinned: list[str], defaults: list[str],
              on_open: Callable[[str], None]) -> None:
    """Most used tools and history, drawn in the browser from its own storage."""
    _dash(key="dashboard", data={"tools": tools, "pinned": pinned, "defaults": defaults},
          on_open_change=lambda: on_open(str(st.session_state["dashboard"].open)))
