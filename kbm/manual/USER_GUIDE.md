# S2P-KBM-Macro User Guide

[繁體中文](USER_GUIDE_zh-TW.md) · [README](../README.md) · [S2P-Extensions User Guide](../../manual/USER_GUIDE.md)

S2P-KBM-Macro plays keyboard/mouse macros when you press controller buttons.
The keys are pressed by S2P-XInput-Lite itself: with S2P-Sim-Hardware running,
they leave the ESP32's USB keyboard and mouse, and a held key repeats like on a
real keyboard.

## 1. Add the tool to S2P

1. In S2P-XInput-Lite 0.8.4 or later, open **Extensions** and choose
   **Add Tool...**.
2. Select `S2P-KBM-Macro.exe`. It is enabled in the list right away.
3. When the tool connects, S2P asks for **Allow keyboard/mouse input** (to
   play) and **Allow reading controller state** (for controller triggers);
   select **Allow**, or tick both under **Permissions**.
4. Choose **Open**. The first launch shows a notice; choose **I understand**.

![The notice shown on the first launch](assets/notice.png)

## 2. Make a macro

![S2P-KBM-Macro with a macro selected; its 20 ms clicks are shown in orange](assets/main.png)

1. Under **Macros**, choose **New** and give it a name. **Import...** and **Export...**
   share macros as JSON files; an imported trigger that another macro already uses
   is cleared.
2. Build the steps in either way:
   - **By hand**: **New** under **Steps** opens the step editor. **Keys** are
     joined with `+` (for example `CTRL+C`, `SHIFT+F1`, `SPACE`); leave it empty
     for no key. Tick the mouse buttons to hold and set **Hold ms**. **Up** and
     **Down** reorder steps; double-click a step to edit it.
   - **Recording**: choose **Record** and use the real keyboard and mouse. Each
     change of held keys becomes a step with its real timing. Press **Esc** or
     choose **Stop** to finish; the recording replaces the macro's steps.
3. **Play** plays the selected macro once to check it.

![The step editor](assets/edit-step.png)

![Recording: each change of held keys becomes a step](assets/recording.png)

Keys S2P can send: `A`-`Z`, `0`-`9`, `F1`-`F12`, `CTRL`, `SHIFT`, `ALT`, `WIN`,
`ENTER`, `ESC`, `SPACE`, `TAB`, `BACKSPACE`, `DELETE`, `INSERT`, `HOME`, `END`,
`PAGEUP`, `PAGEDOWN`, the arrow keys and the media and volume keys. Recording
skips other keys (for example punctuation and the number pad) and says how
many were skipped. Recording only observes input; clicks on the tool's own
window and keys sent by software are not recorded.

A step holds at most 16 keys at once and a macro at most 100,000 steps.
Recording skips keys pressed while 16 are already held, and ends by itself at
the step limit.

### Game input rate

Most games read the keyboard and mouse as key events, so even very short
presses arrive. Some games instead check which keys are down once per frame,
and hardware keyboard/mouse output (S2P-Sim-Hardware) also sends key state at
intervals; both can miss a press or a pause shorter than one read.

Choose the game's rate in **Game input rate** under the step table; the **?**
next to it explains it. Steps shorter than its limit are shown in orange, with
a count next to the setting, and a too short **Repeat gap ms** is flagged the
same way (its label turns orange). The step editor shows the limit too. This
only warns; playback is unchanged.

| Game input rate | Steps shown in orange |
|---|---|
| 30 Hz | under 66 ms |
| 60 Hz (default) | under 33 ms |
| 144 Hz or more | under 16 ms |

If you are not sure, keep 60 Hz, or test the game: make a macro of 40 steps,
a 10 ms key press and then at least 100 ms with nothing pressed, 20 times in a row, and
count how often the game reacts. About 6 reactions means 30 Hz, about 12 means
60 Hz; if all 20 react, choose 144 Hz or more.

## 3. Trigger it from the controller

**Set Trigger...** picks the buttons to hold together and the mode:

![Choosing the trigger buttons and mode](assets/trigger.png)

| Mode | Behaviour |
|---|---|
| **Press** | Plays the macro once. Pressing the buttons again while it plays stops it. |
| **Hold to repeat** | Repeats while the buttons are held, pausing **Repeat gap ms** (all keys up) after each play, and stops as soon as they are let go. After the connection to S2P was interrupted, let go and press them again. |

You can also stop playback with **Stop**, or with **Esc** while the tool's
window is active.

Triggers use the controller's own buttons, before S2P's mapping (`A B X Y L R
ZL ZR MINUS PLUS L_STK R_STK HOME CAPT C UP DOWN LEFT RIGHT GL GR`). Map a
trigger button to **None** in S2P and the game never sees it. Untick
**Controller triggers** to pause all triggers.

## 4. Background and closing

- The X button only closes the window; controller triggers keep working.
  Show it again by clicking its name in S2P's notification area menu or
  choosing **Open** in S2P's Extensions window.
- To quit the tool, disable or remove it in S2P's Extensions window, or close
  S2P.
- When the tool stops, closes or crashes, S2P releases every key it holds;
  S2P also releases them if the tool goes silent for 1 s.
- S2P-Joystick-Macro and S2P-Sim-Hardware can run at the same time.

## 5. Troubleshooting

| Message | What to do |
|---|---|
| S2P refused the connection: allow "keyboard/mouse input" and "reading controller state" | Tick both permissions in S2P's Extensions window. S2P-XInput-Lite before 0.8.4 does not have them; update S2P |
| Connected to S2P (not allowed: ...) | The listed permission is still off; tick it in S2P |
| Not connected to S2P, or "keyboard/mouse input" is not allowed | Open S2P and allow the permission |
| Keys S2P cannot send were skipped: ... | Those keys are not in the list above; edit the step by hand |
| More than 16 keys were held at once; the extra ones were skipped | A step holds at most 16 keys; record with fewer keys held |
| The macro "..." is not saved | The macro file could not be written, for example because the disk is full. The recording or edited steps are kept while the tool runs. Select **Export...** and save it somewhere else before you close the tool |
| The game misses short presses | Lengthen the orange steps and check **Game input rate** (see 2). |
