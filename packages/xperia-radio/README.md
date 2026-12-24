# Xperia vendor radio adapter

The QRTR adapter is built from the original SP127 sony.c and the PDX234
selector allowlist. The launcher now uses the Bionic runtime in qcom-qms-compat/root/qms.
The firmware digest list still matches the clean7 device archive. Only the adapter source is built here. Neither a dmail
executable nor a prebuilt sony-qmi is required. The shared linker and 11 libraries are pinned
in runtime.sha256. The speaker plugin is independent of this runtime. The MIT notice covers project code only.

The two entries in vendor.sha256 are proprietary inputs supplied locally.
Keep the existing read-only factory service, its isolated socket namespace
and the restriction to the modem peer. Do not put TA data, factory images,
firmware or vendor libraries in this repository.

Run `bash build VENDOR_DIR BIONIC_DIR EMPTY_OUTPUT_DIR` to cross-compile
without a phone. The output must match the established binary and all
input digests. The build does not run the adapter.
