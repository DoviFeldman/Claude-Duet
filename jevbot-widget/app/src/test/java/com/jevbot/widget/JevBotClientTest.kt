package com.jevbot.widget

import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import kotlin.concurrent.thread

/**
 * Runs JevBotClient against a tiny local HTTP server (plain ServerSocket: com.sun.net.httpserver is not on
 * the Android unit-test compile classpath) that answers like JevBot's chat bridge.
 */
class JevBotClientTest {
    private lateinit var server: ServerSocket
    @Volatile private var lastBody: String = ""
    @Volatile private var lastAuth: String? = null
    @Volatile private var lastPath: String = ""
    @Volatile private var lastHeaders: Map<String, String> = emptyMap()
    @Volatile private var extraResponseHeaders = ""
    @Volatile private var status = 200
    @Volatile private var response = """{"reply":"pong","ms":12}"""

    private val base get() = "http://127.0.0.1:${server.localPort}"

    @Before
    fun start() {
        server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        val s = server
        thread(isDaemon = true) {
            while (!s.isClosed) {
                val c = try { s.accept() } catch (e: Exception) { break }
                c.use { handle(it) }
            }
        }
    }

    private fun handle(c: Socket) {
        val input = c.getInputStream()
        // Headers, byte by byte up to the blank line.
        val head = ByteArrayOutputStream()
        while (true) {
            val b = input.read()
            if (b < 0) break
            head.write(b)
            val h = head.toByteArray()
            if (h.size >= 4 && h[h.size - 4] == '\r'.code.toByte() && h[h.size - 3] == '\n'.code.toByte() &&
                h[h.size - 2] == '\r'.code.toByte() && h[h.size - 1] == '\n'.code.toByte()) break
        }
        val lines = head.toString("UTF-8").split("\r\n")
        lastPath = lines.first().split(" ").getOrElse(1) { "" }
        val headers = lines.drop(1).filter { it.contains(":") }
            .associate { it.substringBefore(":").trim().lowercase() to it.substringAfter(":").trim() }
        lastAuth = headers["authorization"]
        lastHeaders = headers
        val len = headers["content-length"]?.toInt() ?: 0
        val body = ByteArray(len)
        var read = 0
        while (read < len) {
            val n = input.read(body, read, len - read)
            if (n < 0) break
            read += n
        }
        lastBody = String(body, 0, read, Charsets.UTF_8)
        val bytes = response.toByteArray(Charsets.UTF_8)
        val out = c.getOutputStream()
        out.write(("HTTP/1.1 $status X\r\nContent-Type: application/json\r\nContent-Length: ${bytes.size}\r\n" +
            extraResponseHeaders + "Connection: close\r\n\r\n").toByteArray(Charsets.UTF_8))
        out.write(bytes)
        out.flush()
    }

    @After
    fun stop() = server.close()

    @Test
    fun sendsChatAndTextAndParsesReply() {
        val r = JevBotClient().send("$base/chat", "", "widget", "héllo \"bot\"")
        assertEquals(JevBotClient.Result.Ok("pong", 12), r)
        assertEquals("/chat", lastPath)
        val body = JSONObject(lastBody)
        assertEquals("widget", body.getString("chat"))
        assertEquals("héllo \"bot\"", body.getString("text"))
        assertEquals(null, lastAuth)
    }

    @Test
    fun sendsBearerTokenAndDefaultChat() {
        JevBotClient().send(base, " s3cret ", "", "hi")
        assertEquals("Bearer s3cret", lastAuth)
        assertEquals("/chat", lastPath)
        assertEquals(JevBotClient.DEFAULT_CHAT_ID, JSONObject(lastBody).getString("chat"))
    }

    @Test
    fun sendsCloudflareAccessHeaders() {
        val headers = JevBotClient.cloudflareHeaders(" abc.access ", "s3cr3t")
        val r = JevBotClient().send(base, "", "widget", "hi", headers)
        assertEquals(JevBotClient.Result.Ok("pong", 12), r)
        assertEquals("abc.access", lastHeaders["cf-access-client-id"])
        assertEquals("s3cr3t", lastHeaders["cf-access-client-secret"])
        assertEquals(null, lastAuth)
        assertEquals(emptyMap<String, String>(), JevBotClient.cloudflareHeaders("", " "))
    }

    @Test
    fun reportsCloudflareLoginRedirect() {
        status = 302
        response = ""
        extraResponseHeaders = "Location: https://team.cloudflareaccess.com/cdn-cgi/access/login/jevbot.example.com\r\n"
        val r = JevBotClient().send(base, "", "c", "x")
        assertTrue(r.toString(), r is JevBotClient.Result.Error && r.message.contains("Cloudflare Access"))
    }

    @Test
    fun reportsServerError() {
        status = 500
        response = """{"error":"model down"}"""
        assertEquals(JevBotClient.Result.Error("HTTP 500: model down"), JevBotClient().send(base, "", "c", "x"))
    }

    @Test
    fun reportsNonJson() {
        status = 404
        response = "Not found"
        assertEquals(JevBotClient.Result.Error("HTTP 404: Not found"), JevBotClient().send(base, "", "c", "x"))
    }

    @Test
    fun reportsUnauthorized() {
        status = 401
        response = "Unauthorized"
        assertEquals(
            JevBotClient.Result.Error("HTTP 401: not authorized (check the token)"),
            JevBotClient().send(base, "bad", "c", "x"),
        )
    }

    @Test
    fun reportsNetworkError() {
        val port = server.localPort
        server.close()
        val r = JevBotClient(connectTimeoutMs = 2000).send("http://127.0.0.1:$port/chat", "", "c", "x")
        assertTrue(r.toString(), r is JevBotClient.Result.Error && r.message.startsWith("Network error"))
        start() // so @After has something to stop
    }

    @Test
    fun normalizesUrls() {
        assertEquals("https://bot.example.com/chat", JevBotClient.normalizeUrl("bot.example.com"))
        assertEquals("https://bot.example.com/chat", JevBotClient.normalizeUrl(" https://bot.example.com/ "))
        assertEquals("http://10.0.2.2:8099/chat", JevBotClient.normalizeUrl("http://10.0.2.2:8099"))
        assertEquals("https://x.y/jev/chat", JevBotClient.normalizeUrl("https://x.y/jev/chat"))
    }

    @Test
    fun badUrlIsAnError() {
        assertTrue(JevBotClient().send("", "", "c", "x") is JevBotClient.Result.Error)
    }

    @Test
    fun parsesLinesAndEmptyBodies() {
        assertEquals(JevBotClient.Result.Ok("a\nb", null), JevBotClient.parseResponse(200, """{"lines":["a","b"]}"""))
        assertEquals(JevBotClient.Result.Error("HTTP 502 (empty response)"), JevBotClient.parseResponse(502, ""))
        assertEquals(JevBotClient.Result.Ok("x", null), JevBotClient.parseResponse(200, """{"reply":"x","ms":null}"""))
    }
}
