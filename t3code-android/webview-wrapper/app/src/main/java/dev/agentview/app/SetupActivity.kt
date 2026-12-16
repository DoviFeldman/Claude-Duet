package dev.agentview.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.util.Log
import android.view.KeyEvent
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.TextView

/** First-launch (and "Change server") screen: asks for the T3 Code server URL. */
class SetupActivity : Activity() {
    private lateinit var prefs: Prefs
    private lateinit var input: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_setup)
        prefs = Prefs(this)

        input = findViewById(R.id.url_input)
        input.setText(prefs.serverUrl ?: "")
        input.setSelection(input.text.length)
        input.requestFocus()
        input.setOnEditorActionListener { _, _, event ->
            // Any IME action (Go/Done/Enter) submits; ignore the key-up half of hardware Enter.
            if (event == null || event.action == KeyEvent.ACTION_DOWN) submit()
            true
        }

        val ptr = findViewById<CheckBox>(R.id.ptr_toggle)
        ptr.isChecked = prefs.pullToRefresh
        ptr.setOnCheckedChangeListener { _, checked -> prefs.pullToRefresh = checked }

        findViewById<Button>(R.id.connect).setOnClickListener { submit() }

        val info = WebViewInfo.detect(this)
        findViewById<TextView>(R.id.webview_info).text = if (info == null) {
            "WebView: unknown"
        } else {
            val status = if (info.isNewEnough) "OK" else "TOO OLD – update it in the Play Store"
            "WebView: ${info.label} ${info.versionName} (${info.packageName})\n" +
                "Needs ${BuildConfig.MIN_WEBVIEW_MAJOR}+ : $status"
        }
    }

    private fun submit() {
        val parsed = Prefs.parse(input.text.toString())
        if (parsed == null) {
            input.error = getString(R.string.setup_invalid)
            return
        }
        Log.i(TAG, "Server set to ${parsed.baseUrl}")
        prefs.serverUrl = parsed.baseUrl
        prefs.pendingUrl = parsed.firstLoadUrl
        startActivity(
            Intent(this, MainActivity::class.java)
                .setAction(MainActivity.ACTION_RELOAD_SERVER)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_NEW_TASK)
        )
        finish()
    }

    companion object {
        private const val TAG = "AgentView"
    }
}
