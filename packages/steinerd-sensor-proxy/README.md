# steinerd-sensor-proxy

這個本機候選套件將 steinerd 的 Orientation 轉成 KWin 能讀取的 net.hadess.SensorProxy。只實作方向感測。安裝只提供二進位檔及一份範例服務配置，避免影響已有標準 IIO 感測器的機型。裝置維護者可在確定使用 steinerd 的機型上，將 75-xperia.conf 作為 iio-sensor-proxy.service 的 systemd drop-in。Xperia 的現行 boot 映像已提供相同程式，不需重複啟用。

本機的來源碼使用 MIT 授權。未封裝 steinerd 和 DSP 韌體。請勿將這個目錄直接當成已通過官方審核的套件。送審前須先提供 steinerd 的可安裝依賴、公開來源及維護者資料，並在 AArch64 的乾淨 chroot 編譯與測試。
