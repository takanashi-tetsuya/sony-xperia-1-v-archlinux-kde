# Xperia 1 V 根系統遷移

這套流程限已配對的 XQ-DQ72 測試機。使用 B 槽配套映像，不執行全新安裝腳本，不格式化 userdata。兩個根共用 /home 和硬體持久化資料。切回舊根可以恢復系統套件，無法回退共用檔案、硬體憑證或數據機狀態。請勿在兩個根輪流變更密碼或錄入指紋。

## 開機與套件切換

1. 以原本的 /arch-pdx234 開機。只有明確加入遷移工具的開發映像會在第一次啟動時嘗試複製。複製來源是沒有子掛載的獨立視圖，不包含共用家目錄、開機映像和 /run。空間檢查另預留 8 GiB。已有目標目錄時跳過複製。
2. 停在 Plasma Login。透過配對 USB 的 root-check 查驗執行中的根和 cold-v1 標記。若沒有完整標記，不能安裝。原始目錄及不完整複本均保留待檢查。
3. root-prepare 在私有掛載命名空間中用 chroot 操作 /arch-pdx234-pacman。先校驗唯讀套件清單，僅在離線複本移除舊套件，保留未納入套件管理的裝置設定副本，再執行 pacman -U。最後以 pacman -Dk、-Qk、ABI 清單、硬體檔案雜湊和帳號狀態檢查結果。只有全數通過才保存 prepared 標記。
4. root-activate 重新核對套件清單及硬體檔案後，原子寫入選擇標記。兩個命令都要求沒有已登入的 KDE 桌面和語音通話。標記寫入後需正常重啟才生效。
5. 在新根驗證實際的 FSROOT、pacman 檔案歸屬、硬體執行檔 inode、ZRAM、FastRPC、音訊、網路、登入與感測器。由使用者在手機核對鎖屏、指紋與顯示。需等桌面與系統健康檢查通過，再核對 B 槽標記。

## 遷移範圍

- 官方套件包括 zram-generator、fprintd、libfprint 和 libgusb。
- 本地套件包括 device-sony-pdx234、pdx234-hexagonrpc、pdx234-keymint、pdx234-upgrade-guard 和 pdx234-hardware。最後一項保存本機編譯的 ET617 執行檔和 qbootctl。開機以單檔掛載保留原服務路徑，需在重啟後檢查執行中的檔案。KeyMint socket 不會自動啟用。
- 核心模組、硬體韌體、部分系統服務及圖形與電話試驗程式仍由配套 boot 提供。詳細依賴見 DEPENDENCIES.md。

## 建置前提與驗收

開發映像需設定 `PDX234_MIGRATE=1`，且 `PDX234_ROOT_PLAN` 要指定已封裝及驗證的本機計畫。使用 [inputs.sha256](../src/migration/inputs.sha256) 固定八個套件，在同一次建置由硬體執行檔生成第九個。dev138 起另加 [三個數據機套件](../src/platform/msm.sha256)，共十二個。遷移與 `PDX234_RPC_TRIAL` 互斥。驗證時用 `python3 -B src/testing/root-selection.py` 測試不完整複本、標記與符號連結處理。舊根副本一旦存在，後續不會自動重新同步，若在原系統更改過帳號或其他獨立資料，應先核對差異。

切換完成後，以開發映像讀取以下狀態。僅限配對 USB，無須一般 SSH shell。

```bash
bash src/link root-check
bash src/link platform-check
bash src/link login-report
bash src/link health
bash src/link finger-report
```

若停在 Plasma Login，B 槽顯示 pending 屬預期。當次開機至少 60 秒且使用者登入桌面後，核對 `Slot b: marked successful.`。若等待逾 10 分鐘使 slot-success.service 失敗，登入後先核對其他服務，再執行 `bash src/link login-slot-check` 重新啟動同一套健康檢查，最後用 health 確認回讀。不要為了消除 pending 直接改寫槽位。

## 回退和狀態

dev132 的核心固定載入原根，已保留原始映像及對應核心並加入獨立雜湊核對。若有開機異常，回刷此映像的 boot_b 即可使用舊根。較新的核心仍會看選擇標記。切回舊根後，先檢查兩邊是否已有不同狀態再切換，不要直接刪除任何根。

## 2026-12-23 實機結果

- dev134 在舊根啟動期間出現全屏花屏。無法確定從哪一幀開始。當時尚未執行 pacman 交易。USB 可用，已正常重啟並回刷 dev132，使用者確認登入、滑動和熄屏喚醒正常。
- dev135 修正 userdata 裝置編號比對。dev136 回讀日誌，確認 dev134 已完成冷複製。該次從開機到啟動 systemd 為 47.6 秒，另外兩次為 6.6 秒。三次均無 FIFO、underrun 或 timeout 關鍵字。粗分類 fault 包含 IOMMU 一般訊息，三次計數都是 1，無法由此判定花屏原因。
- dev136 對應 `be15e7d`。boot.img 的 SHA-256 為 `b733816b1bbda8b122a88c9822e938d65bd79313e54f5fd2e712db7abd845e0f`。九個封裝檔的 packages.sha256 清單雜湊為 `9c399f0da2ccde44ba722ec295e8ff367333d43ab96f0bdb6968452312ae4ae1`。
- 複本上交易前 744 個套件，交易後 736 個。裝置實際安裝了九個指定包，其中兩個為原版本重裝。交易清單、相依性、ABI 基準和帳號檢查通過。重新開機後 FSROOT 為 `/arch-pdx234-pacman`，再次通過資料庫與檔案檢查。逐檔確認 ET617 和 qbootctl 掛載使用套件內的檔案。pacman 的遠端同步資料庫仍缺少索引，這輪僅用本機封裝，未執行系統升級。
- Zstd ZRAM 為 4 GiB，優先級 100。UFS 控制器在開機前 49 秒內累計暫停約 19.4 秒，儲存錯誤 0。已從保存值恢復時間。ADSP、CDSP、數據機、FastRPC 及感測器代理運行中，SIM1 本地註網，IMS 鏈路存在，行動數據保持斷線。左右功放校準讀回、靜音播放及保護啟動成功。
- 開機第 637 秒仍在 Plasma Login，登入嘗試為 0。slot-success.service 等待 KDE 使用者工作階段逾時，B 槽為 pending，剩餘 5 次嘗試。未手動略過檢查。再次檢查新根檔案、套件與掛載通過，數據機仍註網。
- 稍後使用者確認登入、顯示、旋轉、滑動與原指紋解鎖正常。USB 確認 KWin、Plasma Shell、feedbackd、fprintd 和安全儲存服務均在運行。指紋計數器在登入前已結束，本輪以使用者實測為準，沒有獨立的匹配計數。
- 登入後執行 `bash src/link login-slot-check`，由原服務檢查健康狀態並確認 B 槽。第 1944 秒 health 與 platform-check 均回讀 `Slot b: marked successful.`，服務正常結束，UFS 儲存錯誤為 0。未再次刷機或重啟。另有 Wi-Fi 逾時 待查。

## dev138 在既有 pacman 根系統上更新數據機服務

本輪沒有再複製根系統。dev138（`f84c513`）透過開發映像的固定指令 `modem-upgrade` 從唯讀映像取出 qrtr、rmtfs 和 tqftpserv。只有在 B 槽、已提交的 pacman 根、三包均為舊版、相依性正常、服務運作中且沒有通話時才會升級。一般版沒有這條指令。操作前必須儲存工作，期間電話功能會暫時中斷。

- 實機升級前為 `2026.10.27-4`，之後為 `2026.10.27-5`，兩次清點都是 736 包。沒有同步遠端索引。變更寫在 pacman 根，單獨刷回 dev137 不會降級這三包，舊根保留。
- 首次實機交易後指令退出碼為 127，完整清單比對未取得結果。快照沒有提供 cmp 的 diffutils。重新讀取確認三包版本、pacman -Dk 及 -Qk 正常。原始碼 `a67eea2` 改以 Bash 比較清單及驗證預期變更，已通過 `bash src/testing/modem-upgrade`。沒有為了重跑檢查而在手機降級或重裝。
- 正常重啟後，root-check 比對兩個服務的 /proc/PID/exe 和已安裝的程式，並確認都載入 libqrtr.so.1.2。tqftpserv-stock 成功。第 58 秒 SIM1 本地註網，IMS 服務和網路介面就緒。未撥號或啟用一般行動數據，未確認 IMS 電信商端註冊。
- 同一電腦在固定位置重建安裝計畫兩次，兩份 arch.tar 的 SHA-256 同為 `fcc05386b2b1bf624c18eac52925e183acac34edd736f2053cdfc7c5e743ce74`。這份檔案供分階段安裝使用，未覆寫手機的根系統。
- 第 336.08 秒，數據機、ADSP、CDSP 均為 running，ModemManager 回報 registered / home，IMS 介面仍在。兩個服務都載入已安裝的執行檔與 libqrtr，套件檢查通過。當時 B 槽仍 pending，剩餘 5 次，尚未驗證登入後的工作階段。
- 第 858 秒，KWin 與 Plasma Shell 已就緒，slot-success.service 曾失敗，B 槽仍為 pending。服務最多等候桌面 600 秒，沒有原始錯誤日誌可確認失敗原因。透過配對 USB 執行 `login-slot-check` 重跑既有健康檢查。第 877 秒的 platform-check 和第 878 秒的 health 均讀回 `Slot b: marked successful.`，單次服務正常結束。未再次重啟或刷寫。
- 登入後複核 736 個套件，資料庫與指定套件檔案檢查均通過。rmtfs 和 tqftpserv 均使用已安裝版本和 libqrtr，ModemManager 回報本地註網，xperia-ims 運作中，IMS 介面存在，一般行動數據未連線。未實撥或重測指紋解鎖。
