package com.jevbot.widget

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

/** Launcher screen: bot URL, token, Cloudflare Access service token, chat id, connection test, mic permission. */
class SettingsActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var urlField: EditText
    private lateinit var tokenField: EditText
    private lateinit var cfIdField: EditText
    private lateinit var cfSecretField: EditText
    private lateinit var chatField: EditText
    private lateinit var status: TextView
    private lateinit var micButton: Button
    private val main = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        prefs = Prefs(this)

        urlField = findViewById(R.id.settings_url)
        tokenField = findViewById(R.id.settings_token)
        cfIdField = findViewById(R.id.settings_cf_id)
        cfSecretField = findViewById(R.id.settings_cf_secret)
        chatField = findViewById(R.id.settings_chat)
        status = findViewById(R.id.settings_status)
        micButton = findViewById(R.id.settings_mic)

        urlField.setText(prefs.botUrl)
        tokenField.setText(prefs.token)
        cfIdField.setText(prefs.cfClientId)
        cfSecretField.setText(prefs.cfClientSecret)
        chatField.setText(prefs.chatId)

        findViewById<Button>(R.id.settings_save).setOnClickListener {
            save()
            setStatus(getString(R.string.saved))
        }
        findViewById<Button>(R.id.settings_test).setOnClickListener { test() }
        micButton.setOnClickListener { requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_MIC) }
    }

    override fun onResume() {
        super.onResume()
        micButton.isEnabled = !hasMic()
        if (hasMic()) micButton.text = getString(R.string.settings_mic_ok)
    }

    private fun setStatus(text: CharSequence) {
        status.text = text
        status.visibility = if (text.isEmpty()) android.view.View.GONE else android.view.View.VISIBLE
    }

    private fun hasMic() = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_MIC) return
        val ok = grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED
        setStatus(getString(if (ok) R.string.settings_mic_ok else R.string.settings_mic_denied))
        if (ok) {
            prefs.clearStatus() // clear a "microphone not allowed" note on the widget
            JevBotWidgetProvider.updateAll(this)
        }
        onResume()
    }

    private fun save() {
        prefs.botUrl = urlField.text.toString()
        prefs.token = tokenField.text.toString()
        prefs.cfClientId = cfIdField.text.toString()
        prefs.cfClientSecret = cfSecretField.text.toString()
        prefs.chatId = chatField.text.toString()
        JevBotWidgetProvider.updateAll(this)
    }

    private fun test() {
        save()
        if (!prefs.isConfigured) {
            setStatus(getString(R.string.set_up_first)); return
        }
        setStatus(getString(R.string.testing))
        val url = prefs.botUrl
        val token = prefs.token
        val chat = prefs.chatId
        val headers = prefs.extraHeaders
        // "/help" is answered by JevBot's chat bridge itself, without a model call, so the test costs nothing.
        Thread {
            val result = JevBotClient(readTimeoutMs = 30_000).send(url, token, chat, "/help", headers)
            main.post {
                if (isDestroyed) return@post
                setStatus(
                    when (result) {
                        is JevBotClient.Result.Ok -> getString(R.string.test_ok, result.reply.take(300))
                        is JevBotClient.Result.Error -> getString(R.string.test_failed, result.message)
                    },
                )
            }
        }.start()
    }

    companion object {
        private const val REQ_MIC = 1
    }
}
