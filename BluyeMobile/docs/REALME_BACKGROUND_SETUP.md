# Realme X7 5G Background Setup

Bluye Mobile uses Android background location with a foreground-service notification
so `/ws/mobile` can continue carrying GPS and phone commands while the screen is
off. Realme/ColorOS may still stop background work if battery optimization is
enabled for the app.

For real-device testing, set Bluye Mobile to unrestricted background operation:

1. Open Android Settings.
2. Open Apps > BluyeMobile > Battery.
3. Choose Unrestricted or Allow background activity.
4. If available, enable Auto launch / Allow auto-start for BluyeMobile.
5. Keep Location permission set to Allow all the time.
6. Allow notifications so Android can show the foreground-service notification.

Diagnostics to watch in Metro logs:

- `BACKGROUND_LOCATION_SERVICE_STARTED`
- `BACKGROUND_LOCATION_UPDATE`
- `PHONE_BRIDGE_CONNECTED`
- `PHONE_BRIDGE_DISCONNECTED`
- `PHONE_BRIDGE_RECONNECTING`
- `PHONE_BRIDGE_RECONNECTED`
- `APP_STATE active -> background`

If background updates stop after locking the phone and these logs stop appearing,
ColorOS likely suspended or killed the app. That cannot be fully solved in
JavaScript; the OS battery setting must allow the foreground service to keep
running.

