package com.jevbot.widget

import android.Manifest
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast

/**
 * Small translucent dialog opened from the widget: type or speak, send to JevBot, show the reply.
 *
 * Voice input, in order of preference:
 *  1. RecognizerIntent.ACTION_RECOGNIZE_SPEECH: the phone's own voice-input screen. On a Samsung Galaxy
 *     this is answered by the Google app ("Google voice typing") if it is installed, or by Samsung's
 *     voice service; with EXTRA_PREFER_OFFLINE it uses the downloaded offline language pack when there is
 *     one. Needs no microphone permission in this app.
 *  2. If no app answers that intent but a RecognitionService exists: SpeechRecognizer inside this dialog
 *     (asks for the microphone permission once).
 *  3. Otherwise: a short message and the keyboard (typed input always works).
 */
class AskActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var input: EditText
    private lateinit var replyView: TextView
    private lateinit var questionView: TextView
    private lateinit var progress: ProgressBar
    private lateinit var micButton: ImageButton
    private lateinit var sendButton: ImageButton
    private var recognizer: SpeechRecognizer? = null
    private var listening = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_ask)
        prefs = Prefs(this)

        input = findViewById(R.id.ask_input)
        replyView = findViewById(R.id.ask_reply)
        questionView = findViewById(R.id.ask_question)
        progress = findViewById(R.id.ask_progress)
        micButton = findViewById(R.id.ask_mic)
        sendButton = findViewById(R.id.ask_send)

        sendButton.setOnClickListener { sendCurrent() }
        micButton.setOnClickListener { startVoice() }
        findViewById<ImageButton>(R.id.ask_settings).setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }
        input.setOnEditorActionListener { _, actionId, event ->
            val enter = event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN
            if (actionId == EditorInfo.IME_ACTION_SEND || enter) {
                sendCurrent(); true
            } else false
        }

        if (savedInstanceState == null) handleIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    override fun onResume() {
        super.onResume()
        BotSender.listener = { q, result -> showResult(q, result) }
        renderStored()
    }

    override fun onPause() {
        BotSender.listener = null
        super.onPause()
    }

    override fun onDestroy() {
        recognizer?.destroy()
        recognizer = null
        super.onDestroy()
    }

    private fun handleIntent(intent: Intent?) {
        if (!prefs.isConfigured) {
            Toast.makeText(this, R.string.set_up_first, Toast.LENGTH_LONG).show()
            startActivity(Intent(this, SettingsActivity::class.java))
            finish()
            return
        }
        val preset = intent?.getStringExtra(EXTRA_TEXT)
        val autoSend = intent?.getBooleanExtra(EXTRA_AUTO_SEND, false) ?: false
        val mode = intent?.getStringExtra(EXTRA_MODE)
        if (!preset.isNullOrBlank()) input.setText(preset)
        when {
            !preset.isNullOrBlank() && autoSend -> sendCurrent()
            mode == MODE_VOICE -> startVoice()
            mode == MODE_VIEW -> Unit // just show the last exchange
            else -> showKeyboard()
        }
    }

    private fun renderStored() {
        val busy = prefs.pending
        setBusy(busy)
        val q = prefs.lastQuestion
        questionView.text = q
        questionView.visibility = if (q.isEmpty()) View.GONE else View.VISIBLE
        replyView.text = when {
            busy -> getString(R.string.thinking)
            prefs.lastReply.isNotEmpty() -> prefs.lastReply
            else -> getString(R.string.ask_hint_reply)
        }
    }

    private fun sendCurrent() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) {
            showKeyboard(); return
        }
        input.setText("")
        BotSender.send(this, text)
        renderStored()
    }

    private fun showResult(question: String, result: JevBotClient.Result) {
        if (isFinishing || isDestroyed) return
        setBusy(false)
        questionView.text = question
        questionView.visibility = View.VISIBLE
        replyView.text = when (result) {
            is JevBotClient.Result.Ok -> result.reply.ifBlank { "(empty reply)" }
            is JevBotClient.Result.Error -> "⚠ " + result.message
        }
    }

    private fun setBusy(busy: Boolean) {
        progress.visibility = if (busy) View.VISIBLE else View.INVISIBLE
        sendButton.isEnabled = !busy
    }

    private fun showKeyboard() {
        input.requestFocus()
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE)
    }

    // ---- Voice ----

    private fun recognizerIntent() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_PROMPT, getString(R.string.speak_now))
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
    }

    private fun startVoice() {
        if (listening) {
            recognizer?.stopListening(); return
        }
        val intent = recognizerIntent()
        if (intent.resolveActivity(packageManager) != null) {
            try {
                startActivityForResult(intent, REQ_SPEECH)
                return
            } catch (e: ActivityNotFoundException) {
                // fall through
            } catch (e: SecurityException) {
                // fall through
            }
        }
        if (SpeechRecognizer.isRecognitionAvailable(this)) {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                listenInline()
            } else {
                requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_MIC_PERMISSION)
            }
            return
        }
        voiceUnavailable()
    }

    private fun voiceUnavailable() {
        Toast.makeText(this, R.string.voice_unavailable, Toast.LENGTH_LONG).show()
        showKeyboard()
    }

    // Plain framework callback (no AndroidX Activity Result API, to stay dependency-free).
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_SPEECH) return
        val heard = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (resultCode == RESULT_OK && !heard.isNullOrBlank()) {
            input.setText(heard)
            sendCurrent()
        } else {
            showKeyboard()
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_MIC_PERMISSION) return
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) listenInline() else voiceUnavailable()
    }

    private fun listenInline() {
        val r = recognizer ?: SpeechRecognizer.createSpeechRecognizer(this).also { recognizer = it }
        r.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {
                input.hint = getString(R.string.listening)
            }
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(eventType: Int, params: Bundle?) {}
            override fun onPartialResults(partialResults: Bundle?) {
                partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    ?.let { input.setText(it) }
            }
            override fun onError(error: Int) {
                stopListeningUi()
                Toast.makeText(this@AskActivity, getString(R.string.voice_error, error), Toast.LENGTH_SHORT).show()
                showKeyboard()
            }
            override fun onResults(results: Bundle?) {
                stopListeningUi()
                val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                if (!heard.isNullOrBlank()) {
                    input.setText(heard)
                    sendCurrent()
                } else showKeyboard()
            }
        })
        listening = true
        micButton.isActivated = true
        r.startListening(recognizerIntent().putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true))
    }

    private fun stopListeningUi() {
        listening = false
        micButton.isActivated = false
        input.hint = getString(R.string.ask_hint)
    }

    companion object {
        const val EXTRA_MODE = "com.jevbot.widget.extra.MODE"
        const val EXTRA_TEXT = "com.jevbot.widget.extra.TEXT"
        const val EXTRA_AUTO_SEND = "com.jevbot.widget.extra.AUTO_SEND"
        const val MODE_TEXT = "text"
        const val MODE_VOICE = "voice"
        const val MODE_VIEW = "view"
        private const val REQ_SPEECH = 10
        private const val REQ_MIC_PERMISSION = 11
    }
}
