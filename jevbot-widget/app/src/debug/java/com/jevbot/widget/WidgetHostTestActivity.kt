package com.jevbot.widget

import android.app.Activity
import android.appwidget.AppWidgetHost
import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Debug build only, for the CI smoke test: a minimal home-screen stand-in (AppWidgetHost) that binds a real
 * JevBot widget through AppWidgetManager, exactly like a launcher does, and shows it. The system then sends
 * APPWIDGET_UPDATE to JevBotWidgetProvider, and the RemoteViews it produces are rendered here, so the test
 * can check (uiautomator dump + screenshot) what the widget shows and tap its buttons.
 *
 * Binding without the "Allow app to create widgets" prompt needs `adb shell appwidget grantbind --package
 * com.jevbot.widget` first. The widget id is kept, so relaunching shows the same (updated) widget.
 *
 * Extra EXTRA_FAKE_RECOGNIZER (boolean) turns the debug-only FakeRecognitionService on or off. An app may change its own
 * components; on Android 9 the adb shell may not (`pm enable` is refused), so the test goes through here.
 */
class WidgetHostTestActivity : Activity() {
    // One host for the whole process, always listening. (Per-activity start/stopListening loses updates when the
    // test relaunches the activity: the old instance's onStop runs after the new one's onStart.)
    private val host: AppWidgetHost get() = sharedHost(applicationContext)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (intent.hasExtra(EXTRA_FAKE_RECOGNIZER)) {
            val on = intent.getBooleanExtra(EXTRA_FAKE_RECOGNIZER, false)
            packageManager.setComponentEnabledSetting(
                ComponentName(this, FakeRecognitionService::class.java),
                if (on) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                PackageManager.DONT_KILL_APP,
            )
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            // A soft "wallpaper", so the widget's translucency and shape are visible.
            background = GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                intArrayOf(Color.rgb(0x6f, 0x86, 0xd6), Color.rgb(0x9d, 0x7f, 0xc9), Color.rgb(0xe0, 0x9f, 0xb3)),
            )
            val pad = dp(16)
            setPadding(pad, pad * 3, pad, pad)
        }
        val status = TextView(this).apply {
            setTextColor(Color.argb(0xb0, 0xff, 0xff, 0xff))
            textSize = 11f
        }
        root.addView(status)
        setContentView(root)

        val manager = AppWidgetManager.getInstance(this)
        val provider = ComponentName(this, JevBotWidgetProvider::class.java)
        val sp = getSharedPreferences("widget_host_test", MODE_PRIVATE)
        var id = sp.getInt("id", AppWidgetManager.INVALID_APPWIDGET_ID)
        if (id == AppWidgetManager.INVALID_APPWIDGET_ID || manager.getAppWidgetInfo(id) == null) {
            id = host.allocateAppWidgetId()
            if (!manager.bindAppWidgetIdIfAllowed(id, provider)) {
                host.deleteAppWidgetId(id)
                status.text = "WIDGET_BIND_FAILED (run: adb shell appwidget grantbind --package $packageName)"
                return
            }
            sp.edit().putInt("id", id).commit()
        }
        val info = manager.getAppWidgetInfo(id)
        val view = host.createView(applicationContext, id, info)
        // Size like a launcher cell span: full 4x2 (the default) or compact 2x1 (extra SIZE=compact). Reporting the
        // size makes the system call the provider's onAppWidgetOptionsChanged, which picks the layout.
        val compact = intent.getStringExtra(EXTRA_SIZE) == "compact"
        val screenWdp = (resources.displayMetrics.widthPixels / resources.displayMetrics.density).toInt()
        val wDp = if (compact) 190 else screenWdp - 32
        val hDp = if (compact) 76 else 180
        @Suppress("DEPRECATION")
        view.updateAppWidgetSize(null, wDp, hDp, wDp, hDp)
        root.addView(view, LinearLayout.LayoutParams(dp(wDp), dp(hDp)).apply { topMargin = dp(16) })
        status.text = "WIDGET_BOUND id=$id provider=${info.provider.flattenToShortString()}"
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    companion object {
        private const val HOST_ID = 4242
        private var shared: AppWidgetHost? = null

        private fun sharedHost(context: android.content.Context): AppWidgetHost =
            shared ?: AppWidgetHost(context, HOST_ID).also {
                it.startListening()
                shared = it
            }
        const val EXTRA_SIZE = "com.jevbot.widget.extra.SIZE"
        const val EXTRA_FAKE_RECOGNIZER = "com.jevbot.widget.extra.FAKE_RECOGNIZER"
    }
}
