package com.jevbot.widget

import com.sun.net.httpserver.HttpServer
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.net.InetSocketAddress

class JevBotClientTest {
    private lateinit var server: HttpServer
    private var lastBody: String = ""
    private var lastAuth: String? = null
    private var lastPath: String = ""
    private var status = 200
    private var response = """{"reply":"pong","ms":12}"""

    private val base get() = "http://127.0.0.1:${server.address.port}"

    @Before
    fun start() {
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            lastPath = ex.requestURI.path
            lastAuth = ex.requestHeaders.getFirst("Authorization")
            lastBody = ex.requestBody.readBytes().toString(Charsets.UTF_8)
            val bytes = response.toByteArray(Charsets.UTF_8)
            ex.sendResponseHeaders(status, if (bytes.isEmpty()) -1 else bytes.size.toLong())
            if (bytes.isNotEmpty()) ex.responseBody.use { it.write(bytes) }
            ex.close()
        }
        server.start()
    }

    @After
    fun stop() = server.stop(0)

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
        val port = server.address.port
        server.stop(0)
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
