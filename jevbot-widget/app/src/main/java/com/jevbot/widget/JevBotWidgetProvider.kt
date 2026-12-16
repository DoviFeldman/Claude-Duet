package com.jevbot.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.util.Log
import android.widget.RemoteViews

class JevBotWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(context: Context, manager: AppWidgetManager, appWidgetIds: IntArray) {
        Log.i(TAG, "onUpdate ids=${appWidgetIds.joinToString()}")
        val views = buildViews(context)
        for (id in appWidgetIds) manager.updateAppWidget(id, views)
    }

    companion object {
        private const val TAG = "JevBotWidget"
        private const val REQ_TEXT = 1
        private const val REQ_VOICE = 2
        private const val REQ_OPEN = 3

        fun updateAll(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            val ids = manager.getAppWidgetIds(ComponentName(context, JevBotWidgetProvider::class.java))
            if (ids.isEmpty()) return
            Log.i(TAG, "updateAll ids=${ids.joinToString()}")
            val views = buildViews(context)
            for (id in ids) manager.updateAppWidget(id, views)
        }

        private fun buildViews(context: Context): RemoteViews {
            val prefs = Prefs(context)
            val views = RemoteViews(context.packageName, R.layout.widget_jevbot)

            val question: String
            val reply: String
            when {
                !prefs.isConfigured -> {
                    question = ""
                    reply = context.getString(R.string.widget_not_configured)
                }
                prefs.pending -> {
                    question = prefs.lastQuestion
                    reply = context.getString(R.string.thinking)
                }
                prefs.lastReply.isEmpty() -> {
                    question = ""
                    reply = context.getString(R.string.widget_empty)
                }
                else -> {
                    question = prefs.lastQuestion
                    reply = prefs.lastReply
                }
            }
            views.setTextViewText(R.id.widget_question, question)
            views.setViewVisibility(R.id.widget_question, if (question.isEmpty()) android.view.View.GONE else android.view.View.VISIBLE)
            views.setTextViewText(R.id.widget_reply, reply)

            views.setOnClickPendingIntent(R.id.widget_btn_text, askIntent(context, AskActivity.MODE_TEXT, REQ_TEXT))
            views.setOnClickPendingIntent(R.id.widget_btn_mic, askIntent(context, AskActivity.MODE_VOICE, REQ_VOICE))
            views.setOnClickPendingIntent(R.id.widget_reply_area, askIntent(context, AskActivity.MODE_VIEW, REQ_OPEN))
            return views
        }

        private fun askIntent(context: Context, mode: String, requestCode: Int): PendingIntent {
            val intent = Intent(context, AskActivity::class.java).apply {
                action = "com.jevbot.widget.ASK_$mode" // distinct action so the PendingIntents never merge
                putExtra(AskActivity.EXTRA_MODE, mode)
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
            }
            return PendingIntent.getActivity(
                context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }
    }
}
