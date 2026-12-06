const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup(api) {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const script = html.slice(html.indexOf('let _clienteCnpjLookupId='), html.indexOf('async function buscarCEP(){'));
  const nodes = {};
  const get = id => nodes[id] ||= { value: '', style: {}, textContent: '', disabled: false };
  const ctx = vm.createContext({
    document: { getElementById: get }, api, alert() {},
    maskTelefone() {}, maskCEP(el) { el.value = el.value.replace(/^(\d{5})(\d{3})$/, '$1-$2'); },
  });
  vm.runInContext(script, ctx);
  get('mc').value = '12345678000190';
  return { ctx, get };
}

test('fills local contact and full address, including fields without CEP', async () => {
  const { ctx, get } = setup(async url => {
    assert.equal(url, '/api/clientes/buscar-cnpj/12345678000190');
    return { origem: 'cliente', nome: 'Cliente', responsavel: 'Contato', email: 'c@example.com',
      telefone: '11999999999', logradouro: 'Rua A', numero: '23', complemento: 'Sala',
      bairro: 'Centro', cidade: 'Cidade', estado: 'SP' };
  });
  get('mcep').value = 'CEP existente';
  get('me').value = 'manual@example.com';
  await ctx.buscarCNPJ();
  assert.equal(get('mr').value, 'Contato');
  assert.equal(get('me').value, 'manual@example.com');
  assert.equal(get('mt').value, '11999999999');
  assert.equal(get('mend').value, 'Rua A');
  assert.equal(get('mnum-end').value, '23');
  assert.equal(get('mcidade').value, 'Cidade');
  assert.equal(get('mcep').value, 'CEP existente');
  assert.match(get('cnpj-st').textContent, /cadastro de cliente/);
});

test('does not overwrite values edited during lookup and reports duplicate errors', async () => {
  let resolve;
  const { ctx, get } = setup(() => new Promise(r => { resolve = r; }));
  const pending = ctx.buscarCNPJ();
  get('mend').value = 'Editado durante a busca';
  resolve({ nome: 'Empresa', logradouro: 'Rua antiga', cep: '12345678' });
  await pending;
  assert.equal(get('mend').value, 'Editado durante a busca');
  assert.equal(get('mcep').value, '12345-678');
  ctx.api = async () => ({ erro: 'Há mais de um cliente com este CNPJ.' });
  await ctx.buscarCNPJ();
  assert.match(get('cnpj-st').textContent, /mais de um cliente/);
  assert.equal(get('btn-bcnpj').disabled, false);
});

test('ignores a stale response after a different CNPJ search', async () => {
  let resolve;
  const { ctx, get } = setup(url => url.endsWith('12345678000190')
    ? new Promise(r => { resolve = r; })
    : Promise.resolve({ nome: 'Nova empresa', email: 'novo@example.com' }));
  const old = ctx.buscarCNPJ();
  get('mc').value = '12345678000199';
  await ctx.buscarCNPJ();
  resolve({ nome: 'Empresa antiga', email: 'antigo@example.com' });
  await old;
  assert.equal(get('mn').value, 'Nova empresa');
  assert.equal(get('me').value, 'novo@example.com');
  assert.equal(get('btn-bcnpj').disabled, false);
});
