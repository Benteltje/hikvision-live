# Hikvision Live View for Home Assistant

Add Hikvision cameras and recorders (NVR/DVR) to Home Assistant:

- **Live view** in the camera card. Home Assistant gets the RTSP stream and serves it as HLS.
- **Snapshots and still images** from the camera (JPEG over ISAPI). No ffmpeg decoding for the picture.
- **One camera entity per channel.** The integration finds the channels of the device, so a recorder gives one entity for each camera.
- **Setup in the UI.** No YAML. It tests the connection and the account before it saves.

The integration uses the Hikvision ISAPI interface with HTTP digest authentication. It needs no extra Python package.

## Requirements

- Home Assistant 2025.8 or newer.
- A Hikvision camera, NVR or DVR with ISAPI (Hikvision-CGI) enabled.
- An account on the device that can view the live stream.
- The RTSP stream must use **H.264**. The browser live view does not play H.265. You can change the codec on the camera web page.

## Install with HACS

1. Open **HACS** → **Integrations**.
2. Select the three dots (top right) → **Custom repositories**.
3. Paste the address of this repository. Select **Integration** as the category. Select **Add**.
4. Find **Hikvision Live View** in the list and select **Download**.
5. Restart Home Assistant.

The repository address for step 3 is `https://github.com/Benteltje/hikvision-live`.

## Install by hand

Copy the folder `custom_components/hikvision_live` to `custom_components/` in your Home Assistant config folder, then restart Home Assistant.

If you cannot copy folders, unpack the release zip (or make one with `./scripts/build_zip.sh`) in the Home Assistant config folder. The zip contains `custom_components/hikvision_live/`.

The result must be `/config/custom_components/hikvision_live/manifest.json`.

## Add a camera

1. Go to **Settings** → **Devices & services** → **Add integration**.
2. Search for **Hikvision Live View**.
3. Enter:
   - **Host**: the IP address, for example `192.168.1.64`. You can paste `http://192.168.1.64:8000`; the port is then used.
   - **HTTP port**: `80` in most cases.
   - **User name** and **Password** of the device account.
   - **Use HTTPS** only when the camera web page also uses HTTPS.
   - **Verify the HTTPS certificate** off for the usual self-signed camera certificate.
4. Select **Submit**. The integration tests the device and adds every channel that it finds.

A single camera gets one entity, named after the device. A recorder gets one entity for each enabled channel.

## Live view

Open the camera entity, or add a **Picture glance** card with the camera entity. The card shows the live stream automatically. Select the card to see the large view.

## Options

Select **Configure** on the integration entry to change:

- **Stream for the live view**: main stream (best quality) or sub stream (less bandwidth, smoother over Wi-Fi).
- **RTSP port**: `554` in most cases. Change it when you changed the RTSP port on the device.

Home Assistant reloads the integration after you save the options.

## Prepare the camera

Do these steps on the Hikvision web page of the device:

1. **Network** → **Advanced** → **Integration Protocol**: enable **Hikvision-CGI** (ISAPI) if your firmware shows this option.
2. **System** → **User Management**: make a user for Home Assistant. Give it **Remote: Live View** rights. Use HTTP digest authentication, which is the default.
3. **Video/Audio** → **Video**: set the video codec to **H.264** for the main stream and the sub stream. Use H.265 only if you do not need the browser live view.

## Troubleshooting

| Message or problem | What to do |
| --- | --- |
| `The device rejected the user name or the password` | Check the password. The account may be locked after too many wrong tries. Make sure the device uses HTTP digest, not basic authentication. |
| `Cannot reach the device` | Check the IP address and the HTTP port. Open the camera web page from another computer. Check that the camera and Home Assistant are on the same network. |
| A snapshot shows, but the live view stays black | The stream uses H.265. Set H.264 on the camera. Also check the RTSP port in the options. |
| The live view starts slowly or stops | Select the sub stream in the options and use a wired network where possible. |
| A recorder shows only some cameras | Give the Home Assistant user rights on all channels of the recorder. |
| The setup fails with a certificate error | Turn off **Verify the HTTPS certificate**, or install a valid certificate on the camera. |

For low latency, use go2rtc or the WebRTC Camera card with the same RTSP address. The camera card uses HLS by default, which has a delay of a few seconds.

## Security

- Make a separate account for Home Assistant. Give it only the rights that it needs.
- Do not forward the camera HTTP or RTSP port on your router. Use a VPN such as WireGuard or Tailscale.
- Use HTTPS when the camera supports it. A self-signed certificate is common; turn off certificate verification for that camera only.

## Development

The tests use the Home Assistant test harness:

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python homeassistant==2026.12.0 pytest-homeassistant==2026.12.0 pytest pytest-asyncio numpy av PyTurboJPEG
.venv/bin/python -m pytest
```

The tests run against Home Assistant 2026.12.

Build the install zip with:

```bash
./scripts/build_zip.sh
```
