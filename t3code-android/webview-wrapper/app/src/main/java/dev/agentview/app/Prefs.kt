package dev.agentview.app

import android.content.Context
import android.net.Uri

/** Small wrapper around SharedPreferences plus URL parsing for the setup screen. */
class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("agentview", Context.MODE_PRIVATE)

    /** Base URL of the T3 Code server, e.g. http://100.64.0.5:3773/ (never contains a token). */
    var serverUrl: String?
        get() = sp.getString(KEY_SERVER, null)
        set(value) { sp.edit().putString(KEY_SERVER, value).apply() }

    /** One-shot URL (a pairing link) to load on next start, then forgotten. */
    var pendingUrl: String?
        get() = sp.getString(KEY_PENDING, null)
        set(value) { sp.edit().putString(KEY_PENDING, value).commit() }

    var pullToRefresh: Boolean
        get() = sp.getBoolean(KEY_PTR, true)
        set(value) { sp.edit().putBoolean(KEY_PTR, value).apply() }

    var ignoredWebViewVersion: String?
        get() = sp.getString(KEY_IGNORED_WV, null)
        set(value) { sp.edit().putString(KEY_IGNORED_WV, value).apply() }

    companion object {
        private const val KEY_SERVER = "server_url"
        private const val KEY_PENDING = "pending_url"
        private const val KEY_PTR = "pull_to_refresh"
        private const val KEY_IGNORED_WV = "ignored_webview_version"

        data class Parsed(val baseUrl: String, val firstLoadUrl: String)

        /**
         * Accepts "host:3773", "http://host:3773", "https://box.tailnet.ts.net" or a full
         * pairing URL ("http://host:3773/pair#token=XYZ"). Returns null if unusable.
         */
        fun parse(input: String): Parsed? {
            var text = input.trim()
            if (text.isEmpty()) return null
            if (!text.contains("://")) text = "http://$text"
            val uri = Uri.parse(text)
            val scheme = uri.scheme?.lowercase() ?: return null
            if (scheme != "http" && scheme != "https") return null
            if (uri.host.isNullOrEmpty()) return null
            // Use the raw authority (host[:port]) so IPv6 literals like [fd7a::1]:3773 survive.
            val authority = uri.encodedAuthority?.substringAfterLast('@') ?: return null
            val base = "$scheme://$authority/"
            return Parsed(baseUrl = base, firstLoadUrl = text)
        }

        fun sameOrigin(a: Uri, b: Uri): Boolean =
            a.scheme.equals(b.scheme, ignoreCase = true) &&
                a.host.equals(b.host, ignoreCase = true) &&
                effectivePort(a) == effectivePort(b)

        private fun effectivePort(u: Uri): Int = when {
            u.port != -1 -> u.port
            u.scheme.equals("https", ignoreCase = true) -> 443
            else -> 80
        }
    }
}
