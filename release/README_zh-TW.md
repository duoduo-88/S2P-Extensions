# S2P-Extensions

[English](README.md) · [S2P-XInput-Lite](https://github.com/duoduo-88/S2P-XInput-Lite) · [原始碼](https://github.com/duoduo-88/S2P-Extensions)

[S2P-XInput-Lite](https://github.com/duoduo-88/S2P-XInput-Lite) 的選用擴充工具。每個資料夾是一個獨立工具，
透過 S2P 的「擴充工具」介面送出輸入或讀取控制器狀態；S2P 仍是唯一的虛擬 XInput 手把，不需要這些工具也能正常運作。

## 使用手冊

使用手冊放在線上：

- [S2P-Extensions 使用手冊](https://github.com/duoduo-88/S2P-Extensions/blob/main/manual/USER_GUIDE_zh-TW.md)：安裝、在 S2P 連接工具、權限與疑難排解。
- 每個工具各有自己的手冊：

| 資料夾 | 工具 | 手冊 |
|---|---|---|
| `S2P-Joystick-Macro\` | 錄製、播放、編輯手把按鍵與搖桿操作 | [使用手冊](https://github.com/duoduo-88/S2P-Extensions/blob/main/macro/manual/USER_GUIDE_zh-TW.md) |
| `S2P-Sim-Hardware\` | 讓 S2P 的鍵盤／滑鼠映射改由 ESP32 的 USB 鍵盤與滑鼠送出（S2P-XInput-Lite 0.8.4 以上） | [使用手冊](https://github.com/duoduo-88/S2P-Extensions/blob/main/sim/manual/USER_GUIDE_zh-TW.md) |
| `S2P-KBM-Macro\` | 用手把按鍵經由 S2P 播放鍵盤／滑鼠巨集（S2P-XInput-Lite 0.8.4 以上） | [使用手冊](https://github.com/duoduo-88/S2P-Extensions/blob/main/kbm/manual/USER_GUIDE_zh-TW.md) |

## 使用方式

1. 把整個 `S2P-Extensions` 資料夾放在任意位置（各工具的設定會存在自己的資料夾內）。
   每個工具的 EXE 都需要旁邊的 `_internal\` 資料夾，搬移時請整個工具資料夾一起，不要只搬 EXE。
2. 開啟 S2P-XInput-Lite →「擴充工具」，按「新增工具...」選擇要用的工具 EXE，加入後即在清單中啟用。
   最多可同時啟用 4 個工具。
3. 工具連線後，S2P（v0.8.4 以上）會詢問它需要的權限，按「允許」即可；也可以在「權限」自行勾選。再按「開啟」。
4. 已啟用的工具會在 S2P 連線開始時自動於背景啟動；關閉 S2P 時，工具也會一起關閉。
5. 請讓每個工具的 `.s2p.json` 檔和 EXE 放在一起，S2P 的「檢查更新」會讀取它來尋找新版本。

## Windows 擋住工具時

這些工具沒有程式碼簽章。

- **出現「Windows 已保護您的電腦」**：按「其他資訊」，再按「仍要執行」。下次可在解壓縮前對 ZIP 按右鍵 →「內容」，
  勾選「解除封鎖」，所有工具就不會再出現這個提示。
- **防毒軟體刪除了工具**：確認檔案來自官方 Releases 頁面後，從隔離區還原，並把工具資料夾加入排除清單。
- **Windows 11 的智慧型應用程式控制**會直接擋下沒有簽章的程式。

詳細說明：[Windows 擋住工具時](https://github.com/duoduo-88/S2P-Extensions/blob/main/manual/USER_GUIDE_zh-TW.md#13-windows-擋住工具時)。

## 責任歸屬

擴充工具由本專案提供，與 S2P-XInput-Lite 主程式分開發佈。使用擴充工具所產生的操作與結果由使用者自行負責；
部分遊戲或線上服務禁止外部輸入或自動化操作，使用前請先確認相關規範。本專案不提供任何規避反作弊系統的功能。

## 授權

S2P-Extensions 採用 [GNU General Public License v3.0](LICENSE) 授權，與 S2P-XInput-Lite 相同。
你可以依此條款使用、修改與再散布；散布修改後的版本時，也必須以 GPL-3.0 授權並提供原始碼。
