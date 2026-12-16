package com.jevbot.widget

import android.content.Context
import android.content.SharedPreferences

/**
 * Settings and the last exchange, in plain app-private SharedPreferences (file shared_prefs/jevbot.xml).
 * App-private storage is only readable by this app on a non-rooted phone. EncryptedSharedPreferences was
 * skipped on purpose: it pulls in AndroidX security-crypto + Tink and is deprecated upstream.
 * The CI smoke test pre-seeds this exact file, so keep the file name and keys stable.
 */
class Prefs(context: Context) {
    private val sp: SharedPreferences =
        context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    var botUrl: String
        get() = sp.getString(KEY_URL, "") ?: ""
        set(v) = sp.edit().putString(KEY_URL, v.trim()).apply()

    var token: String
        get() = sp.getString(KEY_TOKEN, "") ?: ""
        set(v) = sp.edit().putString(KEY_TOKEN, v.trim()).apply()

    var chatId: String
        get() = (sp.getString(KEY_CHAT, "") ?: "").ifBlank { JevBotClient.DEFAULT_CHAT_ID }
        set(v) = sp.edit().putString(KEY_CHAT, v.trim()).apply()

    /** Cloudflare Access service token (optional), sent as CF-Access-Client-Id / CF-Access-Client-Secret. */
    var cfClientId: String
        get() = sp.getString(KEY_CF_ID, "") ?: ""
        set(v) = sp.edit().putString(KEY_CF_ID, v.trim()).apply()

    var cfClientSecret: String
        get() = sp.getString(KEY_CF_SECRET, "") ?: ""
        set(v) = sp.edit().putString(KEY_CF_SECRET, v.trim()).apply()

    val extraHeaders: Map<String, String> get() = JevBotClient.cloudflareHeaders(cfClientId, cfClientSecret)

    /** Voice state shown on the widget: STATUS_LISTENING, STATUS_ERROR (with [status] saying why) or "". */
    val statusKind: String get() = sp.getString(KEY_STATUS_KIND, "") ?: ""

    /** Why voice input didn't work (with STATUS_ERROR). */
    val status: String get() = sp.getString(KEY_STATUS, "") ?: ""

    /** Words heard so far while listening. */
    val heard: String get() = sp.getString(KEY_HEARD, "") ?: ""

    fun setListening(heard: String = "") {
        sp.edit().putString(KEY_STATUS_KIND, STATUS_LISTENING).putString(KEY_STATUS, "").putString(KEY_HEARD, heard).commit()
    }

    fun setError(message: String) {
        sp.edit().putString(KEY_STATUS_KIND, STATUS_ERROR).putString(KEY_STATUS, message).putString(KEY_HEARD, "").commit()
    }

    fun clearStatus() {
        sp.edit().putString(KEY_STATUS_KIND, "").putString(KEY_STATUS, "").putString(KEY_HEARD, "").commit()
    }

    val lastQuestion: String get() = sp.getString(KEY_LAST_Q, "") ?: ""
    val lastReply: String get() = sp.getString(KEY_LAST_REPLY, "") ?: ""
    val lastAt: Long get() = sp.getLong(KEY_LAST_AT, 0L)
    val pending: Boolean get() = sp.getBoolean(KEY_PENDING, false)

    fun markPending(question: String) {
        sp.edit().putString(KEY_LAST_Q, question).putBoolean(KEY_PENDING, true)
            .putString(KEY_STATUS_KIND, "").putString(KEY_STATUS, "").putString(KEY_HEARD, "").commit()
    }

    fun saveExchange(question: String, reply: String) {
        sp.edit()
            .putString(KEY_LAST_Q, question)
            .putString(KEY_LAST_REPLY, reply)
            .putLong(KEY_LAST_AT, System.currentTimeMillis())
            .putBoolean(KEY_PENDING, false)
            .commit()
    }

    val isConfigured: Boolean get() = botUrl.isNotBlank()

    companion object {
        const val FILE = "jevbot"
        const val KEY_URL = "bot_url"
        const val KEY_TOKEN = "bot_token"
        const val KEY_CHAT = "chat_id"
        const val KEY_LAST_Q = "last_question"
        const val KEY_LAST_REPLY = "last_reply"
        const val KEY_LAST_AT = "last_at"
        const val KEY_PENDING = "pending"
        const val KEY_CF_ID = "cf_access_client_id"
        const val KEY_CF_SECRET = "cf_access_client_secret"
        const val KEY_STATUS = "status"
        const val KEY_STATUS_KIND = "status_kind"
        const val KEY_HEARD = "heard"
        const val STATUS_LISTENING = "listening"
        const val STATUS_ERROR = "error"
    }
}
