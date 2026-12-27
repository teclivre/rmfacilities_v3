/* ========================================================================
   RM Express — Toast leve (popup flutuante)
   
   Funciona em todos os portais (Empresa, Profissional, Gestão/Admin) por
   meio do template base app.html.
   
   1. Ouve HX-Trigger: showToast  — disparado pelo servidor via cabeçalho
      HX-Trigger (htmx) ou pelo interceptador global de fetch abaixo.
   2. Ouve htmx:responseError        — exibe 400/404/409/422/500 no mesmo
      cartão leve.
   3. Máximo de 2 toasts ativos; substitui o anterior quando a chave é
      igual, evitando empilhamento infinito.
   4. Sem backdrop bloqueante; fechar com ×, CTA opcional ou auto-desaparecer.
   ======================================================================== */

(function () {
  'use strict';

  var STATUS_ERROR_TOAST = [400, 404, 409, 422, 500];
  var MAX_TOASTS = 2;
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
  var TYPE_ICON = { success: 'success', info: 'info', warn: 'warn', error: 'error' };

  var container = null;
  var toasts = new Map(); // chave -> elemento

  function ensureContainer() {
    if (container) return container;
    container = document.getElementById('rm-toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'rm-toast-container';
      container.className = 'rm-toast-container';
      container.setAttribute('role', 'region');
      container.setAttribute('aria-label', 'Avisos e notificações');
      container.setAttribute('aria-live', 'polite');
      document.body.appendChild(container);
    }
    return container;
  }

  function uid() {
    return 'rm-toast-' + Date.now() + '-' + Math.floor(Math.random() * 10000);
  }

  function escapeHtml(text) {
    var d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  }

  function escapeAttr(v) {
    return String(v == null ? '' : v).replace(/"/g, '&quot;');
  }

  var RMToast = (window.RMToast = window.RMToast || {});

  RMToast.show = function (opts) {
    opts = opts || {};
    var type = String(opts.type || 'info').toLowerCase();
    if (!TYPE_CLASS[type]) type = 'info';
    var title = escapeHtml(opts.title || '');
    var message = escapeHtml(opts.message || '');
    var cta = opts.cta ? escapeHtml(opts.cta) : null;
    var ctaUrl = opts.ctaUrl || '#';
    var duration = opts.duration !== undefined ? Number(opts.duration) : DEFAULT_DURATION;
    var key = opts.key || uid();

    ensureContainer();

    // Substitui o toast anterior com a mesma chave (atualiza conteúdo e renova o temporizador)
    if (toasts.has(key)) {
      var existing = toasts.get(key);
      fillToast(existing, { type: type, title: title, message: message, cta: cta, ctaUrl: ctaUrl });
      resetTimer(existing, duration);
      return key;
    }

    // Máximo de toasts ativos: remove o mais antigo para evitar empilhamento infinito
    while (toasts.size >= MAX_TOASTS) {
      var oldestKey = toasts.keys().next().value;
      RMToast.hide(oldestKey);
    }

    var el = document.createElement('div');
    el.className = 'rm-toast ' + TYPE_CLASS[type];
    el.setAttribute('role', 'alert');
    el.setAttribute('aria-live', 'polite');
    el.innerHTML =
      '<button type="button" class="rm-toast-close" aria-label="Fechar aviso">&times;</button>' +
      '<div class="rm-toast-icon" aria-hidden="true">' +
      (ICONS[TYPE_ICON[type]] || ICONS.info) +
      '</div>' +
      '<div class="rm-toast-body"><div class="rm-toast-title">' +
      title +
      '</div><div class="rm-toast-message">' +
      message +
      '</div></div>' +
      (cta
        ? '<a href="' + escapeAttr(ctaUrl) + '" class="rm-toast-cta">' + cta + '</a>'
        : '<a href="#" class="rm-toast-cta" style="display:none"></a>');

    var btnClose = el.querySelector('.rm-toast-close');
    btnClose.addEventListener('click', function (ev) {
      ev.preventDefault();
      RMToast.hide(key);
    });

    var ctaEl = el.querySelector('.rm-toast-cta');
    if (ctaEl && cta) {
      ctaEl.addEventListener('click', function (ev) {
        if (ctaUrl && ctaUrl !== '#') {
          // navegação normal; o fechamento ocorre depois do clique
          setTimeout(function () { RMToast.hide(key); }, 120);
        } else {
          ev.preventDefault();
          RMToast.hide(key);
        }
      });
    }

    // Insere no topo (novo aviso acima dos anteriores)
    var cont = ensureContainer();
    cont.insertBefore(el, cont.firstChild);
    toasts.set(key, el);

    if (duration > 0) {
      resetTimer(el, duration);
    }
    return key;
  };

  function fillToast(el, data) {
    el.className = 'rm-toast ' + (TYPE_CLASS[data.type] || 'rm-toast--info');
    el.querySelector('.rm-toast-icon').innerHTML =
      ICONS[TYPE_ICON[data.type]] || ICONS.info;
    el.querySelector('.rm-toast-title').textContent = data.title;
    el.querySelector('.rm-toast-message').textContent = data.message;
    var ctaEl = el.querySelector('.rm-toast-cta');
    if (data.cta) {
      ctaEl.textContent = data.cta;
      ctaEl.href = data.ctaUrl || '#';
      ctaEl.style.display = 'inline-block';
      // re-vincula clique do CTA (o listener antigo persiste, mas é idempotente)
    } else {
      ctaEl.style.display = 'none';
    }
  }

  function resetTimer(el, duration) {
    if (el._toastTimer) {
      clearTimeout(el._toastTimer);
      el._toastTimer = null;
    }
    el._toastTimer = setTimeout(function () {
      RMToast.hideByElement(el);
    }, duration);
  }

  RMToast.hide = function (key) {
    var el = toasts.get(key);
    if (el) RMToast.hideByElement(el);
  };

  RMToast.hideByElement = function (el) {
    if (!el || !el.parentNode) return;
    toasts.forEach(function (v, k) {
      if (v === el) toasts.delete(k);
    });
    if (el._toastTimer) {
      clearTimeout(el._toastTimer);
      el._toastTimer = null;
    }
    el.classList.add('rm-toast--exit');
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, EXIT_MS);
  };

  RMToast.hideAll = function () {
    Array.from(toasts.keys()).forEach(function (k) {
      RMToast.hide(k);
    });
  };

  function extractErrorMessage(resp, json) {
    if (json && (json.erro || json.mensagem || json.message)) {
      return json.erro || json.mensagem || json.message;
    }
    return resp.statusText || 'Erro na requisição.';
  }

  function processHxTrigger(headerValue) {
    if (!headerValue) return;
    var parsed;
    try {
      parsed = JSON.parse(headerValue);
    } catch (e) {
      // formato simples, ex.: "showToast"
      if (String(headerValue).indexOf('showToast') >= 0) {
        RMToast.show({ type: 'info', title: 'Aviso', message: 'Operação concluída.' });
      }
      return;
    }
    if (parsed && parsed.showToast) {
      var t = parsed.showToast;
      RMToast.show({
        type: t.type || 'info',
        title: t.title || 'Aviso',
        message: t.message || '',
        cta: t.cta || null,
        ctaUrl: t.ctaUrl || '#',
        duration: t.duration,
        key: t.key,
      });
    }
  }

  /* ------------------------------------------------------------------
     Listener global: htmx:responseError — erros 400/404/409/422/500
     ------------------------------------------------------------------ */
  document.addEventListener('htmx:responseError', function (event) {
    try {
      var detail = event.detail || {};
      var xhr = detail.xhr || detail.response || null;
      var status = xhr && xhr.status ? Number(xhr.status) : 0;
      if (!STATUS_ERROR_TOAST.includes(status)) return;
      var msg = '';
      try {
        var txt = xhr.responseText || '';
        if (txt) {
          var json = JSON.parse(txt);
          msg = json && (json.erro || json.mensagem || json.message || '');
        }
      } catch (e) {
        msg = xhr.statusText || 'Erro na requisição.';
      }
      RMToast.show({
        type: 'error',
        title: 'Erro ' + status,
        message: msg,
        key: 'http-' + status,
      });
    } catch (e) {
      // nunca interromper o fluxo do htmx
    }
  });

  /* ------------------------------------------------------------------
     HX-Trigger via htmx:afterRequest (servidor retorna cabeçalho
     HX-Trigger: {"showToast": {...}})
     ------------------------------------------------------------------ */
  document.addEventListener('htmx:afterRequest', function (event) {
    try {
      var detail = event.detail || {};
      var xhr = detail.xhr || null;
      var header = xhr && xhr.getResponseHeader ? xhr.getResponseHeader('HX-Trigger') : null;
      processHxTrigger(header);
    } catch (e) {
      // ignorar
    }
  });

  /* ------------------------------------------------------------------
     Interceptador global de fetch.
     O app chama as APIs via fetch (não usa htmx nas páginas), então:
     - cabeçalho HX-Trigger: showToast  -> dispara toast
     - respostas !ok com status 400/404/409/422/500 -> toast de erro
     A resposta original é devolvida intacta para quem já trata erros localmente.
     ------------------------------------------------------------------ */
  var origFetch = window.fetch;
  window.fetch = function (input, init) {
    return origFetch.apply(this, arguments).then(function (res) {
      try {
        var header = res.headers && res.headers.get ? res.headers.get('HX-Trigger') : null;
        if (header) processHxTrigger(header);

        if (!res.ok && STATUS_ERROR_TOAST.includes(res.status)) {
          var clone = res.clone();
          (clone.text ? clone.text() : Promise.resolve('')).then(function (text) {
            try {
              var json = JSON.parse(text);
            } catch (e) {
              var json = null;
            }
            var msg =
              (json && (json.erro || json.mensagem || json.message)) ||
              (text || res.statusText || 'Erro na requisição.');
            RMToast.show({
              type: 'error',
              title: 'Erro ' + res.status,
              message: msg,
              key: 'fetch-' + res.status,
            });
          }).catch(function () {
            // ignorar falha de leitura do corpo
          });
        }
      } catch (e) {
        // nunca quebrar o fetch original
      }
      return res;
    });
  };

  /* API global para uso direto nos fluxos */
  window.showToast = RMToast.show;
  window.hideToast = RMToast.hide;
  window.hideAllToasts = RMToast.hideAll;

  /* Monta o container assim que o DOM estiver pronto */
  function init() {
    ensureContainer();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
