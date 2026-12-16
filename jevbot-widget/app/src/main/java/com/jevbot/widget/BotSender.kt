package com.jevbot.widget

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.util.concurrent.Executors

/**
 * Sends a message off the main thread, stores the exchange and refreshes every widget: the widget shows
 * "Thinking…" while JevBot works and then the reply. [onDone] runs on the main thread afterwards (the voice
 * service uses it to stop itself).
 */
object BotSender {
    private val executor = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val client = JevBotClient()

    fun send(context: Context, text: String, onDone: ((JevBotClient.Result) -> Unit)? = null) {
        val app = context.applicationContext
        val prefs = Prefs(app)
        val question = text.trim()
        if (question.isEmpty()) return
        prefs.markPending(question)
        JevBotWidgetProvider.updateAll(app)
        val url = prefs.botUrl
        val token = prefs.token
        val chat = prefs.chatId
        val headers = prefs.extraHeaders
        executor.execute {
            val result = client.send(url, token, chat, question, headers)
            val shown = when (result) {
                is JevBotClient.Result.Ok -> result.reply.ifBlank { "(empty reply)" }
                is JevBotClient.Result.Error -> "⚠ " + result.message
            }
            prefs.saveExchange(question, shown)
            main.post {
                JevBotWidgetProvider.updateAll(app)
                onDone?.invoke(result)
            }
        }
    }
}
