/* ========================================================================
   RM Express — Popup leve (window.showPopup)
   
   Posições suportadas:
   - 'center'  : cartão centralizado na tela
   - 'corner'  : cartão no canto superior direito (abaixo do header)
   - 'anchor'  : cartão fixo em relação a um elemento âncora
   
   Sem backdrop bloqueante. Cores âmbar/laranja do RM Express.
   Máximo de 1 popup ativo por chave; substitui o anterior com a mesma chave.
   ======================================================================== */

(function () {
  'use strict';

  var POPUP_Z = 750;
  var DEFAULT_DURATION = 5000;
  var EXIT_MS = 240;

  var ICONS = {
    success: '<svg viewBox="0 0 24 24"><path d="M20 6L9 17l-5-5"/></svg>',
    info: '<svg viewBox="0 0 24 24"><path d="M12 2L1 21h22L12 2"/><path d="M12 17h.01"/><path d="M12 12h.01"/></svg>',
    warn: '<svg viewBox="0 0 24 24"><path d="M12 2L2 22l20-20z"/><path d="M12 17h.01"/><path d="M12 12h.01"/></svg>',
    error: '<svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12"/></svg>',
  };

  var TYPE_CLASS = {
    success: 'rm-toast--success',
    info: 'rm-toast--info',
    warn: 'rm-toast--warn',
    error: 'rm-toast--error',
  };

  var popups = new Map(); // chave -> elemento

  var container = null;
  function ensureContainer() {
    if (container) return container;
    container = document.getElementById('rm-popup-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'rm-popup-container';
      container.className = 'rm-popup-container';
      container.setAttribute('role', 'region');
      container.setAttribute('aria-label', 'Popups e avisos');
      container.setAttribute('aria-hidden', 'true');
      document.body.appendChild(container);
    }
    return container;
  }

  function uid() {
    return 'rm-popup-' + Date.now() + '-' + Math.floor(Math.random() * 10000);
  }

  function escapeHtml(text) {
    var d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  }

  function escapeAttr(v) {
    return String(v == null ? '' : v).replace(/"/g, '&quot;');
  }

  var RMPopup = (window.RMPopup = window.RMPopup || {});

  RMPopup.show = function (opts) {
    opts = opts || {};
    var position = String(opts.position || 'corner').toLowerCase();
    var type = String(opts.type || 'info').toLowerCase();
    if (!TYPE_CLASS[type]) type = 'info';

    var key = opts.key || uid();
    var title = escapeHtml(opts.title || '');
    var message = escapeHtml(opts.message || '');
    var cta = opts.cta ? escapeHtml(opts.cta) : null;
    var ctaUrl = opts.ctaUrl || '#';
    var duration = opts.duration !== undefined ? Number(opts.duration) : DEFAULT_DURATION;

    ensureContainer();

    // Substitui popup anterior com a mesma chave
    if (popups.has(key)) {
      var existing = popups.get(key);
      fillPopup(existing, {
        position: position,
        type: type,
        title: title,
        message: message,
        cta: cta,
        ctaUrl: ctaUrl,
        anchor: opts.anchor || null,
      });
      resetTimer(existing, duration);
      return key;
    }

    var el = document.createElement('div');
    el.className = 'rm-popup rm-popup--' + position + ' ' + TYPE_CLASS[type];
    el.setAttribute('role', 'dialog');
    el.setAttribute('aria-modal', 'true');
    el.innerHTML =
      '<button type="button" class="rm-popup-close" aria-label="Fechar">&times;</button>' +
      '<div class="rm-popup-icon" aria-hidden="true">' +
      (ICONS[type] || ICONS.info) +
      '</div>' +
      '<div class="rm-popup-body"><div class="rm-popup-title">' +
      title +
      '</div><div class="rm-popup-message">' +
      message +
      '</div></div>' +
      (cta
        ? '<a href="' + escapeAttr(ctaUrl) + '" class="rm-popup-cta">' + cta + '</a>'
        : '<a href="#" class="rm-popup-cta" style="display:none"></a>');

    applyPosition(el, position, opts.anchor || null);

    var btnClose = el.querySelector('.rm-popup-close');
    btnClose.addEventListener('click', function (ev) {
      ev.preventDefault();
      RMPopup.hide(key);
    });

    var ctaEl = el.querySelector('.rm-popup-cta');
    if (ctaEl && cta) {
      ctaEl.addEventListener('click', function (ev) {
        if (ctaUrl && ctaUrl !== '#') {
          setTimeout(function () { RMPopup.hide(key); }, 120);
        } else {
          ev.preventDefault();
          RMPopup.hide(key);
        }
      });
    }

    var cont = ensureContainer();
    cont.appendChild(el);
    // Reforça o z-index para ficar acima de outros conteúdos
    el.style.zIndex = POPUP_Z;
    popups.set(key, el);

    if (duration > 0) {
      resetTimer(el, duration);
    }
    return key;
  };

  function fillPopup(el, data) {
    el.className =
      'rm-popup rm-popup--' +
      (data.position || 'corner') +
      ' ' +
      (TYPE_CLASS[data.type] || 'rm-toast--info');
    el.querySelector('.rm-popup-icon').innerHTML =
      ICONS[data.type] || ICONS.info;
    el.querySelector('.rm-popup-title').textContent = data.title;
    el.querySelector('.rm-popup-message').textContent = data.message;
    var ctaEl = el.querySelector('.rm-popup-cta');
    if (data.cta) {
      ctaEl.textContent = data.cta;
      ctaEl.href = data.ctaUrl || '#';
      ctaEl.style.display = 'inline-block';
    } else {
      ctaEl.style.display = 'none';
    }
    applyPosition(el, data.position || 'corner', data.anchor || null);
  }

  function applyPosition(el, position, anchor) {
    var anchorEl = null;
    if (anchor) {
      if (typeof anchor === 'string') anchorEl = document.querySelector(anchor);
      else if (anchor && anchor.nodeType === 1) anchorEl = anchor;
    }

    if (position === 'anchor' && anchorEl) {
      var rect = anchorEl.getBoundingClientRect();
      el.style.top = rect.bottom + 8 + 'px';
      el.style.left = rect.left + 'px';
      el.style.right = 'auto';
      el.style.transform = 'none';
    } else if (position === 'center') {
      el.style.top = '50%';
      el.style.left = '50%';
      el.style.right = 'auto';
      el.style.transform = 'translate(-50%, -50%)';
    } else {
      // corner
      el.style.top = 'var(--rm-toast-top, 60px)';
      el.style.right = '12px';
      el.style.left = 'auto';
      el.style.transform = 'none';
    }
  }

  function resetTimer(el, duration) {
    if (el._popupTimer) {
      clearTimeout(el._popupTimer);
      el._popupTimer = null;
    }
    el._popupTimer = setTimeout(function () {
      RMPopup.hideByElement(el);
    }, duration);
  }

  RMPopup.hide = function (key) {
    var el = popups.get(key);
    if (el) RMPopup.hideByElement(el);
  };

  RMPopup.hideByElement = function (el) {
    if (!el || !el.parentNode) return;
    popups.forEach(function (v, k) {
      if (v === el) popups.delete(k);
    });
    if (el._popupTimer) {
      clearTimeout(el._popupTimer);
      el._popupTimer = null;
    }
    el.classList.add('rm-popup--exit');
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, EXIT_MS);
  };

  RMPopup.hideAll = function () {
    Array.from(popups.keys()).forEach(function (k) {
      RMPopup.hide(k);
    });
  };

  // API global
  window.showPopup = RMPopup.show;
  window.hidePopup = RMPopup.hide;
  window.hideAllPopups = RMPopup.hideAll;

  // Inicializa container quando o DOM estiver pronto
  function init() {
    ensureContainer();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
