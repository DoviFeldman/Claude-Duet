package com.jevbot.widget

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.EditText
import android.widget.TextView

/** Launcher screen: bot URL, token, chat id, and a connection test. */
class SettingsActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var urlField: EditText
    private lateinit var tokenField: EditText
    private lateinit var chatField: EditText
    private lateinit var status: TextView
    private val main = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_settings)
        prefs = Prefs(this)

        urlField = findViewById(R.id.settings_url)
        tokenField = findViewById(R.id.settings_token)
        chatField = findViewById(R.id.settings_chat)
        status = findViewById(R.id.settings_status)

        urlField.setText(prefs.botUrl)
        tokenField.setText(prefs.token)
        chatField.setText(prefs.chatId)

        findViewById<Button>(R.id.settings_save).setOnClickListener {
            save()
            status.text = getString(R.string.saved)
        }
        findViewById<Button>(R.id.settings_test).setOnClickListener { test() }
        findViewById<Button>(R.id.settings_open).setOnClickListener {
            save()
            startActivity(Intent(this, AskActivity::class.java).putExtra(AskActivity.EXTRA_MODE, AskActivity.MODE_TEXT))
        }
    }

    private fun save() {
        prefs.botUrl = urlField.text.toString()
        prefs.token = tokenField.text.toString()
        prefs.chatId = chatField.text.toString()
        JevBotWidgetProvider.updateAll(this)
    }

    private fun test() {
        save()
        if (!prefs.isConfigured) {
            status.text = getString(R.string.set_up_first); return
        }
        status.text = getString(R.string.testing)
        val url = prefs.botUrl
        val token = prefs.token
        val chat = prefs.chatId
        // "/help" is answered by JevBot's chat bridge itself, without a model call, so the test costs nothing.
        Thread {
            val result = JevBotClient(readTimeoutMs = 30_000).send(url, token, chat, "/help")
            main.post {
                if (isDestroyed) return@post
                status.text = when (result) {
                    is JevBotClient.Result.Ok -> getString(R.string.test_ok, result.reply.take(300))
                    is JevBotClient.Result.Error -> getString(R.string.test_failed, result.message)
                }
            }
        }.start()
    }
}
