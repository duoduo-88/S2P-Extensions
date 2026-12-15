# Developing extension tools

[繁體中文](development_zh-TW.md) · [S2P-Extensions](../README.md)

The full protocol is described in S2P-XInput-Lite's
[`docs/extensions-ipc.md`](https://github.com/duoduo-88/S2P-XInput-Lite/blob/v0.8.6/docs/extensions-ipc.md)
(protocol v1). This page shows how to build a tool with
`sdk/s2p_ext`.

## Minimal example

```python
import time
from s2p_ext import AutoConnection, ExtensionClient

def factory():
    # Declare only the permissions and sticks you need to avoid conflicts.
    return ExtensionClient("My Tool", "0.1.0", capabilities=("input",), sticks=())

connection = AutoConnection(factory, on_change=lambda state, detail: print(state, detail))
connection.start()
while connection.client is None:
    time.sleep(0.2)

client = connection.client
client.send_state(["A"])      # hold A; resend every 250 ms while holding it for over 1 s (heartbeat)
time.sleep(0.1)
client.send_state([])         # release
connection.stop()             # sends bye; S2P clears this tool's input
```

## Rules at a glance

| Topic | Rule |
|---|---|
| Identification | The user must add the tool's EXE to S2P's Extensions list. A tool started by S2P is identified by a one-time token in an environment variable. |
| Permissions | `input` submits input (allowed by default in S2P); `read` reads controller state; `hardware_output` switches S2P's keyboard/mouse output to the ESP32 (S2P 0.8.4+); `desktop_input` presses keys and mouse buttons through S2P (S2P 0.8.4+). All but `input` are off by default. S2P 0.8.4+ asks the user once about each declared permission they have not decided on, so declare only what the tool needs. |
| Sticks | Declare the sticks you need exclusively in hello's `sticks`. If another tool already claims one, the connection is refused (`conflict`). |
| Heartbeat | While holding input, send a message at least every 1000 ms, or S2P clears the input (the connection stays). |
| Merging | Buttons are ORed, triggers take the larger value, and the physical stick has priority. |
| Reading | `get_input` returns S2P's output from before extension input is merged, so a tool never reads back its own input. |
| Errors | S2P closes the connection after replying with `error`; `AutoConnection` retries automatically. |
| Background start | When S2P starts an enabled tool by itself, it sets `S2P_EXTENSION_BACKGROUND=1`; the tool should not show a window. |
| Single instance | **Open** starts the tool again; the tool should bring back its existing window instead of starting a second copy. The new copy may take the foreground (S2P started it) but the running copy may not, so the new copy calls `AllowSetForegroundWindow` with the running copy's process id (which the running copy publishes, for example in named shared memory) before signalling it and then exits. The running copy shows the window even when it is minimized or hidden: restore it, bring it to the front and give it focus. Use the shared `s2p_ext.single_instance.SingleInstance` (see `MacroApp.show_window`). |
| Help | For a "?" next to a setting, use `s2p_ext.help_tip.HelpTip(parent, text)` and pack its `label`. It shows the text while hovered, wrapped like S2P's own help so Chinese punctuation and numbers with units never split. |
| Closing | Do not add a notification area icon: S2P's notification area menu lists every enabled tool. X closes only the window and the tool keeps running, unless S2P could not show it again (it did not start the tool and is not connected); then X quits. Pass `on_quit` to `SingleInstance`: S2P-XInput-Lite 0.8.4+ sets the event named by `quit_event_name()` when the user disables or removes the tool, and the tool quits. |
| Update check (required) | Ship `<EXE name>.s2p.json` next to the EXE with the tool's `name`, `version` and an HTTPS `update_url`, so S2P's **Check for Updates** can find newer versions. Format: [Tool manifest and updates](https://github.com/duoduo-88/S2P-XInput-Lite/blob/v0.8.6/docs/extensions-ipc.md#tool-manifest-and-updates). |
| Closing with S2P | `welcome` carries `host_pid`, the S2P window process. Pass `on_host_exit` to `AutoConnection` (it uses `ProcessExitWatcher`) and quit when it fires. A connection restart keeps that process, so it does not fire. |

## Releasing

For every release:

1. Raise `VERSION`, and `__version__` in the `__init__.py` of each tool that
   changed, also when only the shared `sdk/` did: S2P's **Check for Updates**
   compares the tool's version, not the release's. Update the versions in
   `README.md` and `README_zh-TW.md`.
2. Run `scripts/package_release.ps1` (tests, builds, zip, checksum, feed).
3. Merge to `main`, and tag the release commit `v<VERSION>`.
4. Create the GitHub release with notes in English and Traditional Chinese,
   and attach the zip, its `.sha256` and `dist\s2p-extensions-updates.json`.

For a new tool:

- Develop in Python and package the tool as a folder with PyInstaller
  (onedir: `<Tool>.exe` next to `_internal\`). A one-file EXE is misjudged
  by antivirus software more often. Give the tool a `build.ps1` that calls
  `scripts/build_tool.ps1` with its name, folder and package (example:
  `macro/build.ps1`). The script builds in `build\<Tool>\` and replaces only
  the EXE and `_internal\` in `dist\<Tool>\`, so test data kept there
  survives, and it refuses to build while the tool runs.
- Add the tool to the `$tools` list in `scripts/package_release.ps1` so it
  gets its own folder inside the release zip's `S2P-Extensions\` folder. Its
  build output goes to `dist\<Tool>\` with `<Tool>.exe`, `_internal\`,
  `README.md` and `README_zh-TW.md`; also list it in `release/README*.md`.
- Write the manifest from the tool's version at build time
  (`scripts/build_tool.ps1` runs `scripts/tool_manifest.py manifest`) and copy it into
  the tool's zip folder. `scripts/package_release.ps1` then writes
  `dist\s2p-extensions-updates.json` listing every tool; attach it to each
  GitHub release next to the zip, because every manifest's `update_url`
  points at the latest release's copy.
- Write the tool's own user guide in `<source folder>/manual/USER_GUIDE.md`
  and `USER_GUIDE_zh-TW.md`, with screenshots in `manual/assets/`, and add it
  to the tool table in `manual/USER_GUIDE*.md`. Things every tool shares
  (adding it in S2P, permissions, connection states) belong in the shared
  guide, not in the tool's guide. Guides are not shipped in the release
  zip, so READMEs that go into the zip link to them with full GitHub URLs.
- On first launch, explain clearly what the tool does, who is responsible for
  its use, and that games may have rules against it.
- Do not create a virtual controller, do not inject into or hook other
  programs, and add no anti-cheat bypass of any kind. A low-level keyboard and
  mouse hook may only observe, and only while the user records (as in
  S2P-KBM-Macro).

## Testing tips

- Unit-test with fake `send` / `get_input` functions in place of S2P (see
  `tests/test_engine.py`).
- Integration-test against S2P's `ExtensionManager` and a real pipe (see
  `tests/test_s2p_integration.py`).
- On real hardware, use S2P's built-in **Gamepad Test** to watch the merged
  XInput output.
- Input reaches the game only on S2P's next report and the game's next
  frame; [playback-timing.md](playback-timing.md) measures how short a step
  can be.
