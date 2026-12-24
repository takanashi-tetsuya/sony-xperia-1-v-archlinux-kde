# NFC-F 與實體快門

來源為先前 Xperia 移植的 Phonewave 提交 `82df0a0395092b31044a83a7ddc9fcd2c8a3870b`，位於 devices/pdx234/nfc 和 services/camera/pdx234/shutter.c。保留 MIT 授權與 NCI 核心模組的 GPL-2.0-only 標記。建置使用本庫原始碼，無需它的工作目錄。擁有者查詢僅供讀取，NCI 模組由服務依狀態載入。這些程式未替換安全環境或晶片內部韌體。

請將下列公開原始碼壓縮檔按 [public.sha256](public.sha256) 中的檔名放入 `build/platform/sources`，或將 `PDX_PUBLIC_SOURCES` 指到存放目錄。建置前會檢查兩個檔案的 SHA-256。

* [quic-teec 736419e](https://github.com/qualcomm/quic-teec/archive/736419e25a2036aac3292a10a93e394a90750ca3.tar.gz)
* [QCBOR a3fce5f](https://github.com/laurencelundblade/QCBOR/archive/a3fce5f34d7b30f12d7b9161185171c6fe137737.tar.gz)

在專案根目錄執行 `bash src/stock/kernel`，再執行 `bash src/stock/check`。建置腳本會執行 NFC 模擬、擁有者查詢結果及快門按鍵的主機測試，檢查交叉編譯的 ARM64 執行檔與模組依賴。這些步驟不會觸發手機讀卡或拍照。
