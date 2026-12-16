package com.jevbot.widget

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.speech.RecognizerIntent

/**
 * Debug build only, disabled by default: a stand-in for the phone's voice-input screen (Google voice typing /
 * Samsung voice input), which the emulator doesn't have. The CI smoke test enables it (through WidgetHostTestActivity), taps the
 * widget's mic button and checks that the "heard" text reaches the (mock) JevBot and its reply is shown.
 * It answers ACTION_RECOGNIZE_SPEECH exactly like a real recognizer: RESULT_OK + EXTRA_RESULTS.
 */
class FakeSpeechActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val heard = intent.getStringExtra(EXTRA_FAKE_TEXT) ?: HEARD
        setResult(RESULT_OK, Intent().putStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS, arrayListOf(heard)))
        finish()
    }

    companion object {
        const val HEARD = "hello from voice"
        const val EXTRA_FAKE_TEXT = "com.jevbot.widget.extra.FAKE_TEXT"
    }
}
