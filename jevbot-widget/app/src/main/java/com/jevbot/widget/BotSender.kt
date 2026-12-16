package com.jevbot.widget

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.util.concurrent.Executors

/**
 * Sends a message off the main thread, stores the exchange, refreshes every widget and tells the
 * currently visible dialog (if any). The result is stored even if the dialog was closed meanwhile,
 * so the widget still shows the reply.
 */
object BotSender {
    private val executor = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val client = JevBotClient()

    /** Set by the visible AskActivity (onResume / onPause). Only touched on the main thread. */
    var listener: ((question: String, result: JevBotClient.Result) -> Unit)? = null

    fun send(context: Context, text: String) {
        val app = context.applicationContext
        val prefs = Prefs(app)
        val question = text.trim()
        if (question.isEmpty()) return
        prefs.markPending(question)
        JevBotWidgetProvider.updateAll(app)
        val url = prefs.botUrl
        val token = prefs.token
        val chat = prefs.chatId
        executor.execute {
            val result = client.send(url, token, chat, question)
            val shown = when (result) {
                is JevBotClient.Result.Ok -> result.reply.ifBlank { "(empty reply)" }
                is JevBotClient.Result.Error -> "⚠ " + result.message
            }
            prefs.saveExchange(question, shown)
            main.post {
                JevBotWidgetProvider.updateAll(app)
                listener?.invoke(question, result)
            }
        }
    }
}
