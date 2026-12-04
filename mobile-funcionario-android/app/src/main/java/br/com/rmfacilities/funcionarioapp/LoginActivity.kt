package br.com.rmfacilities.funcionarioapp

import android.content.Intent
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.textfield.TextInputEditText
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.lifecycle.lifecycleScope
import androidx.appcompat.app.AlertDialog

class LoginActivity : AppCompatActivity() {
    private lateinit var session: SessionManager
    private lateinit var api: ApiClient

    private lateinit var etCpf: TextInputEditText
    private lateinit var etSenha: TextInputEditText
    private lateinit var btnBiometria: MaterialButton
    private lateinit var btnEntrar: MaterialButton
    private lateinit var progress: ProgressBar
    private lateinit var tvErro: TextView

    private var biometricPromptShown = false
    private var silentAuthInProgress = false
    private var appUpdateDialogShown = false
    private var updateDialog: AlertDialog? = null
    private var loginImeVisible = false

    private fun intentExtraStringSafe(key: String): String? {
        return try {
            intent?.extras?.get(key)?.toString()
        } catch (_: Exception) {
            null
        }
    }

    private fun checkAppVersionIfNeeded() {
        if (
            appUpdateDialogShown ||
            AppVersionCheckState.inProgress ||
            AppVersionCheckState.checked
        ) return
        AppVersionCheckState.inProgress = true
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                val versao = api.getVersaoApp()
                val atualizacaoDisponivel = versao.versao_atual > BuildConfig.VERSION_CODE
                val atualizacaoObrigatoria = versao.versao_minima > 0 && BuildConfig.VERSION_CODE < versao.versao_minima
                if (atualizacaoDisponivel || atualizacaoObrigatoria) {
                    withContext(Dispatchers.Main) {
                        if (
                            lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED) &&
                            !isFinishing && !isDestroyed
                        ) {
                            AppVersionCheckState.checked = true
                            appUpdateDialogShown = true
                            val dialog = AlertDialog.Builder(this@LoginActivity)
                                .setTitle("Nova versão disponível")
                                .setMessage(
                                    "Versão instalada: ${BuildConfig.VERSION_CODE}. " +
                                        "Nova versão disponível: ${maxOf(versao.versao_atual, versao.versao_minima)}."
                                )
                                .setCancelable(!atualizacaoObrigatoria)
                                .setPositiveButton("Atualizar") { _, _ ->
                                    val baseUrl = session.apiBaseUrl.ifBlank { BuildConfig.DEFAULT_API_BASE_URL }.trimEnd('/')
                                    val url = versao.download_url?.takeIf { it.isNotBlank() } ?: "$baseUrl/app/download"
                                    try {
                                        startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url)))
                                    } catch (_: Exception) {}
                                }
                                .create()
                            if (!atualizacaoObrigatoria) {
                                dialog.setButton(AlertDialog.BUTTON_NEGATIVE, "Agora não", null as android.content.DialogInterface.OnClickListener?)
                            }
                            dialog.setOnDismissListener {
                                appUpdateDialogShown = false
                                updateDialog = null
                            }
                            updateDialog = dialog
                            dialog.show()
                        }
                    }
                } else {
                    AppVersionCheckState.checked = true
                }
            } catch (e: Exception) {
                TelemetryLogger.e("AppVersion", "Falha ao consultar versão disponível", e)
            } finally {
                AppVersionCheckState.inProgress = false
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        TelemetryLogger.init(this)
        setContentView(R.layout.activity_login)
        EdgeToEdgeUtils.apply(this)

        session = SessionManager(this)
        api = ApiClient(session)

        if (session.accessToken.isNotBlank()) {
            if (session.mustChangePassword) {
                startActivity(Intent(this, PasswordChangeActivity::class.java))
                finish()
            } else {
                goHomeOrDeepLink()
            }
            return
        }
        checkAppVersionIfNeeded()

        etCpf = findViewById(R.id.etCpf)
        etSenha = findViewById(R.id.etSenha)
        btnBiometria = findViewById(R.id.btnBiometria)
        btnEntrar = findViewById(R.id.btnEntrar)
        progress = findViewById(R.id.progressLogin)
        tvErro = findViewById(R.id.tvErro)
        val tvPrivacidade: TextView = findViewById(R.id.tvPrivacidade)
        configureLoginKeyboardInsets()

        if (intent.getBooleanExtra(SessionManager.EXTRA_SESSION_EXPIRED, false)) {
            AlertDialog.Builder(this)
                .setTitle("Sessão encerrada")
                .setMessage("Sua sessão expirou. Faça login novamente para continuar.")
                .setPositiveButton("Entendi", null)
                .show()
        }

        // Se o Keystore falhou, dados foram apagados por seguran\u00e7a — avisar o usu\u00e1rio
        if (session.keystoreFailed) {
            tvErro.visibility = android.view.View.VISIBLE
            tvErro.text = "Armazenamento seguro indispon\u00edvel. Seus dados foram apagados. Fa\u00e7a login novamente."
        }

        btnBiometria.setOnClickListener { autenticarComBiometria() }
        btnEntrar.setOnClickListener { entrarComSenha() }
        findViewById<TextView>(R.id.btnEsqueciSenha).setOnClickListener {
            startActivity(Intent(this, PasswordResetActivity::class.java))
        }

        // Máscara CPF: 000.000.000-00
        etCpf.addTextChangedListener(object : TextWatcher {
            private var isFormatting = false
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                if (isFormatting || s == null) return
                isFormatting = true
                val digits = s.toString().replace("\\D".toRegex(), "").take(11)
                val formatted = buildString {
                    digits.forEachIndexed { i, c ->
                        if (i == 3 || i == 6) append('.')
                        if (i == 9) append('-')
                        append(c)
                    }
                }
                s.replace(0, s.length, formatted)
                isFormatting = false
            }
        })
        tvPrivacidade.setOnClickListener {
            val base = (session.apiBaseUrl.ifBlank { BuildConfig.DEFAULT_API_BASE_URL }).trimEnd('/')
            val url = "$base/politica-de-privacidade"
            try {
                startActivity(Intent(this, PrivacyPolicyActivity::class.java).apply {
                    putExtra(PrivacyPolicyActivity.EXTRA_URL, url)
                })
            } catch (_: Exception) {
                showErro("Não foi possível abrir a Política de Privacidade.")
            }
        }

        inicializarBiometriaUI()

        // Pré-preencher CPF salvo (último login ou biometria)
        if (etCpf.text.isNullOrBlank()) {
            val savedCpf = session.lastLoginCpf.takeIf { it.isNotBlank() }
                ?: session.biometricCpf.takeIf { it.isNotBlank() }
            if (!savedCpf.isNullOrBlank()) etCpf.setText(savedCpf)
        }

        if (!intent.getBooleanExtra(SessionManager.EXTRA_SESSION_EXPIRED, false)) {
            tentarRenovacaoSilenciosa()
        }
    }

    override fun onResume() {
        super.onResume()
        checkAppVersionIfNeeded()
        if (!intent.getBooleanExtra(SessionManager.EXTRA_SESSION_EXPIRED, false) &&
            !silentAuthInProgress && !biometricPromptShown && shouldOfferBiometric()
        ) {
            biometricPromptShown = true
            autenticarComBiometria()
        }
    }

    private fun tentarRenovacaoSilenciosa() {
        if (session.accessToken.isNotBlank()) return
        if (session.refreshToken.isBlank()) return
        if (!session.isTrustedDeviceValid()) return

        silentAuthInProgress = true
        setLoading(true)
        hideErro()
        lifecycleScope.launch(Dispatchers.IO) {
            val resp = try {
                api.renovarSessao(session.refreshToken)
            } catch (e: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, session.lastLoginCpf, "renovacao_silenciosa", e.message, throwable = e)
                LoginResponse(ok = false, erro = "Erro de conexão: ${e.message}")
            }
            withContext(Dispatchers.Main) {
                silentAuthInProgress = false
                setLoading(false)
                if (resp.ok && !resp.access_token.isNullOrBlank()) {
                    session.accessToken = resp.access_token
                    if (!resp.refresh_token.isNullOrBlank()) {
                        session.refreshToken = resp.refresh_token
                    }
                    session.markLoginSuccess(label = android.os.Build.MODEL)
                    session.touchActivity()
                    goHomeOrDeepLink()
                } else {
                    if (resp.http_status == 401 || resp.http_status == 403) {
                        session.refreshToken = ""
                    } else {
                        showErro(resp.erro ?: "Não foi possível renovar a sessão. Tente novamente.")
                    }
                }
            }
        }
    }

    private fun entrarComSenha() {
        val cpf = etCpf.text?.toString()?.replace("\\D".toRegex(), "").orEmpty()
        val senha = etSenha.text?.toString().orEmpty()
        if (cpf.length != 11) { showErro("Informe o CPF com 11 dígitos."); return }
        if (senha.isBlank()) { showErro("Informe sua senha."); return }
        session.lastLoginCpf = cpf
        setLoading(true)
        hideErro()

        lifecycleScope.launch(Dispatchers.IO) {
            val resp = try {
                api.login(cpf, senha)
            } catch (e: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "login_senha", e.message, throwable = e)
                LoginResponse(ok = false, erro = "Erro de conexão: ${e.message}")
            }

            withContext(Dispatchers.Main) {
                setLoading(false)
                if (resp.ok && !resp.access_token.isNullOrBlank()) {
                    session.accessToken = resp.access_token
                    session.refreshToken = resp.refresh_token ?: ""
                    if (resp.trocar_senha) {
                        session.mustChangePassword = true
                        startActivity(Intent(this@LoginActivity, PasswordChangeActivity::class.java))
                        finish()
                    } else {
                        concluirLogin(cpf)
                    }
                } else {
                    showErro(resp.erro ?: "CPF ou senha inválidos.")
                }
            }
        }
    }

    private fun configureLoginKeyboardInsets() {
        val content = findViewById<View>(android.R.id.content)
        val formScroll = findViewById<ScrollView>(R.id.loginFormScroll)
        val btnEntrarView = findViewById<MaterialButton>(R.id.btnEntrar)

        ViewCompat.setOnApplyWindowInsetsListener(content) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            val ime = insets.getInsets(WindowInsetsCompat.Type.ime())
            view.setPadding(
                bars.left,
                bars.top,
                bars.right,
                maxOf(bars.bottom, ime.bottom)
            )

            val imeVisible = insets.isVisible(WindowInsetsCompat.Type.ime())
            if (imeVisible != loginImeVisible) {
                loginImeVisible = imeVisible
                setLoginCompactLayout(imeVisible)
                formScroll.post {
                    if (imeVisible) {
                        val targetScroll = (
                            btnEntrarView.bottom + formScroll.paddingBottom - formScroll.height
                        ).coerceAtLeast(0)
                        formScroll.smoothScrollTo(0, targetScroll)
                    } else {
                        formScroll.smoothScrollTo(0, 0)
                    }
                }
            }
            insets
        }
        ViewCompat.requestApplyInsets(content)
    }

    private fun setLoginCompactLayout(compact: Boolean) {
        fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
        fun setTopMargin(view: View, marginDp: Int) {
            val params = view.layoutParams as? ViewGroup.MarginLayoutParams ?: return
            params.topMargin = dp(marginDp)
            view.layoutParams = params
        }

        val header = findViewById<View>(R.id.loginHeader)
        val logo = findViewById<View>(R.id.loginLogo)
        val headerSubtitle = findViewById<View>(R.id.loginHeaderSubtitle)
        val formContent = findViewById<View>(R.id.loginFormContent)
        val title = findViewById<TextView>(R.id.loginTitle)
        val subtitle = findViewById<TextView>(R.id.loginSubtitle)

        header.setPadding(
            dp(32),
            dp(if (compact) 8 else 64),
            dp(32),
            dp(if (compact) 8 else 36)
        )
        logo.layoutParams = logo.layoutParams.apply {
            width = dp(if (compact) 112 else 200)
            height = if (compact) dp(42) else ViewGroup.LayoutParams.WRAP_CONTENT
        }
        headerSubtitle.visibility = if (compact) View.GONE else View.VISIBLE
        formContent.setPadding(
            dp(28),
            dp(if (compact) 12 else 32),
            dp(28),
            dp(if (compact) 12 else 32)
        )
        title.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, if (compact) 22f else 26f)
        setTopMargin(subtitle, if (compact) 4 else 6)
        setTopMargin(findViewById(R.id.loginCpfInput), if (compact) 12 else 28)
        setTopMargin(findViewById(R.id.loginPasswordInput), if (compact) 10 else 16)
        setTopMargin(findViewById(R.id.btnEntrar), if (compact) 12 else 20)
    }

    private fun concluirLogin(cpf: String) {
        session.mustChangePassword = false
        session.lastLoginCpf = cpf
        session.markLoginSuccess(label = android.os.Build.MODEL)
        if (session.biometricCpf.isBlank()) {
            session.biometricCpf = cpf
        }
        if (!session.biometricEnabled) {
            perguntarAtivarBiometria(cpf)
        }
        FirebaseMessaging.getInstance().token.addOnSuccessListener { fcmToken ->
            lifecycleScope.launch(Dispatchers.IO) {
                try { api.registrarPushToken(fcmToken) } catch (_: Exception) {}
            }
        }
        goHomeOrDeepLink()
    }

    private fun setLoading(loading: Boolean) {
        progress.visibility = if (loading) View.VISIBLE else View.GONE
        btnBiometria.isEnabled = !loading
        btnEntrar.isEnabled = !loading
    }

    private fun inicializarBiometriaUI() {
        val canBio = canUseBiometric()
        btnBiometria.visibility = if (canBio && session.biometricEnabled && session.biometricCpf.isNotBlank()) View.VISIBLE else View.GONE
        if (session.biometricCpf.isNotBlank() && etCpf.text.isNullOrBlank()) {
            etCpf.setText(session.biometricCpf)
        }
    }

    private fun autenticarComBiometria() {
        if (!canUseBiometric()) {
            showErro("Biometria não disponível neste aparelho.")
            return
        }
        val executor = ContextCompat.getMainExecutor(this)
        val prompt = BiometricPrompt(this, executor,
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    super.onAuthenticationSucceeded(result)
                    loginComBiometria()
                }

                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    super.onAuthenticationError(errorCode, errString)
                    TelemetryLogger.logLoginFailure(
                        session.apiBaseUrl,
                        session.biometricCpf,
                        "biometria",
                        "Erro $errorCode: $errString"
                    )
                    showErro(errString.toString())
                }
            })

        val promptInfo = BiometricPrompt.PromptInfo.Builder()
            .setTitle("Entrar com biometria")
            .setSubtitle("Confirme sua identidade para continuar")
            .setNegativeButtonText("Cancelar")
            .build()

        prompt.authenticate(promptInfo)
    }

    private fun shouldOfferBiometric(): Boolean {
        return canUseBiometric() && session.biometricEnabled && session.biometricCpf.isNotBlank()
    }

    private fun canUseBiometric(): Boolean {
        val biometricManager = BiometricManager.from(this)
        return biometricManager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_WEAK) == BiometricManager.BIOMETRIC_SUCCESS
    }

    private fun loginComBiometria() {
        val cpf = session.biometricCpf
        if (cpf.length != 11) {
            showErro("CPF biométrico não configurado. Entre com CPF e senha.")
            return
        }
        etCpf.setText(cpf)

        if (session.refreshToken.isBlank()) {
            showErro("A sessão biométrica expirou. Entre com CPF e senha.")
            return
        }

        setLoading(true)
        hideErro()
        lifecycleScope.launch(Dispatchers.IO) {
            val resp = try {
                api.renovarSessao(session.refreshToken)
            } catch (e: Exception) {
                TelemetryLogger.logLoginFailure(session.apiBaseUrl, cpf, "biometria_renovar", e.message, throwable = e)
                LoginResponse(ok = false, erro = "Erro de conexão: ${e.message}")
            }
            withContext(Dispatchers.Main) {
                setLoading(false)
                if (resp.ok && !resp.access_token.isNullOrBlank()) {
                    session.accessToken = resp.access_token
                    if (!resp.refresh_token.isNullOrBlank()) {
                        session.refreshToken = resp.refresh_token
                    }
                    session.markLoginSuccess(label = android.os.Build.MODEL)
                    session.touchActivity()
                    goHomeOrDeepLink()
                } else {
                    if (resp.http_status == 401 || resp.http_status == 403) {
                        session.refreshToken = ""
                        showErro("A sessão biométrica expirou. Entre com CPF e senha.")
                    } else {
                        showErro(resp.erro ?: "Não foi possível renovar a sessão. Tente novamente.")
                    }
                }
            }
        }
    }

    private fun perguntarAtivarBiometria(cpf: String) {
        val canBio = canUseBiometric()
        if (!canBio) return
        androidx.appcompat.app.AlertDialog.Builder(this)
            .setTitle("Ativar biometria?")
            .setMessage("Deseja usar biometria nos próximos acessos deste colaborador?")
            .setPositiveButton("Ativar") { _, _ ->
                session.biometricEnabled = true
                session.biometricCpf = cpf
                btnBiometria.visibility = View.VISIBLE
            }
            .setNegativeButton("Agora não", null)
            .show()
    }

    private fun showErro(msg: String) {
        tvErro.text = msg
        tvErro.visibility = View.VISIBLE
    }

    private fun hideErro() {
        tvErro.visibility = View.GONE
    }

    private fun goHome() {
        startActivity(Intent(this, PontoActivity::class.java))
        finish()
    }

    private fun goHomeOrDeepLink() {
        val tipo = intentExtraStringSafe("tipo") ?: ""
        val arquivoId = intentExtraStringSafe("arquivo_id")?.toIntOrNull() ?: -1
        val target: Intent = when {
            tipo == "documento_assinar" && arquivoId > 0 ->
                Intent(this, DocumentosActivity::class.java).apply {
                    putExtra(FcmService.EXTRA_ARQUIVO_ID, arquivoId)
                }
            tipo == "chat" || tipo == "chat_broadcast" ->
                Intent(this, MensagensActivity::class.java)
            else ->
                Intent(this, PontoActivity::class.java)
        }
        startActivity(target)
        finish()
    }

    override fun onDestroy() {
        super.onDestroy()
    }
}
