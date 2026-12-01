"""Traditional Chinese source strings with English translations."""

EN = {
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
    "已在 S2P 中手動中斷": "disconnected by hand in S2P",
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
    "共 {count} 步，總長 {seconds:.2f} 秒": "{count} steps, {seconds:.2f} s total",
    "錄製與播放": "Record and play",
    "匯入...": "Import...",
    "匯出...": "Export...",
    "巨集檔案": "Macro files",
    "所有檔案": "All files",
    "（按住重複時，兩次播放之間的停頓）": "(pause between plays while held)",
    "提示：Esc 可立即停止，使用前請確認遊戲與服務規範，使用後果由使用者自行負責。": (
        "Tip: Esc stops at once. Check game and service rules before use; you are "
        "responsible for how you use this tool."
    ),
    "觸發鍵": "Trigger",
    "設定觸發鍵...": "Set Trigger...",
    "未設定": "not set",
    "（按住時重複）": " (hold)",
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
    "播放中斷：{error}": "Playback stopped: {error}",
    "無法開始錄製：{error}": "Could not start recording: {error}",
    "錄製中：直接操作鍵盤與滑鼠，按 Esc 或「停止」結束。": (
        "Recording: use the keyboard and mouse; press Esc or Stop to finish."
    ),
    "錄製中：{seconds:.1f} 秒，{count} 次變化。按 Esc 或「停止」結束。": (
        "Recording: {seconds:.1f} s, {count} changes. Press Esc or Stop to finish."
    ),
    "錄製完成：{count} 步。": "Recorded {count} steps.",
    "沒有錄到任何按鍵。": "Nothing was recorded.",
    "有 {skipped} 個按鍵 S2P 無法送出，已略過。": "{skipped} key(s) S2P cannot send were skipped.",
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
    "同時按住這些手把按鍵即播放「{name}」。": "Holding these controller buttons together plays \"{name}\".",
    "按一下：播放一次，播放中再按一次停止": "Press: play once; press again while playing to stop",
    "按住時重複：按住時不停重複播放，放開立即停止": "Hold: repeat while held, stop as soon as it is released",
    "這裡用的是手把本身的按鍵（映射前）。在 S2P 把觸發鍵設成「無」，遊戲就不會收到它。": (
        "These are the controller's own buttons (before mapping). Map the trigger to "
        "\"None\" in S2P and the game will not see it."
    ),
    "這組觸發鍵已用於「{name}」。": "This trigger is already used by \"{name}\".",
    "清除": "Clear",
    "取消": "Cancel",
    "確定": "OK",
    "顯示": "Show",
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
            "錄製只觀察鍵盤與滑鼠，不攔截任何輸入；按 Esc 或「停止」結束錄製與播放。",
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
                "or Stop to end recording or playback."
            ),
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
