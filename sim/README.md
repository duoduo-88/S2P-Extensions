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
- S2P-FW 1.0.10 or later on the ESP32. Update it in S2P's main window; the
  ESP32's keyboard and mouse are on from then on, with no extra step.

## Notice

- The ESP32 still appears with S2P's name and Espressif's USB IDs. This tool
  does not pose as another vendor's device and contains no feature to bypass
  any anti-cheat system.
- Some games and online services prohibit external input devices; check their
  rules first. You are responsible for how you use this tool.
- The first launch shows this notice; choose **I understand** to start.

## Set up

1. Put the `S2P-Sim-Hardware` folder anywhere. The EXE needs the `_internal\`
   folder next to it; `settings.json` is kept there too.
2. In S2P-XInput-Lite, open **Extensions**, choose **Add Tool...** and select
   the EXE. When the tool connects, S2P asks for **Allow hardware
   keyboard/mouse output**; select **Allow** (or tick it under
   **Permissions**). The tool needs no other permission.
3. Open the tool. With **Use hardware keyboard/mouse output** checked
   (default), the output line shows **Active**. That is all.

## Running

- The X button only closes the window; the tool and the hardware output keep
  running. Show it again by clicking its name in S2P's notification area menu or choosing **Open** in S2P's Extensions window. To quit the tool, disable or remove it in S2P's Extensions window (S2P-XInput-Lite v0.8.4 or later), or close S2P.
- When the tool exits or crashes, or the ESP32 disconnects, S2P returns to
  injected output and the ESP32 releases every key. Keys never stay stuck:
  the ESP32 also releases them after 0.5 s without an update from S2P.
- Only one copy runs at a time; S2P starts it in the background with the
  connection once it is enabled, and closes it together with S2P.
- It works alongside S2P-Joystick-Macro: the macro tool sends controller
  buttons, this tool only changes how S2P's keyboard/mouse mappings are sent.

## Window

| Area | Shows |
|---|---|
| **Connection** | Whether the tool is connected to S2P, or why S2P refused it |
| **Hardware output** | The on/off choice, whether S2P's output now goes through the ESP32, or why not, and how often the ESP32 released held keys after a timeout (see its **?**) |
| **Keyboard and mouse mappings** | Buttons and stick directions the active profile maps to the keyboard or mouse, and their output |

Media and volume keys have no USB keyboard code, so S2P keeps injecting them;
they show as **Injected** in the mapping list.
