/* ========================================================================
   RM Facilities v3 — Popups dinâmicos e contextuais
   
   API:
     window.showPopup(opts)  -> mostra popup e retorna o id
     window.hidePopup(id)    -> esconde popup específico
     window.hideAllPopups()  -> esconde todos
   
   opts:
     mode   : 'anchor' (padrão) | 'center' | 'corner'
     title  : título curto (string)
     content: texto curto (string)  OU  html: HTML curto (string)
     icon   : emoji ou SVG (string); padrão '•'
     cta    : { label, href?, onclick? } ação/CTA opcional
     onClose: função chamada ao fechar (recebe o id)
     key    : identificador para substituir (não duplicar) o mesmo gatilho
     duration: ms de auto-fechamento (0 = sem auto-fechamento)
     anchor : Element | seletor CSS | MouseEvent (âncora do clique)
     align  : 'start' | 'center' | 'end' (reservado para alinhamento)
     offset : distância em px da âncora (padrão 8)
   
   Declartivo: elementos com data-popup='{...json...}' abrem um popup
   âncora ao clique. data-popup-key define a chave de substituição.
   ======================================================================== */

(function () {
  'use strict';

  var MAX_CORNER = 2;
  var DEFAULT_OFFSET = 8;
  var EXIT_MS = 180;

  var popups = new Map();   // id -> {el, mode, key, timer, onClose}
  var cornerOrder = [];     // ids de canto, mais recente primeiro
  var doc = document;
  var root = null;
  var cornerCont = null;
  var escapeHandler = null;
  var clickHandler = null;

  /* ---------- utilitários ---------- */
  function escHtml(text) {
    var d = doc.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  }

  function escAttr(v) {
    return String(v == null ? '' : v).replace(/"/g, '&quot;');
  }

  function uid() {
    return 'rm-popup-' + Date.now() + '-' + Math.floor(Math.random() * 10000);
  }

  function defaultIcon() {
    return '<span style="display:grid;place-items:center;font-size:16px;line-height:1">&#9679;</span>';
  }

  /* ---------- containers ---------- */
  function ensureRoot() {
    if (root) return root;
    root = doc.getElementById('rm-popup-root');
    if (!root) {
      root = doc.createElement('div');
      root.id = 'rm-popup-root';
      root.className = 'rm-popup-root';
      root.setAttribute('aria-hidden', 'true');
      doc.body.appendChild(root);
    }
    return root;
  }

  function ensureCorner() {
    if (cornerCont) return cornerCont;
    cornerCont = doc.getElementById('rm-popup-corner');
    if (!cornerCont) {
      cornerCont = doc.createElement('div');
      cornerCont.id = 'rm-popup-corner';
      cornerCont.className = 'rm-popup-corner';
      cornerCont.setAttribute('role', 'region');
      cornerCont.setAttribute('aria-label', 'Avisos do sistema');
      doc.body.appendChild(cornerCont);
    }
    return cornerCont;
  }

  function removeGlobalListeners() {
    if (escapeHandler) {
      doc.removeEventListener('keydown', escapeHandler);
      escapeHandler = null;
    }
    if (clickHandler) {
      doc.removeEventListener('mousedown', clickHandler, true);
      clickHandler = null;
    }
  }

  function installGlobalListeners() {
    removeGlobalListeners();
    escapeHandler = function (ev) {
      if (ev.key !== 'Escape') return;
      ev.preventDefault();
      ev.stopImmediatePropagation();
      var id = lastPopupId();
      if (id) hidePopup(id);
    };
    clickHandler = function (ev) {
      if (popups.size === 0) return;
      var target = ev.target;
      var hit = false;
      popups.forEach(function (entry) {
        if (entry.el && entry.el.contains(target)) hit = true;
      });
      if (target.closest && target.closest('[data-popup]')) hit = true;
      if (hit) return;
      // fecha popups de âncora/centro ao clicar fora; canto só pelo ×
      popups.forEach(function (entry, id) {
        if (entry.mode !== 'corner') hidePopup(id);
      });
    };
    doc.addEventListener('keydown', escapeHandler);
    doc.addEventListener('mousedown', clickHandler, true);
  }

  function lastPopupId() {
    var ids = Array.from(popups.keys());
    return ids.length ? ids[ids.length - 1] : null;
  }

  function refreshCornerStack() {
    cornerOrder.forEach(function (id, i) {
      var entry = popups.get(id);
      if (!entry || !entry.el) return;
      entry.el.style.top = 'calc(var(--rm-header-height, 52px) + ' + (12 + i * 66) + 'px)';
      entry.el.style.right = '12px';
      entry.el.style.left = 'auto';
    });
  }

  /* ---------- construção do elemento ---------- */
  function buildPopup(id, opts) {
    var icon = opts.icon || defaultIcon();
    var titleHtml = opts.title ? escHtml(opts.title) : '';
    var contentHtml = opts.html !== undefined ? opts.html : escHtml(opts.content || '');
    var ctaHtml = '';
    if (opts.cta && opts.cta.label) {
      ctaHtml =
        '<a href="' +
        escAttr(opts.cta.href || '#') +
        '" class="rm-popup-cta" data-popup-cta="1">' +
        escHtml(opts.cta.label) +
        '</a>';
    }

    var el = doc.createElement('div');
    el.id = id;
    el.className = 'rm-popup rm-popup--' + opts.mode;
    el.setAttribute('role', opts.mode === 'corner' ? 'status' : 'dialog');
    el.setAttribute('aria-modal', opts.mode === 'center' ? 'true' : 'false');
    el.setAttribute('aria-live', 'polite');

    el.innerHTML =
      '<button type="button" class="rm-popup-close" aria-label="Fechar" data-popup-close="1">&#215;</button>' +
      '<div class="rm-popup-head">' +
      '<div class="rm-popup-icon" aria-hidden="true">' +
      icon +
      '</div>' +
      (titleHtml ? '<div class="rm-popup-title">' + titleHtml + '</div>' : '') +
      '</div>' +
      '<div class="rm-popup-body"><div class="rm-popup-content">' +
      contentHtml +
      '</div></div>' +
      (ctaHtml ? '<div class="rm-popup-actions">' + ctaHtml + '</div>' : '');

    el.querySelector('[data-popup-close]').addEventListener('click', function (ev) {
      ev.preventDefault();
      hidePopup(id);
    });

    var ctaEl = el.querySelector('[data-popup-cta]');
    if (ctaEl && opts.cta && opts.cta.label) {
      ctaEl.addEventListener('click', function (ev) {
        if (opts.cta.onclick) {
          try { opts.cta.onclick(ev, id); } catch (e) { /* nunca quebrar o fluxo */ }
        }
        if (opts.cta.href && opts.cta.href !== '#' && !opts.cta.onclick) {
          setTimeout(function () { hidePopup(id); }, 120);
        } else if (!opts.cta.onclick) {
          ev.preventDefault();
          hidePopup(id);
        }
      });
    }

    return el;
  }

  /* ---------- posicionamento âncora (getBoundingClientRect + flip/clamp) ---------- */
  function placeAnchor(el, anchor) {
    if (!anchor) return;
    var rect = anchor.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0 && rect.top === 0 && rect.left === 0) return;

    var vpW = doc.documentElement.clientWidth;
    var vpH = doc.documentElement.clientHeight;
    var offset = DEFAULT_OFFSET;

    // força fluxo de layout para medir tamanho real
    el.style.position = 'fixed';
    el.style.visibility = 'hidden';
    var w = el.offsetWidth || 300;
    var h = el.offsetHeight || 120;
    el.style.visibility = '';

    var candidates = [
      { top: rect.bottom + offset, left: rect.left, originX: '0%', originY: '0%' },
      { top: rect.top - h - offset, left: rect.left, originX: '0%', originY: '100%' },
      { top: rect.top, left: rect.right + offset, originX: '0%', originY: '0%' },
      { top: rect.top, left: rect.left - w - offset, originX: '100%', originY: '0%' }
    ];

    var chosen = null;
    candidates.some(function (c) {
      var t = Math.min(Math.max(c.top, 8), vpH - h - 8);
      var l = Math.min(Math.max(c.left, 8), vpW - w - 8);
      if (t < 8) t = 8;
      if (l < 8) l = 8;
      if (t + h > vpH - 8) t = vpH - h - 8;
      if (l + w > vpW - 8) l = vpW - w - 8;
      if (t >= 8 && l >= 8 && t + h <= vpH && l + w <= vpW) {
        chosen = { top: t, left: l, originX: c.originX, originY: c.originY };
        return true;
      }
      return false;
    });
    if (!chosen) {
      chosen = {
        top: Math.min(Math.max(rect.bottom + offset, 8), vpH - h - 8),
        left: Math.min(Math.max(rect.left, 8), vpW - w - 8),
        originX: '0%', originY: '0%'
      };
    }

    el.style.top = chosen.top + 'px';
    el.style.left = chosen.left + 'px';
    el.style.right = 'auto';
    el.style.bottom = 'auto';
    el.style.transformOrigin = chosen.originX + ' ' + chosen.originY;
  }

  /* ---------- API pública ---------- */
  function showPopup(opts) {
    opts = opts || {};
    var mode = opts.mode || 'anchor';
    if (mode !== 'center' && mode !== 'corner') mode = 'anchor';
    var key = opts.key || uid();

    // mesma chave substitui conteúdo (nunca duplica o mesmo gatilho)
    if (popups.has(key)) {
      var entry = popups.get(key);
      if (entry.el && entry.el.parentNode) {
        if (entry.timer) { clearTimeout(entry.timer); entry.timer = null; }
        var oldEl = entry.el;
        var newEl = buildPopup(key, opts);
        if (mode === 'anchor') newEl.style.cssText = oldEl.style.cssText;
        oldEl.parentNode.replaceChild(newEl, oldEl);
        entry.el = newEl;
        entry.onClose = opts.onClose || null;
        if (mode === 'anchor') {
          var anchor = resolveAnchor(opts.anchor);
          if (anchor) placeAnchor(newEl, anchor);
        }
        if (opts.duration && opts.duration > 0) {
          entry.timer = setTimeout(function () { hidePopup(key); }, opts.duration);
        }
        popups.set(key, entry);
        return key;
      }
      popups.delete(key);
    }

    // limite de canto: no máximo 1–2 ativos para não empilhar
    if (mode === 'corner') {
      while (cornerOrder.length >= MAX_CORNER) {
        hidePopup(cornerOrder.pop());
      }
    }

    ensureRoot();
    installGlobalListeners();

    var el = buildPopup(key, opts);
    var anchor = null;

    if (mode === 'anchor') {
      anchor = resolveAnchor(opts.anchor);
      root.appendChild(el); // insere para medir tamanho real
      if (anchor) placeAnchor(el, anchor);
    } else if (mode === 'center') {
      var backdrop = doc.createElement('div');
      backdrop.className = 'rm-popup-backdrop';
      backdrop.addEventListener('click', function () { hidePopup(key); });
      root.appendChild(backdrop);
      el._backdrop = backdrop;
      root.appendChild(el);
    } else if (mode === 'corner') {
      ensureCorner();
      cornerCont.insertAdjacentElement('afterbegin', el);
      cornerOrder.unshift(key);
      refreshCornerStack();
    }

    popups.set(key, {
      el: el,
      mode: mode,
      key: key,
      timer: null,
      onClose: opts.onClose || null
    });

    if (opts.duration && opts.duration > 0) {
      popups.get(key).timer = setTimeout(function () { hidePopup(key); }, opts.duration);
    }

    return key;
  }

  function resolveAnchor(anchor) {
    if (!anchor) return null;
    if (anchor instanceof Element) return anchor;
    if (typeof anchor === 'string') return doc.querySelector(anchor);
    if (anchor && anchor.target && anchor.target instanceof Element) return anchor.target; // MouseEvent
    return null;
  }

  function hidePopup(id) {
    var entry = popups.get(id);
    if (!entry || !entry.el) return;
    if (entry.timer) { clearTimeout(entry.timer); entry.timer = null; }

    var el = entry.el;
    var mode = entry.mode;

    if (mode === 'center' && el._backdrop && el._backdrop.parentNode) {
      el._backdrop.parentNode.removeChild(el._backdrop);
      el._backdrop = null;
    }
    if (mode === 'corner') {
      cornerOrder = cornerOrder.filter(function (k) { return k !== id; });
      refreshCornerStack();
    }

    if (typeof entry.onClose === 'function') {
      try { entry.onClose(id); } catch (e) { /* nunca quebrar o fluxo */ }
    }

    el.classList.add('rm-popup--exit');
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
      popups.delete(id);
      if (popups.size === 0) removeGlobalListeners();
    }, EXIT_MS);
  }

  function hideAllPopups() {
    Array.from(popups.keys()).forEach(function (id) { hidePopup(id); });
  }

  /* ---------- declarativo data-popup ---------- */
  function onDeclClick(ev) {
    var trigger = ev.target.closest('[data-popup]');
    if (!trigger) return;
    var raw = trigger.getAttribute('data-popup');
    if (!raw) return;
    var opts = {};
    try { opts = JSON.parse(raw); } catch (e) { opts = { content: raw }; }
    if (!opts.mode) opts.mode = 'anchor';
    opts.anchor = ev;
    if (trigger.getAttribute('data-popup-key')) opts.key = trigger.getAttribute('data-popup-key');
    showPopup(opts);
  }
  doc.addEventListener('click', onDeclClick);

  /* ---------- expõe API ---------- */
  window.RMPopup = { show: showPopup, hide: hidePopup, hideAll: hideAllPopups };
  window.showPopup = showPopup;
  window.hidePopup = hidePopup;
  window.hideAllPopups = hideAllPopups;

  /* ---------- init ---------- */
  function init() {
    ensureRoot();
    ensureCorner();
  }
  if (doc.readyState === 'loading') {
    doc.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
