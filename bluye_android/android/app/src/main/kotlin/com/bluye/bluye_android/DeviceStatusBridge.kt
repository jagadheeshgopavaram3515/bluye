package com.bluye.bluye_android

import android.Manifest
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.BatteryManager
import android.os.Build
import androidx.core.content.ContextCompat
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel

/**
 * Exposes real Android battery level/charging, network connectivity, and
 * Bluetooth adapter state to Flutter (`bluye/device_status`).
 */
class DeviceStatusBridge(private val context: Context) : MethodChannel.MethodCallHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/device_status"
    }

    private val appContext = context.applicationContext

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "getDeviceStatus" -> result.success(readStatus())
            else -> result.notImplemented()
        }
    }

    private fun readStatus(): Map<String, Any?> {
        val batteryStatus = appContext.registerReceiver(
            null,
            IntentFilter(Intent.ACTION_BATTERY_CHANGED)
        )
        val level = batteryStatus?.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val scale = batteryStatus?.getIntExtra(BatteryManager.EXTRA_SCALE, -1) ?: -1
        val batteryPct = if (level >= 0 && scale > 0) {
            ((level * 100f) / scale).toInt().coerceIn(0, 100)
        } else {
            null
        }
        val status = batteryStatus?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        val charging = status == BatteryManager.BATTERY_STATUS_CHARGING ||
            status == BatteryManager.BATTERY_STATUS_FULL

        val cm = appContext.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
        val networkType = readNetworkType(cm)
        val bluetoothEnabled = readBluetoothEnabled()

        return mapOf(
            "batteryPercent" to batteryPct,
            "charging" to charging,
            "networkType" to networkType,
            "online" to (networkType != "OFFLINE"),
            "bluetoothEnabled" to bluetoothEnabled
        )
    }

    private fun readNetworkType(cm: ConnectivityManager?): String {
        if (cm == null) return "OFFLINE"
        val active = cm.activeNetwork ?: return "OFFLINE"
        val caps = cm.getNetworkCapabilities(active) ?: return "OFFLINE"
        return when {
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "WIFI"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "MOBILE"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "ETHERNET"
            else -> "ONLINE"
        }
    }

    private fun readBluetoothEnabled(): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val granted = ContextCompat.checkSelfPermission(
                appContext,
                Manifest.permission.BLUETOOTH_CONNECT
            ) == PackageManager.PERMISSION_GRANTED
            if (!granted) {
                val bm = appContext.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
                return try {
                    bm?.adapter?.isEnabled == true
                } catch (_: SecurityException) {
                    false
                }
            }
        }
        val bm = appContext.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager
        return try {
            bm?.adapter?.isEnabled == true
        } catch (_: SecurityException) {
            false
        }
    }
}
