package dev.agentview.app

import android.content.Context
import android.content.pm.PackageManager
import android.webkit.WebView

/**
 * Describes the WebView implementation the system will use. On Android 7-9 this is often
 * Google Chrome itself; otherwise "Android System WebView" (com.google.android.webview).
 */
data class WebViewInfo(val packageName: String, val label: String, val versionName: String, val major: Int) {
    val isNewEnough: Boolean get() = major >= BuildConfig.MIN_WEBVIEW_MAJOR

    companion object {
        fun detect(context: Context): WebViewInfo? {
            val pkg = try {
                WebView.getCurrentWebViewPackage() // API 26+
            } catch (t: Throwable) {
                null
            } ?: return null
            val label = try {
                val ai = context.packageManager.getApplicationInfo(pkg.packageName, 0)
                context.packageManager.getApplicationLabel(ai).toString()
            } catch (e: PackageManager.NameNotFoundException) {
                pkg.packageName
            }
            val version = pkg.versionName ?: "0"
            return WebViewInfo(pkg.packageName, label, version, parseMajor(version))
        }

        fun parseMajor(versionName: String): Int =
            versionName.trim().takeWhile { it.isDigit() }.toIntOrNull() ?: 0
    }
}
