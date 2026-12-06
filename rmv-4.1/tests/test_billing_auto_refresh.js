const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatEnvioSugestoesTimer=null;'), html.indexOf('async function fatEnvioEditarContrato'));
  const events = {};
  const card = { style: { display: '' } };
  const nodes = {
    'pg-cobrancas': { classList: { contains: () => true } },
    'fat-kanban': { closest: () => card, addEventListener: (name, fn) => { events[name] = fn; }, querySelectorAll: () => [] },
    'fat-envio-comp': { value: '2026-12' },
    'fat-envio-filtro': { value: '' },
    'fat-envio-dia-ini': { value: '' },
    'fat-envio-dia-fim': { value: '' },
    'fat-envio-atualizacao-status': { textContent: '' },
    'fat-restaurar-erros': { textContent: '' },
    'modal-fat-agendado': { style: { display: 'none' } },
    'modal-fat-agendado-msg': { textContent: '' },
  };
  const timers = new Map();
  const alerts = [];
  let nextTimer = 0;
  const ctx = vm.createContext({
    document: { visibilityState: 'visible', getElementById: id => nodes[id] || null },
    URLSearchParams, Date, Promise, Set, console,
    setTimeout: fn => { timers.set(++nextTimer, fn); return nextTimer; },
    clearTimeout: id => timers.delete(id),
    rmMostrarAviso: text => alerts.push(text),
    api: null,
  });
  vm.runInContext(script, ctx);
  vm.runInContext('_fatEnvioEmpresasCarregadas=true; fatKanbanRender=()=>{ renderCount++; };', ctx);
  ctx.renderCount = 0;
  return { ctx, nodes, card, events, timers, alerts };
}

test('measurement preview identifies its billing record for invoice net value', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('async function gerarPDF(){'), html.indexOf('function limparMed(){'));
  const nodes = {
    'btn-pdf': {}, 'emp-sel': { value: '7', selectedIndex: 0, options: [{ text: 'Empresa' }] },
    'nmed': { value: '123' }, 'tipo-doc': { value: 'Medição' }, 'mesref': { value: '2026-12' },
    'dtem': { value: '2026-12-01' }, 'dtvenc': { value: '2026-12-10' },
    'c-cnpj': { value: '12345678000195' }, 'c-end': { value: '' }, 'c-resp': { value: '' },
    'obs': { value: '' }, 'ass1': { value: '' }, 'ass2': { value: '' },
  };
  let submitted;
  const ctx = vm.createContext({
    document: { getElementById: id => nodes[id] }, medicaoAtualId: 42, cliAtual: { nome: 'Cliente' },
    getSvcs: () => [{ desc: 'Serviço', vtot: 100 }], showSt: () => {},
    fetch: async (url, opts) => { submitted = { url, body: JSON.parse(opts.body) }; return { ok: true, blob: async () => ({}) }; },
    URL: { createObjectURL: () => 'blob:test', revokeObjectURL() {} },
    window: { open() {} }, setTimeout() {},
  });
  vm.runInContext(script, ctx);
  await ctx.gerarPDF();
  assert.equal(submitted.url, '/api/pdf/preview');
  assert.equal(submitted.body.medicao_id, 42);
  assert.equal(submitted.body.cliente_cnpj, '12345678000195');
});

test('opening a measurement preserves its saved client and company until explicitly reselected', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const nodes = {};
  for (const id of ['btn-med-assinatura', 'btn-emitir', 'tipo-doc', 'nmed', 'mesref', 'dtem',
    'dtvenc', 'emp-sel', 'acl', 'busca-box', 'cli-sel-box', 'cs-nm', 'cs-sb', 'cs-med-aviso',
    'c-cnpj', 'c-end', 'c-resp', 'bcli', 'svcs', 'obs', 'ass1', 'ass2', 'btn-med-atualizar-doc']) {
    nodes[id] = { value: '', textContent: '', style: {}, innerHTML: '' };
  }
  nodes['emp-sel'].options = [];
  nodes['emp-sel'].selectedIndex = -1;
  const measurement = {
    cliente_id: 1, cliente_nome: 'Cliente salvo', cliente_cnpj: '11111111111',
    cliente_end: 'Endereço salvo', empresa_id: null, status: 'emitida', svcs: [],
  };
  let saved;
  const ctx = vm.createContext({
    document: { getElementById: id => nodes[id], querySelector: () => null },
    todos: [{ id: 1, nome: 'Cliente atual', cnpj: '22222222222', empresa_id: 7 }],
    cliAtual: null, medicaoAtualId: null, svcId: 0, N: '',
    fmtDoc: value => value || '', fmtTelefone: () => '', onEmpSel() {}, showSt() {},
    nav() {}, addS() {}, calc() {}, getSvcs: () => [], renderHist() {},
    api: async (url, method, data) => {
      if (method === 'PUT') { saved = data; return { ok: true }; }
      return measurement;
    },
  });
  vm.runInContext(html.slice(html.indexOf('async function selCli('), html.indexOf('function clearCli()')), ctx);
  vm.runInContext(html.slice(html.indexOf('async function abrirMedicao('), html.indexOf('async function solicitarAssinaturaMedicaoAtual()')), ctx);
  vm.runInContext(html.slice(html.indexOf('async function salvarRascunho()'), html.indexOf('async function emitirMedicao()')), ctx);
  await ctx.abrirMedicao(23);
  assert.equal(nodes['cs-nm'].textContent, 'Cliente salvo');
  assert.equal(nodes['cs-sb'].textContent, '11111111111');
  assert.equal(nodes['c-cnpj'].value, '11111111111');
  assert.equal(nodes['emp-sel'].value, '');
  assert.match(nodes['cs-med-aviso'].textContent, /Dados salvos na medição/);
  await ctx.salvarRascunho();
  assert.equal(saved.cliente_cnpj, '11111111111');
  assert.equal(saved.empresa_id, null);
  assert.equal('status' in saved, false);
  await ctx.selCli(1, true);
  assert.equal(nodes['c-cnpj'].value, '22222222222');
  assert.equal(nodes['emp-sel'].value, '7');
  assert.equal(nodes['cs-med-aviso'].style.display, 'none');
});

test('updating the measurement document explicitly saves the registered client document', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('async function atualizarDocumentoMedicao()'), html.indexOf('function addS('));
  const nodes = { 'btn-med-atualizar-doc': {}, 'c-cnpj': {}, 'cs-sb': {} };
  const calls = [], notices = [];
  let confirmResult = true, putResponse = { ok: true };
  const ctx = vm.createContext({
    document: { getElementById: id => nodes[id] },
    medicaoAtualId: 23, cliAtual: { id: 4, cnpj: '' },
    fmtDoc: value => value || '',
    confirm: () => confirmResult,
    showSt: (id, message, error) => notices.push({ message, error }),
    api: async (url, method, data) => {
      calls.push({ url, method, data });
      if (method === 'PUT') return putResponse;
      if (url === '/api/clientes') return [{ id: 4, cnpj: '04.517.241/0023-79' }];
      return { cliente_id: 4, cliente_cnpj: '', cliente_resp: '' };
    },
  });
  vm.runInContext(script, ctx);
  confirmResult = false;
  await ctx.atualizarDocumentoMedicao();
  assert.equal(calls.filter(c => c.method === 'PUT').length, 0);
  confirmResult = true;
  putResponse = { erro: 'Medição assinada' };
  await ctx.atualizarDocumentoMedicao();
  assert.equal(nodes['c-cnpj'].value, undefined);
  assert.equal(notices.at(-1).message, 'Medição assinada');
  putResponse = { ok: true };
  await ctx.atualizarDocumentoMedicao();
  const saved = calls.filter(c => c.method === 'PUT').at(-1);
  assert.equal(saved.url, '/api/medicoes/23');
  assert.deepEqual(JSON.parse(JSON.stringify(saved.data)), {
    cliente_id_esperado: 4, cliente_cnpj_anterior: '', cliente_cnpj: '04517241002379',
  });
  assert.equal(nodes['c-cnpj'].value, '04517241002379');
  assert.equal(nodes['cs-sb'].textContent, '04517241002379');
  assert.equal(nodes['btn-med-atualizar-doc'].disabled, false);
});

test('billing detail keeps the identity mismatch visible after the popup', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const nodes = { 'fat-det-enviar': {}, 'fat-det-medicao-info': {} };
  let aviso;
  const ctx = vm.createContext({
    document: { getElementById: id => nodes[id] || null },
    _fatRateioSnapshot: null, _fatDetalheId: 1,
    fatDetalheOperacao: fn => fn(), fatDetalheSalvar: async () => true,
    fatDetalheCarregar: async () => { nodes['fat-det-medicao-info'].textContent = 'Medição gerada'; },
    fatEnviarProcesso: async () => ({ erro: 'CPF/CNPJ diferente', divergencias_cadastrais: true }),
    fatDetalheStatus: value => { aviso = value; },
  });
  vm.runInContext(html.slice(html.indexOf('async function fatDetalheEnviar()'), html.indexOf('async function fatDetalheCancelar()')), ctx);
  await ctx.fatDetalheEnviar();
  assert.equal(aviso, 'CPF/CNPJ diferente');
  assert.equal(nodes['fat-det-medicao-info'].textContent, aviso);
});

test('fiscal discounts require saved billing and submit the loaded version', async () => {
  const { ctx, nodes, alerts } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatDetalheId='), html.indexOf('async function fatDetalheAnexar('));
  vm.runInContext(script, ctx);
  const createElement = () => ({
    style: {}, children: [], value: '', textContent: '',
    appendChild(child) { this.children.push(child); },
  });
  Object.assign(nodes, {
    'fat-rateio-lista': createElement(),
    'fat-rateio-salvar': {},
    'fat-rateio-aviso': {},
    'fat-detalhe-status': {},
    'fat-detalhe-status-acoes': {},
  });
  ctx.document.createElement = createElement;
  ctx.confirm = () => true;
  let submitted;
  ctx.api = async (url, method, data) => {
    if (method) { submitted = data; return { ok: true }; }
    return { versao: 'versao-1', salvo: false, itens: [
      { id: 7, codigo: 'L', descricao: 'Limpeza', valor: '100.00', desconto: '0.00' },
    ] };
  };
  vm.runInContext("_fatDetalheId=42; _fatDetalheSeq=1; _fatDetalheSnapshot='{}'; fatDetalheDados=()=>({}); fatDetalheOperacao=fn=>fn();", ctx);
  await ctx.fatRateioCarregar();
  const input = nodes['fat-rateio-lista'].children[0].children[0].children[0];
  input.value = '5.00';
  assert.equal(ctx.fatDetalheTemAlteracoes(), true);
  vm.runInContext("fatDetalheDados=()=>({valor:1})", ctx);
  await ctx.fatRateioSalvar();
  assert.equal(submitted, undefined);
  assert.match(alerts[0], /Salve primeiro/);
  vm.runInContext("fatDetalheDados=()=>({})", ctx);
  await ctx.fatRateioSalvar();
  assert.deepEqual(JSON.parse(JSON.stringify(submitted)), {
    versao: 'versao-1', descontos: [{ id: 7, valor: '5.00' }],
  });
  assert.equal(ctx.fatDetalheTemAlteracoes(), false);
});

test('system alerts display safely for five seconds and queue distinct messages', () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _rmAvisoTimer='), html.indexOf('function _rmConfirm('));
  const nodes = {
    'modal-rm-aviso': { style: { display: 'none' } },
    'modal-rm-aviso-msg': { textContent: '' },
  };
  const timers = new Map();
  const listeners = {};
  let nextTimer = 0;
  const ctx = vm.createContext({
    document: { getElementById: id => nodes[id], addEventListener: (name, fn) => { listeners[name] = fn; } },
    setTimeout: (fn, delay) => { timers.set(++nextTimer, { fn, delay }); return nextTimer; },
    clearTimeout: id => timers.delete(id),
  });
  vm.runInContext(script, ctx);
  ctx.rmMostrarAviso('<Aviso 1>');
  ctx.rmMostrarAviso('<Aviso 1>');
  ctx.rmMostrarAviso('Aviso 2');
  assert.equal(nodes['modal-rm-aviso'].style.display, 'flex');
  assert.equal(nodes['modal-rm-aviso-msg'].textContent, '<Aviso 1>');
  assert.equal(timers.size, 1);
  assert.equal([...timers.values()][0].delay, 5000);
  [...timers.values()][0].fn();
  assert.equal(nodes['modal-rm-aviso-msg'].textContent, 'Aviso 2');
  assert.equal([...timers.values()][0].delay, 5000);
  [...timers.values()][0].fn();
  assert.equal(nodes['modal-rm-aviso'].style.display, 'none');
  assert.equal(timers.size, 0);
  ctx.rmMostrarAviso('Fechar');
  let prevented = false;
  listeners.keydown({ key: 'Escape', preventDefault: () => { prevented = true; }, stopImmediatePropagation() {} });
  assert.equal(prevented, true);
  assert.equal(nodes['modal-rm-aviso'].style.display, 'none');
  assert.equal(timers.size, 0);
});

test('shared status errors use popups while success remains inline', () => {
  const { ctx, alerts } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('function showSt('), html.indexOf('async function cancelarMedicao('));
  const node = {};
  ctx.document.getElementById = () => node;
  vm.runInContext(script, ctx);
  ctx.showSt('st-cli', 'Problema', true);
  assert.deepEqual(alerts, ['Problema']);
  assert.equal(node.className, 'st');
  ctx.showSt('st-cli', 'Salvo', false);
  assert.equal(node.className, 'st ok');
  assert.equal(node.textContent, 'Salvo');
});

test('coalesces requests and applies only the latest filters', async () => {
  const { ctx, nodes } = setup();
  const pending = [];
  ctx.api = url => new Promise(resolve => pending.push({ url, resolve }));
  const first = ctx.fatEnvioCarregar();
  await Promise.resolve();
  nodes['fat-envio-filtro'].value = 'enviado';
  const second = ctx.fatEnvioCarregar();
  assert.equal(first, second);
  pending[0].resolve({ itens: [{ id: 1 }] });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ctx.renderCount, 0);
  assert.match(pending[1].url, /status=enviado/);
  pending[1].resolve({ itens: [{ id: 2 }] });
  await second;
  assert.equal(ctx.renderCount, 1);
  assert.equal(vm.runInContext('_fatKanbanItens[0].id', ctx), 2);

  ctx.api = async () => ({ itens: [{ id: 2 }] });
  await ctx.fatEnvioCarregar();
  assert.equal(ctx.renderCount, 1);
});

test('automatic updates run only when visible and report failures separately', async () => {
  const { ctx, nodes, card, timers, alerts } = setup();
  let requests = 0;
  ctx.api = async () => { requests++; return { erro: 'Falha de conexão' }; };
  ctx.document.visibilityState = 'hidden';
  ctx.fatEnvioAgendar();
  assert.equal(timers.size, 0);
  ctx.document.visibilityState = 'visible';
  card.style.display = 'none';
  ctx.fatEnvioAgendar();
  assert.equal(timers.size, 0);
  card.style.display = '';
  ctx.fatEnvioAgendar();
  ctx.fatEnvioAgendar();
  assert.equal(timers.size, 1);
  const callback = [...timers.values()][0];
  timers.clear();
  callback();
  await vm.runInContext('_fatEnvioCarregando', ctx);
  assert.equal(requests, 1);
  assert.match(nodes['fat-envio-atualizacao-status'].textContent, /Falha de conexão/);
  assert.deepEqual(alerts, ['Não foi possível atualizar o faturamento: Falha de conexão']);
  await ctx.fatEnvioCarregar();
  assert.equal(alerts.length, 1);
  ctx.api = async () => ({ itens: [] });
  await ctx.fatEnvioCarregar();
  assert.equal(nodes['fat-envio-atualizacao-status'].textContent, '');
  assert.equal(nodes['fat-envio-atualizacao-status'].className, 'st');
});

test('defers an in-flight update while dragging', async () => {
  const { ctx, events } = setup();
  let resolve;
  ctx.api = () => new Promise(r => { resolve = r; });
  ctx.fatKanbanInit();
  const request = ctx.fatEnvioCarregar();
  await Promise.resolve();
  events.dragstart({
    target: { closest: () => ({ draggable: true, dataset: { id: '1' }, classList: { add() {} } }) },
    dataTransfer: { setData() {} },
  });
  resolve({ itens: [{ id: 1 }] });
  await request;
  assert.equal(ctx.renderCount, 0);
  ctx.api = async () => ({ itens: [{ id: 2 }] });
  events.dragend();
  await vm.runInContext('_fatEnvioCarregando', ctx);
  assert.equal(ctx.renderCount, 1);
  assert.equal(vm.runInContext('_fatKanbanItens[0].id', ctx), 2);
});

test('billing events from another tab schedule a visible board update', async () => {
  const { ctx, timers } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const sse = html.slice(html.indexOf('let _sseConn = null;'), html.indexOf('function tick(){'));
  const listeners = {};
  function EventSource() {
    this.addEventListener = (name, fn) => { listeners[name] = fn; };
    this.close = () => {};
  }
  ctx.EventSource = EventSource;
  ctx.window = { EventSource };
  vm.runInContext(sse, ctx);
  ctx._initSSE();
  let requests = 0;
  ctx.api = async () => { requests++; return { itens: [] }; };
  listeners.faturamento();
  assert.equal(timers.size, 1);
  const callback = [...timers.values()][0];
  timers.clear();
  callback();
  await vm.runInContext('_fatEnvioCarregando', ctx);
  assert.equal(requests, 1);
});

test('billing and detail errors use popups instead of red banners', () => {
  const { ctx, alerts } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const detailStatus = html.slice(html.indexOf('function fatDetalheStatus('), html.indexOf('function fatDetalheAtualizarLiquido('));
  const nodes = {
    'fat-envio-status': {}, 'fat-detalhe-status': {}, 'fat-detalhe-status-acoes': {},
  };
  ctx.document.getElementById = id => nodes[id] || null;
  vm.runInContext(detailStatus, ctx);
  ctx.fatEnvioStatus('Falha');
  ctx.fatDetalheStatus('Falha');
  assert.equal(nodes['fat-envio-status'].className, 'st');
  assert.equal(nodes['fat-detalhe-status'].className, 'st');
  assert.equal(nodes['fat-detalhe-status-acoes'].className, 'st');
  assert.deepEqual(alerts, ['Falha', 'Falha']);
});

test('moving to an automatic billing column shows its explanation as a popup', async () => {
  const { ctx, alerts, nodes } = setup();
  nodes['fat-envio-status'] = {};
  vm.runInContext("_fatKanbanItens=[{id:1,status:'pendente'}]", ctx);
  await ctx.fatKanbanMover(1, 'hoje');
  assert.match(alerts[0], /são preenchidas automaticamente/);
  assert.equal(nodes['fat-envio-status'].className, 'st');
});

test('billing board and detail show persisted partial delivery warnings', async () => {
  const { ctx } = setup();
  const card = ctx.fatKanbanCard({
    id: 1, cliente_nome: 'Cliente', status: 'enviado',
    envio_erro: 'Não foi possível enviar o boleto pelo WhatsApp.',
  });
  assert.match(card, /Falha no envio/);
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatDetalheId='), html.indexOf('async function fatDetalheAnexar('));
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) nodes.set(id, { value: '', style: {}, textContent: '' });
    return nodes.get(id);
  };
  ctx.document.getElementById = get;
  ctx.document.querySelectorAll = () => [];
  ctx.api = async url => url === '/api/empresas' ? [] : ({
    item: { id: 1, status: 'enviado', envio_erro: 'Não foi possível enviar o boleto pelo WhatsApp.' },
  });
  vm.runInContext(script, ctx);
  await ctx.fatDetalheCarregar(1);
  assert.match(get('fat-detalhe-aviso-envio').textContent, /boleto pelo WhatsApp/);
});

test('a pending Inter PDF opens a five-second popup instead of a red status', async () => {
  const { ctx, nodes } = setup();
  const messages = [];
  let callback, delay;
  ctx.setTimeout = (fn, ms) => { callback = fn; delay = ms; return 1; };
  ctx.confirm = () => true;
  ctx.api = async () => ({ processando_inter: true, envio_automatico: true, mensagem: 'Envio automático agendado' });
  ctx.captureStatus = (text, ok) => messages.push([text, ok]);
  vm.runInContext(`
    _fatKanbanItens=[{id:1,cliente_nome:'Cliente',status:'pendente'}];
    fatEnvioStatus=captureStatus;
    fatEnvioCarregar=async()=>{};
  `, ctx);
  await ctx.fatKanbanMover(1, 'enviar');
  assert.equal(nodes['modal-fat-agendado'].style.display, 'flex');
  assert.equal(nodes['modal-fat-agendado-msg'].textContent, 'Envio automático agendado');
  assert.equal(delay, 5000);
  assert.ok(messages.every(([text]) => text !== 'Envio automático agendado'));
  callback();
  assert.equal(nodes['modal-fat-agendado'].style.display, 'none');
});

test('a new scheduled message replaces the popup and restarts its timer', () => {
  const { ctx, nodes, timers } = setup();
  nodes['fat-envio-status'] = { textContent: 'Enviando...', className: 'st ok' };
  ctx.fatMostrarAgendamento('Primeiro');
  assert.equal(nodes['fat-envio-status'].textContent, '');
  assert.equal(nodes['fat-envio-status'].className, 'st');
  assert.equal(timers.size, 1);
  ctx.fatMostrarAgendamento('Segundo');
  assert.equal(timers.size, 1);
  assert.equal(nodes['modal-fat-agendado-msg'].textContent, 'Segundo');
  ctx.fatFecharAgendamento();
  assert.equal(timers.size, 0);
  assert.equal(nodes['modal-fat-agendado'].style.display, 'none');
});

test('billing detail shows the scheduled popup but keeps errors visible', async () => {
  const { ctx } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('async function fatDetalheEnviar()'), html.indexOf('async function fatDetalheCancelar()'));
  const button = { disabled: false };
  const statuses = [], popups = [];
  ctx.document.getElementById = id => id === 'fat-det-enviar' ? button : null;
  ctx.fatDetalheSalvar = async () => true;
  ctx.fatDetalheOperacao = fn => fn();
  ctx.fatDetalheCarregar = async () => {};
  ctx.fatEnvioCarregar = async () => {};
  ctx.fatDetalheStatus = msg => statuses.push(msg);
  ctx.fatMostrarAgendamento = msg => popups.push(msg);
  vm.runInContext('let _fatDetalheId=1, _fatRateioSnapshot=null;', ctx);
  vm.runInContext(script, ctx);
  ctx.fatEnviarProcesso = async () => ({ processando_inter: true, mensagem: 'Agendado' });
  await ctx.fatDetalheEnviar();
  assert.deepEqual(popups, ['Agendado']);
  assert.deepEqual(statuses, []);
  ctx.fatEnviarProcesso = async () => ({ erro: 'Falha ao enviar' });
  await ctx.fatDetalheEnviar();
  assert.deepEqual(statuses, ['Falha ao enviar']);
  assert.deepEqual(popups, ['Agendado']);
  assert.equal(button.disabled, false);
});

test('billing detail opens in the same window and protects unsaved edits', async () => {
  const { ctx } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatDetalheId='), html.indexOf('async function fatDetalheAnexar('));
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) {
      const classes = new Set();
      nodes.set(id, {
        value: '', style: {}, textContent: '', files: [], focus() {}, hidden: false,
        classList: { add: x => classes.add(x), remove: x => classes.delete(x), contains: x => classes.has(x) },
      });
    }
    return nodes.get(id);
  };
  let promptCount = 0, allowClose = false;
  ctx.document.getElementById = get;
  ctx.document.querySelectorAll = () => [];
  ctx.document.activeElement = { focus() {} };
  ctx.URL = URL;
  ctx.window = { location: { href: 'https://example.test/' }, history: { replaceState() {} } };
  ctx.confirm = () => { promptCount++; return allowClose; };
  ctx.fatEnvioAgendar = () => {};
  ctx.api = async url => url === '/api/empresas' ? [] : ({
    item: { id: 7, cliente_nome: 'Cliente', valor: 100, status: 'pendente' },
  });
  vm.runInContext(script, ctx);
  const card = ctx.fatKanbanCard({ id: 7, status: 'pendente' });
  assert.match(card, /fatDetalheAbrir\(7\)/);
  await ctx.fatDetalheAbrir(7);
  assert.equal(get('pg-faturamento-envio-detalhe').classList.contains('on'), true);
  assert.equal(get('fat-detalhe-conteudo').hidden, false);
  assert.equal(get('fat-det-nome').value, 'Cliente');
  get('fat-det-nome').value = 'Alterado';
  assert.equal(ctx.fatDetalheFechar(), false);
  assert.equal(promptCount, 1);
  let resolveSave;
  ctx.api = () => new Promise(resolve => { resolveSave = resolve; });
  const saving = ctx.fatDetalheSalvar();
  assert.equal(get('fat-detalhe-fechar').disabled, true);
  assert.equal(ctx.fatDetalheFechar(), false);
  resolveSave({ ok: true });
  assert.equal(await saving, true);
  assert.equal(get('fat-detalhe-fechar').disabled, false);
  get('fat-det-nome').value = 'Alterado novamente';
  allowClose = true;
  assert.equal(ctx.fatDetalheFechar(), true);
  assert.equal(get('pg-faturamento-envio-detalhe').classList.contains('on'), false);
});

test('closing a loading billing modal ignores its late response', async () => {
  const { ctx } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatDetalheId='), html.indexOf('async function fatDetalheAnexar('));
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) {
      const classes = new Set();
      nodes.set(id, {
        value: '', style: {}, textContent: '', files: [], focus() {}, hidden: false,
        classList: { add: x => classes.add(x), remove: x => classes.delete(x), contains: x => classes.has(x) },
      });
    }
    return nodes.get(id);
  };
  ctx.document.getElementById = get; ctx.document.querySelectorAll = () => [];
  ctx.document.activeElement = { focus() {} }; ctx.URL = URL;
  ctx.window = { location: { href: 'https://example.test/?faturamento_envio=1' }, history: { replaceState() {} } };
  ctx.confirm = () => true; ctx.fatEnvioAgendar = () => {};
  const requests = {};
  ctx.api = url => url === '/api/empresas' ? Promise.resolve([]) : new Promise(resolve => { requests[url] = resolve; });
  vm.runInContext(script, ctx);
  const first = ctx.fatDetalheAbrir(1);
  assert.equal(ctx.fatDetalheFechar(), true);
  const second = ctx.fatDetalheAbrir(2);
  requests['/api/cobranca/faturamento/2']({ item: { id: 2, cliente_nome: 'Segundo', status: 'pendente' } });
  await second;
  requests['/api/cobranca/faturamento/1']({ item: { id: 1, cliente_nome: 'Primeiro', status: 'pendente' } });
  await first;
  assert.equal(get('fat-det-nome').value, 'Segundo');
  assert.equal(vm.runInContext('_fatDetalheId', ctx), 2);
});

test('legacy billing links open the modal over the billing board', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const start = html.indexOf("document.addEventListener('DOMContentLoaded',async()=>{", html.indexOf('async function fatDetalheDiagnosticoInter'));
  const script = html.slice(start, html.indexOf('async function cobrancarProcessar()', start));
  const listeners = {}, calls = [];
  const ctx = vm.createContext({
    document: {
      addEventListener: (event, fn) => { listeners[event] = fn; },
      querySelector: () => ({}), getElementById: () => null,
    },
    window: { addEventListener() {} }, location: { search: '?faturamento_envio=12' },
    URLSearchParams, _appInitPromise: Promise.resolve(), setInterval() {},
    nav: page => calls.push(page), setSubAba: page => calls.push(page),
    fatDetalheAbrir: id => calls.push(id), fatEnvioAgendar() {},
  });
  vm.runInContext(script, ctx);
  await listeners.DOMContentLoaded();
  assert.deepEqual(calls, ['cobrancas', 'pg-cobrancas', 12]);
});

test('billing quick send shows the popup for scheduled jobs', async () => {
  const { ctx } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('async function fatEnvioEnviar('), html.indexOf('async function fatEnvioCancelar('));
  const popups = [], statuses = [];
  ctx.document.getElementById = () => null;
  ctx.fatEnvioCarregar = async () => {};
  ctx.fatEnvioStatus = msg => statuses.push(msg);
  ctx.fatMostrarAgendamento = msg => popups.push(msg);
  ctx.fatEnviarProcesso = async () => ({ processando_inter: true, mensagem: 'Agendado' });
  vm.runInContext(script, ctx);
  await ctx.fatEnvioEnviar(1);
  assert.deepEqual(popups, ['Agendado']);
  assert.deepEqual(statuses, []);
});

test('billing request is submitted once because retries run on the server', async () => {
  const { ctx } = setup();
  let calls = 0;
  ctx.api = async () => { calls++; return { processando_inter: true, envio_automatico: true }; };
  const result = await ctx.fatEnviarProcesso(1, {});
  assert.equal(calls, 1);
  assert.equal(result.envio_automatico, true);
});

test('contract form defaults WhatsApp off, restores the option and saves it', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _mcFiscalToken='), html.indexOf('async function excluirContrato('));
  const nodes = new Map();
  const getNode = id => {
    if (!nodes.has(id)) nodes.set(id, { value: '', checked: false, style: {}, classList: { add() {}, contains: () => false }, replaceChildren() {}, querySelectorAll() { return []; } });
    return nodes.get(id);
  };
  let saved;
  const ctx = vm.createContext({
    document: { getElementById: getNode },
    todos: [{ id: 1, nome: 'Cliente' }],
    api: async (url, method, data) => {
      if (method) { saved = data; return { ok: true }; }
      if (url.includes('/servicos-fiscais')) return { empresa_configurada: true, servicos: [] };
      return { id: 2, cliente_id: 1, whatsapp_faturamento: true, servicos_fiscais_ids: [] };
    },
    toggleTipoVencimento() {}, calcVencimentoContrato() {}, setModalClean() {},
    numBR: () => 0, showSt() {}, closeModal() {}, renderCli() {}, renderContratosCli() {}, rmMostrarAviso() {},
  });
  vm.runInContext(script, ctx);
  ctx.openModalContrato(1);
  assert.equal(getNode('mct-whatsapp-fat').checked, false);
  ctx.openModalContrato(1, 2);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(getNode('mct-whatsapp-fat').checked, true);
  getNode('mct-whatsapp-fat').checked = false;
  await ctx.salvarContratoCliente();
  assert.equal(saved.whatsapp_faturamento, false);
  ctx.openModalContrato(1);
  assert.equal(getNode('mct-whatsapp-fat').checked, false);
});

test('billing detail loads and saves the WhatsApp override independently of the contract', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatDetalheId='), html.indexOf('async function fatDetalheAnexar('));
  const nodes = new Map();
  const getNode = id => {
    if (!nodes.has(id)) nodes.set(id, { value: '', style: {}, textContent: '' });
    return nodes.get(id);
  };
  let override = null;
  const ctx = vm.createContext({
    document: { getElementById: getNode, querySelectorAll: () => [] },
    fatEnvioEsc: value => value,
    api: async url => url === '/api/empresas' ? [] : ({
      item: { id: 1, whatsapp_faturamento: override, status: 'pendente' },
    }),
  });
  vm.runInContext(script, ctx);
  for (const [value, selected] of [[null, 'contrato'], [true, 'sim'], [false, 'nao']]) {
    override = value;
    await ctx.fatDetalheCarregar(1);
    assert.equal(getNode('fat-det-whatsapp').value, selected);
    assert.equal(ctx.fatDetalheDados().whatsapp_faturamento, value);
  }
});

test('API helpers never expose gateway HTML or invalid JSON', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('async function api(url'), html.indexOf('function certInfoHtml('));
  const ctx = vm.createContext({ fetch: null });
  vm.runInContext(script, ctx);
  for (const contentType of ['text/html', 'application/json']) {
    ctx.fetch = async () => ({
      status: 502, ok: false,
      headers: { get: () => contentType },
      json: async () => { throw new Error('<!DOCTYPE html> private gateway'); },
      text: async () => '<!DOCTYPE html> private gateway',
    });

    for (const result of [await ctx.api('/api/test'), await ctx.apiForm('/api/test', {})]) {
      assert.match(result.erro, /HTTP 502/);
      assert.doesNotMatch(result.erro, /html|private gateway/i);
    }
  }
});

test('avulso finds registered companies by CNPJ and name without stale results', async () => {
      const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
      const script = html.slice(html.indexOf('let _fatAvulsoTimer='), html.indexOf('async function fatEnvioEnviar('));
      const nodes = {};
      const get = id => nodes[id] ||= { value: '', innerHTML: '', textContent: '' };
      let timer;
      const empresa = { id: 8, nome: 'Empresa Exemplo', razao: 'Exemplo LTDA', cnpj: '39.416.796/0001-01', email: 'contato@example.com' };
      const ctx = vm.createContext({
        document: { getElementById: get }, setTimeout: fn => { timer = fn; return 1; }, clearTimeout() {},
        fmtDoc: v => v, fatEnvioEsc: v => v, api: async url => url === '/api/empresas' ? [empresa] : [],
      });
      vm.runInContext(script, ctx);
      get('fat-avulso-cnpj').value = '39416796000101';
      ctx.fatAvulsoBuscar('cnpj'); await timer();
      assert.equal(get('fat-avulso-nome').value, 'Empresa Exemplo');
      assert.equal(get('fat-avulso-email').value, 'contato@example.com');
      get('fat-avulso-nome').value = 'exemplo';
      ctx.fatAvulsoBuscar('nome'); await timer();
      assert.match(get('fat-avulso-sugestoes').innerHTML, /Empresa Exemplo/);
      get('fat-avulso-nome').value = 'outro';
      ctx.fatAvulsoBuscar('nome');
      const old = timer;
      get('fat-avulso-nome').value = '';
      ctx.fatAvulsoBuscar('nome');
      await old();
      assert.equal(get('fat-avulso-sugestoes').innerHTML, '');
    });

    test('client CNPJ lookup falls back from placeholder and unlocks button on errors', async () => {
      const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
      const script = html.slice(html.indexOf('let _clienteCnpjLookupId='), html.indexOf('async function buscarCEP(){'));
      const nodes = {};
      const get = id => nodes[id] ||= { value: '', style: {}, textContent: '', disabled: false };
      const ctx = vm.createContext({
        document: { getElementById: get }, alert() {}, maskTelefone() {},
        api: async () => ({ nome: 'Selecione...', razao: 'Empresa Exemplo LTDA' }),
      });
      vm.runInContext(script, ctx);
      get('mc').value = '39416796000101';
      await ctx.buscarCNPJ();
      assert.equal(get('mn').value, 'Empresa Exemplo LTDA');
      ctx.api = async () => ({ erro: 'Consulta indisponível' });
      await ctx.buscarCNPJ();
      assert.equal(get('btn-bcnpj').disabled, false);
      assert.equal(get('cnpj-st').textContent, 'Consulta indisponível');
    });

test('avulso submits all service types and prevents duplicate creation', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _fatAvulsoTimer='), html.indexOf('async function fatEnvioEnviar('));
  const rows = [
    { querySelector: key => key === 'select' ? { value: 'Limpeza' } : { value: '70.50' } },
    { querySelector: key => key === 'select' ? { value: 'Jardinagem' } : { value: '29.50' } },
  ];
  const nodes = {};
  const get = id => nodes[id] ||= { value: '', innerHTML: '', textContent: '', disabled: false };
  get('fat-avulso-nome').value = 'Cliente';
  get('fat-avulso-cnpj').value = '12345678000195';
  get('fat-avulso-desc').value = 'Descrição detalhada';
  let resolve, payload, calls = 0;
  const ctx = vm.createContext({
    document: { getElementById: get, querySelectorAll: () => rows },
    Date, setTimeout, clearTimeout, fmtDoc: v => v, fatEnvioEsc: v => v,
    api: (url, method, data) => { calls++; payload = data; return new Promise(r => { resolve = r; }); },
  });
  vm.runInContext(script, ctx);
  const first = ctx.fatEnvioCriarAvulso();
  await ctx.fatEnvioCriarAvulso();
  assert.equal(calls, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(payload.servicos)), [
    { desc: 'Limpeza', valor: 70.5 }, { desc: 'Jardinagem', valor: 29.5 },
  ]);
  assert.equal(payload.descricao_servico, 'Descrição detalhada');
  resolve({ erro: 'Erro simulado' });
  await first;
  assert.equal(get('fat-avulso-criar').disabled, false);
});
