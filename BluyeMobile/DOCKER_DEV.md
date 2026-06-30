# Bluye Mobile Docker development

This runs the Expo SDK 54 development server inside Docker.

## Start

From PowerShell:

```powershell
cd D:\Bluye\BluyeMobile
docker compose up --build
```

Scan the QR code with Expo Go 54.0.8.

## If the phone cannot open the QR code

Expo must advertise your Windows PC LAN IP, not `localhost`.

Find your Wi-Fi IPv4 address:

```powershell
Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
  $_.IPAddress -like "192.168.*" -and $_.PrefixOrigin -ne "WellKnown"
} | Select-Object IPAddress,InterfaceAlias
```

Then start Docker with that IP:

```powershell
$env:BLUYE_MOBILE_HOST_IP="192.168.x.x"
docker compose up --build
```

Replace `192.168.x.x` with your real PC IP.

## Stop

```powershell
docker compose down
```

## Notes

- This Docker setup is only for BluyeMobile development.
- It does not modify the backend, dashboard, Docker deployment stack, websocket protocol, Gemini logic, memory system, or navigation logic.
- If Windows Firewall asks for access, allow Docker/Node on your private network so Expo Go can reach port `8081`.
