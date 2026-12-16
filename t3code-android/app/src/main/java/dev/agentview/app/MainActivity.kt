package dev.agentview.app

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout

/**
 * Full-screen WebView pointed at the user's own T3 Code server. T3 Code's web UI talks to the
 * server over HTTP + a WebSocket on the same origin, which the platform WebView supports natively.
 */
class MainActivity : Activity() {
    private lateinit var prefs: Prefs
    private lateinit var webView: WebView
    private lateinit var swipe: SwipeRefreshLayout
    private lateinit var progress: ProgressBar
    private lateinit var errorView: View
    private lateinit var errorDetail: TextView

    private val mainHandler = Handler(Looper.getMainLooper())

    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private var pendingPermission: PermissionRequest? = null
    private var pendingDownload: DownloadManager.Request? = null

    /** Updated from JS on every touchstart: true if the touched element can still scroll up. */
    @Volatile
    private var jsCanScrollUp = false
    private var webViewDestroyed = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = Prefs(this)

        if (prefs.serverUrl == null) {
            startActivity(Intent(this, SetupActivity::class.java))
            finish()
            return
        }

        setContentView(R.layout.activity_main)
        webView = findViewById(R.id.webview)
        swipe = findViewById(R.id.swipe)
        progress = findViewById(R.id.progress)
        errorView = findViewById(R.id.error_view)
        errorDetail = findViewById(R.id.error_detail)

        findViewById<Button>(R.id.error_retry).setOnClickListener {
            errorView.visibility = View.GONE
            if (webView.url.isNullOrEmpty() || webView.url == "about:blank") loadStart() else webView.reload()
        }
        findViewById<Button>(R.id.error_change).setOnClickListener { openSetup() }

        configureWebView()
        configureSwipe()

        if (intent?.action == ACTION_CHANGE_SERVER) openSetup()
        loadStart()
        checkWebViewVersion()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        when (intent.action) {
            ACTION_RELOAD_SERVER -> {
                swipe.isEnabled = prefs.pullToRefresh
                loadStart()
            }
            ACTION_CHANGE_SERVER -> openSetup()
        }
    }

    private fun loadStart() {
        val pending = prefs.pendingUrl
        prefs.pendingUrl = null // pairing tokens are single-use; never reload them
        val url = pending ?: prefs.serverUrl ?: return
        Log.i(TAG, "Loading ${redact(url)}")
        errorView.visibility = View.GONE
        webView.loadUrl(url)
    }

    private fun openSetup() {
        startActivity(Intent(this, SetupActivity::class.java))
    }

    @SuppressLint("SetJavaScriptEnabled", "JavascriptInterface")
    private fun configureWebView() {
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG) // chrome://inspect from a PC

        val cookies = CookieManager.getInstance()
        cookies.setAcceptCookie(true)
        cookies.setAcceptThirdPartyCookies(webView, true)

        with(webView.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true // localStorage / IndexedDB used by the web app
            databaseEnabled = true
            mediaPlaybackRequiresUserGesture = false
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            loadWithOverviewMode = true
            useWideViewPort = true
            setSupportZoom(false)
            builtInZoomControls = false
            displayZoomControls = false
            allowFileAccess = false
            allowContentAccess = true
            javaScriptCanOpenWindowsAutomatically = false
            setSupportMultipleWindows(false) // target=_blank navigations go through shouldOverrideUrlLoading
            cacheMode = WebSettings.LOAD_DEFAULT
            userAgentString = "$userAgentString AgentView/${BuildConfig.VERSION_NAME}"
        }

        webView.addJavascriptInterface(Bridge(), "AgentViewAndroid")
        webView.webViewClient = Client()
        webView.webChromeClient = ChromeClient()
        webView.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            startDownload(url, userAgent, contentDisposition, mimeType)
        }
    }

    private fun configureSwipe() {
        swipe.isEnabled = prefs.pullToRefresh
        swipe.setColorSchemeColors(getColor(R.color.accent))
        swipe.setProgressBackgroundColorSchemeColor(getColor(R.color.icon_bg))
        // The T3 Code UI scrolls inside inner containers, so window scrollY is almost always 0.
        // Only allow the refresh gesture when the touched element is itself scrolled to the top.
        swipe.setOnChildScrollUpCallback { _, _ -> webView.scrollY > 0 || jsCanScrollUp }
        swipe.setOnRefreshListener {
            webView.reload()
            mainHandler.postDelayed({ swipe.isRefreshing = false }, 10_000)
        }
    }

    private inner class Bridge {
        @JavascriptInterface
        fun setCanScrollUp(value: Boolean) {
            jsCanScrollUp = value
        }
    }

    private inner class Client : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (!request.isForMainFrame) return false
            val url = request.url
            val scheme = url.scheme?.lowercase()
            if (scheme == "about" || scheme == "blob" || scheme == "data" || scheme == "javascript") return false
            val server = prefs.serverUrl?.let(Uri::parse)
            if ((scheme == "http" || scheme == "https") && server != null && Prefs.sameOrigin(url, server)) {
                return false
            }
            // Everything else (GitHub links, docs, mailto:, intent:…) opens outside the app.
            openExternal(url)
            return true
        }

        override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
            progress.visibility = View.VISIBLE
            jsCanScrollUp = false
        }

        override fun onPageFinished(view: WebView, url: String) {
            progress.visibility = View.GONE
            swipe.isRefreshing = false
            view.evaluateJavascript(PULL_TO_REFRESH_JS, null)
            CookieManager.getInstance().flush()
            Log.i(TAG, "PAGE_FINISHED url=${redact(url)} title=${view.title}")
            if (BuildConfig.DEBUG) {
                // Diagnostic line used by the CI smoke test (and handy with `adb logcat -s AgentView`).
                mainHandler.postDelayed({
                    if (!isDestroyed) view.evaluateJavascript(PAGE_CHECK_JS) { result ->
                        Log.i(TAG, "PAGE_CHECK $result")
                    }
                }, 8_000)
            }
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (!request.isForMainFrame) return
            Log.w(TAG, "Main frame error ${error.errorCode}: ${error.description}")
            progress.visibility = View.GONE
            swipe.isRefreshing = false
            errorDetail.text = "${error.description}\n\n${prefs.serverUrl}"
            errorView.visibility = View.VISIBLE
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            // The renderer crashed or was killed for memory: rebuild the activity instead of dying.
            Log.e(TAG, "WebView renderer gone (crash=${detail.didCrash()}), recreating")
            (view.parent as? ViewGroup)?.removeView(view)
            view.destroy()
            webViewDestroyed = true
            recreate()
            return true
        }
    }

    private inner class ChromeClient : WebChromeClient() {
        override fun onProgressChanged(view: WebView, newProgress: Int) {
            progress.progress = newProgress
            if (newProgress >= 100) progress.visibility = View.GONE
        }

        override fun onReceivedTitle(view: WebView, title: String?) {
            Log.i(TAG, "TITLE $title")
        }

        override fun onConsoleMessage(message: ConsoleMessage): Boolean {
            if (BuildConfig.DEBUG) {
                Log.d(TAG, "console[${message.messageLevel()}] ${message.message()} (${message.sourceId()}:${message.lineNumber()})")
            }
            return true
        }

        override fun onShowFileChooser(
            webView: WebView,
            filePathCallback: ValueCallback<Array<Uri>>,
            fileChooserParams: FileChooserParams,
        ): Boolean {
            fileCallback?.onReceiveValue(null)
            fileCallback = filePathCallback
            val intent = fileChooserParams.createIntent().apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                if (type.isNullOrEmpty()) type = "*/*"
                if (fileChooserParams.mode == FileChooserParams.MODE_OPEN_MULTIPLE) {
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                }
            }
            return try {
                startActivityForResult(Intent.createChooser(intent, null), REQ_FILE)
                true
            } catch (e: ActivityNotFoundException) {
                fileCallback = null
                filePathCallback.onReceiveValue(null)
                Toast.makeText(this@MainActivity, R.string.no_file_picker, Toast.LENGTH_SHORT).show()
                true
            }
        }

        override fun onPermissionRequest(request: PermissionRequest) {
            val server = prefs.serverUrl?.let(Uri::parse)
            val fromServer = server != null && Prefs.sameOrigin(request.origin, server)
            val wantsAudio = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
            if (!fromServer || !wantsAudio) {
                request.deny()
                return
            }
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
            } else {
                pendingPermission?.deny()
                pendingPermission = request
                requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_AUDIO)
            }
        }
    }

    @Deprecated("Activity result API from the framework; fine for this tiny app")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode != REQ_FILE) {
            super.onActivityResult(requestCode, resultCode, data)
            return
        }
        val callback = fileCallback ?: return
        fileCallback = null
        val uris: Array<Uri>? = if (resultCode != RESULT_OK || data == null) {
            null
        } else {
            val clip = data.clipData
            if (clip != null && clip.itemCount > 0) {
                Array(clip.itemCount) { clip.getItemAt(it).uri }
            } else {
                data.data?.let { arrayOf(it) }
                    ?: WebChromeClient.FileChooserParams.parseResult(resultCode, data)
            }
        }
        callback.onReceiveValue(uris)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, grantResults: IntArray) {
        val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
        when (requestCode) {
            REQ_AUDIO -> {
                val req = pendingPermission ?: return
                pendingPermission = null
                if (granted) req.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else req.deny()
            }
            REQ_STORAGE -> {
                val dl = pendingDownload ?: return
                pendingDownload = null
                if (granted) enqueue(dl)
            }
        }
    }

    private fun startDownload(url: String, userAgent: String, contentDisposition: String?, mimeType: String?) {
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            Toast.makeText(this, R.string.download_unsupported, Toast.LENGTH_SHORT).show()
            return
        }
        val fileName = URLUtil.guessFileName(url, contentDisposition, mimeType)
        val request = DownloadManager.Request(Uri.parse(url)).apply {
            setMimeType(mimeType)
            CookieManager.getInstance().getCookie(url)?.let { addRequestHeader("Cookie", it) }
            addRequestHeader("User-Agent", userAgent)
            setTitle(fileName)
            setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName)
        }
        // Android 9 and older need the storage permission to write to Downloads.
        if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.P &&
            checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED
        ) {
            pendingDownload = request
            requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), REQ_STORAGE)
            return
        }
        enqueue(request)
    }

    private fun enqueue(request: DownloadManager.Request) {
        try {
            (getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager).enqueue(request)
            Toast.makeText(this, R.string.download_started, Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Log.w(TAG, "Download failed", e)
            Toast.makeText(this, R.string.download_unsupported, Toast.LENGTH_SHORT).show()
        }
    }

    private fun openExternal(uri: Uri) {
        try {
            val intent = if (uri.scheme.equals("intent", ignoreCase = true)) {
                Intent.parseUri(uri.toString(), Intent.URI_INTENT_SCHEME).apply {
                    addCategory(Intent.CATEGORY_BROWSABLE)
                    component = null
                    selector = null
                }
            } else {
                Intent(Intent.ACTION_VIEW, uri)
            }
            startActivity(intent)
        } catch (e: Exception) {
            Log.w(TAG, "No app for $uri", e)
        }
    }

    private fun checkWebViewVersion() {
        val info = WebViewInfo.detect(this)
        if (info == null) {
            Log.w(TAG, "WEBVIEW unknown")
            return
        }
        Log.i(TAG, "WEBVIEW package=${info.packageName} version=${info.versionName} newEnough=${info.isNewEnough}")
        if (info.isNewEnough || prefs.ignoredWebViewVersion == info.versionName) return
        AlertDialog.Builder(this)
            .setTitle(R.string.webview_old_title)
            .setMessage(getString(R.string.webview_old_body, info.label, info.versionName, BuildConfig.MIN_WEBVIEW_MAJOR))
            .setPositiveButton(R.string.webview_update) { _, _ -> openPlayStore(info.packageName) }
            .setNegativeButton(R.string.webview_ignore) { _, _ -> prefs.ignoredWebViewVersion = info.versionName }
            .show()
    }

    private fun openPlayStore(pkg: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=$pkg")))
        } catch (e: ActivityNotFoundException) {
            openExternal(Uri.parse("https://play.google.com/store/apps/details?id=$pkg"))
        }
    }

    @Deprecated("Framework back handling; still delivered with targetSdk 34")
    override fun onBackPressed() {
        when {
            errorView.visibility == View.VISIBLE -> showRootMenu()
            webView.canGoBack() -> webView.goBack()
            else -> showRootMenu()
        }
    }

    private fun showRootMenu() {
        val items = arrayOf(getString(R.string.reload), getString(R.string.change_server), getString(R.string.exit))
        AlertDialog.Builder(this)
            .setTitle(R.string.root_back_title)
            .setItems(items) { _, which ->
                when (which) {
                    0 -> { errorView.visibility = View.GONE; webView.reload() }
                    1 -> openSetup()
                    2 -> finish()
                }
            }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    override fun onResume() {
        super.onResume()
        if (::webView.isInitialized && !webViewDestroyed) webView.onResume()
    }

    override fun onPause() {
        if (::webView.isInitialized && !webViewDestroyed) {
            webView.onPause()
            CookieManager.getInstance().flush()
        }
        super.onPause()
    }

    override fun onDestroy() {
        mainHandler.removeCallbacksAndMessages(null)
        fileCallback?.onReceiveValue(null)
        fileCallback = null
        if (::webView.isInitialized && !webViewDestroyed) {
            (webView.parent as? ViewGroup)?.removeView(webView)
            webView.destroy()
        }
        super.onDestroy()
    }

    companion object {
        private const val TAG = "AgentView"
        const val ACTION_RELOAD_SERVER = "dev.agentview.app.RELOAD_SERVER"
        const val ACTION_CHANGE_SERVER = "dev.agentview.app.CHANGE_SERVER"
        private const val REQ_FILE = 1001
        private const val REQ_AUDIO = 1002
        private const val REQ_STORAGE = 1003

        /** Never write pairing tokens to logcat. */
        fun redact(url: String): String = url.replace(Regex("token=[^&#]*"), "token=REDACTED")

        private val PULL_TO_REFRESH_JS = """
            (function () {
              if (window.__agentViewPtr) return;
              window.__agentViewPtr = true;
              function canScrollUp(el) {
                while (el && el.nodeType === 1) {
                  var s = window.getComputedStyle(el);
                  var scrollable = (s.overflowY === 'auto' || s.overflowY === 'scroll') &&
                                   el.scrollHeight > el.clientHeight + 1;
                  if (scrollable) {
                    if (s.flexDirection === 'column-reverse' || el.scrollTop > 0) return true;
                  }
                  el = el.parentElement;
                }
                var root = document.scrollingElement || document.documentElement;
                return !!root && root.scrollTop > 0;
              }
              document.addEventListener('touchstart', function (e) {
                try { AgentViewAndroid.setCanScrollUp(canScrollUp(e.target)); } catch (_) {}
              }, { passive: true, capture: true });
            })();
        """.trimIndent()

        private val PAGE_CHECK_JS = """
            (function () {
              var r = document.getElementById('root');
              return JSON.stringify({
                title: document.title,
                path: location.pathname,
                rootChildren: r ? r.children.length : -1,
                bootShellVisible: !!document.getElementById('boot-shell'),
                ua: navigator.userAgent
              });
            })();
        """.trimIndent()
    }
}
