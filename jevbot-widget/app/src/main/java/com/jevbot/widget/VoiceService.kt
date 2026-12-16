package com.jevbot.widget

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.util.Log

/**
 * Voice input straight from the widget's mic button, with no screen in between.
 *
 * Runs as a short-lived foreground service: on Android 9 an app that isn't on screen gets silence from the
 * mic unless it has one. It listens with SpeechRecognizer (the phone's speech service: Google or Samsung),
 * shows "Listening…" and the words heard so far on the widget, sends the text to JevBot (the widget shows
 * "Thinking…", then the reply) and stops. Tapping the mic again while listening stops listening early.
 * If there's no speech service or no mic permission, the widget says so instead.
 */
class VoiceService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var recognizer: SpeechRecognizer? = null
    private var listening = false
    private var sending = false
    private val timeout = Runnable { finishWithStatus(getString(R.string.voice_no_match)) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        goForeground() // first, always: startForegroundService() must be answered within 5 s
        val prefs = Prefs(this)
        when {
            listening -> { recognizer?.stopListening(); return START_NOT_STICKY }
            sending -> return START_NOT_STICKY
            !prefs.isConfigured -> return finishWithStatus(getString(R.string.widget_not_configured))
        }
        val component = recognizerComponent(this)
            ?: return finishWithStatus(getString(R.string.voice_unavailable))
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            return finishWithStatus(getString(R.string.voice_need_permission))
        }
        Log.i(TAG, "listening with $component")
        prefs.status = getString(R.string.listening)
        JevBotWidgetProvider.updateAll(this)
        val r = SpeechRecognizer.createSpeechRecognizer(this, component).also { recognizer = it }
        r.setRecognitionListener(listener)
        listening = true
        r.startListening(
            Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName),
        )
        main.postDelayed(timeout, MAX_LISTEN_MS)
        return START_NOT_STICKY
    }

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            val heard = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
            if (!heard.isNullOrBlank()) {
                Prefs(this@VoiceService).status = getString(R.string.listening_heard, heard)
                JevBotWidgetProvider.updateAll(this@VoiceService)
            }
        }

        override fun onError(error: Int) {
            Log.i(TAG, "recognizer error $error")
            val msg = when (error) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> getString(R.string.voice_no_match)
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> getString(R.string.voice_need_permission)
                else -> getString(R.string.voice_error, error)
            }
            finishWithStatus(msg)
        }

        override fun onResults(results: Bundle?) {
            val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
            Log.i(TAG, "heard: $heard")
            stopRecognizer()
            if (heard.isNullOrBlank()) {
                finishWithStatus(getString(R.string.voice_no_match)); return
            }
            sending = true
            // markPending clears the status line; the widget shows the question and "Thinking…".
            BotSender.send(this@VoiceService, heard) { stopService() }
        }
    }

    private fun stopRecognizer() {
        main.removeCallbacks(timeout)
        listening = false
        recognizer?.destroy()
        recognizer = null
    }

    private fun finishWithStatus(message: String): Int {
        stopRecognizer()
        Prefs(this).status = message
        JevBotWidgetProvider.updateAll(this)
        stopService()
        return START_NOT_STICKY
    }

    private fun stopService() {
        sending = false
        stopForeground(true)
        stopSelf()
    }

    override fun onDestroy() {
        stopRecognizer()
        super.onDestroy()
    }

    private fun goForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.voice_channel), NotificationManager.IMPORTANCE_LOW),
        )
        val n = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_mic)
            .setContentTitle(getString(R.string.voice_notification))
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        } else {
            startForeground(NOTIFICATION_ID, n)
        }
    }

    companion object {
        const val ACTION_TOGGLE = "com.jevbot.widget.VOICE_TOGGLE"
        private const val TAG = "JevBotVoice"
        private const val CHANNEL = "voice"
        private const val NOTIFICATION_ID = 1
        private const val MAX_LISTEN_MS = 30_000L

        /**
         * The speech service to use: the phone's chosen one (Settings > voice input) if it is installed, else
         * Google's, else any. Picking it ourselves also works on phones where no default is set, where
         * SpeechRecognizer.createSpeechRecognizer(context) would just fail.
         */
        fun recognizerComponent(context: Context): ComponentName? {
            val services = context.packageManager.queryIntentServices(Intent(RecognitionService.SERVICE_INTERFACE), 0)
                .map { ComponentName(it.serviceInfo.packageName, it.serviceInfo.name) }
            Log.i(TAG, "speech services: $services")
            if (services.isEmpty()) return null
            val chosen = Settings.Secure.getString(context.contentResolver, "voice_recognition_service")
                ?.let { ComponentName.unflattenFromString(it) }
            return services.firstOrNull { it == chosen }
                ?: services.firstOrNull { it.packageName == "com.google.android.googlequicksearchbox" }
                ?: services.first()
        }
    }
}
