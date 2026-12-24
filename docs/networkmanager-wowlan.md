# Wi-Fi WoWLAN association is torn down just after s2idle resume

Draft for NetworkManager maintainers. No identifying network details are needed to reproduce this test.

## Environment and scope

NetworkManager 1.58.1 with wpa_supplicant on Arch Linux ARM. Sony Xperia 1 V, WCN7850 with ath12k, 2.4 GHz WPA3 infrastructure, USB 2.0 diagnostics, working PCIe wake handoff. This is a downstream kernel. The observations below cover short, successful firmware resumes only.

## Reproduction

1. Activate one managed infrastructure connection and verify IPv4 and HTTPS through that interface.
2. Enable disconnect wake and confirm the corresponding WoWLAN trigger and endpoint wake state. Keep the AP in range.
3. Use a 16-second RTC wake and s2idle. Compare the kernel PM exit and NetworkManager device state transitions with supplicant and mac80211 events on the same monotonic clock.
4. Leave at least one trial free of post-resume scan requests until the connection settles.

## Observations

With the distribution daemon, three short cycles showed deauthentication 81, 16 and 70 ms after kernel PM exit. Address events followed about 9 seconds later. The last cycle used passive observation. In a local experiment with the same version of NetworkManager, three short cycles retained the association without a new authentication exchange. The local guard checked the same activation, managed state, infrastructure mode, carrier and peer before asking NetworkManager to refresh dynamic IP configuration.

[do_sleep_wake in 1.58.1](https://github.com/NetworkManager/NetworkManager/blob/1.58.1/src/core/nm-manager.c#L7351-L7392) defers teardown of wake-capable devices, then marks them unmanaged on resume to check connectivity. The experiment suggests that this can be disruptive for a station that stayed associated. An unchanged peer alone cannot establish IP reachability.

## Question

Would a Wi-Fi-specific resume revalidation path be acceptable when the original activation, supplicant state and kernel association are all still valid? It should recheck lease lifetimes, routes, DNS and connectivity, honor rfkill, and fall back to normal activation on changed or missing state. The local proof of concept uses a device-specific trial marker which should stay downstream. Tests still needed include roaming, AP loss, expired leases, blocked radios, a restarted supplicant and other Wi-Fi backends.

Long-sleep ath12k -ESHUTDOWN errors and failures to associate before sleep are separate observations. This change does not address either one.
