# S2P-KBM-Macro

[繁體中文](README_zh-TW.md) · [User Guide](https://github.com/duoduo-88/S2P-Extensions/blob/main/kbm/manual/USER_GUIDE.md) · [S2P-Extensions](../README.md)

This page is a quick reference; the [User Guide](https://github.com/duoduo-88/S2P-Extensions/blob/main/kbm/manual/USER_GUIDE.md)
explains each step.

An independent extension tool for S2P-XInput-Lite: a controller button plays a
keyboard/mouse macro. The keys go out through S2P's own keyboard/mouse output,
so with S2P-Sim-Hardware running they leave the ESP32's USB keyboard and mouse.
The tool does not create a virtual controller and does not modify S2P.

## Requirements

- S2P-XInput-Lite 0.8.4 or later (any connection; hardware keys need the ESP32
  Bridge and S2P-Sim-Hardware).

## Notice

- You are responsible for how you use this tool and for the results.
- Some games and online services prohibit macros, automation or external
  input. Check their rules first; using it where it is not allowed may get
  your account restricted.
- This tool contains no feature to bypass any anti-cheat system.
- The first launch shows this notice; choose **I understand** to start.

## Set up

1. Put the `S2P-KBM-Macro` folder anywhere. The EXE needs the `_internal\`
   folder next to it; macros and settings are kept there too, in
   `kbm_macros\` and `settings.json`.
2. In S2P-XInput-Lite, open **Extensions**, choose **Add Tool...** and select
   the EXE. When the tool connects, S2P asks for **Allow keyboard/mouse input**
   and **Allow reading controller state**; select **Allow** (or tick both under
   **Permissions**).
3. Open the tool. **Connection** shows **Connected to S2P** when it is ready.

## Make a macro

1. **New** creates a macro; **Import...** and **Export...** share macros as JSON files.
2. Add steps by hand (**New** under **Steps**: keys such as `CTRL+C`, mouse
   buttons, and how long they stay held), or choose **Record** and use the
   real keyboard and mouse; press **Esc** or **Stop** to finish. Recording only
   observes and never blocks input; clicks on the tool's own window and keys
   S2P cannot send are skipped. Steps too short for the **Game input rate**
   under the step table turn orange; see its **?**.
3. **Set Trigger...** picks the controller buttons and the mode:
   - **Press**: plays once; pressing again while it plays stops it.
   - **Hold to repeat**: repeats while the buttons are held, pausing
     **Repeat gap ms** (all keys up) after each play, and stops as soon as
     they are let go.

To stop playback with the keyboard, press **Esc** in the tool's window; while
the game has the focus, Esc goes to the game.

Triggers use the controller's own buttons, before S2P's mapping. Map the
trigger button to **None** in S2P and the game never sees it.

## Running

- The X button only closes the window; the tool and its triggers keep running.
  Show it again by clicking its name in S2P's notification area menu or
  choosing **Open** in S2P's Extensions window. To quit the tool, disable or
  remove it in S2P's Extensions window, or close S2P.
- When the tool stops, closes or crashes, S2P releases every key it holds.
- Only one copy runs at a time; S2P starts it in the background with the
  connection once it is enabled, and closes it together with S2P.
