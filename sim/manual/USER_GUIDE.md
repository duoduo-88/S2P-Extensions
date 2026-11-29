# S2P-Sim-Hardware User Guide

[繁體中文](USER_GUIDE_zh-TW.md) · [README](../README.md) · [S2P-Extensions User Guide](../../manual/USER_GUIDE.md)

S2P-Sim-Hardware switches S2P-XInput-Lite's keyboard and mouse mappings from
Windows' injected input to the ESP32's own USB keyboard and mouse. Nothing
about the mappings changes: the same buttons press the same keys, but Windows
receives them from a USB keyboard and mouse, and key repeat follows Windows'
keyboard settings.

## 1. What you need

| Item | Version |
|---|---|
| S2P-XInput-Lite | 0.8.4 or later |
| Connection | ESP32 Bridge (the controller connects to the ESP32 over Bluetooth) |
| ESP32 firmware | S2P-FW 1.0.10 or later, bundled with S2P-XInput-Lite 0.8.4 |

USB-wired and native Bluetooth connections have no ESP32 in the path, so the
tool shows **S2P is not connected through the ESP32 Bridge** and S2P keeps its
injected output.

## 2. Add the tool to S2P

1. In S2P-XInput-Lite, open **Extensions** and choose **Add Tool...**.
2. Select `S2P-Sim-Hardware.exe`. It is enabled in the list right away.
3. Under **Permissions**, check **Allow hardware keyboard/mouse output**.
   This permission is off by default; the tool needs no other permission.
4. Choose **Open**. The first launch shows a notice; choose **I understand**.

## 3. Turn on the ESP32 keyboard and mouse

The ESP32 only exposes a keyboard and mouse after you turn them on once:

1. In the tool, **ESP32 keyboard/mouse** shows **Off**. Choose
   **Turn on in ESP32** and confirm.
2. The line changes to **Turned on; replug the ESP32 and click Restart in S2P**. Unplug the
   ESP32's USB cable, plug it back in, then click **Restart** in S2P's main
   window. The tool reconnects by itself.
3. The line shows **On**. Device Manager now also lists a keyboard and a mouse
   under the same ESP32; its COM port does not change.

To remove them, choose **Turn off in ESP32**, replug the ESP32 and click
**Restart** in S2P again.

## 4. Use the hardware output

With **Use hardware keyboard/mouse output** checked (the default), the output
line shows **Active: mapped keys leave the ESP32's USB keyboard and mouse**.
Uncheck it to return to injected output while keeping the tool open.

The mapping list shows every button the active profile and mapping layer map
to the keyboard or mouse:

| Output | Meaning |
|---|---|
| **Hardware** | Sent by the ESP32's USB keyboard or mouse |
| **Injected** | Media and volume keys: no USB keyboard code, so S2P injects them |
| **Partly injected** | A combination that includes a media or volume key |

## 5. Background and closing

- The X button hides the window to the notification area; the hardware output
  stays on. Right-click the icon and choose **Exit** to quit.
- When the tool exits or crashes, S2P closes, or the ESP32 disconnects, S2P
  returns to injected output and the ESP32 releases every key.
- The ESP32 also releases every key after 0.5 s without an update from S2P,
  so a key can never stay held down.

## 6. Troubleshooting

| Message | What to do |
|---|---|
| S2P refused the connection: S2P has not allowed "hardware keyboard/mouse output" | Check the permission in S2P's Extensions window, or update S2P-XInput-Lite to 0.8.4 |
| S2P is not connected through the ESP32 Bridge | Connect the controller through the ESP32 |
| The ESP32 firmware does not support it | Update the ESP32 firmware from S2P-XInput-Lite 0.8.4 |
| The ESP32 keyboard/mouse is off | Choose **Turn on in ESP32**, replug the ESP32, then click **Restart** in S2P |
| Another extension tool is using the hardware output | Close the other tool, or uncheck its hardware output |
| The ESP32 link was lost; back to injected output | Reconnect the ESP32 and click **Restart** in S2P; the tool turns the output on again by itself |

## 7. Notice

The ESP32 still appears with S2P's name and Espressif's USB IDs. The tool does
not pose as another vendor's device and contains no feature to bypass any
anti-cheat system. Some games and online services prohibit external input
devices; check their rules first. You are responsible for how you use it.
