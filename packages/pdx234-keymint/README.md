# Local OneKeyMint host proxy for Droidloom

The daemon, its filter, fixture and socket come from
[Phonewave 53b58311](https://github.com/denialwm/phonewave/tree/53b58311d41cd55fa8c701cf0da8bf9f18d883ef/services/keymint/qcom-keymint).
The service points to the local binary. No Phonewave checkout, prebuilt
daemon, tail-unit metadata or automatic enablement is needed. The source
retains the LGPL-2.1-or-later notices. See the pinned PKGBUILD for the
two upstream library versions and their licenses.

Keep the socket root-only. This package does not opt the Xperia into
hardware KeyMint, start a TEE session, provision anything, or change the
firmware. It preserves the optional host interface for Droidloom. KDE
fingerprint authentication uses a separate ET617/Gatekeeper path.
