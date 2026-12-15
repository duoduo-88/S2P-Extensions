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

Update the ESP32 firmware in S2P's main window if S2P offers it; S2P restarts
the ESP32 and reconnects by itself. From S2P-FW 1.0.10 the ESP32 always offers
a USB keyboard and mouse next to its COM port (Device Manager lists them under
the same ESP32). They stay idle until this tool switches S2P's output to them.

USB-wired and native Bluetooth connections have no ESP32 in the path, so the
tool shows **S2P is not connected through the ESP32 Bridge** and S2P keeps its
injected output.

## 2. Add the tool to S2P

1. In S2P-XInput-Lite, open **Extensions** and choose **Add Tool...**.
2. Select `S2P-Sim-Hardware.exe`. It is enabled in the list right away.
3. When the tool connects, S2P asks for **Allow hardware keyboard/mouse
   output**; select **Allow**, or tick it under **Permissions**. The tool needs
   no other permission.
4. Choose **Open**. The first launch shows a notice; choose **I understand**.

![The notice shown on the first launch](assets/notice.png)

## 3. Use the hardware output

![S2P-Sim-Hardware sending S2P's keyboard and mouse mappings through the ESP32](assets/main.png)

With **Use hardware keyboard/mouse output** checked (the default), the output
line shows **Active: mapped keys leave the ESP32's USB keyboard and mouse**.
Uncheck it to return to injected output while keeping the tool open.

The mapping list shows every button and stick direction the active profile and
mapping layer map to the keyboard or mouse. A stick direction appears in the
Source column as, for example, "Left stick ↑"; only the directions the stick's
mode uses are listed (no diagonals in 4-way mode).

| Output | Meaning |
|---|---|
| **Hardware** | Sent by the ESP32's USB keyboard or mouse |
| **Injected** | Media and volume keys: no USB keyboard code, so S2P injects them |
| **Partly injected** | A combination that includes a media or volume key |

While the hardware output is not active (unchecked, or for the reason the
output line gives), every row shows **Injected**: S2P injects all mappings.

The grey line below the output shows how many times, since the ESP32 was
plugged in, it released held keys itself because S2P sent no update for 0.5 s.
An occasional count is harmless: a short PC stall, a settings change or a
restarted connection can cause one. If it keeps rising while you play, held
keys are being let go early; report it. Hover over the **?** next to it for
the same explanation.

## 4. Background and closing

- The X button only closes the window; the hardware output stays on.
  Show it again by clicking its name in S2P's notification area menu or
  choosing **Open** in S2P's Extensions window.
- To quit the tool, disable or remove it in S2P's Extensions window, or close
  S2P.
- When the tool exits or crashes, S2P closes, or the ESP32 disconnects, S2P
  returns to injected output and the ESP32 releases every key.
- After you click **Restart** in S2P or reconnect, the tool switches the
  hardware output on again by itself while its box is checked.
- The ESP32 also releases every key after 0.5 s without an update from S2P,
  so a key can never stay held down.
- S2P-Joystick-Macro can run at the same time. It sends controller buttons,
  not keyboard keys, so the two tools do not interfere.

## 5. Troubleshooting

When the hardware output cannot start, the output line says why and every
mapping shows **Injected**:

![Injected output because the controller is not connected through the ESP32 Bridge](assets/injected.png)

| Message | What to do |
|---|---|
| S2P refused the connection: allow "hardware keyboard/mouse output" in S2P's Extensions window | Check the permission in S2P's Extensions window. S2P-XInput-Lite before 0.8.4 does not have it; update S2P |
| S2P is not connected through the ESP32 Bridge | Connect the controller through the ESP32 |
| The ESP32 firmware needs an update | Update the firmware to S2P-FW 1.0.10 or later in S2P's main window |
| Replug the ESP32 and click Restart in S2P | The ESP32 has not restarted since its setting changed: replug it, then click **Restart** in S2P |
| The ESP32 keyboard/mouse was turned off (bridge_hid off) | Someone turned it off with a firmware command; send `bridge_hid on`, replug the ESP32 and click **Restart** |
| Another extension tool is using the hardware output | Close the other tool, or uncheck its hardware output |
| Sending to the ESP32 failed; untick and tick the box above to retry | The tool does not switch back by itself, so held keys do not jump between the two outputs. Untick and tick **Use hardware keyboard/mouse output**, or click **Restart** in S2P |
| The ESP32 link was lost; back to injected output | Reconnect the ESP32 and click **Restart** in S2P; the tool turns the output on again by itself |

## 6. Notice

The ESP32 still appears with S2P's name and Espressif's USB IDs. The tool does
not pose as another vendor's device and contains no feature to bypass any
anti-cheat system. Some games and online services prohibit external input
devices; check their rules first. You are responsible for how you use it.
