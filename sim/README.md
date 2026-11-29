# S2P-Sim-Hardware

[繁體中文](README_zh-TW.md) · [User Guide](https://github.com/duoduo-88/S2P-Extensions/blob/main/sim/manual/USER_GUIDE.md) · [S2P-Extensions](../README.md)

This page is a quick reference; the [User Guide](https://github.com/duoduo-88/S2P-Extensions/blob/main/sim/manual/USER_GUIDE.md)
explains each step.

An independent extension tool for S2P-XInput-Lite. While it runs, the
controller buttons that S2P maps to the keyboard or mouse leave the ESP32 as
real USB keyboard and mouse reports instead of Windows' injected input
(`keybd_event`/`mouse_event`). Key repeat then follows Windows' keyboard
settings, as with any USB keyboard. The tool does not create a virtual
controller and does not change S2P's mappings.

## Requirements

- S2P-XInput-Lite 0.8.4 or later, connected through the **ESP32 Bridge**
  (USB-wired and native Bluetooth connections have no ESP32 to send from).
- S2P-FW 1.0.10 or later on the ESP32 (bundled with S2P-XInput-Lite 0.8.4).

## Notice

- The ESP32 still appears with S2P's name and Espressif's USB IDs. This tool
  does not pose as another vendor's device and contains no feature to bypass
  any anti-cheat system.
- Some games and online services prohibit external input devices; check their
  rules first. You are responsible for how you use this tool.
- The first launch shows this notice; choose **I understand** to start.

## Set up

1. Put `S2P-Sim-Hardware.exe` in any folder; `settings.json` is kept next to it.
2. In S2P-XInput-Lite, open **Extensions**, choose **Add Tool...** and select
   the EXE. Under **Permissions**, check **Allow hardware keyboard/mouse
   output** (off by default). The tool needs no other permission.
3. Open the tool. When **ESP32 keyboard/mouse** shows **Off**, choose
   **Turn on in ESP32**, unplug and replug the ESP32, then click **Restart**
   in S2P's main window. Device Manager then also lists a keyboard and a mouse
   under the same ESP32.
4. With **Use hardware keyboard/mouse output** checked (default), the output
   line shows **Active**.

## Running

- The X button keeps the tool and the hardware output running in the
  notification area. Right-click the icon and choose **Exit** to quit.
- When the tool exits or crashes, or the ESP32 disconnects, S2P returns to
  injected output and the ESP32 releases every key. Keys never stay stuck:
  the ESP32 also releases them after 0.5 s without an update from S2P.
- Only one copy runs at a time; S2P starts it in the background with the
  connection once it is enabled, and closes it together with S2P.

## Window

| Area | Shows |
|---|---|
| **Connection** | Whether the tool is connected to S2P, or why S2P refused it |
| **ESP32 keyboard/mouse** | The firmware switch, and whether the ESP32 must be replugged |
| **Hardware output** | The on/off choice and whether S2P's output now goes through the ESP32 |
| **Keyboard and mouse mappings** | Buttons the active profile maps to the keyboard or mouse, and their output |

Media and volume keys have no USB keyboard code, so S2P keeps injecting them;
they show as **Injected** in the mapping list.
