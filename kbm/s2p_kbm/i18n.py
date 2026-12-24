"""Traditional Chinese source strings with English translations."""

EN = {
    # errors in a macro file or an entered value
    "「{label}」必須是 {low} 到 {high} 的整數": "{label} must be a whole number from {low} to {high}",
    "持續時間": "Duration",
    "巨集最多 {limit} 步": "a macro can have at most {limit} steps",
    "已達 {limit} 步上限，無法再新增步驟。": "This macro already has the maximum of {limit} steps.",
    "步驟格式錯誤": "a step is not in the right format",
    "觸發鍵格式錯誤": "the trigger is not in the right format",
    "不支援的巨集版本：{version}": "unsupported macro version: {version}",
    "缺少巨集版本": "the macro version is missing",
    "缺少巨集名稱": "the macro name is missing",
    "不是有效的 JSON 檔案": "not a valid JSON file",
    "巨集檔案格式錯誤": "the macro file is not in the right format",
    "與 S2P 的連線已中斷": "the connection to S2P was lost",
    "無法重新命名巨集：{error}": "Could not rename the macro: {error}",
    "無法刪除巨集：{error}": "Could not delete the macro: {error}",
    "觸發鍵與「{name}」相同，已清除匯入巨集的觸發鍵。": (
        "\"{name}\" already uses the same trigger, so the imported macro's trigger was cleared."
    ),
    "未知的按鍵：{names}": "unknown key(s): {names}",
    "未知的滑鼠按鍵：{names}": "unknown mouse button(s): {names}",
    "未知的觸發鍵：{names}": "unknown trigger button(s): {names}",
    "不是 S2P-KBM-Macro 的巨集檔案": "not an S2P-KBM-Macro file",
    "每個步驟最多 {limit} 個按鍵": "at most {limit} keys per step",
    # connection
    "連線": "Connection",
    "等待 S2P-XInput-Lite…": "Waiting for S2P-XInput-Lite…",
    "已連接 S2P": "Connected to S2P",
    "（未允許：{names}）": " (not allowed: {names})",
    "送出鍵盤／滑鼠": "keyboard/mouse input",
    "讀取控制器狀態": "reading controller state",
    "S2P 拒絕連線：{reason}": "S2P refused the connection: {reason}",
    "未授權（請先把此工具加入 S2P 的擴充工具清單）": (
        "not authorized (add this tool to S2P's Extensions list first)"
    ),
    "請在 S2P 擴充工具視窗允許「送出鍵盤／滑鼠」與「讀取控制器狀態」": (
        "allow \"keyboard/mouse input\" and \"reading controller state\" in S2P's Extensions window"
    ),
    "已在 S2P 中手動中斷": "disconnected manually in S2P",
    "此工具已有另一份在執行": "another copy of this tool is running",
    "協定版本不相容": "incompatible protocol version",
    "尚未連接 S2P-XInput-Lite。": "Not connected to S2P-XInput-Lite.",
    # window
    "巨集": "Macros",
    "新增": "New",
    "重新命名": "Rename",
    "刪除": "Delete",
    "步驟": "Steps",
    "按鍵": "Keys",
    "滑鼠": "Mouse",
    "持續 ms": "Hold ms",
    "編輯": "Edit",
    "上移": "Up",
    "下移": "Down",
    "共 {count} 步，總長 {seconds:.2f} 秒": "Steps: {count}, total: {seconds:.2f} s",
    "錄製與播放": "Record and play",
    "匯入...": "Import...",
    "匯出...": "Export...",
    "巨集檔案": "Macro files",
    "所有檔案": "All files",
    "（按住重複時，兩次播放之間的停頓）": "(pause between plays while held)",
    "提示：在此視窗按 Esc 可立即停止播放。使用前請確認遊戲與服務規範，使用後果由使用者自行負責。": (
        "Tip: Esc in this window stops playback at once. Check game and service rules before use; you are "
        "responsible for how you use this tool."
    ),
    "觸發鍵": "Trigger",
    "設定觸發鍵...": "Set Trigger...",
    "未設定": "not set",
    "（按住時重複）": " (hold to repeat)",
    "（按一下播放一次）": " (press)",
    "錄製": "Record",
    "播放": "Play",
    "停止": "Stop",
    "啟用手把觸發": "Controller triggers",
    "重複間隔 ms": "Repeat gap ms",
    "狀態": "Status",
    "目前": "Now",
    "左鍵": "Left",
    "右鍵": "Right",
    "中鍵": "Middle",
    # status
    "就緒": "Ready",
    "無法讀取巨集：{error}": "Could not read the macro: {error}",
    "無法儲存巨集：{error}": "Could not save the macro: {error}",
    "「{name}」沒有任何步驟。": "\"{name}\" has no steps.",
    "尚未連接 S2P，或未允許「送出鍵盤／滑鼠」。": (
        "Not connected to S2P, or \"keyboard/mouse input\" is not allowed."
    ),
    "播放中：{name}": "Playing: {name}",
    "播放中斷：{error}": "Playback interrupted: {error}",
    "上一個巨集尚未停止。": "the previous macro has not stopped yet.",
    "無法開始錄製：{error}": "Could not start recording: {error}",
    "錄製內容（{count} 步）尚未存檔，結束工具前請先按「匯出...」保存。": (
        "The recording (steps: {count}) is not saved. Choose Export... before the tool closes."
    ),
    "錄製中：直接操作鍵盤與滑鼠，按 Esc 或「停止」結束。": (
        "Recording: use the keyboard and mouse; press Esc or Stop to finish."
    ),
    "錄製中：{seconds:.1f} 秒，{count} 次變化。按 Esc 或「停止」結束。": (
        "Recording: {seconds:.1f} s, changes: {count}. Press Esc or Stop to finish."
    ),
    "錄製完成：{count} 步。": "Recording finished (steps: {count}).",
    "錄製完成：{count} 步，已達步數上限。": "Recording ended at the step limit (steps: {count}).",
    "沒有錄到任何按鍵。": "Nothing was recorded.",
    "有 {skipped} 個按鍵 S2P 無法送出，已略過。": "Keys S2P cannot send were skipped: {skipped}.",
    "同時按住超過 {limit} 個按鍵，多出的已略過。": "More than {limit} keys were held at once; the extra ones were skipped.",
    # dialogs
    "名稱": "Name",
    "新增巨集": "New Macro",
    "已有同名巨集。": "A macro with this name already exists.",
    "刪除巨集「{name}」？": "Delete the macro \"{name}\"?",
    "請先選擇或新增一個巨集。": "Select or create a macro first.",
    "編輯步驟": "Edit Step",
    "以 + 連接，例如 CTRL+C、SHIFT+F1、SPACE；空白表示不按鍵盤。": (
        "Join with +, for example CTRL+C, SHIFT+F1 or SPACE; leave it empty for no key."
    ),
    "步驟無效：{error}": "Invalid step: {error}",
    "設定觸發鍵": "Set Trigger",
    "同時按住這些手把按鍵即播放「{name}」。": (
        "Hold these controller buttons together to play \"{name}\"."
    ),
    "按一下：播放一次，播放中再按一次停止": "Press: play once; press again while playing to stop",
    "按住時重複：按住時不停重複播放，放開立即停止": (
        "Hold to repeat: repeat while held; stop as soon as you let go"
    ),
    "這裡用的是手把本身的按鍵（映射前）。在 S2P 把觸發鍵設成「無」，遊戲就不會收到它。": (
        "These are the controller's own buttons (before mapping). Map the trigger to "
        "\"None\" in S2P and the game will not see it."
    ),
    "這組觸發鍵已用於「{name}」。": "This combination is already used by \"{name}\".",
    "清除": "Clear",
    "取消": "Cancel",
    "確定": "OK",
    "結束": "Exit",
    "使用聲明": "Notice",
    "我已了解": "I understand",
    (
        "視窗已關閉，S2P-KBM-Macro 仍在背景執行，手把觸發仍然有效。\n"
        "要再開啟，請在 S2P 系統匣選單點工具名稱，或在擴充工具視窗按「開啟」；在擴充工具停用它就會結束。"
    ): (
        "The window is closed, but S2P-KBM-Macro keeps running in the background "
        "and controller triggers keep working.\nTo show it again, click its name in S2P's tray menu or choose Open in S2P's Extensions window. Disable it there to quit."
    ),
    "遊戲讀取頻率": "Game input rate",
    "{hz} Hz 以上": "{hz} Hz or more",
    "{rate} 為 {ms} ms": "{ms} ms at {rate}",
    "{short} 個橘色步驟：短於 {ms} ms": "Orange steps ({short}): under {ms} ms",
    "{short} 個橘色步驟與重複間隔：短於 {ms} ms": (
        "Orange steps ({short}) and repeat gap: under {ms} ms"
    ),
    "重複間隔：短於 {ms} ms": "Repeat gap: under {ms} ms",
    "遊戲讀取頻率 {rate}：每個步驟建議至少 {ms} ms，太短時部分遊戲可能讀不到。": (
        "Game input rate {rate}: keep each step at least {ms} ms; some games miss shorter ones."
    ),
    (
        "遊戲每秒讀取輸入幾次，不一定等於畫面 FPS。\n\n"
        "大多數遊戲以按鍵事件讀取鍵盤與滑鼠，很短的按鍵也收得到。但每幀讀取一次按鍵狀態的遊戲，"
        "或使用實體鍵鼠輸出（S2P-Sim-Hardware）時，短於一次讀取間隔的按鍵或停頓可能被漏掉。\n\n"
        "短於下列長度的步驟會以橘色標示：{limits}。\n\n"
        "不確定時選 60 Hz，或用巨集實測：\n"
        "1. 做一個 40 步的巨集：10 ms 按鍵與 100 ms 以上不按鍵交替 20 次；停頓要比該動作的冷卻時間長。\n"
        "2. 數遊戲做出反應的次數，例如角色跳了幾下、開了幾槍。\n"
        "3. 約 6 次有反應是 30 Hz，約 12 次是 60 Hz；20 次都有反應就選 144 Hz 以上。"
    ): (
        "How often the game reads input each second; not always its frame rate.\n\n"
        "Most games read the keyboard and mouse as key events, so even very short "
        "presses arrive. Games that check which keys are down once per frame, or "
        "hardware keyboard/mouse output (S2P-Sim-Hardware), can miss a press or "
        "pause shorter than one read.\n\n"
        "Steps shorter than these are shown in orange: {limits}.\n\n"
        "If unsure, choose 60 Hz, or test with a macro:\n"
        "1. Make a macro of 40 steps: a 10 ms key press, then at least 100 ms with "
        "nothing pressed, 20 times in a row; the pause must be longer than the "
        "action's cooldown.\n"
        "2. Count how often the game reacts, for example how many times the "
        "character jumps or fires.\n"
        "3. About 6 reactions means 30 Hz, about 12 means 60 Hz; if all 20 react, "
        "choose 144 Hz or more."
    ),
}

NOTICE = {
    "zh": {
        "intro": (
            "S2P-KBM-Macro 是 S2P-XInput-Lite 的獨立擴充工具。",
            (
                "按下手把按鍵時，經由 S2P 播放一段鍵盤／滑鼠巨集；開著 S2P-Sim-Hardware 時，"
                "巨集會從 ESP32 的 USB 鍵盤與滑鼠送出。"
            ),
        ),
        "heading": "使用前請確認：",
        "items": (
            "使用本工具產生的操作與結果，由使用者自行負責。",
            "部分遊戲或線上服務禁止巨集、自動化或外部輸入，請先確認規範；在不允許的情況下使用，可能導致帳號受限。",
            "本工具不包含任何規避反作弊系統的功能。",
            "錄製只觀察鍵盤與滑鼠，不攔截任何輸入；按 Esc 或「停止」結束錄製。",
            "要結束播放，請按「停止」，或在工具視窗按 Esc。",
            "本工具停止、關閉或當機時，S2P 會立即放開它按住的所有按鍵。",
        ),
    },
    "en": {
        "intro": (
            "S2P-KBM-Macro is an independent extension tool for S2P-XInput-Lite.",
            (
                "A controller button plays a keyboard/mouse macro through S2P; with "
                "S2P-Sim-Hardware running, the macro leaves the ESP32's USB keyboard and mouse."
            ),
        ),
        "heading": "Before you use it:",
        "items": (
            "You are responsible for how you use this tool and for the results.",
            (
                "Some games and online services prohibit macros, automation or external input; "
                "check their rules first. Using it where it is not allowed may get your account "
                "restricted."
            ),
            "This tool contains no feature to bypass any anti-cheat system.",
            (
                "Recording only observes the keyboard and mouse and blocks nothing; press Esc "
                "or Stop to end the recording."
            ),
            "To end playback, choose Stop or press Esc in the tool's window.",
            "When this tool stops, closes or crashes, S2P releases every key it holds at once.",
        ),
    },
}


class Translator:
    def __init__(self, language="zh"):
        self.language = language

    def __call__(self, text):
        if self.language == "en":
            return EN.get(text, text)
        return text
