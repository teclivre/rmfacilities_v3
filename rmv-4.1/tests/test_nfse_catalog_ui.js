const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('service catalog loads and saves fiscal parameters for the selected company', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../templates/app.html'), 'utf8');
  const code = html.slice(html.indexOf('let _nfservItens='), html.indexOf('function nfseSerieAlterada('));
  const nodes = {
    eid: { value: '7' },
    'nfserv-selecao': { value: '', replaceChildren() { this.options = []; this.value = ''; }, add(option) { this.options.push(option); } },
  };
  const document = { getElementById(id) { return nodes[id] ||= { value: '', checked: false, disabled: false, textContent: '' }; } };
  const calls = [];
  const ctx = vm.createContext({
    document, Option: function (text, value) { this.text = text; this.value = value; },
    api: async (url, method, data) => {
      calls.push({ url, method, data });
      if (method) return { id: 3 };
      return [{ id: 3, codigo: 'LIM', descricao: 'Limpeza', ativo: true,
        tributacao_nacional: '071001', exigibilidade: 'exigivel', iss_responsavel: 'tomador' }];
    },
  });
  vm.runInContext(code, ctx);
  await ctx.nfservRecarregar('3');
  assert.equal(nodes['nfserv-salvar'].disabled, false);
  assert.equal(nodes['nfserv-codigo'].value, 'LIM');
  nodes['nfserv-iss_aliquota'].value = '2';
  nodes['nfserv-inss_retido'].checked = true;
  await ctx.nfservSalvar();
  assert.equal(calls[1].url, '/api/empresas/7/servicos-fiscais/3');
  assert.equal(calls[1].method, 'PUT');
  assert.equal(calls[1].data.iss_aliquota, '2');
  assert.equal(calls[1].data.inss_retido, true);
});
