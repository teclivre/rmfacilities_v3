# ESCOPO_MAPA.md — Aplicativo do Colaborador e Operacao

- **Rotas principais:** /login, /recuperar-acesso, /funcionario, /ponto, /coletivo, /api/ponto/coletivo/marcar, /supervisor, /api/supervisor/*, /s/<codigo>
- **Templates ligados:** funcionario_app.html, ponto_kiosk.html, ponto_totem.html, coletivo_ponto.html, supervisor.html, assinatura.html, assinatura_validacao.html, doc_assinatura.html, doc_validacao.html, envelope_assinar.html, envelope_validar.html, codigo_conduta.html
- **Scripts/PWA ligados:** static/js/app-ponto.js, static/js/assinatura-common.js, static/js/rm-mobile.js, static/sw.js, static/manifest.webmanifest
- **Back-end/Testes ligados:** rmv-4.1/ponto_module.py, rmv-4.1/app.py (rotas do escopo), tests/test_coletivo_ponto.py, tests/test_ponto_escala.py, tests/test_app_access_whatsapp.py, tests/test_app_password_reset.py, tests/test_comunicado_app_push.py
- **Ignorar/Nunca editar:** *.bak, script_temp.py, instance/*.db*, instance/backups/*, .env*
