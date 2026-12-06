const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup(api) {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _mcFiscalToken='), html.indexOf('async function excluirContrato('));
  const nodes = new Map(), avisos = [];
  function element() {
    return {
      value: '', checked: false, disabled: false, style: {}, textContent: '', children: [],
      classList: { add() {}, contains() { return false; } },
      append(...items) { this.children.push(...items); },
      addEventListener(name, fn) { this['on'+name] = fn; },
      replaceChildren() { this.children = []; },
      querySelectorAll() { return this.children.flatMap(row => row.children.flatMap(label => label.children.filter(c => c.type === 'checkbox' && c.checked))); },
    };
  }
  const getNode = id => {
    if (!nodes.has(id)) nodes.set(id, element());
    return nodes.get(id);
  };
  const ctx = vm.createContext({
    document: { getElementById: getNode, createElement: element },
    todos: [{ id: 1, nome: 'Cliente A' }, { id: 2, nome: 'Cliente B' }],
    api, rmMostrarAviso: msg => avisos.push(msg), _modalDirty: {},
    toggleTipoVencimento() {}, calcVencimentoContrato() {}, setModalClean() {},
    numBR: () => 0, showSt() {}, closeModal() {}, renderCli() {}, renderContratosCli() {},
  });
  vm.runInContext(script, ctx);
  return { ctx, getNode, avisos };
}
const tick = () => new Promise(resolve => setImmediate(resolve));

test('new contract lists and saves multiple services from selected client', async () => {
  let saved;
  const { ctx, getNode } = setup(async (url, method, data) => {
    if (method) { saved = { url, data }; return { id: 10 }; }
    return { empresa_configurada: true, servicos: [
      { id: 7, codigo: 'LIMP', descricao: 'Limpeza', ativo: true, valor_unitario: '90.00' },
      { id: 8, codigo: 'JARD', descricao: 'Jardinagem', ativo: true, valor_unitario: '10.00' },
    ] };
  });
  ctx.openModalContrato(1);
  await tick();
  const labels = getNode('mc-servicos-fiscais').children;
  assert.equal(labels.length, 2);
  assert.equal(labels[0].children[0].children[1].textContent, 'LIMP — Limpeza');
  labels.forEach(row => row.children[0].children[0].checked = true);
  labels[0].children[0].children[0].onchange();
  labels[0].children[1].children[0].value = '100.25';
  assert.equal(ctx._modalDirty.contrato, true);
  await ctx.salvarContratoCliente();
  assert.equal(saved.url, '/api/clientes/1/contratos');
  assert.deepEqual(Array.from(saved.data.servicos_fiscais_ids), [7, 8]);
  assert.deepEqual(JSON.parse(JSON.stringify(saved.data.servicos_fiscais_valores)), [
    { id: 7, valor: '100.25' }, { id: 8, valor: '10.00' },
  ]);
});

test('failed reload retains selections and blocks save until recovered', async () => {
  let calls = 0, saved = false;
  const { ctx, getNode, avisos } = setup(async (url, method) => {
    if (method) { saved = true; return { id: 10 }; }
    calls++;
    if (calls === 2) return { erro: 'Erro de conexão' };
    return { empresa_configurada: true, servicos: [{ id: 7, codigo: 'L', descricao: 'Limpeza', ativo: true }] };
  });
  ctx.openModalContrato(1);
  await tick();
  getNode('mc-servicos-fiscais').children[0].children[0].children[0].checked = true;
  getNode('mc-servicos-fiscais').children[0].children[1].children[0].value = '123.45';
  ctx.contratoRecarregarServicos();
  await tick();
  assert.equal(getNode('btn-salvar-contrato').disabled, true);
  await ctx.salvarContratoCliente();
  assert.equal(saved, false);
  assert.match(avisos[0], /Erro de conexão/);
  ctx.contratoRecarregarServicos();
  await tick();
  assert.equal(getNode('mc-servicos-fiscais').children[0].children[0].children[0].checked, true);
  assert.equal(getNode('mc-servicos-fiscais').children[0].children[1].children[0].value, '123.45');
  assert.equal(getNode('btn-salvar-contrato').disabled, false);
});

test('stale client response cannot overwrite the latest service list', async () => {
  let firstResolve;
  const { ctx, getNode } = setup(url => {
    if (url.includes('/1/servicos')) return new Promise(resolve => { firstResolve = resolve; });
    return Promise.resolve({ empresa_configurada: true, servicos: [{ id: 9, codigo: 'B', descricao: 'Serviço B', ativo: true }] });
  });
  ctx.openModalContrato(1);
  getNode('mc-cli-sel').value = '2';
  ctx.contratoClienteAlterado();
  await tick();
  firstResolve({ empresa_configurada: true, servicos: [{ id: 7, codigo: 'A', descricao: 'Serviço A', ativo: true }] });
  await tick();
  assert.equal(getNode('mc-servicos-fiscais').children[0].children[0].children[1].textContent, 'B — Serviço B');
});

test('editing retains inactive linked services and prevents changing client', async () => {
  const { ctx, getNode } = setup(async url => {
    if (url === '/api/contratos/42') return { id: 42, cliente_id: 1, servicos_fiscais_ids: [7] };
    return { empresa_configurada: true, servicos: [{ id: 7, codigo: 'L', descricao: 'Limpeza', ativo: false }] };
  });
  ctx.openModalContrato(1, 42);
  await tick();
  assert.equal(getNode('mc-cli-sel').disabled, true);
  const label = getNode('mc-servicos-fiscais').children[0];
  assert.equal(label.children[0].children[0].checked, true);
  assert.match(label.children[0].children[1].textContent, /inativo/);
});
