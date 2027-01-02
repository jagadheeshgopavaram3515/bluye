package com.bluye.bluye_android

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var locationBridge: LocationBridge? = null
    private var credentialStore: CredentialStore? = null
    private var audioCaptureBridge: AudioCaptureBridge? = null
    private var deviceStatusBridge: DeviceStatusBridge? = null
    private var ttsStreamBridge: TtsStreamBridge? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val messenger = flutterEngine.dartExecutor.binaryMessenger

        val bridge = LocationBridge(this)
        locationBridge = bridge
        MethodChannel(messenger, LocationBridge.METHOD_CHANNEL).setMethodCallHandler(bridge)
        EventChannel(messenger, LocationBridge.EVENT_CHANNEL).setStreamHandler(bridge)

        val store = CredentialStore(applicationContext)
        credentialStore = store
        MethodChannel(messenger, CredentialStore.METHOD_CHANNEL).setMethodCallHandler(store)

        val audio = AudioCaptureBridge(this)
        audioCaptureBridge = audio
        MethodChannel(messenger, AudioCaptureBridge.METHOD_CHANNEL).setMethodCallHandler(audio)
        EventChannel(messenger, AudioCaptureBridge.EVENT_CHANNEL).setStreamHandler(audio)

        val deviceStatus = DeviceStatusBridge(applicationContext)
        deviceStatusBridge = deviceStatus
        MethodChannel(messenger, DeviceStatusBridge.METHOD_CHANNEL).setMethodCallHandler(deviceStatus)

        val ttsStream = TtsStreamBridge(applicationContext)
        ttsStreamBridge = ttsStream
        MethodChannel(messenger, TtsStreamBridge.METHOD_CHANNEL).setMethodCallHandler(ttsStream)
        EventChannel(messenger, TtsStreamBridge.EVENT_CHANNEL).setStreamHandler(ttsStream)
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        val handledLoc = locationBridge?.handleRequestPermissionsResult(
            requestCode,
            permissions,
            grantResults
        ) ?: false
        val handledAudio = audioCaptureBridge?.handleRequestPermissionsResult(
            requestCode,
            grantResults
        ) ?: false
        if (!handledLoc && !handledAudio) {
            super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        }
    }

    override fun onDestroy() {
        locationBridge?.dispose()
        locationBridge = null
        audioCaptureBridge?.dispose()
        audioCaptureBridge = null
        ttsStreamBridge?.dispose()
        ttsStreamBridge = null
        credentialStore = null
        super.onDestroy()
    }
}
