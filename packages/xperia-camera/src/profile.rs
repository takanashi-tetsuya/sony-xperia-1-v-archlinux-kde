//! Device-specific calibration embedded at build time.
use serde::Deserialize;

use crate::camera::{Ccm, Colour, LocusPoint, Role, SHADING_NODES, Shading};

#[derive(Debug, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SensorProfile {
    /// The black level, in 10-bit codes.
    pub black: Option<f32>,
    /// A raw sample at or over this is clipped.
    pub white: Option<f32>,
    pub analogue_gain: Option<GainModel>,
    /// The most analogue gain auto exposure uses.
    pub max_gain: Option<f32>,
}

/// gain = (m0 x code + c0) / (m1 x code + c1), as SMIA sensors describe it:
/// a linear code has m1 = 0, a Sony one m0 = 0.
#[derive(Clone, Copy, Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct GainModel {
    pub m0: f32,
    pub c0: f32,
    pub m1: f32,
    pub c1: f32,
}

#[derive(Debug, Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Calibration {
    pub role: Option<Role>,
    /// The zoom at which the main camera shows what this one does: 0.6 for
    /// an ultrawide that sees as far around as the main camera at 0.6x.
    pub zoom: Option<f32>,
    /// Overrides the kernel's `camera_sensor_rotation` (counter-clockwise
    /// correction, as the kernel states it) where the device tree is wrong.
    pub rotation: Option<u32>,
    pub focus: Option<Focus>,
    #[serde(default)]
    pub locus: Vec<LocusPoint>,
    #[serde(default)]
    pub ccm: Vec<Ccm>,
    #[serde(default)]
    pub shading: Vec<ShadingMap>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Focus {
    /// The lens positions the focus sweep covers.
    pub travel: [u32; 2],
    /// Where the lens starts, before the first sweep ends.
    pub start: Option<u32>,
}

/// Lens shading gains under a light of `ct` kelvin, row by row over the
/// grid, corner to corner over the sensor.
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ShadingMap {
    pub ct: f32,
    pub red: Vec<f32>,
    pub green: Vec<f32>,
    pub blue: Vec<f32>,
}

// All four PDX234 controls report Q8 analogue codes from 256 to 2048.
// Keep the previous ISP black/clip defaults. This is not a color profile.
pub fn sensor(model: &str) -> Result<Option<SensorProfile>, String> {
    if !matches!(model, "imx563" | "imx888" | "imx650" | "imx663") {
        return Ok(None);
    }
    Ok(Some(SensorProfile {
        analogue_gain: Some(GainModel {
            m0: 1.,
            c0: 0.,
            m1: 0.,
            c1: 256.,
        }),
        max_gain: Some(8.),
        ..SensorProfile::default()
    }))
}

pub fn calibration(id: &str) -> Result<Option<Calibration>, String> {
    let data = match id {
        "imx563" => include_str!("../calibration/imx563.toml"),
        "imx650" => include_str!("../calibration/imx650.toml"),
        "imx663" => include_str!("../calibration/imx663.toml"),
        "imx888" => include_str!("../calibration/imx888.toml"),
        _ => return Ok(None),
    };
    toml::from_str(data).map(Some).map_err(|e| e.to_string())
}

impl Calibration {
    /// Its colour, checked: every list warm to cool, every map the grid's size.
    pub fn colour(&self) -> Result<Colour, String> {
        let warm_to_cool = |cts: &mut dyn Iterator<Item = f32>| {
            let cts: Vec<f32> = cts.collect();
            cts.windows(2).all(|pair| pair[0] < pair[1])
        };
        if !warm_to_cool(&mut self.locus.iter().map(|point| point.ct))
            || !warm_to_cool(&mut self.ccm.iter().map(|ccm| ccm.ct))
            || !warm_to_cool(&mut self.shading.iter().map(|map| map.ct))
        {
            return Err("locus, ccm and shading go warm to cool".into());
        }
        if self.locus.len() == 1 {
            return Err("a locus needs two points or none".into());
        }
        let mut shading = Vec::with_capacity(self.shading.len());
        for map in &self.shading {
            let channel = |values: &[f32]| -> Result<[f32; SHADING_NODES], String> {
                values.try_into().map_err(|_| {
                    format!(
                        "shading at {} K: {} gains, not {SHADING_NODES}",
                        map.ct,
                        values.len()
                    )
                })
            };
            shading.push(Shading {
                ct: map.ct,
                gains: [
                    channel(&map.red)?,
                    channel(&map.green)?,
                    channel(&map.blue)?,
                ],
            });
        }
        let untuned = Colour::untuned();
        Ok(Colour {
            locus: self.locus.clone(),
            ccms: if self.ccm.is_empty() {
                untuned.ccms
            } else {
                self.ccm.clone()
            },
            shading,
        })
    }

    pub fn has_colour(&self) -> bool {
        !self.locus.is_empty() || !self.ccm.is_empty() || !self.shading.is_empty()
    }
}

#[cfg(test)]
mod tests {
    use super::{Calibration, calibration};

    #[test]
    fn sensor_gain_limits() {
        for id in ["imx563", "imx650", "imx663", "imx888"] {
            let profile = super::sensor(id).unwrap().unwrap();
            let model = profile.analogue_gain.unwrap();
            assert_eq!(model.c1, 256.);
            assert_eq!(profile.max_gain, Some(8.));
        }
        assert!(super::sensor("unknown").unwrap().is_none());
    }

    #[test]
    fn xperia_profiles() {
        for id in ["imx563", "imx650", "imx663", "imx888"] {
            calibration(id).unwrap().unwrap().colour().unwrap();
        }
        assert!(calibration("unknown").unwrap().is_none());
    }

    #[test]
    fn short_shading_is_refused() {
        let calibration: Calibration =
            toml::from_str("[[shading]]\nct = 5000\nred = [1.0]\ngreen = [1.0]\nblue = [1.0]\n")
                .unwrap();
        assert!(calibration.colour().is_err());
    }
}
