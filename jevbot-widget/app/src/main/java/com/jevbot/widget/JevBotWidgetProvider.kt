package com.jevbot.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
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
        for (id in appWidgetIds) manager.updateAppWidget(id, buildViews(context, isCompact(manager.getAppWidgetOptions(id))))
    }

    /** Resized on the home screen. Android 9 has no size-mapped RemoteViews, so pick the layout here. */
    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, appWidgetId: Int, newOptions: Bundle) {
        val compact = isCompact(newOptions)
        Log.i(TAG, "options changed id=$appWidgetId compact=$compact")
        manager.updateAppWidget(appWidgetId, buildViews(context, compact))
    }

    companion object {
        private const val TAG = "JevBotWidget"
        private const val REQ_TEXT = 1
        private const val REQ_VOICE = 2
        private const val REQ_OPEN = 3
        private const val REQ_SETTINGS = 4

        /**
         * Compact (2x1-ish) when narrower than 200dp or lower than 100dp. In portrait a launcher shows the widget at
         * MIN_WIDTH x MAX_HEIGHT. No size info yet (0) = the full layout, which is also the default size.
         */
        fun isCompact(options: Bundle?): Boolean {
            if (options == null) return false
            val w = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH)
            val h = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT)
            return (w in 1 until 200) || (h in 1 until 100)
        }

        fun updateAll(context: Context) {
            val manager = AppWidgetManager.getInstance(context) ?: return
            val ids = manager.getAppWidgetIds(ComponentName(context, JevBotWidgetProvider::class.java))
            if (ids.isEmpty()) return
            Log.i(TAG, "updateAll ids=${ids.joinToString()}")
            for (id in ids) manager.updateAppWidget(id, buildViews(context, isCompact(manager.getAppWidgetOptions(id))))
        }

        private enum class Pill(val bg: Int, val dot: Int, val text: Int) {
            NEUTRAL(R.drawable.pill_neutral, R.drawable.dot_neutral, R.color.pill_neutral_text),
            ACCENT(R.drawable.pill_accent, R.drawable.dot_accent, R.color.pill_accent_text),
            ERROR(R.drawable.pill_error, R.drawable.dot_error, R.color.pill_error_text),
        }

        private fun buildViews(context: Context, compact: Boolean): RemoteViews {
            val prefs = Prefs(context)
            val configured = prefs.isConfigured
            val listening = configured && prefs.statusKind == Prefs.STATUS_LISTENING
            val error = configured && prefs.statusKind == Prefs.STATUS_ERROR
            val pending = configured && prefs.pending

            // What the status pill says, if anything
            val pill: Pair<String, Pill>? = when {
                listening -> context.getString(R.string.status_listening) to Pill.ACCENT
                pending -> context.getString(R.string.thinking) to Pill.NEUTRAL
                error -> context.getString(R.string.status_voice_problem) to Pill.ERROR
                else -> null
            }
            val question: String
            val reply: String
            when {
                !configured -> { question = ""; reply = context.getString(R.string.widget_not_configured) }
                listening && prefs.heard.isNotEmpty() -> { question = ""; reply = prefs.heard + "…" }
                pending -> { question = ""; reply = prefs.lastQuestion }
                prefs.lastReply.isEmpty() -> { question = ""; reply = context.getString(R.string.widget_empty) }
                else -> { question = prefs.lastQuestion; reply = prefs.lastReply }
            }

            val views: RemoteViews
            if (compact) {
                views = RemoteViews(context.packageName, R.layout.widget_jevbot_compact)
                val line = when {
                    error -> prefs.status
                    pill != null && !(listening && prefs.heard.isNotEmpty()) -> pill.first
                    else -> reply
                }
                views.setTextViewText(R.id.widget_line, line)
                views.setTextViewCompoundDrawablesRelative(R.id.widget_line, pill?.second?.dot ?: 0, 0, 0, 0)
                views.setTextColor(
                    R.id.widget_line,
                    context.getColor(if (error) R.color.pill_error_text else R.color.widget_on_surface),
                )
            } else {
                views = RemoteViews(context.packageName, R.layout.widget_jevbot)
                if (pill == null) {
                    views.setViewVisibility(R.id.widget_status, View.GONE)
                } else {
                    views.setViewVisibility(R.id.widget_status, View.VISIBLE)
                    views.setTextViewText(R.id.widget_status, pill.first)
                    views.setInt(R.id.widget_status, "setBackgroundResource", pill.second.bg)
                    views.setTextViewCompoundDrawablesRelative(R.id.widget_status, pill.second.dot, 0, 0, 0)
                    views.setTextColor(R.id.widget_status, context.getColor(pill.second.text))
                }
                val note = if (error) prefs.status else ""
                views.setTextViewText(R.id.widget_note, note)
                views.setViewVisibility(R.id.widget_note, if (note.isEmpty()) View.GONE else View.VISIBLE)
                views.setTextViewText(R.id.widget_question, question)
                views.setViewVisibility(R.id.widget_question, if (question.isEmpty()) View.GONE else View.VISIBLE)
                views.setTextViewText(R.id.widget_reply, reply)
                // While waiting, the question itself is the big line, a bit muted.
                views.setTextColor(
                    R.id.widget_reply,
                    context.getColor(if (pending || listening) R.color.widget_muted else R.color.widget_on_surface),
                )
            }

            if (configured) {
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
