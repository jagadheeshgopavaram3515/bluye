package com.bluye.bluye_android

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.util.concurrent.Executors

/**
 * Native Android GPS / Location bridge for Bluye.
 *
 * Uses Android's built-in [LocationManager] across GPS, Network, and Fused
 * (API 31+) providers so it operates cleanly without external Play Services
 * lock-in while remaining compatible with Android Studio emulator geo fixes.
 */
class LocationBridge(private val activity: Activity) :
    MethodChannel.MethodCallHandler,
    EventChannel.StreamHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/location"
        const val EVENT_CHANNEL = "bluye/location_stream"
        private const val REQUEST_CODE_LOCATION = 4101
        private const val DEFAULT_INTERVAL_MS = 1000L
        private const val DEFAULT_DISTANCE_M = 2.0f
    }

    private val appContext: Context = activity.applicationContext
    private val locationManager: LocationManager =
        appContext.getSystemService(Context.LOCATION_SERVICE) as LocationManager
    private val mainHandler = Handler(Looper.getMainLooper())
    private val singleFixExecutor = Executors.newSingleThreadExecutor()

    private var eventSink: EventChannel.EventSink? = null
    private var pendingPermissionResult: MethodChannel.Result? = null
    private var updatesActive = false
    private var activeIntervalMs = DEFAULT_INTERVAL_MS
    private var activeDistanceM = DEFAULT_DISTANCE_M
    private var lastBestLocation: Location? = null

    private val activeListener = object : LocationListener {
        override fun onLocationChanged(location: Location) {
            if (!isBetterLocation(location, lastBestLocation)) {
                return
            }
            lastBestLocation = location
            emitLocationEvent(location)
        }

        @Deprecated("Deprecated in Android API 29")
        override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {
            // Ignored; provider disabled/enabled callbacks drive status updates.
        }

        override fun onProviderEnabled(provider: String) {
            emitStatusEvent(null)
        }

        override fun onProviderDisabled(provider: String) {
            emitStatusEvent(
                if (isLocationEnabled()) null else "GPS or location services disabled on device."
            )
        }
    }

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "getStatus" -> result.success(buildStatusMap())
            "requestPermission" -> requestPermission(result)
            "getCurrentLocation" -> getCurrentLocation(result)
            "startUpdates" -> {
                val intervalMs = (call.argument<Number>("intervalMs")?.toLong() ?: DEFAULT_INTERVAL_MS)
                    .coerceAtLeast(250L)
                val distanceM = (call.argument<Number>("distanceM")?.toFloat() ?: DEFAULT_DISTANCE_M)
                    .coerceAtLeast(0.0f)
                startUpdates(intervalMs, distanceM, result)
            }
            "stopUpdates" -> {
                stopUpdatesInternal()
                result.success(true)
            }
            "openLocationSettings" -> {
                openIntent(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS), result)
            }
            "openAppSettings" -> {
                val intent = Intent(
                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.fromParts("package", appContext.packageName, null)
                )
                openIntent(intent, result)
            }
            else -> result.notImplemented()
        }
    }

    override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
        eventSink = events
        emitStatusEvent(null)
        lastBestLocation?.let { emitLocationEvent(it) }
        if (hasAnyPermission() && isLocationEnabled()) {
            registerProviders(activeIntervalMs, activeDistanceM)
        }
    }

    override fun onCancel(arguments: Any?) {
        eventSink = null
        stopUpdatesInternal()
    }

    fun handleRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ): Boolean {
        if (requestCode != REQUEST_CODE_LOCATION) {
            return false
        }
        val pending = pendingPermissionResult
        pendingPermissionResult = null
        val granted = hasAnyPermission()
        val fineGranted = isFineGranted()
        val permanentlyDenied = !granted &&
            !ActivityCompat.shouldShowRequestPermissionRationale(
                activity,
                Manifest.permission.ACCESS_FINE_LOCATION
            ) &&
            !ActivityCompat.shouldShowRequestPermissionRationale(
                activity,
                Manifest.permission.ACCESS_COARSE_LOCATION
            )

        emitStatusEvent(if (granted) null else "Location permission denied.")
        if (granted && eventSink != null && isLocationEnabled()) {
            registerProviders(activeIntervalMs, activeDistanceM)
            seedLastKnownLocation()
        }

        val payload = buildStatusMap().toMutableMap()
        payload["granted"] = granted
        payload["fineGranted"] = fineGranted
        payload["permanentlyDenied"] = permanentlyDenied
        pending?.success(payload)
        return true
    }

    fun dispose() {
        stopUpdatesInternal()
        eventSink = null
        pendingPermissionResult = null
        singleFixExecutor.shutdownNow()
    }

    private fun requestPermission(result: MethodChannel.Result) {
        if (isFineGranted()) {
            val payload = buildStatusMap().toMutableMap()
            payload["granted"] = true
            payload["fineGranted"] = true
            payload["permanentlyDenied"] = false
            result.success(payload)
            return
        }
        if (pendingPermissionResult != null) {
            result.error("PERMISSION_IN_PROGRESS", "Permission request already in progress", null)
            return
        }
        pendingPermissionResult = result
        ActivityCompat.requestPermissions(
            activity,
            arrayOf(
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.ACCESS_COARSE_LOCATION
            ),
            REQUEST_CODE_LOCATION
        )
    }

    private fun startUpdates(intervalMs: Long, distanceM: Float, result: MethodChannel.Result) {
        activeIntervalMs = intervalMs
        activeDistanceM = distanceM
        if (!hasAnyPermission()) {
            emitStatusEvent("Location permission denied.")
            result.success(buildStatusMap())
            return
        }
        if (!isLocationEnabled()) {
            emitStatusEvent("GPS or location services disabled on device.")
            result.success(buildStatusMap())
            return
        }
        registerProviders(intervalMs, distanceM)
        seedLastKnownLocation()
        emitStatusEvent(null)
        result.success(buildStatusMap())
    }

    private fun registerProviders(intervalMs: Long, distanceM: Float) {
        if (!hasAnyPermission()) return
        stopUpdatesInternal()
        val providers = availableProviders()
        var registered = 0
        for (provider in providers) {
            try {
                if (locationManager.isProviderEnabled(provider)) {
                    locationManager.requestLocationUpdates(
                        provider,
                        intervalMs,
                        distanceM,
                        activeListener,
                        Looper.getMainLooper()
                    )
                    registered++
                }
            } catch (_: SecurityException) {
                // Permission revoked asynchronously.
            } catch (_: IllegalArgumentException) {
                // Provider unavailable on this device.
            }
        }
        updatesActive = registered > 0
    }

    private fun stopUpdatesInternal() {
        if (updatesActive) {
            try {
                locationManager.removeUpdates(activeListener)
            } catch (_: SecurityException) {
                // Ignore.
            }
        }
        updatesActive = false
    }

    private fun getCurrentLocation(result: MethodChannel.Result) {
        if (!hasAnyPermission()) {
            result.success(buildErrorPayload("denied", "Location permission denied."))
            return
        }
        if (!isLocationEnabled()) {
            result.success(buildErrorPayload("disabled", "GPS or location services disabled on device."))
            return
        }

        val freshLast = bestLastKnownLocation()
        if (freshLast != null && (System.currentTimeMillis() - freshLast.time) <= 15_000L) {
            lastBestLocation = freshLast
            result.success(locationToMap(freshLast, connected = true, status = "enabled"))
            return
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val provider = preferredSingleFixProvider()
            if (provider != null) {
                try {
                    locationManager.getCurrentLocation(
                        provider,
                        null,
                        singleFixExecutor
                    ) { loc ->
                        mainHandler.post {
                            val chosen = loc ?: bestLastKnownLocation()
                            if (chosen != null) {
                                lastBestLocation = chosen
                                result.success(locationToMap(chosen, connected = true, status = "enabled"))
                            } else {
                                result.success(buildErrorPayload("enabled", "Waiting for GPS fix..."))
                            }
                        }
                    }
                    return
                } catch (_: SecurityException) {
                    result.success(buildErrorPayload("denied", "Location permission denied."))
                    return
                } catch (_: IllegalArgumentException) {
                    // Fall through to legacy path.
                }
            }
        }

        if (freshLast != null) {
            lastBestLocation = freshLast
            result.success(locationToMap(freshLast, connected = true, status = "enabled"))
        } else {
            result.success(buildErrorPayload("enabled", "Waiting for GPS fix..."))
        }
    }

    private fun seedLastKnownLocation() {
        val best = bestLastKnownLocation() ?: return
        if (isBetterLocation(best, lastBestLocation)) {
            lastBestLocation = best
        }
        lastBestLocation?.let { emitLocationEvent(it) }
    }

    private fun bestLastKnownLocation(): Location? {
        if (!hasAnyPermission()) return null
        var best: Location? = null
        for (provider in availableProviders() + LocationManager.PASSIVE_PROVIDER) {
            try {
                val loc = locationManager.getLastKnownLocation(provider)
                if (loc != null && isBetterLocation(loc, best)) {
                    best = loc
                }
            } catch (_: SecurityException) {
                return null
            } catch (_: IllegalArgumentException) {
                // Provider missing.
            }
        }
        return best
    }

    private fun availableProviders(): List<String> {
        val candidates = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            candidates.add(LocationManager.FUSED_PROVIDER)
        }
        candidates.add(LocationManager.GPS_PROVIDER)
        candidates.add(LocationManager.NETWORK_PROVIDER)
        return candidates.distinct().filter { provider ->
            try {
                locationManager.allProviders.contains(provider)
            } catch (_: Exception) {
                false
            }
        }
    }

    private fun preferredSingleFixProvider(): String? {
        for (provider in availableProviders()) {
            try {
                if (locationManager.isProviderEnabled(provider)) {
                    return provider
                }
            } catch (_: Exception) {
                // Continue.
            }
        }
        return null
    }

    private fun hasAnyPermission(): Boolean {
        val fine = ContextCompat.checkSelfPermission(
            appContext,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(
            appContext,
            Manifest.permission.ACCESS_COARSE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        return fine || coarse
    }

    private fun isFineGranted(): Boolean {
        return ContextCompat.checkSelfPermission(
            appContext,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun isLocationEnabled(): Boolean {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                locationManager.isLocationEnabled
            } else {
                locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER) ||
                    locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
            }
        } catch (_: Exception) {
            false
        }
    }

    private fun buildStatusMap(): Map<String, Any?> {
        val permission = hasAnyPermission()
        val enabled = isLocationEnabled()
        val status = when {
            !permission -> "denied"
            !enabled -> "disabled"
            else -> "enabled"
        }
        return mapOf(
            "permissionGranted" to permission,
            "fineGranted" to isFineGranted(),
            "locationEnabled" to enabled,
            "gpsEnabled" to isProviderEnabledSafe(LocationManager.GPS_PROVIDER),
            "networkEnabled" to isProviderEnabledSafe(LocationManager.NETWORK_PROVIDER),
            "updatesActive" to updatesActive,
            "status" to status
        )
    }

    private fun isProviderEnabledSafe(provider: String): Boolean {
        return try {
            locationManager.isProviderEnabled(provider)
        } catch (_: Exception) {
            false
        }
    }

    private fun emitStatusEvent(error: String?) {
        val sink = eventSink ?: return
        val map = buildStatusMap().toMutableMap()
        val loc = lastBestLocation
        if (loc != null && hasAnyPermission() && isLocationEnabled()) {
            map.putAll(locationToMap(loc, connected = true, status = "enabled"))
        } else {
            map["connected"] = false
            map["error"] = error
        }
        mainHandler.post { sink.success(map) }
    }

    private fun emitLocationEvent(location: Location) {
        val sink = eventSink ?: return
        val map = buildStatusMap().toMutableMap()
        map.putAll(locationToMap(location, connected = true, status = "enabled"))
        mainHandler.post { sink.success(map) }
    }

    private fun buildErrorPayload(status: String, message: String): Map<String, Any?> {
        val map = buildStatusMap().toMutableMap()
        map["connected"] = false
        map["status"] = status
        map["error"] = message
        return map
    }

    private fun locationToMap(
        location: Location,
        connected: Boolean,
        status: String
    ): Map<String, Any?> {
        return mapOf(
            "connected" to connected,
            "status" to status,
            "latitude" to location.latitude,
            "longitude" to location.longitude,
            "accuracy" to if (location.hasAccuracy()) location.accuracy.toDouble() else null,
            "speed" to if (location.hasSpeed()) location.speed.toDouble() else null,
            "heading" to if (location.hasBearing()) location.bearing.toDouble() else null,
            "altitude" to if (location.hasAltitude()) location.altitude else null,
            "provider" to location.provider,
            "timestampMs" to location.time,
            "error" to null
        )
    }

    private fun openIntent(intent: Intent, result: MethodChannel.Result) {
        try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            appContext.startActivity(intent)
            result.success(true)
        } catch (exc: Exception) {
            result.error("SETTINGS_OPEN_FAILED", exc.message, null)
        }
    }

    private fun isBetterLocation(candidate: Location, currentBest: Location?): Boolean {
        if (currentBest == null) return true
        val timeDelta = candidate.time - currentBest.time
        val isSignificantlyNewer = timeDelta > 15_000L
        val isSignificantlyOlder = timeDelta < -15_000L
        val isNewer = timeDelta > 0L

        if (isSignificantlyNewer) return true
        if (isSignificantlyOlder) return false

        val accuracyDelta = (candidate.accuracy - currentBest.accuracy).toInt()
        val isLessAccurate = accuracyDelta > 0
        val isMoreAccurate = accuracyDelta < 0
        val isSignificantlyLessAccurate = accuracyDelta > 100
        val isSameProvider = candidate.provider == currentBest.provider

        return when {
            isMoreAccurate -> true
            isNewer && !isLessAccurate -> true
            isNewer && !isSignificantlyLessAccurate && isSameProvider -> true
            else -> false
        }
    }
}
