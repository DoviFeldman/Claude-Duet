package com.jevbot.widget

import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * Talks to JevBot's chat-bridge HTTP endpoint:
 *
 *   POST <base>/chat   {"chat": "<chat id>", "text": "<message>"}
 *   -> 200 {"reply": "...", "ms": 1234, "stats": {...}}
 *   -> 500 {"error": "..."}
 *
 * JevBot itself listens on 127.0.0.1:3999 without auth, so from a phone it has to be reached through a
 * reverse proxy / tunnel (see README). If a token is set it is sent as "Authorization: Bearer <token>"
 * for that proxy to check; JevBot ignores the header.
 *
 * Pure JVM code (no android.* imports) so it is unit-tested on the JVM.
 */
class JevBotClient(
    private val connectTimeoutMs: Int = 15_000,
    // A JevBot turn can run several tool steps (web search, weather...). bench/ask.py waits up to 400 s.
    private val readTimeoutMs: Int = 180_000,
) {
    sealed class Result {
        data class Ok(val reply: String, val ms: Long?) : Result()
        data class Error(val message: String) : Result()
    }

    fun send(baseUrl: String, token: String, chatId: String, text: String): Result {
        val url = try {
            URL(normalizeUrl(baseUrl))
        } catch (e: Exception) {
            return Result.Error("Bad bot URL: ${e.message}")
        }
        val body = JSONObject()
            .put("chat", chatId.ifBlank { DEFAULT_CHAT_ID })
            .put("text", text)
            .toString()
            .toByteArray(Charsets.UTF_8)

        var conn: HttpURLConnection? = null
        return try {
            conn = (url.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = connectTimeoutMs
                readTimeout = readTimeoutMs
                doOutput = true
                useCaches = false
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
                setRequestProperty("Accept", "application/json")
                setRequestProperty("User-Agent", "JevBotWidget/1")
                if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer ${token.trim()}")
                setFixedLengthStreamingMode(body.size)
            }
            conn.outputStream.use { it.write(body) }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val raw = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            parseResponse(code, raw)
        } catch (e: IOException) {
            Result.Error("Network error: ${e.javaClass.simpleName}${e.message?.let { ": $it" } ?: ""}")
        } catch (e: Exception) {
            Result.Error("Error: ${e.message ?: e.javaClass.simpleName}")
        } finally {
            conn?.disconnect()
        }
    }

    companion object {
        const val DEFAULT_CHAT_ID = "widget"

        /** "https://host" or "https://host/" -> "https://host/chat"; a URL with a path is kept as is. */
        fun normalizeUrl(input: String): String {
            var s = input.trim()
            require(s.isNotEmpty()) { "empty" }
            if (!s.contains("://")) s = "https://$s"
            val u = URL(s)
            val path = u.path
            return if (path.isNullOrEmpty() || path == "/") s.trimEnd('/') + "/chat" else s
        }

        fun parseResponse(code: Int, raw: String): Result {
            val json = try {
                if (raw.isBlank()) null else JSONObject(raw)
            } catch (e: Exception) {
                null
            }
            if (json == null) {
                if (code == 401 || code == 403) return Result.Error("HTTP $code: not authorized (check the token)")
                val snippet = raw.trim().take(200)
                return Result.Error("HTTP $code" + if (snippet.isNotEmpty()) ": $snippet" else " (empty response)")
            }
            if (code in 200..299) {
                if (json.has("reply")) {
                    val ms = if (json.has("ms") && !json.isNull("ms")) json.optLong("ms") else null
                    return Result.Ok(json.optString("reply"), ms)
                }
                // Image requests answer {"lines": [...]}; not used by the widget but harmless to show.
                val lines = json.optJSONArray("lines")
                if (lines != null) {
                    return Result.Ok((0 until lines.length()).joinToString("\n") { lines.optString(it) }, null)
                }
            }
            val err = json.optString("error", "")
            return Result.Error(if (err.isNotEmpty()) "HTTP $code: $err" else "HTTP $code: unexpected response")
        }
    }
}
