package com.jevbot.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.util.Log
import android.view.View
import android.widget.RemoteViews

/**
 * The home-screen widget. Everything happens on the widget itself:
 *  - mic button: VoiceService listens (a short foreground service), the widget shows "Listening…", then
 *    "Thinking…", then JevBot's reply;
 *  - keyboard button: QuickInputActivity, a thin transparent input bar above the keyboard (RemoteViews can't
 *    hold a text field), which closes on send; the reply shows on the widget.
 */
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
        private const val REQ_SETTINGS = 4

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
            val status = if (prefs.isConfigured) prefs.status else ""
            views.setTextViewText(R.id.widget_status, status)
            views.setViewVisibility(R.id.widget_status, if (status.isEmpty()) View.GONE else View.VISIBLE)
            views.setTextViewText(R.id.widget_question, question)
            views.setViewVisibility(R.id.widget_question, if (question.isEmpty()) View.GONE else View.VISIBLE)
            views.setTextViewText(R.id.widget_reply, reply)

            if (prefs.isConfigured) {
                views.setOnClickPendingIntent(R.id.widget_btn_text, typeIntent(context, REQ_TEXT))
                views.setOnClickPendingIntent(R.id.widget_btn_mic, voiceIntent(context))
                views.setOnClickPendingIntent(R.id.widget_reply_area, typeIntent(context, REQ_OPEN))
            } else {
                val settings = settingsIntent(context)
                views.setOnClickPendingIntent(R.id.widget_btn_text, settings)
                views.setOnClickPendingIntent(R.id.widget_btn_mic, settings)
                views.setOnClickPendingIntent(R.id.widget_reply_area, settings)
            }
            return views
        }

        private fun typeIntent(context: Context, requestCode: Int): PendingIntent {
            val intent = Intent(context, QuickInputActivity::class.java).apply {
                action = "com.jevbot.widget.TYPE_$requestCode" // distinct so the PendingIntents never merge
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK or
                    Intent.FLAG_ACTIVITY_NO_ANIMATION
            }
            return PendingIntent.getActivity(
                context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }

        private fun voiceIntent(context: Context): PendingIntent {
            val intent = Intent(context, VoiceService::class.java).setAction(VoiceService.ACTION_TOGGLE)
            // A foreground service: on Android 9 an app in the background may only use the mic from one.
            return PendingIntent.getForegroundService(
                context, REQ_VOICE, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }

        private fun settingsIntent(context: Context): PendingIntent {
            val intent = Intent(context, SettingsActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            return PendingIntent.getActivity(
                context, REQ_SETTINGS, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
        }
    }
}
