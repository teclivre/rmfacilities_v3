const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
const script = html.slice(html.indexOf('const FP_STATE = {'), html.indexOf('// ── Gráfico evolução mensal'));

function setup() {
  const nodes = {};
  const get = id => nodes[id] ||= {
    value: '', textContent: '', innerHTML: '', outerHTML: '', style: {}, disabled: false,
    classList: { toggle() {} }, focus() { this.focused = true; },
  };
  const sortables = [];
  function Sortable(element, options) {
    this.element = element;
    this.options = options;
    this.destroy = () => {};
    sortables.push(this);
  }
  const messages = [];
  const ctx = vm.createContext({
    document: { getElementById: get, body: { appendChild() {} } }, URLSearchParams, Sortable, console,
    rmMostrarAviso: message => messages.push(message),
    api: async () => { throw new Error('unexpected request'); },
  });
  vm.runInContext(script, ctx);
  ctx.employee = { id: 1, nome: 'Ana Teste', re: 299, cargo: 'Auxiliar', posto_operacional: 'Posto A' };
  ctx.initial = { id: 10, nome: 'Folha', status: 'rascunho', competencia: '2026-12', itens: [] };
  vm.runInContext('FP_STATE.folhaSelecionada=initial; FP_STATE.folhas=[initial]; FP_STATE.disponiveis=[employee]; _fpSelecaoDesejada=10;', ctx);
  return { ctx, nodes, get, sortables, messages };
}

function deferred() {
  let resolve;
  const promise = new Promise(r => { resolve = r; });
  return { promise, resolve };
}

function folha(itens) {
  return { id: 10, nome: 'Folha', competencia: '2026-12', status: 'rascunho',
    qtd_funcionarios: itens.length, total_valor: itens.reduce((s, i) => s + i.total_pagar, 0), itens };
}

function item(id, nome, re = 299) {
  return { id: id + 100, funcionario_id: id, nome, re, cargo: 'Auxiliar', posto_operacional: 'Posto A',
    salario_base: 1000, total_adicional: 50, total_desconto: 20, total_pagar: 1030 };
}

test('new payroll uses a real modal and prevents duplicate saves', async () => {
  assert.match(html, /id="fp-mod-folha" class="rm-modal-overlay"/);
  assert.match(html, /role="dialog" aria-modal="true" aria-labelledby="fp-mod-folha-titulo"/);
  const { ctx, get } = setup();
  get('fp-comp').value = '2026-12';
  ctx.fpNovaFolha();
  assert.equal(get('fp-mod-folha').style.display, 'flex');
  assert.equal(get('fp-mod-folha-nome').focused, true);
  get('fp-mod-folha-nome').value = 'Folha teste';
  const request = deferred();
  let posts = 0;
  ctx.api = (url, method) => {
    if (method === 'POST') { posts++; return request.promise; }
    return Promise.resolve([]);
  };
  vm.runInContext('fpCarregarFolhas=async()=>{}; fpSelecionarFolha=async()=>{};', ctx);
  const first = ctx.fpSalvarFolha();
  await ctx.fpSalvarFolha();
  assert.equal(posts, 1);
  ctx.fpFecharModalFolha();
  assert.equal(get('fp-mod-folha').style.display, 'flex');
  request.resolve({ id: 1 });
  await first;
  assert.equal(get('fp-mod-folha').style.display, 'none');
  assert.equal(get('fp-mod-folha-salvar').disabled, false);
});

test('saving a payroll for another company updates the active filter', async () => {
  const { ctx, get } = setup();
  get('fp-comp').value = '2026-12';
  get('fp-empresa').value = '1';
  ctx.fpNovaFolha();
  get('fp-mod-folha-nome').value = 'Folha teste';
  get('fp-mod-folha-empresa').value = '2';
  ctx.api = async () => ({ id: 11 });
  vm.runInContext('fpCarregarFolhas=async()=>{}; fpSelecionarFolha=async()=>{};', ctx);
  await ctx.fpSalvarFolha();
  assert.equal(get('fp-empresa').value, '2');
});

test('click adds a pending row immediately and renders confirmed values without refresh', async () => {
  const { ctx, get } = setup();
  get('fp-filtro-nome').value = 'filtro anterior';
  get('fp-filtro-posto').value = 'outro posto';
  const request = deferred();
  ctx.api = (url, method) => method === 'POST' ? request.promise : Promise.resolve([]);
  const adding = ctx.fpAdicionarFuncionarios([1]);
  assert.match(get('fp-tb-itens').innerHTML, /Ana Teste/);
  assert.match(get('fp-tb-itens').innerHTML, /Adicionando à folha/);
  assert.equal(get('fp-filtro-nome').value, '');
  assert.equal(get('fp-filtro-posto').value, '');
  request.resolve({ adicionados: 1, folha: folha([item(1, 'Ana Teste')]) });
  await adding;
  assert.match(get('fp-tb-itens').innerHTML, /Ana Teste/);
  assert.doesNotMatch(get('fp-tb-itens').innerHTML, /Adicionando à folha/);
  assert.equal(get('fp-resumo-qtd').textContent, 1);
  assert.match(get('fp-resumo-total').textContent, /1\.030,00/);
});

test('dropping uses the same inclusion and a failed request removes the pending row', async () => {
  const { ctx, get, sortables, messages } = setup();
  const request = deferred();
  ctx.api = (url, method) => method === 'POST' ? request.promise : Promise.resolve([ctx.employee]);
  ctx.fpSetupDropZone(true);
  const drop = sortables.at(-1);
  assert.equal(drop.options.draggable, '.fp-disp-item');
  let removed = false;
  const adding = drop.options.onAdd({ item: { dataset: { funcId: '1' }, parentNode: { removeChild() { removed = true; } } } });
  assert.equal(removed, true);
  assert.match(get('fp-tb-itens').innerHTML, /Adicionando à folha/);
  request.resolve({ erro: 'Folha fechada' });
  await adding;
  assert.doesNotMatch(get('fp-tb-itens').innerHTML, /Adicionando à folha/);
  assert.equal(messages.at(-1), 'Folha fechada');
  assert.match(get('fp-lista-disponiveis').innerHTML, /Ana Teste/);
});

test('multiple additions are serialized and a duplicate click does not create another request', async () => {
  const { ctx, get } = setup();
  ctx.employee2 = { id: 2, nome: 'Bia Teste', re: 300, cargo: 'Auxiliar', posto_operacional: 'Posto A' };
  vm.runInContext('FP_STATE.disponiveis.push(employee2)', ctx);
  const requests = [];
  ctx.api = (url, method) => {
    if (method !== 'POST') return Promise.resolve([]);
    const request = deferred(); requests.push(request); return request.promise;
  };
  const a = ctx.fpAdicionarFuncionarios([1]);
  const duplicate = ctx.fpAdicionarFuncionarios([1]);
  const b = ctx.fpAdicionarFuncionarios([2]);
  await Promise.resolve();
  assert.equal(requests.length, 1);
  assert.match(get('fp-tb-itens').innerHTML, /Ana Teste/);
  assert.match(get('fp-tb-itens').innerHTML, /Bia Teste/);
  requests[0].resolve({ adicionados: 1, folha: folha([item(1, 'Ana Teste')]) });
  await a;
  await duplicate;
  await Promise.resolve();
  assert.equal(requests.length, 2);
  requests[1].resolve({ adicionados: 1, folha: folha([item(1, 'Ana Teste'), item(2, 'Bia Teste', 300)]) });
  await b;
  assert.equal(get('fp-resumo-qtd').textContent, 2);
  assert.match(get('fp-tb-itens').innerHTML, /Ana Teste/);
  assert.match(get('fp-tb-itens').innerHTML, /Bia Teste/);
});

test('late response does not replace a different selected payroll', async () => {
  const { ctx } = setup();
  const request = deferred();
  ctx.api = (url, method) => method === 'POST' ? request.promise : Promise.resolve([]);
  const adding = ctx.fpAdicionarFuncionarios([1]);
  vm.runInContext("FP_STATE.folhaSelecionada={id:20,nome:'Outra',status:'rascunho',itens:[]}; _fpSelecaoDesejada=20;", ctx);
  request.resolve({ adicionados: 1, folha: folha([item(1, 'Ana Teste')]) });
  await adding;
  assert.equal(vm.runInContext('FP_STATE.folhaSelecionada.id', ctx), 20);
});

test('numeric RE can be filtered in payroll and available employee lists', () => {
  const { ctx, get } = setup();
  ctx.payroll = folha([item(1, 'Ana Teste')]);
  vm.runInContext('FP_STATE.folhaSelecionada=payroll', ctx);
  get('fp-filtro-nome').value = '299';
  ctx.fpFiltrarItens();
  assert.match(get('fp-tb-itens').innerHTML, /Ana Teste/);
  get('fp-busca-func').value = '299';
  ctx.fpFiltrarDisponiveis();
  assert.match(get('fp-lista-disponiveis').innerHTML, /Ana Teste/);
  get('fp-busca-func').value = 'sem resultado';
  ctx.fpFiltrarDisponiveis();
  assert.match(get('fp-lista-disponiveis').innerHTML, /Nenhum funcionário disponível/);
});

test('available employee cards and sortable drag handlers prevent accidental text selection', () => {
  const { ctx, get, sortables } = setup();
  ctx.fpRenderDisponiveis();
  const htmlDisp = get('fp-lista-disponiveis').innerHTML;
  assert.match(htmlDisp, /user-select:\s*none/);
  assert.match(htmlDisp, /-webkit-user-select:\s*none/);

  const dispSortable = sortables.find(s => s.options?.group?.pull === 'clone');
  assert.ok(dispSortable, 'Sortable da lista de disponíveis deve ser instanciado');
  assert.equal(typeof dispSortable.options.onChoose, 'function');
  assert.equal(typeof dispSortable.options.onStart, 'function');
  assert.equal(typeof dispSortable.options.onEnd, 'function');
});

