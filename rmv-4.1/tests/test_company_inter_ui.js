const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('opening company settings displays saved or missing certificate without reattaching it', () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const code = html.slice(html.indexOf('function interCertInfo('), html.indexOf('async function uploadCertEmpresa('));
  const elements = {};
  const document = { getElementById(id) {
    if (id.startsWith('enfse-')) return null;
    return elements[id] ||= { value: '', style: {}, classList: { add() {} } };
  }};
  const company = { id: 7, inter_cert_configurado: true, inter_cert_disponivel: true };
  const context = vm.createContext({
    document, emps: [company], setModalClean() {}, setTimeout() {},
    certInfoHtml() { return ''; }, maskCNPJ() {}, maskTelefone() {}, maskCEP() {},
  });
  vm.runInContext(code, context);
  context.openModalEmp('editar', 7);
  assert.equal(elements['einter-cert-file'].value, '');
  assert.equal(elements['einter-key-file'].value, '');
  assert.match(elements['einter-cert-info'].textContent, /salvo e disponível.*campos de arquivo ficam vazios/);
  company.inter_cert_disponivel = false;
  context.openModalEmp('editar', 7);
  assert.match(elements['einter-cert-info'].textContent, /arquivo não está disponível/);
  context.openModalEmp('novo');
  assert.match(elements['einter-cert-info'].textContent, /Nenhum certificado Inter salvo/);
});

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

test('diagnostic downloads the safe report even when authentication fails', async () => {
  const { context, elements } = setup(true);
  elements.eid.value = '7';
  const calls = [], messages = [], downloads = [];
  context.api = async (url, method) => {
    calls.push([url, method]);
    return { tipo: 'diagnostico_inter', autenticacao: { status: 'falhou' } };
  };
  context.Blob = class { constructor(data) { this.data = data; } };
  context.URL = { createObjectURL(blob) { downloads.push(blob); return 'blob:diagnostico'; }, revokeObjectURL() {} };
  context.setTimeout = fn => fn();
  context.document.body = { appendChild() {} };
  context.document.createElement = () => ({ click() {}, remove() {} });
  const button = { disabled: false };
  await context.baixarDiagnosticoInter('/api/empresas/7/inter/diagnostico', button, (text, ok) => messages.push([text, ok]));
  assert.deepEqual(calls, [['/api/empresas/7/inter/diagnostico', 'POST']]);
  assert.equal(downloads.length, 1);
  assert.match(downloads[0].data[0], /"status": "falhou"/);
  assert.match(messages.at(-1)[0], /autenticação falhou/);
  assert.equal(messages.at(-1)[1], false);
  assert.equal(button.disabled, false);
});
