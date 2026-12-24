// SPDX-License-Identifier: MIT
//! Keep only the Sony IMS control plane. MM owns SIM, radio power and calls.
mod config {
    pub struct ImsConfig {
        pub bearer_profile: Option<u8>,
        pub manufacturer: String,
        pub model: String,
        pub build: String,
        pub release: String,
        pub sdk: String,
    }
}
mod data;
mod ims;
mod netlink;
mod network;
mod qmi;
mod qrtr;

use qmi::service;
use std::time::Duration;
const PROFILE: u8 = 3;
const IPA: &str = "rmnet_ipa0";

async fn start() -> Result<(), String> {
    // No network changes until the modem reports home registration, packet
    // service and an IMS-only candidate in this firmware's profile 3.
    let cfg = config::ImsConfig {
        manufacturer: "Sony".into(),
        model: "XQ-DQ72".into(),
        release: "15".into(),
        sdk: "35".into(),
        build: "67.2.A.3.178".into(),
        bearer_profile: Some(PROFILE),
    };
    for i in 0.. {
        match ims::profile_ready(PROFILE).await {
            Ok(true) => break,
            Ok(false) if i % 15 == 0 => eprintln!("waiting for home and IMS profile"),
            Err(e) if i % 15 == 0 => eprintln!("waiting for MPSS: {e}"),
            _ => {}
        }
        async_io::Timer::after(Duration::from_secs(2)).await;
    }
    let ep = data::Endpoint {
        kind: data::ENDPOINT_EMBEDDED,
        iface: 1,
    };
    let dpm = ims::client(service::DPM, "DPM").await?;
    let wda = ims::client(service::WDA, "WDA").await?;
    let nas = ims::client(service::NAS, "NAS").await?;
    data::open_port(&dpm, ep, 2, 24)
        .await
        .map_err(|e| format!("DPM: {e}"))?;
    data::set_format(&wda, ep, 16, 8192)
        .await
        .map_err(|e| format!("WDA: {e}"))?;
    netlink::Netlink::new()
        .and_then(|n| n.set_up(IPA, None))
        .map_err(|e| format!("IPA: {e}"))?;
    eprintln!("IMS: DPM and QMAP v5 ready");
    let (send, recv) = async_channel::unbounded();
    let serve = ims::run(cfg, IPA.into(), ep, move |s| {
        let _ = send.try_send(s);
    });
    let policy = async {
        while let Ok(state) = recv.recv().await {
            eprintln!("IMS state {}", state.as_str());
            if state == ims::Registration::Off {
                continue;
            }
            let prefer = (network::VOICE_CENTRIC, network::VOICE_PS_PREFERRED);
            if matches!(network::voice_preference(&nas).await,Ok((Some(u),Some(v))) if (u,v)==prefer)
            {
                continue;
            }
            if let Err(e) = network::set_voice_preference(&nas, prefer.0, prefer.1).await {
                eprintln!("temporary NAS preference: {e}");
            }
        }
    };
    futures_lite::future::or(serve, policy).await;
    Err("IMS loop ended".into())
}

fn main() {
    if let Err(e) = async_io::block_on(start()) {
        eprintln!("IMS startup: {e}");
        std::process::exit(1);
    }
}
