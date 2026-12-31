# ESCOPO_MAPA — Clientes e Contratos (CRUD / Modais)
- Branch: alfa
- Template principal (monolito): rmv-4.1/templates/app.html
  - Clientes: openModal('novo') [linhas 1079, 1206], salvarCliente() [4429]
  - Contratos: openModalContrato(null,null) [1227], Editar [7332], fatEnvioEditarContrato [20136], modal [4438, 4514-4516, 7770, 7800, 7858, 7890]
- Rotas Flask em rmv-4.1/app.py:
  - Clientes: /api/clientes (GET/POST 17374/17401), /api/clientes/<id> (PUT/DELETE 17420/17507), /api/clientes/buscar-cnpj/<cnpj> (16363)
  - Contratos: /api/contratos (GET 17602), /api/clientes/<cid>/contratos (POST 17616), /api/contratos/<id> (GET/PUT/DELETE 17639/17654/17682)
- Ignorar nas buscas: rmv-4.1/templates/app.html.bak, rmv-4.1/templates/app_3.html
- Proibido: .env, instance/*.db*, instance/backups/*, *.bak, script_temp.py, node_modules, git push fora da janela 03:17.
