dnl Dedicated two-channel feedback PCM. No connections to the VA or WCD subgraphs.
STREAM_SG_PCM_ADD(audioreach/subgraph-stream-capture.m4, FRONTEND_DAI_MULTIMEDIA4,
    `S24_LE', 48000, 48000, 2, 2,
    0x00004004, 0x00004004, 0x00006030, `110000')
DEVICE_SG_ADD(audioreach/subgraph-device-i2s-capture.m4, `Senary', SENARY_MI2S_TX,
    `S24_LE', 48000, 48000, 2, 2,
    LPAIF_INTF_TYPE_WSA, I2S_INTF_TYPE_PRIMARY, SD_LINE_IDX_I2S_SD1, DATA_FORMAT_FIXED_POINT,
    0x0000400a, 0x0000400a, 0x000060a0, `Xperia_VMON')
STREAM_DEVICE_CAPTURE_MIXER(FRONTEND_DAI_MULTIMEDIA4, ``Xperia_VMON'')
STREAM_DEVICE_CAPTURE_ROUTE(FRONTEND_DAI_MULTIMEDIA4, ``MultiMedia4 Mixer'', ``Xperia_VMON, device148.logger1'')
