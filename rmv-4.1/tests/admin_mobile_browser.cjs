/* Teste isolado do template real: nenhum pedido de API sai do navegador. */
const { spawn } = require('node:child_process');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = process.argv[2];
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
const pages = ['rh-digital', 'operacional', 'compras', 'beneficios', 'sst',
  'documentos', 'controle-ponto', 'assinaturas', 'empresas', 'usuarios', 'config'];
const pointTabs = ['gestao-facil', 'ponto', 'ciclo-assinatura', 'escalas',
  'feriados', 'painel-dia', 'he-autorizacao', 'auditoria-ponto'];

async function main() {
  if (typeof WebSocket !== 'function') throw Error('Node 22+ é necessário');
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    const name = url.pathname === '/' ? 'index.html' : url.pathname.replace(/^\//, '');
    if (name.includes('..')) { res.writeHead(400).end(); return; }
    const file = path.join(root, name);
    const type = name.endsWith('.html') ? 'text/html' : name.endsWith('.css') ? 'text/css' :
      name.endsWith('.js') ? 'text/javascript' : 'application/octet-stream';
    fs.readFile(file, (err, data) => {
      if (err) { res.writeHead(404).end(); return; }
      res.writeHead(200, { 'Content-Type': type }); res.end(data);
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const url = `http://127.0.0.1:${server.address().port}/`;
  const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu',
    '--remote-debugging-port=0', `--user-data-dir=${path.join(root, 'chrome')}`, 'about:blank'],
  { stdio: ['ignore', 'ignore', 'pipe'] });
  let endpoint = '';
  chrome.stderr.on('data', data => { endpoint += data.toString(); });
  let ws;
  try {
    for (let i = 0; i < 100 && !endpoint.includes('DevTools listening on'); i++) await delay(100);
    const match = endpoint.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//);
    if (!match) throw Error('Chrome não iniciou');
    const targets = await (await fetch(`http://127.0.0.1:${match[1]}/json/list`)).json();
    ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
    let serial = 0;
    const pending = new Map(), exceptions = [];
    ws.onmessage = event => {
      const m = JSON.parse(event.data);
      if (m.id && pending.has(m.id)) {
        const { resolve, reject } = pending.get(m.id); pending.delete(m.id);
        m.error ? reject(Error(JSON.stringify(m.error))) : resolve(m.result);
      } else if (m.method === 'Runtime.exceptionThrown') {
        exceptions.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
      }
    };
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++serial; pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
    const evaluate = async expression => {
      const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
      return result.result.value;
    };
    const click = async selector => {
      await delay(220);
      const point = await evaluate(`(() => {
        const e = document.querySelector(${JSON.stringify(selector)});
        if (!e) return {error:'elemento ausente'};
        e.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
        const r=e.getBoundingClientRect(), x=r.left+r.width/2, y=r.top+r.height/2;
        const hit=document.elementFromPoint(x,y);
        return {x,y,w:r.width,h:r.height,hit:!!hit&&(hit===e||e.contains(hit)),
          top:hit?.outerHTML.slice(0,120), texto:hit?.textContent?.trim().slice(0,200), aviso:document.getElementById('modal-rm-aviso-msg')?.textContent};
      })()`);
      assert.ok(point.w > 0 && point.h > 0 && point.hit, `${selector} inacessível: ${JSON.stringify(point)}`);
      await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: point.x, y: point.y, button: 'left', clickCount: 1 });
      await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: point.x, y: point.y, button: 'left', clickCount: 1 });
      await delay(180);
    };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
    await send('Network.setBlockedURLs', { urls: ['https://cdn.jsdelivr.net/*', 'https://rmfacilities.com.br/*'] });
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `
      window.__testAlerts=[]; window.__testMutations=[];
      window.alert = x => window.__testAlerts.push(String(x));
      window.confirm = () => true;
      window.EventSource = class { addEventListener() {} close() {} };
      window.fetch = async (input, options={}) => {
        const method=(options.method || 'GET').toUpperCase();
        if(method!=='GET'){window.__testMutations.push(method);throw Error('Mutação bloqueada pelo teste');}
        const u=String(input); let body=[];
        if(u.includes('/api/dashboard')) body={};
        if(u.includes('/api/config')) body={};
        if(u.includes('/api/rh/assinaturas/painel')) body={ok:true,totais:{},itens:[]};
        if(u.includes('/api/envelopes?')) body=[{id:1,titulo:'Documento fictício',status:'rascunho',total_arquivos:1,total_signatarios:1}];
        if(u.endsWith('/api/envelopes/1')) body={titulo:'Documento fictício',status:'rascunho',
          arquivos:[{id:11,nome_arquivo:'teste.pdf',origem:'upload'}],signatarios:[{id:2,nome:'Teste',status:'pendente'}]};
        return new Response(JSON.stringify(body),{status:200,headers:{'Content-Type':'application/json'}});
      };` });
    let checks = 0;
    for (const [width, height] of [[320, 480], [360, 640], [390, 844], [640, 800], [768, 768], [769, 768], [800, 768], [900, 768], [901, 768], [1024, 768]]) {
      await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width <= 768 });
      console.log(`Verificando ${width}x${height}`);
      await send('Page.navigate', { url });
      for (let i=0; i<80 && !await evaluate(`!!document.querySelector('.mobile-nav-btn[data-nav="rh-digital"]')`); i++) await delay(100);
      assert.ok(await evaluate(`!!document.querySelector('.mobile-nav-btn[data-nav="rh-digital"]')`), `${width}: template não carregou`);
      assert.ok(await evaluate(`Array.isArray(window.__testMutations)`), `${width}: bloqueio de mutações não foi carregado`);
      await delay(800);
      const nested = await evaluate(`Array.from(document.querySelectorAll('.pg')).filter(p=>p.parentElement.closest('.pg')).map(p=>p.id)`);
      assert.deepEqual(nested, [], `${width}: páginas aninhadas`); checks++;
      if (width <= 768) {
        for (const id of pages) {
          await click(`.mobile-nav-btn[data-nav="${id}"]`);
          const visible = await evaluate(`(() => {const e=document.getElementById('pg-${id}');
            return {on:e?.classList.contains('on'),rects:e?.getClientRects().length,display:e&&getComputedStyle(e).display,
              offset:!!e?.offsetParent,active:document.querySelector('.pg.on')?.id,alerts:window.__testAlerts};})()`);
          assert.ok(visible.on && visible.rects && visible.display!=='none' && visible.offset,
            `${width}: ${id} não está visível ${JSON.stringify(visible)} erros: ${JSON.stringify(exceptions)}`); checks++;
        }
        await click('#mobile-nav-menu-toggle');
        await click('#mod-rh ~ .module-toggle, .nav-module:has(>#mod-rh) > .module-toggle');
        const submenu = await evaluate(`(() => {const e=document.getElementById('mod-rh');return {display:getComputedStyle(e).display,panel:e.className,parent:e.parentElement.className,body:document.body.className}})()`);
        assert.notEqual(submenu.display, 'none', `${width}: submenu RH ${JSON.stringify(submenu)}`); checks++;
        await click(`#mod-rh a[onclick*="ferias-gestao"]`);
        assert.ok(await evaluate(`document.querySelector('[data-rh-pane="ferias-gestao"]').getClientRects().length>0 && !document.body.classList.contains('mobile-menu-open')`), `${width}: submenu Férias`); checks++;
        await click('#mobile-nav-menu-toggle');
        await click('.nav-module:has(>#mod-financeiro) > .module-toggle');
        assert.notEqual(await evaluate(`getComputedStyle(document.getElementById('mod-financeiro')).display`), 'none', `${width}: submenu financeiro`); checks++;
        await send('Input.dispatchMouseEvent', { type:'mousePressed',x:width-4,y:height/2,button:'left',clickCount:1 });
        await send('Input.dispatchMouseEvent', { type:'mouseReleased',x:width-4,y:height/2,button:'left',clickCount:1 });
        await delay(200);
        assert.ok(await evaluate(`!document.body.classList.contains('mobile-menu-open')`), `${width}: menu não fechou ao tocar fora`); checks++;
        await click('.mobile-nav-btn[data-nav="controle-ponto"]');
        for (const tab of pointTabs) {
          await click(`.mobile-nav-btn[data-nav="controle-ponto"]`);
          await click(`#pg-controle-ponto button[onclick*="'${tab}'"]`);
          await delay(250);
          const state = await evaluate(`(() => {const p=document.querySelector('[data-rh-pane="${tab}"]');
            return document.getElementById('pg-rh').classList.contains('on') && p && p.getClientRects().length>0 && getComputedStyle(p).display!=='none';})()`);
          assert.ok(state, `${width}: atalho de ponto ${tab}`); checks++;
        }
        await click('.mobile-nav-btn[data-nav="assinaturas"]');
        assert.equal(await evaluate(`getComputedStyle(document.getElementById('pg-assinaturas')).position`), 'static', `${width}: assinatura fora do fluxo`); checks++;
        await click('#atab-cliente');
        await click('#atab-avulso');
        await click('#atab-enviadas');
        await click('#pg-assinaturas button[onclick="abrirNovoEnvelope()"]');
        assert.ok(await evaluate(`document.getElementById('asi-novo-modal').getClientRects().length>0`), `${width}: modal assinatura`); checks++;
        assert.ok(await evaluate(`Number(getComputedStyle(document.getElementById('asi-novo-modal')).zIndex)>Number(getComputedStyle(document.getElementById('rm-bottom-nav')).zIndex)`), `${width}: modal de assinatura atrás da barra inferior`); checks++;
        await click('#asi-novo-modal .brow button:last-child');
        await click('#atab-funcionario');
        await click('#asi-lista button[onclick="abrirEnvelope(1)"]');
        assert.ok(await evaluate(`document.getElementById('asi-detail-panel').getClientRects().length>0`), `${width}: detalhe da assinatura`); checks++;
        assert.ok(await evaluate(`document.getElementById('asi-preview-scroll').getClientRects().length>0`), `${width}: área de prévia da assinatura`); checks++;
        for (const step of [1,2,3,4,5]) {
          await click(`#wz-${step}`);
          assert.ok(await evaluate(`document.getElementById('wz-${step}').classList.contains('active')`), `${width}: etapa de assinatura ${step}`); checks++;
        }
        // A navegação do assistente usa rolagem suave antes de mudar de área.
        await delay(700);
        await click('#sec-arq button[onclick="abrirPickerArqSistema()"]');
        const picker = await evaluate(`(() => {const e=document.getElementById('asi-picker-modal');return {rects:e.getClientRects().length,display:getComputedStyle(e).display}})()`);
        assert.ok(picker.rects, `${width}: seletor de arquivo ${JSON.stringify(picker)}; exceções: ${JSON.stringify(exceptions)}`); checks++;
        await click('#asi-picker-modal button');
        await click('.mobile-nav-btn[data-nav="empresas"]');
        await click('#pg-empresas button[onclick="openModalEmp(\'novo\')"]');
        const empModal = await evaluate(`(() => {const e=document.getElementById('mod-emp');let a=[],p=e.parentElement;while(p){if(getComputedStyle(p).display==='none')a.push(p.id||p.className||p.tagName);p=p.parentElement}return {rects:e.getClientRects().length,cls:e.className,display:getComputedStyle(e).display,active:document.querySelector('.pg.on')?.id,hidden:a}})()`);
        assert.ok(empModal.rects, `${width}: modal empresa ${JSON.stringify(empModal)}; exceções: ${JSON.stringify(exceptions)}`); checks++;
        await evaluate(`closeModal('emp')`);
        await click('.mobile-nav-btn[data-nav="config"]');
        const configCount = await evaluate(`document.querySelectorAll('#pg-config > .subaba-blocos .subaba-bloco').length`);
        assert.ok(configCount >= 2, `${width}: subabas de configuração ausentes`);
        for (let index=0; index<configCount; index++) {
          await click(`#pg-config > .subaba-blocos .subaba-bloco:nth-child(${index+1})`);
          const current = await evaluate(`(() => {const a=[...document.querySelectorAll('#pg-config > [data-subaba-item="1"]')];return a[${index}]?.getClientRects().length>0})()`);
          assert.ok(current, `${width}: subaba de configuração ${index} não está visível`); checks++;
        }
        for (const id of ['dashboard', 'rh', 'controle-ponto', 'assinaturas']) {
          await click(`#rm-bottom-nav [data-nav="${id}"]`);
          assert.ok(await evaluate(`document.getElementById('pg-${id}').getClientRects().length>0`), `${width}: barra inferior ${id}`); checks++;
        }
      } else {
        assert.equal(await evaluate(`getComputedStyle(document.getElementById('mega-menu')).display`), 'none', `${width}: mega-menu visível fechado`); checks++;
        await click('#mega-menu-toggle');
        assert.notEqual(await evaluate(`getComputedStyle(document.getElementById('mega-menu')).display`), 'none', `${width}: mega-menu não abriu`); checks++;
        await click('#mega-menu-toggle');
        assert.equal(await evaluate(`getComputedStyle(document.getElementById('mega-menu')).display`), 'none', `${width}: mega-menu não fechou`); checks++;
        for (const menu of ['mod-rh', 'mod-financeiro']) {
          await click(`.nav-module:has(>#${menu}) > .module-toggle`);
          assert.ok(await evaluate(`getComputedStyle(document.getElementById('${menu}')).display!=='none'`), `${width}: submenu ${menu}`); checks++;
          await click(`.nav-module:has(>#${menu}) > .module-toggle`);
          assert.equal(await evaluate(`getComputedStyle(document.getElementById('${menu}')).display`), 'none', `${width}: fechar ${menu}`); checks++;
        }
        for (const id of ['assinaturas', 'empresas', 'config', 'controle-ponto']) {
          await evaluate(`navFromMobile('${id}')`); await delay(120);
          assert.ok(await evaluate(`document.getElementById('pg-${id}').getClientRects().length>0`), `${width}: ${id}`); checks++;
        }
      }
      const mutations = await evaluate('window.__testMutations');
      assert.deepEqual(mutations, [], `${width}: tentativa de alteração de dados`);
      assert.deepEqual(exceptions, [], `${width}: exceções JavaScript`);
      exceptions.length = 0;
    }
    await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 700, deviceScaleFactor: 1, mobile: true });
    await send('Page.navigate', { url: url + 'restrito.html' });
    for (let i=0; i<80 && !await evaluate(`!!document.querySelector('.mobile-nav-btn[data-nav="config"]')`); i++) await delay(100);
    await delay(800);
    await click('.mobile-nav-btn[data-nav="config"]');
    assert.ok(await evaluate(`!document.getElementById('pg-config').classList.contains('on') && window.__testAlerts.some(x=>x.includes('acesso'))`), 'perfil restrito acessou configurações'); checks++;
    await click('.mobile-nav-btn[data-nav="controle-ponto"]');
    assert.ok(await evaluate(`document.getElementById('pg-controle-ponto').getClientRects().length>0`), 'perfil RH não abriu ponto'); checks++;
    await click(`#pg-controle-ponto button[onclick*="'ponto'"]`);
    await delay(300);
    assert.ok(await evaluate(`document.querySelector('[data-rh-pane="ponto"]').getClientRects().length>0`), 'perfil RH não abriu subaba de ponto'); checks++;
    await send('Page.navigate', { url: url + 'so_ponto.html' });
    for (let i=0; i<80 && !await evaluate(`!!document.querySelector('.mobile-nav-btn[data-nav="controle-ponto"]')`); i++) await delay(100);
    await delay(800);
    await click('.mobile-nav-btn[data-nav="controle-ponto"]');
    await evaluate(`window.__testRhCalls=[];window.__originalRhSetSubAba=window.rhSetSubAba;window.rhSetSubAba=function(...args){window.__testRhCalls.push(args[0]);return window.__originalRhSetSubAba(...args)}`);
    await click(`#pg-controle-ponto button[onclick*="'ponto'"]`);
    await delay(300);
    assert.ok(await evaluate(`!document.getElementById('pg-rh').classList.contains('on')`), 'perfil ponto recebeu acesso a RH'); checks++;
    assert.deepEqual(await evaluate(`window.__testRhCalls`), [], 'perfil ponto alterou subaba RH após recusa'); checks++;
    console.log(`OK: ${checks} verificações em 10 larguras, com APIs simuladas.`);
  } finally {
    ws?.close(); chrome.kill(); server.close();
  }
}
main().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
