"""Two small browser widgets: draw boxes on a page, and draw a signature."""
from __future__ import annotations

import base64
import binascii

import streamlit as st

Box = list[float]  # x0, y0, x1, y1 as fractions of the visible page

_BOX_CSS = """
.pk { position: relative; touch-action: none; user-select: none; cursor: crosshair; line-height: 0; }
.pk img { width: 100%; border: 1px solid #D9DAE3; border-radius: 4px; pointer-events: none; }
.box { position: absolute; border: 2px solid #D92D20; background: rgba(217,45,32,.18); box-sizing: border-box; }
.box button { position: absolute; top: -13px; right: -13px; width: 26px; height: 26px; border-radius: 50%;
  border: 2px solid #fff; background: #D92D20; color: #fff; font: 700 14px/1 sans-serif; padding: 0; cursor: pointer; }
"""
_BOX_JS = """
export default function ({ data, parentElement, setStateValue }) {
  const root = parentElement.querySelector('.pk'), img = root.querySelector('img');
  if (img.src !== data.image) img.src = data.image;
  if (root._id !== data.id) { root._id = data.id; root._boxes = data.boxes || []; }
  const clamp = v => Math.min(1, Math.max(0, v));
  const place = (el, b) => Object.assign(el.style, { left: b[0]*100+'%', top: b[1]*100+'%',
    width: (b[2]-b[0])*100+'%', height: (b[3]-b[1])*100+'%' });
  const draw = () => {
    root.querySelectorAll('.box').forEach(e => e.remove());
    root._boxes.forEach((b, i) => {
      const el = document.createElement('div'); el.className = 'box'; place(el, b);
      const x = document.createElement('button'); x.textContent = '\\u00d7'; x.setAttribute('aria-label', 'Remove box');
      x.onpointerdown = e => e.stopPropagation();
      x.onclick = () => { root._boxes = root._boxes.filter((_, j) => j !== i); draw(); setStateValue('boxes', root._boxes); };
      el.appendChild(x); root.appendChild(el);
    });
  };
  root.onpointerdown = e => {
    const r = root.getBoundingClientRect(), at = ev => [clamp((ev.clientX-r.left)/r.width), clamp((ev.clientY-r.top)/r.height)];
    const [x, y] = at(e), el = document.createElement('div'); let b = null;
    el.className = 'box'; root.appendChild(el); root.setPointerCapture(e.pointerId);
    root.onpointermove = ev => { const [u, v] = at(ev); b = [Math.min(x,u), Math.min(y,v), Math.max(x,u), Math.max(y,v)]; place(el, b); };
    root.onpointerup = root.onpointercancel = () => {
      root.onpointermove = root.onpointerup = root.onpointercancel = null;
      if (b && b[2]-b[0] > .008 && b[3]-b[1] > .004) {
        root._boxes = data.multiple ? [...root._boxes, b] : [b]; setStateValue('boxes', root._boxes);
      }
      draw();
    };
  };
  draw();
}
"""
_PAD_CSS = """
canvas { width: 100%; height: 180px; background: #fff; border: 2px dashed #B4B6C6; border-radius: 10px;
  touch-action: none; cursor: crosshair; box-sizing: border-box; }
button { margin-top: 6px; border: 1px solid #D9DAE3; background: #fff; border-radius: 8px; padding: 8px 14px; cursor: pointer; }
"""
_PAD_JS = """
export default function ({ parentElement, setStateValue }) {
  const c = parentElement.querySelector('canvas'), g = c.getContext('2d');
  if (c._ready) return; c._ready = true;
  c.width = 1200; c.height = Math.round(1200 * c.clientHeight / Math.max(c.clientWidth, 1));
  g.lineWidth = 7; g.lineCap = g.lineJoin = 'round'; g.strokeStyle = '#14213D';
  const at = e => { const r = c.getBoundingClientRect(); return [(e.clientX-r.left)*c.width/r.width, (e.clientY-r.top)*c.height/r.height]; };
  c.onpointerdown = e => { c.setPointerCapture(e.pointerId); g.beginPath(); g.moveTo(...at(e));
    c.onpointermove = m => { g.lineTo(...at(m)); g.stroke(); }; };
  c.onpointerup = c.onpointercancel = () => { c.onpointermove = null; setStateValue('png', c.toDataURL('image/png')); };
  parentElement.querySelector('button').onclick = () => { g.clearRect(0, 0, c.width, c.height); setStateValue('png', null); };
}
"""
_boxes = st.components.v2.component(
    "page_boxes", css=_BOX_CSS, js=_BOX_JS, html='<div class="pk"><img alt="Page. Drag to draw a box."></div>')
_pad = st.components.v2.component(
    "signature_pad", css=_PAD_CSS, js=_PAD_JS,
    html='<canvas aria-label="Draw your signature here"></canvas><button type="button">Clear</button>')


def _ignore() -> None:
    """State callbacks are required by Streamlit; the value is read from the result."""


def page_boxes(jpeg: bytes, key: str, boxes: list[Box] | None = None, multiple: bool = False) -> list[Box]:
    """Show a page and return the boxes the user dragged on it."""
    result = _boxes(
        data={"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(), "id": key,
              "boxes": boxes or [], "multiple": multiple},
        key=key, on_boxes_change=_ignore)
    drawn = result.boxes
    return (boxes or []) if drawn is None else [_valid(b) for b in drawn]


def _valid(box: list) -> Box:
    """Values come from the browser, so force them into 0..1 and the right order."""
    x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in box)
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def signature_pad(key: str) -> bytes | None:
    """PNG with a transparent background, or None while empty."""
    data = _pad(key=key, on_png_change=_ignore).png
    if not data:
        return None
    try:
        return base64.b64decode(str(data).split(",", 1)[1], validate=True)
    except (IndexError, binascii.Error):
        return None
