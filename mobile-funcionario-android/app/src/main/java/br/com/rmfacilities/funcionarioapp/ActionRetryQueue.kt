package br.com.rmfacilities.funcionarioapp

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import androidx.security.crypto.EncryptedFile
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import java.io.ByteArrayOutputStream
import java.io.File
import java.text.Normalizer
import java.util.UUID

data class PendingAction(
    val id: String,
    val type: String,
    val payload: Map<String, String>,
    val createdAt: Long
)

class ActionRetryQueue(context: Context) {
    private val appContext = context.applicationContext
    private val prefs: SharedPreferences = createEncryptedPrefs(appContext)
    private val gson = Gson()
    private val key = "pending_actions"

    companion object {
        private const val TAG = "ActionRetryQueue"
        private const val MAX_QUEUE_SIZE = 50
        // Pontos expiram em 24h — um ponto offline com mais de 24h tem GPS/hora inválidos
        private const val PONTO_TTL_MS = 24 * 60 * 60 * 1000L
        // Outros tipos expiram em 7 dias
        private const val DEFAULT_TTL_MS = 7 * 24 * 60 * 60 * 1000L
        private const val PREFS_NAME = "rm_funcionario_retry_queue"

        private fun createEncryptedPrefs(ctx: Context): SharedPreferences {
            return try {
                val masterKey = MasterKey.Builder(ctx)
                    .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                    .build()
                EncryptedSharedPreferences.create(
                    ctx,
                    PREFS_NAME,
                    masterKey,
                    EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                    EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
                )
            } catch (e: Exception) {
                // Keystore indisponivel: apaga a fila (pode conter dados pessoais em plain
                // de uma versao antiga) e usa prefs comum como fallback degradado.
                Log.e(TAG, "EncryptedSharedPreferences indisponivel - fila offline operara sem cifra", e)
                try { TelemetryLogger.e(TAG, "retry_queue_keystore_failed: " + (e.message ?: ""), e) } catch (_: Throwable) {}
                ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                    .edit().clear().apply()
                ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            }
        }

        private fun masterKeyOrNull(ctx: Context): MasterKey? = try {
            MasterKey.Builder(ctx).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        } catch (_: Exception) { null }
    }

    init {
        // Migracao one-shot: se existir prefs antiga em plain text com a chave conhecida,
        // tenta importar e remover o blob antigo. Em caso de falha, descarta silenciosamente.
        try {
            val legacy = appContext.getSharedPreferences(PREFS_NAME + "_legacy_plain", Context.MODE_PRIVATE)
            val raw = legacy.getString(key, null)
            if (raw != null) {
                prefs.edit().putString(key, raw).apply()
                legacy.edit().clear().apply()
            }
        } catch (_: Exception) { /* ignore */ }
    }

    private fun isExpired(action: PendingAction): Boolean {
        val ttl = if (action.type == "ponto") PONTO_TTL_MS else DEFAULT_TTL_MS
        return (System.currentTimeMillis() - action.createdAt) > ttl
    }

    private fun shouldDropPontoByBusinessError(msg: String?): Boolean {
        if (msg.isNullOrBlank()) return false
        val norm = Normalizer.normalize(msg.lowercase(), Normalizer.Form.NFD)
            .replace("\\p{Mn}+".toRegex(), "")

        // Erros transitórios devem continuar na fila para nova tentativa.
        if (
            norm.contains("timeout") ||
            norm.contains("temporari") ||
            norm.contains("try again") ||
            norm.contains("too many request") ||
            norm.contains("429") ||
            norm.contains("503")
        ) {
            return false
        }

        // Erros definitivos (regra de negocio) travam a fila se não forem descartados.
        return (
            norm.contains("ordem de marcacao invalida") ||
            norm.contains("ja bateu o ponto ha menos de 10 minutos") ||
            norm.contains("ja existe marcacao neste minuto") ||
            norm.contains("limite de") && norm.contains("marcacoes") ||
            norm.contains("fora da janela permitida") ||
            norm.contains("nao e permitido registrar ponto") ||
            norm.contains("somente funcionarios ativos") ||
            norm.contains("voce esta de ferias") ||
            norm.contains("afastamento") ||
            norm.contains("atestado")
        )
    }

    private fun load(): MutableList<PendingAction> {
        val raw = prefs.getString(key, "[]") ?: "[]"
        return try {
            val type = object : TypeToken<MutableList<PendingAction>>() {}.type
            gson.fromJson(raw, type) ?: mutableListOf()
        } catch (_: Exception) {
            mutableListOf()
        }
    }

    private fun save(items: List<PendingAction>) {
        prefs.edit().putString(key, gson.toJson(items)).apply()
    }

    fun pendingCount(): Int = load().size

    fun enqueueMensagem(texto: String) {
        val items = load()
        items.add(
            PendingAction(
                id = UUID.randomUUID().toString(),
                type = "mensagem",
                payload = mapOf("texto" to texto),
                createdAt = System.currentTimeMillis()
            )
        )
        save(items)
    }

    /** Enfileira um arquivo (anexo de mensagem) cifrado em disco para reenvio posterior.
     *  Resolve o bug em que apenas o nome era guardado e os bytes eram descartados. */
    fun enqueueMensagemArquivo(
        bytes: ByteArray,
        mimeType: String,
        fileName: String,
        legenda: String = "",
        documentoTipo: String = ""
    ) {
        val safeName = fileName.replace('/', '_').replace('\\', '_').replace("..", "_")
        val storedName = "msg_pending_${UUID.randomUUID()}_${safeName}.enc"
        val dir = File(appContext.filesDir, "pending_msg_arquivos").also { it.mkdirs() }
        val file = File(dir, storedName)
        var encrypted = false
        try {
            val mk = masterKeyOrNull(appContext)
            if (mk != null) {
                val ef = EncryptedFile.Builder(
                    appContext, file, mk,
                    EncryptedFile.FileEncryptionScheme.AES256_GCM_HKDF_4KB
                ).build()
                ef.openFileOutput().use { it.write(bytes); it.flush() }
                encrypted = true
            } else {
                file.writeBytes(bytes)
            }
        } catch (e: Exception) {
            try { TelemetryLogger.e(TAG, "enqueueMensagemArquivo encrypt fail: " + (e.message ?: ""), e) } catch (_: Throwable) {}
            try { file.writeBytes(bytes) } catch (_: Exception) { return }
        }
        val items = load()
        items.add(
            PendingAction(
                id = UUID.randomUUID().toString(),
                type = "mensagem_arquivo",
                payload = mapOf(
                    "file_path" to file.absolutePath,
                    "mime" to mimeType.ifBlank { "application/octet-stream" },
                    "nome" to safeName,
                    "legenda" to legenda,
                    "documento_tipo" to documentoTipo,
                    "enc" to if (encrypted) "1" else "0"
                ),
                createdAt = System.currentTimeMillis()
            )
        )
        save(items)
    }

    fun enqueuePonto(
        lat: Double,
        lon: Double,
        precisao: Float?,
        timestampMs: Long = System.currentTimeMillis(),
        tipo: String = ""
    ) {
        // Rejeita ponto offline com mais de 24h (GPS/timestamp inválido para o backend)
        if ((System.currentTimeMillis() - timestampMs) > PONTO_TTL_MS) return
        val items = load()
        // Descarta itens expirados antes de verificar o limite de tamanho
        items.removeAll { it.type == "ponto" && isExpired(it) }
        if (items.size >= MAX_QUEUE_SIZE) return
        val payload = mutableMapOf(
            "lat" to lat.toString(),
            "lon" to lon.toString(),
            "timestamp_ms" to timestampMs.toString()
        )
        if (precisao != null) payload["precisao"] = precisao.toString()
        if (tipo.isNotBlank()) payload["tipo"] = tipo
        items.add(
            PendingAction(
                id = UUID.randomUUID().toString(),
                type = "ponto",
                payload = payload,
                createdAt = timestampMs
            )
        )
        save(items)
    }

    fun enqueueFoto(bytes: ByteArray, mimeType: String) {
        // Salva os bytes em filesDir cifrados com EncryptedFile (AES256_GCM via Keystore).
        // Se EncryptedFile falhar (Keystore indisponivel), grava em plain como fallback degradado.
        val ext = when (mimeType) { "image/png" -> "png"; "image/webp" -> "webp"; else -> "jpg" }
        val fileName = "foto_pending_${UUID.randomUUID()}.$ext.enc"
        val fotoDir = File(appContext.filesDir, "pending_fotos").also { it.mkdirs() }
        val file = File(fotoDir, fileName)
        var encrypted = false
        try {
            val mk = masterKeyOrNull(appContext)
            if (mk != null) {
                val ef = EncryptedFile.Builder(
                    appContext, file, mk,
                    EncryptedFile.FileEncryptionScheme.AES256_GCM_HKDF_4KB
                ).build()
                ef.openFileOutput().use { it.write(bytes); it.flush() }
                encrypted = true
            } else {
                file.writeBytes(bytes)
            }
        } catch (e: Exception) {
            try { TelemetryLogger.e(TAG, "enqueueFoto encrypt fail: " + (e.message ?: ""), e) } catch (_: Throwable) {}
            try { file.writeBytes(bytes) } catch (_: Exception) { return }
        }
        val items = load()
        items.add(
            PendingAction(
                id = UUID.randomUUID().toString(),
                type = "foto",
                payload = mapOf(
                    "file_path" to file.absolutePath,
                    "mime" to mimeType,
                    "enc" to if (encrypted) "1" else "0"
                ),
                createdAt = System.currentTimeMillis()
            )
        )
        save(items)
    }

    fun enqueueDocumentoDownload(item: DocumentoItem) {
        val path = item.app_download_url?.trim().orEmpty()
        if (path.isBlank() || path.startsWith("offline://")) return
        val items = load()
        val alreadyQueued = items.any {
            it.type == "documento_download" && it.payload["download_path"] == path
        }
        if (alreadyQueued) return
        items.add(
            PendingAction(
                id = UUID.randomUUID().toString(),
                type = "documento_download",
                payload = mapOf(
                    "documento_id" to item.id.toString(),
                    "download_path" to path,
                    "nome" to (item.nome_arquivo ?: "Documento ${item.id}"),
                    "categoria" to (item.categoria_label ?: item.categoria.orEmpty()),
                    "ano" to item.ano.orEmpty(),
                    "competencia" to item.competencia.orEmpty(),
                    "criado_fmt" to item.criado_fmt.orEmpty()
                ),
                createdAt = System.currentTimeMillis()
            )
        )
        save(items)
    }

    data class ProcessResult(val enviados: Int, val pendentes: Int)

    fun process(api: ApiClient): ProcessResult {
        val items = load()
        if (items.isEmpty()) return ProcessResult(0, 0)
        val offlineStore = OfflineDocsStore(appContext)

        val remaining = mutableListOf<PendingAction>()
        var sent = 0

        for (action in items) {
            // Descarta silenciosamente itens expirados (não retenta)
            if (isExpired(action)) {
                sent++ // conta como "enviado" para limpeza da fila
                continue
            }
            val ok = try {
                when (action.type) {
                    "mensagem" -> {
                        val texto = action.payload["texto"].orEmpty()
                        texto.isNotBlank() && api.enviarMensagem(texto) != null
                    }
                    "mensagem_arquivo" -> {
                        val filePath = action.payload["file_path"].orEmpty()
                        val mime = action.payload["mime"].orEmpty().ifBlank { "application/octet-stream" }
                        val nome = action.payload["nome"].orEmpty().ifBlank { "arquivo" }
                        val legenda = action.payload["legenda"].orEmpty()
                        val documentoTipo = action.payload["documento_tipo"].orEmpty()
                        val isEnc = action.payload["enc"] == "1"
                        if (filePath.isBlank()) false
                        else {
                            val file = File(filePath)
                            if (!file.exists()) true // arquivo perdido — descarta
                            else {
                                val bytes: ByteArray = if (isEnc) {
                                    val mk = masterKeyOrNull(appContext)
                                    if (mk == null) ByteArray(0) else try {
                                        val ef = EncryptedFile.Builder(
                                            appContext, file, mk,
                                            EncryptedFile.FileEncryptionScheme.AES256_GCM_HKDF_4KB
                                        ).build()
                                        val bos = ByteArrayOutputStream()
                                        ef.openFileInput().use { it.copyTo(bos) }
                                        bos.toByteArray()
                                    } catch (_: Exception) { ByteArray(0) }
                                } else file.readBytes()
                                if (bytes.isEmpty()) {
                                    try { file.delete() } catch (_: Exception) {}
                                    true
                                } else {
                                    val sent2 = api.enviarArquivoMensagem(
                                        bytes, mime, nome, legenda, documentoTipo
                                    ) != null
                                    if (sent2) try { file.delete() } catch (_: Exception) {}
                                    sent2
                                }
                            }
                        }
                    }
                    "ponto" -> {
                        val lat = action.payload["lat"]?.toDoubleOrNull()
                        val lon = action.payload["lon"]?.toDoubleOrNull()
                        val precisao = action.payload["precisao"]?.toFloatOrNull()
                        val tipo = action.payload["tipo"]?.orEmpty() ?: ""
                        val tsMs = action.payload["timestamp_ms"]?.toLongOrNull() ?: action.createdAt
                        // Converte ms → ISO 8601 UTC para enviar ao backend
                        val dataHoraIso = java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).apply {
                            timeZone = java.util.TimeZone.getTimeZone("UTC")
                        }.format(java.util.Date(tsMs))
                        if (lat == null || lon == null) {
                            true // payload invalido: descarta para nao travar fila
                        } else {
                            val resp = api.marcarPonto(lat = lat, lon = lon, precisao = precisao, dataHoraIso = dataHoraIso, tipo = tipo)
                            if (resp.ok) {
                                true
                            } else {
                                val drop = shouldDropPontoByBusinessError(resp.erro)
                                if (drop) {
                                    // Duplicidade detectada e tratada (ponto já sincronizado) — não é uma falha real.
                                    try {
                                        TelemetryLogger.w(TAG, "drop_ponto_offline_business_error: ${resp.erro ?: "erro_desconhecido"}")
                                    } catch (_: Exception) {}
                                }
                                drop
                            }
                        }
                    }
                    "foto" -> {
                        val filePath = action.payload["file_path"].orEmpty()
                        val mime = action.payload["mime"].orEmpty().ifBlank { "image/jpeg" }
                        val isEnc = action.payload["enc"] == "1"
                        if (filePath.isBlank()) false
                        else {
                            val file = File(filePath)
                            if (!file.exists()) true // arquivo perdido — descarta sem retentar
                            else {
                                val fotoBytes: ByteArray = if (isEnc) {
                                    val mk = masterKeyOrNull(appContext)
                                    if (mk == null) ByteArray(0) else try {
                                        val ef = EncryptedFile.Builder(
                                            appContext, file, mk,
                                            EncryptedFile.FileEncryptionScheme.AES256_GCM_HKDF_4KB
                                        ).build()
                                        val bos = ByteArrayOutputStream()
                                        ef.openFileInput().use { it.copyTo(bos) }
                                        bos.toByteArray()
                                    } catch (e: Exception) {
                                        try { TelemetryLogger.e(TAG, "decrypt foto fail: " + (e.message ?: ""), e) } catch (_: Throwable) {}
                                        ByteArray(0)
                                    }
                                } else file.readBytes()
                                if (fotoBytes.isEmpty()) {
                                    // nao consegue decifrar — descarta para nao loopar
                                    try { file.delete() } catch (_: Exception) {}
                                    true
                                } else {
                                    val uploaded = api.uploadFoto(fotoBytes, mime).ok
                                    if (uploaded) file.delete()
                                    uploaded
                                }
                            }
                        }
                    }
                    "documento_download" -> {
                        val path = action.payload["download_path"].orEmpty()
                        val docId = action.payload["documento_id"]?.toIntOrNull()
                        if (path.isBlank() || docId == null) {
                            false
                        } else {
                            try {
                                val bytes = api.downloadFile(path)
                                val item = DocumentoItem(
                                    id = docId,
                                    nome_arquivo = action.payload["nome"],
                                    categoria = action.payload["categoria"],
                                    categoria_label = action.payload["categoria"],
                                    ano = action.payload["ano"],
                                    competencia = action.payload["competencia"],
                                    criado_fmt = action.payload["criado_fmt"],
                                    app_download_url = path,
                                    can_assinar = false
                                )
                                offlineStore.saveDownloaded(item, bytes)
                                true
                            } catch (e: IllegalStateException) {
                                if (e.message?.contains("Sessão expirada") == true) {
                                    // Sessão expirou: descarta o item para não travar a fila em retry infinito.
                                    true
                                } else {
                                    false
                                }
                            }
                        }
                    }
                    else -> false
                }
            } catch (_: Exception) {
                false
            }

            if (ok) sent++ else remaining.add(action)
        }

        save(remaining)
        return ProcessResult(sent, remaining.size)
    }
}
