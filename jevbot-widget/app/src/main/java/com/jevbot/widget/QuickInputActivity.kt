package com.jevbot.widget

import android.app.Activity
import android.os.Bundle
import android.view.KeyEvent
import android.view.inputmethod.EditorInfo
import android.widget.EditText

/**
 * The keyboard button's input: a thin, see-through text bar that sits right above the keyboard, with no
 * dimming, title or dialog frame, so the home screen and the widget stay visible behind it. (A widget can't
 * hold a text field itself.) Sending closes it at once; JevBot's reply shows on the widget. Tapping anywhere
 * else, or Back, closes it without sending.
 */
class QuickInputActivity : Activity() {
    private lateinit var input: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_quick_input)
        input = findViewById(R.id.quick_input)
        findViewById<android.view.View>(R.id.quick_root).setOnClickListener { close() }
        findViewById<android.view.View>(R.id.quick_send).setOnClickListener { send() }
        input.setOnEditorActionListener { _, actionId, event ->
            val enter = event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN
            if (actionId == EditorInfo.IME_ACTION_SEND || enter) {
                send(); true
            } else false
        }
        input.requestFocus()
    }

    private fun send() {
        val text = input.text.toString().trim()
        if (text.isNotEmpty()) BotSender.send(this, text)
        close()
    }

    private fun close() {
        finish()
        @Suppress("DEPRECATION")
        overridePendingTransition(0, 0)
    }
}
