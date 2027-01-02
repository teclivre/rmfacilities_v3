/* ========================================================================
   RM Facilities v3 — Inventário único de navegação
   Dark Operations Center + Accessible First
   
   Fonte única de verdade para: menu desktop, drawer mobile e bottom nav.
   Todos os itens derivam deste objeto. Não duplicar listas em HTML/CSS/JS.
   ======================================================================== */

(function () {
  'use strict';

  // ── Tokens visuais (Dark Operations Center) ───────────────────────────
  const NAV_THEME = {
    bg: '#0B1120',
    surface: '#0F172A',
    surface2: '#162033',
    primary: '#3B82F6',
    primaryHover: '#2563EB',
    text: '#F8FAFC',
    muted: '#94A3B8',
    border: 'rgba(148,163,184,.18)'
  };

  // ── Inventário único ──────────────────────────────────────────────────
  // id        : estável, usado por nav() e USER_AREAS
  // label     : rótulo visível (único em todo o sistema)
  // icon      : emoji ou svg
  // dest      : destino passado para nav(dest)
  // area      : área de permissão (USER_AREAS)
  // group     : agrupamento visual (para seções)
  // submenu   : itens filhos (módulo pai)
  // onlyMobile: aparece apenas no drawer mobile, não na barra desktop
  // bottomNav : aparece na barra inferior fixa mobile (máx 5)
  const NAV_INVENTORY = [
    { id: 'dashboard', label: 'Dashboard', icon: '🏠', dest: 'dashboard', area: 'dashboard', group: 'geral', bottomNav: true },
    { id: 'clientes', label: 'Clientes', icon: '🧾', dest: 'clientes', area: 'clientes', group: 'comercial' },
    { id: 'operacional', label: 'Operacional', icon: '🏭', dest: 'operacional', area: 'operacional', group: 'operacao' },
    { id: 'controle-ponto', label: 'Controle de Ponto', icon: '⏱️', dest: 'controle-ponto', area: 'controle-ponto', group: 'operacao', bottomNav: true },
    { id: 'compras', label: 'Compras', icon: '🛒', dest: 'compras', area: 'compras', group: 'operacao', onlyMobile: true },
    { id: 'rh', label: 'Pessoas e RH', icon: '👥', dest: 'rh', area: 'rh', group: 'rh', bottomNav: true, submenu: [
      { id: 'rh-cadastros', label: 'Cadastros', dest: 'rh', area: 'rh' },
      { id: 'rh-beneficios', label: 'Benefícios', dest: 'beneficios', area: 'beneficios' },
      { id: 'rh-folha', label: 'Folha / Salários', dest: 'pagamento-salario', area: 'pagamento-salario' },
      { id: 'rh-ferias', label: 'Férias', dest: 'rh', area: 'rh' },
      { id: 'rh-aso-sst', label: 'ASO / SST', dest: 'sst', area: 'sst' }
    ]},
    { id: 'financeiro', label: 'Financeiro', icon: '💰', dest: 'financeiro', area: 'financeiro', group: 'financeiro', bottomNav: true, submenu: [
      { id: 'fin-faturamento', label: 'Faturamento / Faturas', dest: 'faturamento', area: 'financeiro' },
      { id: 'fin-inadimplencia', label: 'Inadimplência', dest: 'financeiro', area: 'financeiro' },
      { id: 'fin-repasses', label: 'Repasses', dest: 'financeiro', area: 'financeiro' }
    ]},
    { id: 'documentos', label: 'Documentos', icon: '📄', dest: 'documentos', area: 'documentos', group: 'documentos' },
    { id: 'rh-digital', label: 'Comunicação', icon: '💬', dest: 'rh-digital', area: 'rh-digital', group: 'documentos' },
    { id: 'assinaturas', label: 'Assinaturas', icon: '✍️', dest: 'assinaturas', area: 'assinaturas', group: 'documentos', bottomNav: true },
    { id: 'empresas', label: 'Administração', icon: '⚙️', dest: 'empresas', area: 'empresas', group: 'admin', submenu: [
      { id: 'admin-empresas', label: 'Empresas', dest: 'empresas', area: 'empresas' },
      { id: 'admin-usuarios', label: 'Usuários', dest: 'usuarios', area: 'usuarios' },
      { id: 'admin-config', label: 'Configurações', dest: 'config', area: 'config' }
    ]}
  ];

  // ── Utilitários ───────────────────────────────────────────────────────
  function $ (sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$ (sel, ctx) { return Array.from((ctx || document).querySelectorAll(sel)); }

  function itemTemAcesso (item) {
    // Se não há USER_AREAS definida (ex: sem login ainda), exibe tudo.
    if (typeof USER_AREAS === 'undefined' || !USER_AREAS || USER_AREAS.length === 0) return true;
    if (item.id === 'dashboard') return true;
    return USER_AREAS.includes(item.area);
  }

  function iconHtml (icon) {
    // Ícones emoji já vêm prontos; reservado para SVGs futuros.
    return icon;
  }

  // ── Geração de HTML ───────────────────────────────────────────────────
  function gerarItemDesktop (item) {
    if (item.submenu && item.submenu.length) {
      const filhosHtml = item.submenu.filter(itemTemAcesso).map(function (f) {
        return '<a class="nav-item lv2" href="javascript:void(0)" ' +
               'onclick="nav(\'' + f.dest + '\',this)" ' +
               'title="' + f.label + '" ' +
               'data-nav="' + f.id + '" ' +
               'aria-label="' + f.label + '">' +
               iconHtml(f.icon) + ' <span class="nav-label">' + f.label + '</span>' +
               '</a>';
      }).join('');

      if (filhosHtml === '') return '';

      return '<div class="nav-module" onclick="toggleSidebarModule(\'mod-' + item.id + '\', event)">' +
        '<button class="nav-item module-toggle nav-expand" type="button" ' +
        'id="mod-toggle-' + item.id + '" ' +
        'aria-expanded="false" aria-controls="mod-' + item.id + '" ' +
        'title="' + item.label + '">' +
        iconHtml(item.icon) + ' <span class="nav-label">' + item.label + '</span> <span style="font-size:8px">▾</span>' +
        '</button>' +
        '<div class="module-panel" id="mod-' + item.id + '">' +
        filhosHtml +
        '</div>' +
        '</div>';
    }

    return '<div class="nav-module">' +
      '<button class="nav-item module-toggle" type="button" ' +
      'onclick="nav(\'' + item.dest + '\',this)" ' +
      'title="' + item.label + '" ' +
      'data-nav="' + item.id + '" ' +
      'aria-label="' + item.label + '">' +
      iconHtml(item.icon) + ' <span class="nav-label">' + item.label + '</span>' +
      '</button>' +
      '</div>';
  }

  function gerarItemMobile (item) {
    // Itens de nível superior no drawer
    if (item.submenu && item.submenu.length) {
      const filhosHtml = item.submenu.filter(itemTemAcesso).map(function (f) {
        return '<button type="button" class="mobile-nav-btn" ' +
               'data-nav="' + f.id + '" ' +
               'onclick="navFromMobile(\'' + f.dest + '\')" ' +
               'aria-label="' + f.label + '">' +
               iconHtml(f.icon) + ' ' + f.label +
               '</button>';
      }).join('');

      // Item pai agrupado no drawer mobile (expande inline)
      return '<details class="mobile-nav-group" style="border:1px solid ' + NAV_THEME.border + ';border-radius:8px;overflow:hidden;">' +
        '<summary class="mobile-nav-btn" style="display:flex;align-items:center;justify-content:space-between;padding:8px 14px;cursor:pointer;list-style:none;">' +
        iconHtml(item.icon) + ' <span style="flex:1">' + item.label + '</span> ▾' +
        '</summary>' +
        '<div style="padding:0 14px 10px;display:flex;flex-direction:column;gap:6px;">' +
        filhosHtml +
        '</div>' +
        '</details>';
    }

    return '<button type="button" class="mobile-nav-btn" ' +
           'data-nav="' + item.id + '" ' +
           'onclick="navFromMobile(\'' + item.dest + '\')" ' +
           'aria-label="' + item.label + '">' +
           iconHtml(item.icon) + ' ' + item.label +
           '</button>';
  }

  function gerarBottomNav (itens) {
    var bnItens = itens.filter(function (i) { return i.bottomNav && itemTemAcesso(i); });
    var html = bnItens.map(function (i) {
      return '<a class="rm-bn-item" href="#" ' +
             'data-nav="' + i.id + '" ' +
             'onclick="rmMobileBottomNavClick(this, event)" ' +
             'aria-label="' + i.label + '">' +
          '<svg viewBox="0 0 24 24" aria-hidden="true">' + (i.icon === '🏠' ? '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>' :
                                                                                 i.icon === '⏱️' ? '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>' :
                                                                                 i.icon === '👥' ? '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/>' :
                                                                                 i.icon === '💰' ? '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>' :
                                                                                 i.icon === '✍️' ? '<path d="M1 12s4-8 11-8 11 8-11 8-11-8z"/><polyline points="12 2 12 8"/>' : '') +
          '</svg>' +
          '<span>' + i.label + '</span>' +
          '</a>';
    }).join('');

    // Botao "Mais" quando existem itens fora da barra inferior (designer.md, secao 8)
    var temItensFora = itens.some(function (i) { return itemTemAcesso(i) && !i.bottomNav; });
    if (temItensFora) {
      html += '<a class="rm-bn-item" href="#" onclick="toggleMobileMenu(); return false;" ' +
              'aria-label="Mais opcoes" title="Mais opcoes">' +
          '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="1"/><circle cx="12" cy="5" r="1"/><circle cx="12" cy="19" r="1"/></svg>' +
          '<span>Mais</span>' +
          '</a>';
    }

    return html;
  }

  // ── Renderização ──────────────────────────────────────────────────────
  function renderMenu () {
    // 1) Barra horizontal desktop
    const headerNav = $('.header-nav');
    if (headerNav) {
      const topLevel = NAV_INVENTORY.filter(function (i) { return i.topLevel !== false && !i.onlyMobile && itemTemAcesso(i); });
      headerNav.innerHTML = topLevel.map(gerarItemDesktop).join('');
    }

    // 2) Drawer mobile "Todos os menus"
    const mobileScroller = $('#mobile-nav-scroller');
    if (mobileScroller) {
      const mobileItens = NAV_INVENTORY.filter(function (i) { return itemTemAcesso(i); });
      mobileScroller.innerHTML = mobileItens.map(gerarItemMobile).join('');
    }

    // 3) Barra inferior mobile (bottom nav) — será recriada por rm-mobile.js se necessário,
    //    mas garantimos o container inicial aqui.
    const bottomNav = $('#rm-bottom-nav');
    if (bottomNav) {
      const html = gerarBottomNav(NAV_INVENTORY);
      if (html) bottomNav.innerHTML = html;
    }
  }

  // ── Sincronização de item ativo ───────────────────────────────────────
  function syncActiveItem (activeId) {
    // Desktop
    $$('.nav-item').forEach(function (el) { el.classList.remove('on'); el.setAttribute('aria-current', 'false'); });
    const activeDesktop = $('.nav-item[data-nav="' + activeId + '"]') ||
                          $('.module-toggle[data-nav="' + activeId + '"]') ||
                          $$('.nav-item').find(function (el) {
                            const oc = el.getAttribute('onclick') || '';
                            return oc.includes("'" + activeId + "'");
                          });
    if (activeDesktop) {
      activeDesktop.classList.add('on');
      activeDesktop.setAttribute('aria-current', 'page');
      // Marca módulo pai como ativo se houver submenu aberto correspondente
      const mod = activeDesktop.closest('.nav-module');
      if (mod) mod.classList.add('active');
    }

    // Mobile drawer
    $$('.mobile-nav-btn').forEach(function (el) {
      el.classList.toggle('on', el.getAttribute('data-nav') === activeId);
    });

    // Bottom nav mobile (se existir)
    $$('#rm-bottom-nav .rm-bn-item').forEach(function (el) {
      const on = el.getAttribute('data-nav') === activeId;
      el.classList.toggle('on', on);
      el.setAttribute('aria-current', on ? 'page' : 'false');
    });
  }

  // ── Inicialização ─────────────────────────────────────────────────────
  function initNav () {
    renderMenu();

    // Expor para uso global
    window.NAV_INVENTORY = NAV_INVENTORY;
    window.renderMenu = renderMenu;
    window.syncActiveItem = syncActiveItem;

    // Sincroniza item ativo sempre que nav() trocar a página
    var origNav = window.nav;
    if (typeof origNav === 'function' && !origNav._navInventoryPatched) {
      window.nav = function (id, el, force) {
        var r = origNav(id, el, force);
        try { syncActiveItem(id); } catch (_) {}
        return r;
      };
      window.nav._navInventoryPatched = true;
    }

    var origNavFromMobile = window.navFromMobile;
    if (typeof origNavFromMobile === 'function' && !origNavFromMobile._navInventoryPatched) {
      window.navFromMobile = function (id) {
        var r = origNavFromMobile(id);
        try { syncActiveItem(id); } catch (_) {}
        return r;
      };
      window.navFromMobile._navInventoryPatched = true;
    }

    // Fechar submenus ao clicar fora (reforço)
    document.addEventListener('click', function (e) {
      if (!e.target.closest('nav.sidebar')) {
        $$('.nav-module.open').forEach(function (mod) {
          mod.classList.remove('open');
          var t = mod.querySelector('.module-toggle');
          if (t) t.setAttribute('aria-expanded', 'false');
        });
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        $$('.nav-module.open').forEach(function (mod) {
          mod.classList.remove('open');
          var t = mod.querySelector('.module-toggle');
          if (t) t.setAttribute('aria-expanded', 'false');
        });
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initNav);
  } else {
    initNav();
  }
})();
