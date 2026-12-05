const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup(owner) {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const code = html.slice(html.indexOf('async function salvarEmpresa(){'), html.indexOf('async function excluirEmp('));
  const elements = {};
  const ids = ['eid','enome','erazao','ecnpj','esite','econtato','econtato-email','econtato-tel',
    'elogo','etel','eemail','ecep','elogr','enum-end','ebairro','ecidade','estado','ecompl',
    'epix','ebanco','eagencia','econta','eboleto'];
  if (owner) ids.push('einter-ambiente','einter-client-id','einter-conta','einter-secret',
    'einter-cert-pass','einter-cert-sem-senha','einter-cert-file','einter-key-file','einter-status');
  for (const id of ids) elements[id] = { value: '', style: {}, files: [], checked: false };
  elements.enome.value = 'Empresa';
  const requests = [];
  let interResponse = { ok: true };
  const context = vm.createContext({
    document: { getElementById: id => elements[id] || null },
    FormData: class { append() {} },
    api: async (url, method) => { requests.push([url, method]); return { id: 7 }; },
    apiForm: async (url, form, method) => { requests.push([url, method]); return interResponse; },
    showSt() {}, closeModal() {}, loadEmps: async () => {}, renderEmps() {}, alert() {},
  });
  vm.runInContext(code, context);
  return { context, elements, requests, setInterResponse: value => { interResponse = value; } };
}

test('ordinary company edits do not call the owner-only Inter endpoint', async () => {
  const { context, elements, requests } = setup(false);
  elements.eid.value = '7';
  await context.salvarEmpresa();
  assert.deepEqual(requests, [['/api/empresas/7', 'PUT']]);
});

test('retry after invalid Inter credentials updates the already-created company', async () => {
  const { context, elements, requests, setInterResponse } = setup(true);
  setInterResponse({ erro: 'Certificado inválido' });
  await context.salvarEmpresa();
  assert.equal(elements.eid.value, 7);
  assert.match(elements['einter-status'].textContent, /Certificado inválido/);
  setInterResponse({ ok: true });
  await context.salvarEmpresa();
  assert.deepEqual(requests, [
    ['/api/empresas', 'POST'], ['/api/empresas/7/inter', 'POST'],
    ['/api/empresas/7', 'PUT'], ['/api/empresas/7/inter', 'POST'],
  ]);
});
