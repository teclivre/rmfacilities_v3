

package br.com.rmfacilities.funcionarioapp

import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import okhttp3.Authenticator
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException

class ApiClient(private val session: SessionManager) {
    private val gson = Gson()

    companion object {
        private const val MAX_DOWNLOAD_MB = 50
        private const val MAX_DOWNLOAD_BYTES = MAX_DOWNLOAD_MB * 1024 * 1024
        private const val REFRESH_MAX_ATTEMPTS = 2
        private const val REFRESH_RETRY_DELAY_MS = 500L
    }

    private fun buildHttpClient(withAuthenticator: Boolean = false): OkHttpClient {
        val builder = OkHttpClient.Builder()
            .connectTimeout(15, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(30, java.util.concurrent.TimeUnit.SECONDS)
            .writeTimeout(30, java.util.concurrent.TimeUnit.SECONDS)
        // Certificate Pinning — ativo quando BuildConfig.CERT_PIN está preenchido
        val pin = BuildConfig.CERT_PIN.trim()
        if (pin.isNotBlank()) {
            val hostname = java.net.URI(BuildConfig.DEFAULT_API_BASE_URL).host
            builder.certificatePinner(
                okhttp3.CertificatePinner.Builder()
                    .add(hostname, pin)
                    .build()
            )
        }
        if (withAuthenticator) {
            builder.authenticator(okhttp3.Authenticator { _, response ->
                authRetryRequest(response)
            })
        }
        return builder.build()
    }

    private val refreshHttp = buildHttpClient(withAuthenticator = false)
    private val refreshLock = Any()
    private val http = buildHttpClient(withAuthenticator = true)

    data class UltimoPagamentoResponse(
        val ok: Boolean = false,
        val valor_liquido: Double? = null,
        val total_adicional: Double? = null,
        val total_desconto: Double? = null,
        val total_pagar: Double? = null,
        val competencia: String? = null,
        val erro: String? = null
    )

    data class LancamentoItem(
        val tipo: String = "",
        val natureza: String = "adicional",
        val valor: Double = 0.0,
        val descricao: String = ""
    )

    data class PagamentoItem(
        val competencia: String = "",
        val valor_liquido: Double = 0.0,
        val total_adicional: Double = 0.0,
        val total_desconto: Double = 0.0,
        val total_pagar: Double = 0.0,
        val obs: String = "",
        val lancamentos: List<LancamentoItem> = emptyList()
    )

    data class HistoricoPagamentosResponse(
        val ok: Boolean = false,
        val historico: List<PagamentoItem> = emptyList()
    )

    data class BeneficioItem(
        val competencia: String = "",
        val total: Double = 0.0,
        val detalhes: String = "",
        val obs: String = ""
    )

    data class HistoricoBeneficiosResponse(
        val ok: Boolean = false,
        val historico: List<BeneficioItem> = emptyList()
    )

    fun ultimoPagamento(): UltimoPagamentoResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/ultimo-pagamento"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return UltimoPagamentoResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, UltimoPagamentoResponse::class.java)
            } catch (_: Exception) {
                UltimoPagamentoResponse(ok = false, erro = "Falha ao buscar pagamento.")
            }
        }
    }

    fun historicoPagamentos(): HistoricoPagamentosResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/historico-pagamentos"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return HistoricoPagamentosResponse(ok = false)
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, HistoricoPagamentosResponse::class.java)
            } catch (_: Exception) {
                HistoricoPagamentosResponse(ok = false)
            }
        }
    }

    fun historicoBeneficios(): HistoricoBeneficiosResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/historico-beneficios"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return HistoricoBeneficiosResponse(ok = false)
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, HistoricoBeneficiosResponse::class.java)
            } catch (_: Exception) {
                HistoricoBeneficiosResponse(ok = false)
            }
        }
    }

    private fun parseErro(raw: String, fallback: String): String {
        return try {
            val map = gson.fromJson(raw, Map::class.java)
            (map["erro"] as? String)?.takeIf { it.isNotBlank() } ?: fallback
        } catch (_: Exception) {
            fallback
        }
    }

    private fun handleUnauthorized(tokenUsed: String) {
        val currentToken = session.accessToken.trim()
        if (currentToken.isNotBlank() && currentToken != tokenUsed) return

        session.logout(sessionExpired = true)
    }

    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count++
            prior = prior.priorResponse
        }
        return count
    }

    private fun refreshWithToken(refreshToken: String): LoginResponse {
        val payload = gson.toJson(mapOf("refresh_token" to refreshToken))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/refresh"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Content-Type", "application/json")
            .build()

        for (attempt in 1..REFRESH_MAX_ATTEMPTS) {
            val (code, raw) = try {
                refreshHttp.newCall(req).execute().use { resp ->
                    resp.code to resp.body?.string().orEmpty()
                }
            } catch (e: IOException) {
                if (attempt >= REFRESH_MAX_ATTEMPTS) throw e
                pauseBeforeRefreshRetry()
                continue
            }

            if (code !in 200..299) {
                val erro = parseErro(raw, "Não foi possível renovar a sessão.")
                if (isRetryableRefreshStatus(code) && attempt < REFRESH_MAX_ATTEMPTS) {
                    pauseBeforeRefreshRetry()
                    continue
                }
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, session.lastLoginCpf, "sessao_renovar", erro, code)
                return LoginResponse(ok = false, erro = erro, http_status = code)
            }

            return try {
                gson.fromJson(raw, LoginResponse::class.java)
            } catch (_: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, session.lastLoginCpf, "sessao_renovar", "Resposta inesperada do servidor.", code)
                LoginResponse(ok = false, erro = "Resposta inesperada do servidor.", http_status = code)
            }
        }
        return LoginResponse(ok = false, erro = "Não foi possível renovar a sessão.")
    }

    private fun pauseBeforeRefreshRetry() {
        try {
            Thread.sleep(REFRESH_RETRY_DELAY_MS)
        } catch (interrupted: InterruptedException) {
            Thread.currentThread().interrupt()
            throw IOException("Renovação de sessão interrompida.", interrupted)
        }
    }

    private fun isRetryableRefreshStatus(code: Int): Boolean {
        return code == 408 || code == 429 || code >= 500
    }

    private fun authRetryRequest(response: Response): Request? {
        val authHeader = response.request.header("Authorization") ?: return null
        if (!authHeader.startsWith("Bearer ")) return null
        if (response.request.url.encodedPath.endsWith("/api/app/funcionario/refresh")) return null
        if (responseCount(response) >= 2) return null

        val tokenUsado = authHeader.removePrefix("Bearer ").trim()
        synchronized(refreshLock) {
            val atual = session.accessToken.trim()
            if (atual.isNotBlank() && atual != tokenUsado) {
                return response.request.newBuilder()
                    .header("Authorization", "Bearer $atual")
                    .build()
            }

            val refresh = session.refreshToken.trim()
            if (refresh.isBlank()) {
                handleUnauthorized(tokenUsado)
                return null
            }

            val renovado = try {
                refreshWithToken(refresh)
            } catch (_: Exception) {
                null
            } ?: return null

            if (!renovado.ok || renovado.access_token.isNullOrBlank()) {
                if (renovado.http_status == 401 || renovado.http_status == 403) {
                    handleUnauthorized(tokenUsado)
                }
                return null
            }
            session.accessToken = renovado.access_token
            if (!renovado.refresh_token.isNullOrBlank()) {
                session.refreshToken = renovado.refresh_token
            }

            return response.request.newBuilder()
                .header("Authorization", "Bearer ${session.accessToken}")
                .build()
        }
    }

    private fun url(path: String): String {
        val base = session.apiBaseUrl.trim().trimEnd('/')
        // Garante que a URL final usa HTTPS — rejeita qualquer esquema não seguro
        val resolved = if (path.startsWith("http")) path else "$base$path"
        require(resolved.startsWith("https://", ignoreCase = true)) {
            "URL da requisição não usa HTTPS: $resolved"
        }
        return resolved
    }

    fun login(cpf: String, senha: String): LoginResponse {
        val payload = gson.toJson(mapOf("cpf" to cpf, "senha" to senha))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/login"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Content-Type", "application/json")
            .build()

        refreshHttp.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val erro = parseErro(raw, "CPF ou senha inválidos.")
                TelemetryLogger.logLoginFailure(
                    session.apiBaseUrl,
                    cpf,
                    "login_senha",
                    erro,
                    resp.code
                )
                return LoginResponse(ok = false, erro = erro, http_status = resp.code)
            }
            return try {
                gson.fromJson(raw, LoginResponse::class.java)
            } catch (_: Exception) {
                TelemetryLogger.logLoginFailure(
                    session.apiBaseUrl,
                    cpf,
                    "login_senha",
                    "Resposta inesperada do servidor.",
                    resp.code
                )
                LoginResponse(ok = false, erro = "Resposta inesperada do servidor.")
            }
        }
    }

    fun alterarSenha(senhaAtual: String, novaSenha: String): PasswordChangeResponse {
        val payload = gson.toJson(
            mapOf("senha_atual" to senhaAtual, "nova_senha" to novaSenha)
        )
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/senha"))
            .put(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PasswordChangeResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, PasswordChangeResponse::class.java)
                    .copy(ok = resp.isSuccessful)
            } catch (_: Exception) {
                PasswordChangeResponse(
                    ok = false,
                    erro = if (resp.isSuccessful) null else "Não foi possível alterar a senha."
                )
            }
        }
    }

    fun solicitarRedefinicaoSenha(cpf: String): PasswordResetResponse {
        val payload = gson.toJson(mapOf("cpf" to cpf))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/auth/esqueci-senha"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Content-Type", "application/json")
            .build()

        refreshHttp.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                return PasswordResetResponse(
                    ok = false,
                    erro = parseErro(raw, "Não foi possível solicitar a redefinição.")
                )
            }
            return try {
                gson.fromJson(raw, PasswordResetResponse::class.java)
            } catch (_: Exception) {
                PasswordResetResponse(
                    ok = false,
                    erro = "Resposta inesperada do servidor."
                )
            }
        }
    }

    fun iniciarOtp(cpf: String): OtpStartResponse {
        val payload = gson.toJson(mapOf("cpf" to cpf, "canal" to session.canalOtp))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/auth/iniciar"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Content-Type", "application/json")
            .build()

        http.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val fallback = if (resp.code == 404) "Funcionalidade ainda não disponível neste servidor." else "Erro do servidor (${resp.code})."
                val erro = parseErro(raw, fallback)
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "otp_iniciar", erro, resp.code)
                return OtpStartResponse(ok = false, erro = erro)
            }
            return try {
                gson.fromJson(raw, OtpStartResponse::class.java)
            } catch (_: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "otp_iniciar", "Resposta inesperada do servidor.", resp.code)
                OtpStartResponse(ok = false, erro = "Resposta inesperada do servidor.")
            }
        }
    }

    fun confirmarOtp(cpf: String, codigo: String): LoginResponse {
        val payload = gson.toJson(mapOf("cpf" to cpf, "codigo" to codigo))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/auth/confirmar"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Content-Type", "application/json")
            .build()

        http.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val fallback = if (resp.code == 404) "Funcionalidade ainda não disponível neste servidor." else "Erro do servidor (${resp.code})."
                val erro = parseErro(raw, fallback)
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "otp_confirmar", erro, resp.code)
                return LoginResponse(ok = false, erro = erro)
            }
            return try {
                gson.fromJson(raw, LoginResponse::class.java)
            } catch (_: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "otp_confirmar", "Resposta inesperada do servidor.", resp.code)
                LoginResponse(ok = false, erro = "Resposta inesperada do servidor.")
            }
        }
    }

    fun renovarSessao(refreshToken: String): LoginResponse {
        return refreshWithToken(refreshToken)
    }

    fun atualizarContato(email: String, telefone: String): ContatoUpdateResponse {
        val payload = gson.toJson(mapOf("email" to email, "telefone" to telefone))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/contato"))
            .put(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ContatoUpdateResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ContatoUpdateResponse::class.java)
            } catch (_: Exception) {
                ContatoUpdateResponse(ok = false, erro = "Falha ao atualizar contato.")
            }
        }
    }

    fun getAlteracoesCadastrais(): AlteracaoListResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/solicitacoes-alteracao"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return AlteracaoListResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, AlteracaoListResponse::class.java)
            } catch (_: Exception) {
                AlteracaoListResponse(ok = false, erro = "Falha ao carregar histórico.")
            }
        }
    }

    fun solicitarAlteracao(campos: Map<String,String>, observacao: String): SolicitacaoResponse {
        val payload = gson.toJson(mapOf("campos" to campos, "observacao" to observacao))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/solicitacoes-alteracao"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return SolicitacaoResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, SolicitacaoResponse::class.java)
            } catch (_: Exception) {
                SolicitacaoResponse(ok = false, erro = "Falha ao registrar solicitação.")
            }
        }
    }

    fun getFeriasFuncionario(): FeriasResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ferias"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return FeriasResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, FeriasResponse::class.java)
            } catch (_: Exception) {
                FeriasResponse(ok = false, erro = "Falha ao carregar férias.")
            }
        }
    }

    fun solicitarCorrecaoPonto(
        dataRef: String,
        tipoProbema: String,
        horarioEsperado: String,
        observacao: String,
        marcacaoId: Int? = null,
        horarioCorreto: String? = null
    ): CorrecaoPontoResponse {
        val payload = mutableMapOf<String, Any?>(
            "data_ref" to dataRef,
            "tipo_problema" to tipoProbema,
            "horario_esperado" to horarioEsperado,
            "observacao" to observacao
        )
        if (marcacaoId != null) payload["marcacao_id"] = marcacaoId
        if (!horarioCorreto.isNullOrBlank()) payload["horario_correto"] = horarioCorreto
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/solicitacao-correcao"))
            .post(gson.toJson(payload).toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return CorrecaoPontoResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, CorrecaoPontoResponse::class.java)
            } catch (_: Exception) {
                CorrecaoPontoResponse(ok = false, erro = "Falha ao enviar solicitação.")
            }
        }
    }

    fun getCorrecoesPonto(): CorrecaoPontoListResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/solicitacao-correcao"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return CorrecaoPontoListResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, CorrecaoPontoListResponse::class.java)
            } catch (_: Exception) {
                CorrecaoPontoListResponse(ok = false, erro = "Falha ao carregar solicitações.")
            }
        }
    }

    fun getResumoMes(): ResumoMesResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/resumo-mes"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ResumoMesResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ResumoMesResponse::class.java)
            } catch (_: Exception) {
                ResumoMesResponse(ok = false, erro = "Falha ao carregar saldo.")
            }
        }
    }

    fun me(): MeResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return MeResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, MeResponse::class.java)
            } catch (_: Exception) {
                MeResponse(ok = false, erro = "Falha ao interpretar perfil.")
            }
        }
    }

    fun documentos(q: String = "", categoria: String = "", ano: String = ""): DocsResponse {
        val params = buildList {
            add("formato=lista&page=1&per_page=200")
            if (q.isNotBlank()) add("q=${android.net.Uri.encode(q)}")
            if (categoria.isNotBlank()) add("categoria=${android.net.Uri.encode(categoria)}")
            if (ano.isNotBlank()) add("ano=${android.net.Uri.encode(ano)}")
        }.joinToString("&")
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/documentos?$params"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return DocsResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, DocsResponse::class.java)
            } catch (_: Exception) {
                DocsResponse(ok = false, erro = "Falha ao interpretar documentos.")
            }
        }
    }

    fun pendentesAssinatura(): DocsResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/pendentes-assinatura"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return DocsResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, DocsResponse::class.java)
            } catch (_: Exception) {
                DocsResponse(ok = false, erro = "Falha ao carregar pendentes.")
            }
        }
    }

    fun downloadFile(downloadPath: String): ByteArray {
        val req = Request.Builder()
            .url(url(downloadPath))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                handleUnauthorized(session.accessToken.trim())
                throw IllegalStateException("Sessão expirada.")
            }
            if (!resp.isSuccessful) {
                throw IllegalStateException("Falha no download: HTTP ${resp.code}")
            }
            val body = resp.body ?: throw IllegalStateException("Arquivo vazio")
            val contentLength = body.contentLength()
            if (contentLength > MAX_DOWNLOAD_BYTES) {
                throw IllegalStateException("Arquivo muito grande (máximo ${MAX_DOWNLOAD_MB} MB).")
            }
            val bytes = body.bytes()
            if (bytes.size > MAX_DOWNLOAD_BYTES) {
                throw IllegalStateException("Arquivo muito grande (máximo ${MAX_DOWNLOAD_MB} MB).")
            }
            return bytes
        }
    }

    fun assinarDocumento(documentoId: Int): ApiSimpleResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/arquivos/$documentoId/assinar"))
            .post("{}".toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()

        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ApiSimpleResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ApiSimpleResponse::class.java)
            } catch (_: Exception) {
                ApiSimpleResponse(ok = resp.isSuccessful, erro = if (resp.isSuccessful) null else parseErro(raw, "Falha ao assinar documento."))
            }
        }
    }

    fun salvarPreferenciaCanalOtp(canal: String): ApiSimpleResponse {
        val payload = gson.toJson(mapOf("canal_otp" to canal))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/preferencias"))
            .put(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ApiSimpleResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ApiSimpleResponse::class.java)
            } catch (_: Exception) {
                ApiSimpleResponse(ok = resp.isSuccessful, erro = if (resp.isSuccessful) null else parseErro(raw, "Falha ao salvar preferência."))
            }
        }
    }

    fun getMensagens(): List<MensagemItem> {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return emptyList()
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                val type = object : TypeToken<List<MensagemItem>>() {}.type
                gson.fromJson(raw, type) ?: emptyList()
            } catch (_: Exception) { emptyList() }
        }
    }

    fun enviarMensagem(conteudo: String): MensagemItem? {
        val payload = gson.toJson(mapOf("conteudo" to conteudo))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return null
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, MensagemItem::class.java) } catch (_: Exception) { null }
        }
    }

    fun deletarMensagem(id: Int): Boolean {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens/$id"))
            .delete()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return false
            }
            return resp.isSuccessful
        }
    }

    /** Marca como lidas as mensagens do RH para o funcionário autenticado.
     *  Deve ser chamado pelo app SOMENTE após renderizar a conversa, evitando
     *  que o badge zere se a request original falhar. */
    fun marcarMensagensLidas(): Boolean {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens/marcar-lidas"))
            .post("{}".toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return false
            }
            return resp.isSuccessful
        }
    }

    fun enviarArquivoMensagem(
        bytes: ByteArray,
        mimeType: String,
        fileName: String,
        legenda: String = "",
        documentoTipo: String = ""
    ): MensagemItem? {
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("arquivo", fileName, bytes.toRequestBody(mimeType.toMediaType()))
            .apply { if (legenda.isNotBlank()) addFormDataPart("conteudo", legenda) }
            .apply { if (documentoTipo.isNotBlank()) addFormDataPart("documento_tipo", documentoTipo) }
            .build()
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens/arquivo"))
            .post(body)
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return null
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, MensagemItem::class.java) } catch (_: Exception) { null }
        }
    }

    fun downloadMensagemArquivo(arquivoUrl: String): ByteArray? {
        val req = Request.Builder()
            .url(url(arquivoUrl))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return null
            }
            if (!resp.isSuccessful) throw IllegalStateException("Falha no download: HTTP ${resp.code}")
            val body = resp.body ?: throw IllegalStateException("Arquivo vazio")
            val contentLength = body.contentLength()
            if (contentLength > MAX_DOWNLOAD_BYTES) {
                throw IllegalStateException("Arquivo muito grande (máximo ${MAX_DOWNLOAD_MB} MB).")
            }
            val bytes = body.bytes()
            if (bytes.size > MAX_DOWNLOAD_BYTES) {
                throw IllegalStateException("Arquivo muito grande (máximo ${MAX_DOWNLOAD_MB} MB).")
            }
            return bytes
        }
    }

    fun getNaoLidas(): Int {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/mensagens/nao-lidas"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return 0
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, NaoLidasResponse::class.java).nao_lidas } catch (_: Exception) { 0 }
        }
    }

    fun getComunicados(): List<ComunicadoItem> {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/comunicados"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return emptyList()
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                val type = object : com.google.gson.reflect.TypeToken<List<ComunicadoItem>>() {}.type
                gson.fromJson(raw, type) ?: emptyList()
            } catch (_: Exception) { emptyList() }
        }
    }

    fun marcarComunicadoLido(id: Int): Boolean {
        return try {
            val req = Request.Builder()
                .url(url("/api/app/funcionario/comunicados/$id/lido"))
                .post("{}".toRequestBody("application/json".toMediaType()))
                .addHeader("Authorization", "Bearer ${session.accessToken}")
                .addHeader("Content-Type", "application/json")
                .build()
            http.newCall(req).execute().use { resp ->
                if (resp.code == 401) {
                    false
                } else {
                    resp.isSuccessful
                }
            }
        } catch (_: Exception) {
            false
        }
    }

    fun uploadFoto(bytes: ByteArray, mimeType: String): FotoUploadResponse {
        val ext = when {
            mimeType.contains("png") -> "foto.png"
            mimeType.contains("webp") -> "foto.webp"
            else -> "foto.jpg"
        }
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("foto", ext, bytes.toRequestBody(mimeType.toMediaType()))
            .build()
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/foto"))
            .post(body)
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return FotoUploadResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, FotoUploadResponse::class.java) }
            catch (_: Exception) { FotoUploadResponse(ok = false, erro = "Falha ao enviar foto.") }
        }
    }

    fun registrarPushToken(token: String): ApiSimpleResponse {
        val payload = gson.toJson(mapOf("token" to token))
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/push-token"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ApiSimpleResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ApiSimpleResponse::class.java)
            } catch (_: Exception) {
                ApiSimpleResponse(ok = resp.isSuccessful, erro = if (resp.isSuccessful) null else "Falha ao registrar notificações")
            }
        }
    }

    fun enviarLocalizacao(lat: Double, lon: Double, precisao: Float?): ApiSimpleResponse {
        val payload = gson.toJson(buildMap {
            put("lat", lat); put("lon", lon)
            if (precisao != null) put("precisao", precisao)
        })
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/localizacao"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ApiSimpleResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, ApiSimpleResponse::class.java) }
            catch (_: Exception) { ApiSimpleResponse(ok = resp.isSuccessful) }
        }
    }

    fun testarPushToken(): ApiSimpleResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/push-token/teste"))
            .post("{}".toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return ApiSimpleResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, ApiSimpleResponse::class.java)
            } catch (_: Exception) {
                ApiSimpleResponse(ok = resp.isSuccessful, erro = if (resp.isSuccessful) null else "Falha no teste de push")
            }
        }
    }

    fun getVersaoApp(): VersaoAppResponse {
        val req = Request.Builder()
            .url(url("/api/app/versao"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return VersaoAppResponse()
            }
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                throw IOException("Falha ao consultar versão do app: HTTP ${resp.code}")
            }
            val versao = gson.fromJson(raw, VersaoAppResponse::class.java)
                ?: throw IOException("Resposta vazia ao consultar versão do app.")
            if (versao.versao_atual <= 0 && versao.versao_minima <= 0) {
                throw IOException("Servidor não informou uma versão válida para o app.")
            }
            return versao
        }
    }

    fun historicoAssinaturas(): HistoricoAssinaturasResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/historico-assinaturas"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return HistoricoAssinaturasResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try {
                gson.fromJson(raw, HistoricoAssinaturasResponse::class.java)
            } catch (_: Exception) {
                HistoricoAssinaturasResponse(ok = false, erro = "Falha ao carregar histórico.")
            }
        }
    }

    fun getPontoDia(data: String = ""): PontoDiaResponse {
        val q = if (data.isNotBlank()) "?data=${android.net.Uri.encode(data)}" else ""
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/dia$q"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoDiaResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoDiaResponse::class.java) }
            catch (_: Exception) { PontoDiaResponse(ok = false, erro = "Falha ao carregar ponto do dia.") }
        }
    }

    fun getPontoHistorico(dias: Int = 3): PontoHistoricoResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/historico?dias=$dias"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoHistoricoResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoHistoricoResponse::class.java) }
            catch (_: Exception) { PontoHistoricoResponse(ok = false, erro = "Falha ao carregar histórico.") }
        }
    }

    fun getPontoEspelhoStatus(): PontoEspelhoStatusResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/espelho/status"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoEspelhoStatusResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoEspelhoStatusResponse::class.java) }
            catch (_: Exception) { PontoEspelhoStatusResponse(ok = false, erro = "Falha ao carregar competências.") }
        }
    }

    fun getPontoEspelhoDados(competencia: String): PontoEspelhoDadosResponse {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/espelho/dados?competencia=${android.net.Uri.encode(competencia)}"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoEspelhoDadosResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoEspelhoDadosResponse::class.java) }
            catch (_: Exception) { PontoEspelhoDadosResponse(ok = false, erro = "Falha ao carregar dados.") }
        }
    }

    fun baixarEspelhoPdf(competencia: String): Pair<ByteArray?, String?> {
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/espelho/pdf?competencia=${android.net.Uri.encode(competencia)}"))
            .get()
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return Pair(null, "Sessão expirada.")
            }
            val raw = resp.body?.bytes() ?: return Pair(null, "Resposta vazia do servidor.")
            if (!resp.isSuccessful) {
                val msg = try { gson.fromJson(String(raw), Map::class.java)["erro"] as? String } catch (_: Exception) { null }
                return Pair(null, msg ?: "Erro ao baixar PDF (${resp.code}).")
            }
            return Pair(raw, null)
        }
    }

    fun marcarPonto(tipo: String = "", observacao: String = "", lat: Double? = null, lon: Double? = null, precisao: Float? = null, dataHoraIso: String? = null): PontoDiaResponse {
        val payload = gson.toJson(buildMap {
            if (tipo.isNotBlank()) put("tipo", tipo)
            if (observacao.isNotBlank()) put("observacao", observacao)
            if (lat != null) put("lat", lat)
            if (lon != null) put("lon", lon)
            if (precisao != null) put("precisao", precisao)
            if (!dataHoraIso.isNullOrBlank()) put("data_hora_cliente", dataHoraIso)
        })
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/marcar"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoDiaResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoDiaResponse::class.java) }
            catch (_: Exception) { PontoDiaResponse(ok = false, erro = parseErro(raw, "Falha ao registrar ponto.")) }
        }
    }

    fun marcarPontoQr(qrToken: String, tipo: String = "", observacao: String = "", lat: Double? = null, lon: Double? = null, precisao: Float? = null): PontoDiaResponse {
        val payload = gson.toJson(buildMap {
            put("qr_token", qrToken)
            if (tipo.isNotBlank()) put("tipo", tipo)
            if (observacao.isNotBlank()) put("observacao", observacao)
            if (lat != null) put("lat", lat)
            if (lon != null) put("lon", lon)
            if (precisao != null) put("precisao", precisao)
        })
        val req = Request.Builder()
            .url(url("/api/app/funcionario/me/ponto/marcar-qr"))
            .post(payload.toRequestBody("application/json".toMediaType()))
            .addHeader("Authorization", "Bearer ${session.accessToken}")
            .addHeader("Content-Type", "application/json")
            .build()
        http.newCall(req).execute().use { resp ->
            if (resp.code == 401) {
                return PontoDiaResponse(ok = false, erro = "Sessão expirada.")
            }
            val raw = resp.body?.string().orEmpty()
            return try { gson.fromJson(raw, PontoDiaResponse::class.java) }
            catch (_: Exception) { PontoDiaResponse(ok = false, erro = parseErro(raw, "Falha ao registrar ponto por QR.")) }
        }
    }
}
