// SPDX-License-Identifier: MIT
//! libcamera owns media links, format negotiation, requests and buffers.
//! Sensor and lens subdevices supply the controls missing from simple/RAW.
use crate::{
    camera::{Bayer, Camera},
    media::Graph,
    v4l2::{self, cid},
};
use std::{
    ffi::{CString, c_void},
    fs::File,
    io,
    os::fd::{AsRawFd, FromRawFd, OwnedFd, RawFd},
    sync::Arc,
};

unsafe extern "C" {
    fn xc_open(
        model: *const libc::c_char,
        width: u32,
        height: u32,
        bayer: u32,
        buffers: u32,
        out: *mut *mut c_void,
        stride: *mut u32,
    ) -> i32;
    fn xc_start(c: *mut c_void) -> i32;
    fn xc_stop(c: *mut c_void) -> i32;
    fn xc_buffer(c: *mut c_void, index: u32, len: *mut u32) -> i32;
    fn xc_frame(c: *mut c_void, latest: i32, seq: *mut u32) -> i32;
    fn xc_close(c: *mut c_void);
}
fn checked(rc: i32) -> io::Result<i32> {
    if rc < 0 {
        Err(io::Error::from_raw_os_error(-rc))
    } else {
        Ok(rc)
    }
}
struct Handle(*mut c_void);
impl Drop for Handle {
    fn drop(&mut self) {
        unsafe { xc_close(self.0) }
    }
}

/// One mmap'd capture buffer (plus its exported DMA-BUF fd when supported).
struct Mapping {
    data: *mut u8,
    length: usize,
    dmabuf: Option<OwnedFd>,
}

impl Drop for Mapping {
    fn drop(&mut self) {
        // SAFETY: mapped by `Device::open` with this length.
        unsafe { libc::munmap(self.data.cast(), self.length) };
    }
}

/// A frame the driver handed over; it goes back with the next `frame`.
pub struct Frame<'a> {
    pub sequence: u32,
    pub(crate) lens: Option<&'a File>,
    pub index: usize,
    pub data: &'a [u8],
    pub stride: usize,
}

impl Frame<'_> {
    // The buffer remains dequeued while the independent lens moves.
    pub fn focus(&self, position: u32) -> io::Result<()> {
        let lens = self
            .lens
            .ok_or_else(|| io::Error::other("DW9841 unavailable"))?;
        v4l2::set(lens, cid::FOCUS_ABSOLUTE, position as i32)
    }
}

pub struct Device {
    pub camera: Arc<Camera>,
    sensor: File,
    lens: Option<File>,
    capture: Handle,
    buffers: Vec<Mapping>,
    stride: usize,
}
// SAFETY: single owner, transfer only when there are no borrowed frames.
// The completion callback only touches the synchronized queue in capture.cpp.
unsafe impl Send for Device {}
impl Device {
    pub fn open(camera: Arc<Camera>, _gpu_dmabuf: bool) -> io::Result<Self> {
        if !matches!(
            camera.id.as_str(),
            "imx888" | "imx650" | "imx563" | "imx663"
        ) {
            return Err(io::Error::other("unsupported sensor"));
        }
        let graph = Graph::open(&camera.media)?;
        let sensor = graph.node(&camera.entity)?;
        let lens = camera
            .lens
            .as_ref()
            .map(|l| graph.node(&l.entity))
            .transpose()?;
        let bayer = match camera.bayer {
            Bayer::Bggr => 0,
            Bayer::Gbrg => 1,
            Bayer::Grbg => 2,
            Bayer::Rggb => 3,
        };
        let model = CString::new(camera.id.as_str())?;
        let mut ptr = std::ptr::null_mut();
        let mut stride = 0;
        // SAFETY: xc_open copies the model, and transfers ownership only on success.
        let n = checked(unsafe {
            xc_open(
                model.as_ptr(),
                camera.width,
                camera.height,
                bayer,
                if camera.id == "imx650" { 6 } else { 4 },
                &mut ptr,
                &mut stride,
            )
        })?;
        let capture = Handle(ptr);
        let mut buffers = Vec::new();
        for i in 0..n {
            let mut len = 0;
            let fd = checked(unsafe { xc_buffer(ptr, i as u32, &mut len) })?;
            if u64::from(len) < u64::from(stride) * u64::from(camera.height) {
                return Err(io::Error::other("short raw plane"));
            }
            // SAFETY: allocator retains the original, the duplicate backs our mapping.
            let copy = unsafe { libc::fcntl(fd, libc::F_DUPFD_CLOEXEC, 3) };
            if copy < 0 {
                return Err(io::Error::last_os_error());
            }
            let dmabuf = Some(unsafe { OwnedFd::from_raw_fd(copy) });
            let length = len as usize;
            let data = unsafe {
                libc::mmap(
                    std::ptr::null_mut(),
                    length,
                    libc::PROT_READ,
                    libc::MAP_SHARED,
                    copy,
                    0,
                )
            };
            if data == libc::MAP_FAILED {
                return Err(io::Error::last_os_error());
            }
            buffers.push(Mapping {
                data: data.cast(),
                length,
                dmabuf,
            });
        }
        let device = Self {
            camera,
            sensor,
            lens,
            capture,
            buffers,
            stride: stride as usize,
        };
        if device.camera.id != "imx650" {
            device.stream_on()?;
        }
        Ok(device)
    }
    pub(crate) fn stream_on(&self) -> io::Result<()> {
        checked(unsafe { xc_start(self.capture.0) }).map(drop)
    }
    pub(crate) fn pause_preview(&mut self) -> io::Result<()> {
        checked(unsafe { xc_stop(self.capture.0) }).map(drop)
    }
    pub(crate) fn restart_preview(&mut self) -> io::Result<()> {
        self.stream_on()
    }
    pub fn frame(&mut self) -> io::Result<Frame<'_>> {
        self.dequeue(false)
    }
    pub fn latest_frame(&mut self) -> io::Result<Frame<'_>> {
        self.dequeue(true)
    }
    fn dequeue(&mut self, latest: bool) -> io::Result<Frame<'_>> {
        let mut sequence = 0;
        let index =
            checked(unsafe { xc_frame(self.capture.0, latest.into(), &mut sequence) })? as usize;
        let buf = self
            .buffers
            .get(index)
            .ok_or_else(|| io::Error::other("bad request index"))?;
        // SAFETY: request held until next exclusive borrow. Length checked in open.
        let data = unsafe {
            std::slice::from_raw_parts(buf.data, self.stride * self.camera.height as usize)
        };
        Ok(Frame {
            sequence,
            index,
            lens: self.lens.as_ref(),
            data,
            stride: self.stride,
        })
    }
    pub fn stride(&self) -> usize {
        self.stride
    }

    /// Exported DMA-BUF fds and byte lengths for each capture buffer.
    pub fn dmabufs(&self) -> Vec<Option<(RawFd, usize)>> {
        self.buffers
            .iter()
            .map(|buf| buf.dmabuf.as_ref().map(|fd| (fd.as_raw_fd(), buf.length)))
            .collect()
    }

    /// Byte length of the largest capture buffer.
    pub fn max_frame_bytes(&self) -> usize {
        self.buffers.iter().map(|buf| buf.length).max().unwrap_or(0)
    }

    /// Sets the exposure in lines and the analogue gain, when its codes are
    /// known; the sensor takes them a few frames later.
    pub fn expose(&self, lines: u32, gain: f32) -> io::Result<()> {
        v4l2::set(&self.sensor, cid::EXPOSURE, lines as i32)?;
        match self.camera.gain_code(gain) {
            Some(code) => v4l2::set(&self.sensor, cid::ANALOGUE_GAIN, code as i32),
            None => Ok(()),
        }
    }

    /// Set the calibrated native IMX650 focal length, in hundredths of a millimetre.
    pub fn focal_length(&self, native: i32) -> io::Result<()> {
        if self.camera.id != "imx650" || !(1022..=1450).contains(&native) {
            return Err(io::Error::other("invalid zoom request"));
        }
        let lens = self
            .lens
            .as_ref()
            .ok_or_else(|| io::Error::other("DW9841 missing"))?;
        v4l2::set(lens, 0x009a_090d, native) // V4L2_CID_ZOOM_ABSOLUTE
    }

    pub fn focus_ready(&mut self) -> io::Result<bool> {
        if !crate::camera::xperia() || self.camera.id != "imx650" {
            return Ok(true);
        }
        let Some(lens) = &self.lens else {
            return Ok(true);
        };
        match v4l2::value(lens, 0x009a_091e)? {
            // V4L2_CID_AUTO_FOCUS_STATUS
            2 => Ok(true),
            1 => Ok(false),
            _ => Err(io::Error::other("DW9841 focus position not confirmed")),
        }
    }

    /// Submit a focus goal. IMX650 continues dequeuing during movement.
    pub fn focus(&self, position: u32) -> io::Result<()> {
        match &self.lens {
            Some(lens) => v4l2::set(lens, cid::FOCUS_ABSOLUTE, position as i32),
            None => Ok(()),
        }
    }
}
