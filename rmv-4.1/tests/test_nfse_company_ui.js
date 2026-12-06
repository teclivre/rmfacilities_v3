const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('function nfsePreencherEmpresa('), html.indexOf('function openModalEmp('));
  const nodes = {};
  const document = { getElementById(id) { return nodes[id] ||= { value: '', textContent: '', checked: false, disabled: false, files: [] }; } };
  class FormData {
    constructor() { this.values = {}; }
    append(key, value) { this.values[key] = value; }
  }
  const ctx = vm.createContext({ document, FormData, Date, JSON });
  vm.runInContext(script, ctx);
  nodes.eid = { value: '7' };
  return { ctx, nodes };
}

test('company fiscal settings load and credentials are not redisplayed', async () => {
  const { ctx, nodes } = setup();
  ctx.api = async () => ({
    ambiente: 'producao', serie: '900', ultimo_numero: 12, cnaes_secundarios: ['8122200'],
    certificado_configurado: true, certificado_validade: '2000-01-01T00:00:00Z',
  });
  await ctx.nfseCarregarEmpresa(7);
  assert.equal(nodes['enfse-ambiente'].value, 'producao');
  assert.equal(nodes['enfse-serie'].value, '900');
  assert.match(nodes['enfse-numero-info'].textContent, /12/);
  assert.match(nodes['enfse-cert-info'].textContent, /vencido/);
  assert.equal(nodes['enfse-senha'].value, '');
  assert.equal(nodes['enfse-salvar'].disabled, false);
});

test('loading error does not permit overwriting saved fiscal data', async () => {
  const { ctx, nodes } = setup();
  ctx.api = async () => ({ erro: 'Falha ao carregar' });
  await ctx.nfseCarregarEmpresa(7);
  assert.equal(nodes['enfse-salvar'].disabled, true);
  assert.equal(nodes['enfse-status'].textContent, 'Falha ao carregar');
});

test('save sends company configuration and only newly selected certificate', async () => {
  const { ctx, nodes } = setup();
  ctx.nfsePreencherEmpresa();
  nodes['enfse-cnaes'].value = '8122200, 8129000';
  nodes['enfse-auto'].checked = true;
  nodes['enfse-cert'].files = [{ name: 'cert.pfx' }];
  nodes['enfse-senha'].value = 'senha';
  let sent;
  ctx.apiForm = async (url, form) => {
    sent = { url, form };
    return { ambiente: 'homologacao', serie: '1', cnaes_secundarios: [] };
  };
  await ctx.salvarNfseEmpresa();
  assert.equal(sent.url, '/api/empresas/7/nfse');
  assert.deepEqual(JSON.parse(sent.form.values.dados).cnaes_secundarios, ['8122200', '8129000']);
  assert.equal(JSON.parse(sent.form.values.dados).emissao_automatica, true);
  assert.equal(sent.form.values.certificado_senha, 'senha');
  assert.equal(nodes['enfse-senha'].value, '');
});

test('DPS consultation uses the saved company and describes an ambiguous 404', async () => {
  const { ctx, nodes } = setup();
  nodes['enfse-consulta-numero'] = { value: '42' };
  let sent;
  ctx.api = async (url, method, data) => {
    sent = { url, method, numero: data.numero };
    return { situacao: 'http_404' };
  };
  await ctx.consultarDpsEmpresa();
  assert.deepEqual(sent, { url: '/api/empresas/7/nfse/consultar-dps', method: 'POST', numero: '42' });
  assert.match(nodes['enfse-consulta-status'].textContent, /não comprova a habilitação/);
  assert.equal(nodes['enfse-consultar'].disabled, false);
});
