# Xperia 1 V · Arch Linux ARM + KDE Plasma Mobile 0.0.1

**實驗性全新安裝，會覆寫 boot_b 和 A、B 共用的 userdata。照片、帳號、檔案、應用程式和指紋設定會遺失。** 請先另行備份。沒有加密使用者分區。不要在日用機、唯一的電話或需要緊急通話的手機上安裝。

## 適用條件

只支援已解鎖的 Sony Xperia 1 V **XQ-DQ72 512 GB**，Customized TW，原廠 Android 15 **67.2.A.3.178** 從 A 槽正常開機。測試平台的 B 槽曾安裝其他系統。此套件依賴相容的 B 槽啟動鏈及 modem_b，沒有更換 vendor_boot、dtbo、vbmeta 或基頻分區。兩槽都從未修改的原廠手機尚未驗證。無法確認 B 槽相容性、正在 OTA 或合併快照時請停在 `--check`。

需要 Linux 電腦、Python 3.11 以上、curl、OpenSSL 3、Android SDK Platform-Tools（建議 37.0.1）及 4 GB 以上可用磁碟空間。請用一般帳號，確認可存取 ADB、Sony Fastboot 和安裝用 USB Fastboot。電腦接電、暫停自動休眠，手機先充到 60% 以上。請只連這一部手機，直連同一個 USB 連接埠。

## 安裝

1. 下載 [0.0.1 的安裝包](https://github.com/takanashi-tetsuya/sony-xperia-1-v-archlinux-kde/releases/download/0.0.1/arch-pdx234-0.0.1-installer.tar.gz) 和同頁的 SHA256SUMS。不要使用 GitHub 自動產生的 Source code 壓縮檔。手機先留在原廠 Android，開啟 USB 偵錯並授權這台電腦。無需 root、原廠 SIN 封包或手動提取。
2. 在下載目錄執行下列命令。最後一行只做預檢，會下載系統並讀取九個裝置檔案，不重啟或寫入手機。

```sh
grep '  arch-pdx234-0.0.1-installer.tar.gz$' SHA256SUMS | sha256sum -c -
tar xzf arch-pdx234-0.0.1-installer.tar.gz
cd arch-pdx234-0.0.1
./install.sh --check
```

3. 確認已備份後執行 `./install.sh`。可直接執行此命令，預檢也會自動進行。安裝程式會自動取得並驗證系統分卷（合計約 833 MiB），在本機讀取手機的 GPU、Wi-Fi 與藍牙檔案，核對兩個完整映像。若 Android 禁止存取或雜湊不符就會停止。請不要略過檢查。檔案不會傳上網。
4. 在電腦終端設定新帳號 xperia 的 8 至 32 位數字 PIN。此帳號也有 sudo 權限。程式在本機放入加鹽密碼雜湊。輸入指定清除確認句才開始重啟。全程保持連線，若 Sony 解鎖提示要求按鍵才短按電源鍵。安裝器會先檢查容量和槽位，寫入暫時的 boot_b，切到 B，在安裝用 Fastboot 寫入共用 userdata，再回硬體 Fastboot 寫入正式 boot_b 並重啟。請勿手動刷分卷、模板或 DTB。
5. USB 傳輸結束後，手機第一次啟動會離線安裝 724 個套件，可能黑屏數分鐘。等候 Plasma Login，使用剛設定的 PIN 登入。請在登入畫面出現後儘快登入，桌面就緒及開機滿 60 秒才會嘗試標記 B 槽成功。用終端檢查 `systemctl status slot-success.service` 及 `journalctl -b -u slot-success.service`。未確認成功前不要反覆重啟。

### 範圍與限制

* 這是桌面移植的首次發行。包含 Linux 7.3.7-pdx234-p0、裝置樹、Plasma Mobile 6.8.4、Plasma Login、KWallet、觸控、圖形、網路與槽位檢查。Wi-Fi 及藍牙韌體從自己的手機取得。核心在手機上以唯讀方式使用 modem_b 的 DSP 檔案。
* 未提供通話、簡訊、行動數據、IMS、指紋、內建相機、受保護的喇叭音訊、Droidloom 或 USB 診斷。兩個 CS35L45 音訊模組已排除。日常休眠、喚醒、旋轉、藍牙與重連仍需實機驗證。實驗版本的功能紀錄不代表本包具有相同功能。
* 已驗證套件簽章、相依性預演、檔案系統、原廠檔案重組、AVB 雜湊和模擬 USB 流程。**此包尚未在實機從頭安裝。** AVB 使用 NONE，沒有 Sony 簽章。不要重新鎖定 bootloader。
* 若失敗，先保留終端訊息，不要直接重跑或從中間續刷。寫入前可取消。寫入後若 A 槽仍可用，可在確認是原機的硬體 Fastboot 後選回 A 槽。Android Recovery 可能要求再次清除資料。切槽無法救回資料。請勿公開工作目錄、組合後映像、密碼或完整序號。
* 若要離線使用，把全部 18 個 .part00 至 .part17 與解壓後的 install.sh 放在同一目錄，程式會自行合併。也接受原始合併檔 arch-pdx234-0.0.1-userdata.img.gz。只有公開系統檔案可以分享。電腦上正常結束會清除臨時目錄，異常斷電後請自行移除殘留的 .pdx234-*。

## English quick start

**Fresh install for an unlocked 512 GB XQ-DQ72, TW Android 15 67.2.A.3.178 running from successful slot A. This destroys shared userdata on both slots and replaces boot_b. Back up first. No disk encryption, cellular or emergency calls.** An existing compatible B boot chain and modem_b are required. Neither a completely stock B chain nor this new installation flow has been tested end to end on a device. Do not install during an OTA or snapshot merge. The installer leaves vendor_boot, dtbo, vbmeta and radio partitions untouched.

Use a Linux computer with Python 3.11+, OpenSSL 3, curl, Android platform-tools, 4 GB free and USB permissions for all three modes. Leave Android running with USB debugging authorized. Download the installer tarball and SHA256SUMS, then use the commands above. Run `./install.sh --check` for preflight or `./install.sh` for the full interactive flow. Both download the verified system parts if needed and read exactly nine vendor inputs using ADB. Missing files or hash mismatches stop installation. No manual extraction, root or separate stock package is needed.

Set a private 8–32 digit PIN for the sudo-enabled xperia user. Confirm erasure only after checking backups and compatibility. Keep USB connected throughout. The installer checks the bootloader layout, switches to a temporary B installation environment, writes shared userdata, returns to Sony Fastboot and installs the final boot_b. Wait for first boot to finish installing the pinned packages offline, then log in promptly and verify `systemctl status slot-success.service`. The first boot may be dark for several minutes. If interrupted, inspect the current mode before doing anything else. Switching back to a known-good A in hardware Fastboot may require another data reset and cannot recover the old files. Never relock the bootloader with these images.

This desktop bring-up includes Plasma Mobile, KWallet, display, touch and local Wi-Fi/Bluetooth integration. It omits cellular, audio protection and speaker output, internal cameras, fingerprint authentication, Droidloom and USB diagnostics. Wireless, suspend and display stability still need device testing. The host tests do not establish successful first boot. The Android boot footer uses AVB NONE.
