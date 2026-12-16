package com.jevbot.widget

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionService
import android.speech.SpeechRecognizer

/**
 * Debug build only, disabled by default: a stand-in for the phone's speech service (Google / Samsung), which
 * the emulator doesn't have. The CI smoke test switches it on (through WidgetHostTestActivity), taps the
 * widget's mic and checks the "heard" text reaches the (mock) JevBot. Like a real recognizer it reports
 * ready, a partial result, then the final result; slowly enough that the test can see "Listening…".
 */
class FakeRecognitionService : RecognitionService() {
    private val main = Handler(Looper.getMainLooper())

    override fun onStartListening(recognizerIntent: Intent?, listener: Callback) {
        listener.readyForSpeech(Bundle())
        listener.beginningOfSpeech()
        main.postDelayed({ listener.partialResults(results("hello from")) }, 2_000)
        main.postDelayed({
            listener.endOfSpeech()
            listener.results(results(HEARD))
        }, 5_000)
    }

    override fun onStopListening(listener: Callback) {}

    override fun onCancel(listener: Callback) {
        main.removeCallbacksAndMessages(null)
    }

    private fun results(text: String) = Bundle().apply {
        putStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION, arrayListOf(text))
    }

    companion object {
        const val HEARD = "hello from voice"
    }
}
