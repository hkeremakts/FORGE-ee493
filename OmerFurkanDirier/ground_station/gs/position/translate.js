// Injected by the RAPTOR app into Mehmet Ali's fusion page (MehmetAliAkinci/fusion/web/index.html) to show it in
// English. His files are not changed: Turkish phrases are replaced on display, using translations_en.json.
//   * text nodes and the attributes title / placeholder / aria-label / alt, now and whenever the page changes them
//   * text drawn on the map canvas (fillText / strokeText / measureText)
//   * alert / confirm / prompt messages
// Phrases are matched as whole words, longest first; text typed by the user (input / textarea values) is not touched.
// Anything not in the table stays Turkish.
(function () {
  if (window.__raptorTranslate) return;
  const PAIRS = __PAIRS__;
  const MAP = new Map(PAIRS);
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const parts = PAIRS.map(([tr]) => (/^\p{L}/u.test(tr) ? '(?<!\\p{L})' : '') + esc(tr) + (/\p{L}$/u.test(tr) ? '(?!\\p{L})' : ''));
  const RE = new RegExp(parts.join('|'), 'gu');
  const HINT = /[çğıöşüÇĞİÖŞÜ’“”]|[A-Za-z]{2}/;
  function tr(s) {
    if (typeof s !== 'string' || s.length < 2 || !HINT.test(s)) return s;
    RE.lastIndex = 0;
    return s.replace(RE, m => MAP.get(m) ?? m);
  }
  window.__raptorTranslate = tr;

  // canvas text (map labels such as "Last valid position · 12 s")
  const C2D = window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype;
  if (C2D) {
    for (const name of ['fillText', 'strokeText', 'measureText']) {
      const orig = C2D[name];
      C2D[name] = function (text, ...rest) { return orig.call(this, tr(String(text)), ...rest); };
    }
  }
  for (const name of ['alert', 'confirm', 'prompt']) {
    const orig = window[name];
    if (orig) window[name] = function (msg, ...rest) { return orig.call(window, tr(String(msg ?? '')), ...rest); };
  }

  const ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];
  const SKIP = new Set(['SCRIPT', 'STYLE', 'TEXTAREA']);
  function doText(node) {
    const p = node.parentNode;
    if (!p || SKIP.has(p.nodeName)) return;
    const t = tr(node.data);
    if (t !== node.data) node.data = t;
  }
  function doAttrs(el) {
    for (const a of ATTRS) {
      const v = el.getAttribute && el.getAttribute(a);
      if (v) { const t = tr(v); if (t !== v) el.setAttribute(a, t); }
    }
    if (el.nodeName === 'INPUT' && /^(button|submit|reset)$/i.test(el.type || '') && el.value) {
      const t = tr(el.value); if (t !== el.value) el.value = t;
    }
  }
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1) { if (SKIP.has(root.nodeName)) return; doAttrs(root); }
    const it = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let n = it.nextNode(); n; n = it.nextNode()) {
      if (n.nodeType === 3) doText(n); else doAttrs(n);
    }
  }
  function title() { const t = tr(document.title); if (t !== document.title) document.title = t; }

  const obs = new MutationObserver(list => {
    for (const m of list) {
      if (m.type === 'characterData') doText(m.target);
      else if (m.type === 'attributes') doAttrs(m.target);
      else for (const n of m.addedNodes) walk(n);
    }
    title();
  });
  obs.observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  // the page says lang="tr": CSS uppercase would then turn "i" into "İ" ("ARENA LİMİTS")
  const english = () => { if (document.documentElement) document.documentElement.lang = 'en'; };
  const first = () => { english(); walk(document.documentElement); title(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', first); else first();
})();
