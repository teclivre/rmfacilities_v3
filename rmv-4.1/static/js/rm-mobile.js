/* ========================================================================
   RM Facilities v3 — Comportamento exclusivo MOBILE (telas até 768px)
   
   Guarda de dispositivo: tudo aqui só é aplicado quando
   window.matchMedia('(max-width: 768px)') é verdadeiro, então NÃO afeta
   o desktop (>= 769px).
   
   - Bottom nav (barra inferior fixa): navega entre módulos, destaca o ativo
   - Drawer/gaveta: aria-expanded, foco visível, fechamento por ESC/toque fora
   - Popups mobile: reaproveita rm-popup.js; center vira bottom-sheet,
     anchor clampa seguro, corner respeita header + bottom nav
   ======================================================================== */

(function () {
  'use strict';

  var MQ = window.matchMedia('(max-width: 768px)');
  var initialized = false;

  /* ---------- utilitários ---------- */
  function id(v) { return document.getElementById(v); }

  /* ---------- 1. Bottom nav ──────────────────────────────────────────── */
  function ensureBottomNav() {
    if (id('rm-bottom-nav')) return;
    var nav = document.createElement('nav');
    nav.id = 'rm-bottom-nav';
    nav.className = 'rm-bottom-nav';
    nav.setAttribute('aria-label', 'Navegação rápida');

    // Gera a partir do inventário único, se disponível; senão usa itens fixos.
    var html = '';
    if (typeof window.NAV_INVENTORY !== 'undefined' && typeof window.renderMenu === 'function') {
      // O container já pode ter sido preenchido por renderMenu(); usa o que estiver lá.
      var existing = id('rm-bottom-nav');
      if (existing && existing.innerHTML.trim()) return;
      var bnItens = NAV_INVENTORY.filter(function (i) { return i.bottomNav; });
      html = bnItens.map(function (i) {
        var svg = '';
        if (i.icon === '🏠') svg = '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>';
        if (i.icon === '⏱️') svg = '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>';
        if (i.icon === '👥') svg = '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/>';
        if (i.icon === '💰') svg = '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>';
        if (i.icon === '✍️') svg = '<path d="M1 12s4-8 11-8 11 8-11 8-11-8z"/><polyline points="12 2 12 8"/>';
        return '<a class="rm-bn-item" href="#" data-nav="' + i.id + '" onclick="rmMobileBottomNavClick(this, event)" aria-label="' + i.label + '">' +
          '<svg viewBox="0 0 24 24" aria-hidden="true">' + svg + '</svg><span>' + i.label + '</span></a>';
      }).join('');

      // Botao "Mais" quando existem itens fora da barra inferior (designer.md, secao 8)
      var temItensFora = NAV_INVENTORY.some(function (i) { return !i.bottomNav; });
      if (temItensFora) {
        html += '<a class="rm-bn-item" href="#" onclick="toggleMobileMenu(); return false;" ' +
                'aria-label="Mais opcoes" title="Mais opcoes">' +
          '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="1"/><circle cx="12" cy="5" r="1"/><circle cx="12" cy="19" r="1"/></svg>' +
          '<span>Mais</span>' +
          '</a>';
      }
    } else {
      html =
        '<a class="rm-bn-item on" href="#" data-nav="dashboard" onclick="rmMobileBottomNavClick(this, event)" aria-label="Dashboard, atual"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg><span>Dashboard</span></a>' +
        '<a class="rm-bn-item" href="#" data-nav="rh" onclick="rmMobileBottomNavClick(this, event)" aria-label="RH"><svg viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/></svg><span>RH</span></a>' +
        '<a class="rm-bn-item" href="#" data-nav="controle-ponto" onclick="rmMobileBottomNavClick(this, event)" aria-label="Controle de Ponto"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg><span>Ponto</span></a>' +
        '<a class="rm-bn-item" href="#" data-nav="financeiro" onclick="rmMobileBottomNavClick(this, event)" aria-label="Faturamento"><svg viewBox="0 0 24 24"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg><span>Financeiro</span></a>' +
        '<a class="rm-bn-item" href="#" data-nav="assinaturas" onclick="rmMobileBottomNavClick(this, event)" aria-label="Assinaturas"><svg viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8-11 8-11-8z"/><polyline points="12 2 12 8"/></svg><span>Assinaturas</span></a>';
    }
    nav.innerHTML = html;
    document.body.appendChild(nav);
  }

  function syncBottomNavActive() {
    var active = document.querySelector('.pg.on');
    var activeId = active ? active.id.replace(/^pg-/, '') : 'dashboard';
    var items = document.querySelectorAll('#rm-bottom-nav .rm-bn-item');
    items.forEach(function (it) {
      var dn = it.getAttribute('data-nav');
      var isOn = (dn === activeId) ||
        (activeId === 'dashboard' && dn === 'dashboard');
      it.classList.toggle('on', isOn);
      it.setAttribute('aria-current', isOn ? 'page' : 'false');
    });
  }

  window.rmMobileBottomNavClick = function (el, ev) {
    ev.preventDefault();
    ev.stopPropagation();
    var idn = el.getAttribute('data-nav');
    if (!idn) return;
    var item = document.querySelector('.nav-item[onclick*="' + idn + '"]') ||
              document.querySelector('.nav-item[data-nav="' + idn + '"]');
    if (typeof window.navFromMobile === 'function') {
      window.navFromMobile(idn);
    } else if (typeof window.nav === 'function') {
      window.nav(idn, item || null);
    }
    // fecha drawer se estiver aberto
    if (typeof window.toggleMobileMenu === 'function') {
      window.toggleMobileMenu(false);
    }
  };

  /* ---------- 2. Drawer / gaveta ─────────────────────────────────────── */
  function initDrawerA11y() {
    var toggle = id('mobile-nav-menu-toggle');
    var sidebar = document.querySelector('nav.sidebar');
    if (!toggle || !sidebar) return;

    // aria-expanded sincronizado pelo toggleMobileMenu do shell; garantir atributo
    toggle.setAttribute('aria-controls', 'sidebar');
    toggle.setAttribute('aria-expanded', String(sidebar.style.display !== 'none' && document.body.classList.contains('mobile-menu-open')));

    // Fechar drawer ao tocar/clicar fora (toque fora) — reforça o do shell
    document.addEventListener('click', function (ev) {
      if (!document.body.classList.contains('mobile-menu-open')) return;
      if (ev.target.closest('nav.sidebar')) return;
      if (ev.target.closest('#mobile-nav-menu-toggle')) return;
      window.toggleMobileMenu(false);
    }, { passive: true });
  }

  /* ---------- 3. Popups mobile (ajuste fino ao rm-popup.js) ──────────── */
  function initMobilePopups() {
    // Quando um popup de centro é aberto, garantir comportamento bottom-sheet
    // via classes já definidas no CSS; aqui apenas reajusta se o teclado abrir.
    var origShow = window.showPopup;
    if (origShow && !origShow._rmMobilePatched) {
      window.showPopup = function (opts) {
        var key = origShow(opts);
        var el = document.getElementById(key);
        if (!el) return key;
        if (opts && opts.mode === 'center') {
          // bottom-sheet: garante posição no bottom e altura respeitando teclado
          el.style.position = 'fixed';
          el.style.bottom = '0';
          el.style.left = '0';
          el.style.right = '0';
          el.style.top = 'auto';
          el.style.transform = 'none';
          el.style.margin = '0';
          el.style.maxHeight = '78vh';
          el.style.overflowY = 'auto';
          el.style.paddingBottom = 'calc(env(safe-area-inset-bottom) + 14px)';
        }
        if (opts && opts.mode === 'anchor') {
          // nunca excede o espaço entre header e bottom nav
          el.style.maxHeight = 'calc(100dvh - 92px - 56px - 16px)';
          el.style.overflowY = 'auto';
        }
        return key;
      };
      window.showPopup._rmMobilePatched = true;
    }
  }

  /* ---------- 4. Teclado virtual ─────────────────────────────────────── */
  function initKeyboard() {
    // Evita que inputs fixem o conteúdo quando o teclado abre:
    // ao focar, rola o elemento para o centro da viewport.
    document.addEventListener('focusin', function (ev) {
      var el = ev.target;
      if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement)) return;
      setTimeout(function () {
        el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
      }, 120);
    }, true);
  }

  /* ---------- init ───────────────────────────────────────────────────── */
  function init() {
    if (initialized) return;
    initialized = true;
    ensureBottomNav();
    syncBottomNavActive();
    initDrawerA11y();
    initMobilePopups();
    initKeyboard();
  }

  function onViewportChange(e) {
    if (e.matches) {
      init();
    } else if (typeof window.toggleMobileMenu === 'function') {
      // Ao sair do mobile, garante que o drawer não fique aberto no desktop
      window.toggleMobileMenu(false);
    }
  }

  if (typeof MQ.addEventListener === 'function') {
    MQ.addEventListener('change', onViewportChange);
  } else if (typeof MQ.addListener === 'function') {
    MQ.addListener(onViewportChange);
  }

  // Sincroniza o bottom nav sempre que a página muda (nav do shell altera .pg.on)
  var origNav = window.nav;
  if (typeof origNav === 'function' && !origNav._rmMobilePatched) {
    window.nav = function (id, el, force) {
      var r = origNav(id, el, force);
      setTimeout(syncBottomNavActive, 50);
      return r;
    };
    window.nav._rmMobilePatched = true;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
      if (MQ.matches) init();
    });
  } else if (MQ.matches) {
    init();
  }
})();
