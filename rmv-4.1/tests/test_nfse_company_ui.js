const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('function nfseSerieAlterada('), html.indexOf('function openModalEmp('));
  const nodes = {};
  const document = { getElementById(id) { return nodes[id] ||= { value: '', textContent: '', checked: false, disabled: false, files: [] }; } };
  class FormData {
    constructor() { this.values = {}; }
    append(key, value) { this.values[key] = value; }
  }
  const avisos = [];
  const ctx = vm.createContext({ document, FormData, Date, JSON, rmMostrarAviso: msg => avisos.push(msg) });
  vm.runInContext(script, ctx);
  nodes.eid = { value: '7' };
  return { ctx, nodes, avisos };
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
  const { ctx, nodes, avisos } = setup();
  ctx.api = async () => ({ erro: 'Falha ao carregar' });
  await ctx.nfseCarregarEmpresa(7);
  assert.equal(nodes['enfse-salvar'].disabled, true);
  assert.equal(nodes['enfse-status'].textContent, 'Falha ao carregar');
  assert.deepEqual(avisos, ['Falha ao carregar']);
});

test('save sends company configuration and only newly selected certificate', async () => {
  const { ctx, nodes } = setup();
  ctx.nfsePreencherEmpresa();
  nodes['enfse-cnaes'].value = '8122200, 8129000';
  nodes['enfse-auto'].checked = true;
  nodes['enfse-secret-key'].value = 'nova-chave-segura-com-mais-de-32-caracteres';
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
  assert.equal(JSON.parse(sent.form.values.dados).secret_key, 'nova-chave-segura-com-mais-de-32-caracteres');
  assert.equal(sent.form.values.certificado_senha, 'senha');
  assert.equal(nodes['enfse-senha'].value, '');
});

test('DPS consultation uses the saved company and describes an ambiguous 404', async () => {
  const { ctx, nodes, avisos } = setup();
  nodes['enfse-consulta-numero'] = { value: '42' };
  let sent;
  ctx.api = async (url, method, data) => {
    sent = { url, method, numero: data.numero };
    return { situacao: 'http_404' };
  };
  await ctx.consultarDpsEmpresa();
  assert.deepEqual(sent, { url: '/api/empresas/7/nfse/consultar-dps', method: 'POST', numero: '42' });
  assert.match(nodes['enfse-consulta-status'].textContent, /não comprova a habilitação/);
  assert.equal(avisos[0], nodes['enfse-consulta-status'].textContent);
  assert.equal(nodes['enfse-consultar'].disabled, false);
});

test('a found DPS greater than the saved counter shows a warning without changing it', async () => {
  const { ctx, nodes, avisos } = setup();
  ctx.nfsePreencherEmpresa({ ultimo_numero: 0 });
  nodes['enfse-consulta-numero'] = { value: '21' };
  ctx.api = async () => ({ situacao: 'encontrada', ultimo_numero_sistema: '0' });
  await ctx.consultarDpsEmpresa();
  assert.match(avisos[0], /maior que o último número registrado no sistema \(0\)/);
  assert.match(avisos[0], /não identifica automaticamente a última DPS/);
  assert.equal(nodes['enfse-numero'].value, '');
});

test('fiscal save errors appear in popup and remain visible', async () => {
  const { ctx, nodes, avisos } = setup();
  ctx.nfsePreencherEmpresa();
  ctx.apiForm = async () => ({ erro: 'A série da DPS deve conter até cinco dígitos.' });
  await ctx.salvarNfseEmpresa();
  assert.equal(avisos[0], 'A série da DPS deve conter até cinco dígitos.');
  assert.equal(nodes['enfse-status'].textContent, avisos[0]);
});

test('series from web issuer is warned and can be consulted separately', async () => {
  const { ctx, nodes, avisos } = setup();
  ctx.nfsePreencherEmpresa({ serie: '70000' });
  assert.match(avisos[0], /série 70000 é do emissor web/);
  assert.match(nodes['enfse-serie-info'].textContent, /entre 1 e 49999/);
  nodes['enfse-consulta-serie'] = { value: '70000' };
  nodes['enfse-consulta-numero'] = { value: '21' };
  let sent;
  ctx.api = async (url, method, data) => {
    sent = { serie: data.serie, numero: data.numero };
    return { situacao: 'encontrada' };
  };
  await ctx.consultarDpsEmpresa();
  assert.deepEqual(sent, { serie: '70000', numero: '21' });
  assert.equal(avisos.length, 1);
});
