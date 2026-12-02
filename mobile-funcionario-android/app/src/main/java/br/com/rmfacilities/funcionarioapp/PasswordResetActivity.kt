package br.com.rmfacilities.funcionarioapp

import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.button.MaterialButton
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class PasswordResetActivity : AppCompatActivity() {
    private lateinit var api: ApiClient
    private var resetImeVisible = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_password_reset)
        EdgeToEdgeUtils.apply(this)

        api = ApiClient(SessionManager(this))
        val etCpf = findViewById<TextInputEditText>(R.id.etResetCpf)
        configureKeyboardInsets()
        val tvStatus = findViewById<TextView>(R.id.tvResetStatus)
        val progress = findViewById<ProgressBar>(R.id.progressReset)
        val btnSend = findViewById<MaterialButton>(R.id.btnResetSend)

        fun showStatus(message: String, success: Boolean) {
            tvStatus.text = message
            tvStatus.setBackgroundResource(
                if (success) R.drawable.bg_info_success else R.drawable.bg_info_error
            )
            tvStatus.setTextColor(
                getColor(if (success) R.color.success else R.color.error)
            )
            tvStatus.visibility = View.VISIBLE
        }

        etCpf.addTextChangedListener(object : TextWatcher {
            private var formatting = false

            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit

            override fun afterTextChanged(s: Editable?) {
                if (formatting || s == null) return
                formatting = true
                val digits = s.toString().filter(Char::isDigit).take(11)
                val formatted = buildString {
                    digits.forEachIndexed { index, char ->
                        if (index == 3 || index == 6) append('.')
                        if (index == 9) append('-')
                        append(char)
                    }
                }
                s.replace(0, s.length, formatted)
                formatting = false
            }
        })

        findViewById<MaterialButton>(R.id.btnResetBack).setOnClickListener { finish() }
        btnSend.setOnClickListener {
            val cpf = etCpf.text?.toString()?.filter(Char::isDigit).orEmpty()
            if (cpf.length != 11) {
                showStatus(
                    "CPF inválido. Digite novamente ou entre em contato com o RH.",
                    success = false
                )
                return@setOnClickListener
            }

            tvStatus.visibility = View.GONE
            btnSend.isEnabled = false
            progress.visibility = View.VISIBLE
            lifecycleScope.launch(Dispatchers.IO) {
                val response = try {
                    api.solicitarRedefinicaoSenha(cpf)
                } catch (e: Exception) {
                    PasswordResetResponse(
                        ok = false,
                        erro = e.message ?: "Não foi possível conectar ao servidor."
                    )
                }
                withContext(Dispatchers.Main) {
                    btnSend.isEnabled = true
                    progress.visibility = View.GONE
                    showStatus(
                        response.mensagem ?: response.erro
                            ?: "Não foi possível solicitar a redefinição. Entre em contato com o RH.",
                        success = response.ok
                    )
                }
            }

        }
    }

    private fun configureKeyboardInsets() {
        val content = findViewById<View>(android.R.id.content)
        val formScroll = findViewById<ScrollView>(R.id.resetFormScroll)
        val sendButton = findViewById<MaterialButton>(R.id.btnResetSend)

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
            if (imeVisible != resetImeVisible) {
                resetImeVisible = imeVisible
                setCompactLayout(imeVisible)
                formScroll.post {
                    if (imeVisible) {
                        val targetScroll = (
                            sendButton.bottom + formScroll.paddingBottom - formScroll.height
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

    private fun setCompactLayout(compact: Boolean) {
        fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
        fun setTopMargin(view: View, marginDp: Int) {
            val params = view.layoutParams as? ViewGroup.MarginLayoutParams ?: return
            params.topMargin = dp(marginDp)
            view.layoutParams = params
        }

        val formContent = findViewById<View>(R.id.resetFormContent)
        val title = findViewById<TextView>(R.id.resetTitle)
        val instructions = findViewById<TextView>(R.id.resetInstructions)

        formContent.setPadding(
            dp(28),
            dp(if (compact) 12 else 32),
            dp(28),
            dp(if (compact) 12 else 32)
        )
        title.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, if (compact) 22f else 26f)
        instructions.setTextSize(
            android.util.TypedValue.COMPLEX_UNIT_SP,
            if (compact) 12f else 14f
        )
        setTopMargin(instructions, if (compact) 4 else 8)
        setTopMargin(findViewById(R.id.resetCpfInput), if (compact) 12 else 24)
        setTopMargin(findViewById(R.id.tvResetStatus), if (compact) 10 else 16)
        setTopMargin(findViewById(R.id.progressReset), if (compact) 10 else 16)
        setTopMargin(findViewById(R.id.btnResetSend), if (compact) 12 else 20)
        setTopMargin(findViewById(R.id.btnResetBack), if (compact) 6 else 8)
    }
}
