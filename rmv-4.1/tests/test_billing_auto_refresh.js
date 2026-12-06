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
  let nextTimer = 0;
  const ctx = vm.createContext({
    document: { visibilityState: 'visible', getElementById: id => nodes[id] || null },
    URLSearchParams, Date, Promise, Set, console,
    setTimeout: fn => { timers.set(++nextTimer, fn); return nextTimer; },
    clearTimeout: id => timers.delete(id),
    api: null,
  });
  vm.runInContext(script, ctx);
  vm.runInContext('_fatEnvioEmpresasCarregadas=true; fatKanbanRender=()=>{ renderCount++; };', ctx);
  ctx.renderCount = 0;
  return { ctx, nodes, card, events, timers };
}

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
  const { ctx, nodes, card, timers } = setup();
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
  assert.equal(nodes['fat-envio-atualizacao-status'].className, 'st er');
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

test('billing and detail errors are visible', () => {
  const { ctx } = setup();
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const detailStatus = html.slice(html.indexOf('function fatDetalheStatus('), html.indexOf('function fatDetalheAtualizarLiquido('));
  const nodes = {
    'fat-envio-status': {}, 'fat-detalhe-status': {}, 'fat-detalhe-status-acoes': {},
  };
  ctx.document.getElementById = id => nodes[id] || null;
  vm.runInContext(detailStatus, ctx);
  ctx.fatEnvioStatus('Falha');
  ctx.fatDetalheStatus('Falha');
  assert.equal(nodes['fat-envio-status'].className, 'st er');
  assert.equal(nodes['fat-detalhe-status'].className, 'st er');
  assert.equal(nodes['fat-detalhe-status-acoes'].className, 'st er');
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
  ctx.fatDetalheCarregar = async () => {};
  ctx.fatEnvioCarregar = async () => {};
  ctx.fatDetalheStatus = msg => statuses.push(msg);
  ctx.fatMostrarAgendamento = msg => popups.push(msg);
  vm.runInContext('let _fatDetalheId=1;', ctx);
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
  const script = html.slice(html.indexOf('function openModalContrato('), html.indexOf('async function excluirContrato('));
  const nodes = new Map();
  const getNode = id => {
    if (!nodes.has(id)) nodes.set(id, { value: '', checked: false, style: {}, classList: { add() {}, contains: () => false } });
    return nodes.get(id);
  };
  let saved;
  const ctx = vm.createContext({
    document: { getElementById: getNode },
    todos: [{ id: 1, nome: 'Cliente' }],
    api: async (url, method, data) => {
      if (method) { saved = data; return { ok: true }; }
      return { id: 2, cliente_id: 1, whatsapp_faturamento: true };
    },
    toggleTipoVencimento() {}, calcVencimentoContrato() {}, setModalClean() {},
    numBR: () => 0, showSt() {}, closeModal() {}, renderCli() {}, renderContratosCli() {},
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
