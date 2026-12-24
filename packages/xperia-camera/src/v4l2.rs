//! Sensor and lens controls and read-only subdevice discovery.
use std::fs::{File, OpenOptions};
use std::io;
use std::os::fd::AsRawFd;
use std::path::Path;

pub const fn iowr(kind: u8, nr: u8, size: usize) -> libc::c_ulong {
    (3 << 30)
        | ((size as libc::c_ulong) << 16)
        | ((kind as libc::c_ulong) << 8)
        | nr as libc::c_ulong
}

pub fn ioctl<T>(file: &File, request: libc::c_ulong, arg: &mut T) -> io::Result<()> {
    loop {
        // SAFETY: `arg` is the request's argument struct, laid out as the
        // kernel's, and lives across the call.
        let result = unsafe { libc::ioctl(file.as_raw_fd(), request, arg as *mut T) };
        if result >= 0 {
            return Ok(());
        }
        let error = io::Error::last_os_error();
        if error.kind() != io::ErrorKind::Interrupted {
            return Err(error);
        }
    }
}

pub fn open(path: &Path) -> io::Result<File> {
    OpenOptions::new()
        .read(true)
        .write(true)
        .open(path)
        .map_err(|error| io::Error::new(error.kind(), format!("{}: {error}", path.display())))
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct MbusFormat {
    pub width: u32,
    pub height: u32,
    pub code: u32,
    pub field: u32,
    pub colorspace: u32,
    pub ycbcr_enc: u16,
    pub quantization: u16,
    pub xfer_func: u16,
    pub flags: u16,
    pub reserved: [u16; 10],
}

#[repr(C)]
#[derive(Default)]
struct SubdevFormat {
    which: u32,
    pad: u32,
    format: MbusFormat,
    stream: u32,
    reserved: [u32; 7],
}

const VIDIOC_SUBDEV_G_FMT: libc::c_ulong = iowr(b'V', 4, size_of::<SubdevFormat>());
const SUBDEV_FORMAT_ACTIVE: u32 = 1;

/// The active format on `pad` of a subdevice.
pub fn subdev_format(subdev: &File, pad: u32) -> io::Result<MbusFormat> {
    let mut format = SubdevFormat {
        which: SUBDEV_FORMAT_ACTIVE,
        pad,
        ..Default::default()
    };
    ioctl(subdev, VIDIOC_SUBDEV_G_FMT, &mut format)?;
    Ok(format.format)
}

/// Control IDs.
pub mod cid {
    pub const EXPOSURE: u32 = 0x0098_0911;
    pub const FOCUS_ABSOLUTE: u32 = 0x009a_090a;
    pub const CAMERA_ORIENTATION: u32 = 0x009a_0922;
    pub const CAMERA_SENSOR_ROTATION: u32 = 0x009a_0923;
    pub const HBLANK: u32 = 0x009e_0902;
    pub const ANALOGUE_GAIN: u32 = 0x009e_0903;
    pub const PIXEL_RATE: u32 = 0x009f_0902;
}

#[repr(C)]
struct QueryExtCtrl {
    id: u32,
    kind: u32,
    name: [u8; 32],
    minimum: i64,
    maximum: i64,
    step: u64,
    default_value: i64,
    flags: u32,
    elem_size: u32,
    elems: u32,
    nr_of_dims: u32,
    dims: [u32; 4],
    reserved: [u32; 32],
}

#[repr(C, packed)]
struct ExtControl {
    id: u32,
    size: u32,
    reserved2: u32,
    value: [u8; 8],
}

#[repr(C)]
struct ExtControls {
    which: u32,
    count: u32,
    error_idx: u32,
    request_fd: i32,
    reserved: u32,
    controls: *mut ExtControl,
}

#[repr(C)]
struct Control {
    id: u32,
    value: i32,
}

const VIDIOC_S_CTRL: libc::c_ulong = iowr(b'V', 28, size_of::<Control>());
const VIDIOC_G_EXT_CTRLS: libc::c_ulong = iowr(b'V', 71, size_of::<ExtControls>());
const VIDIOC_QUERY_EXT_CTRL: libc::c_ulong = iowr(b'V', 103, size_of::<QueryExtCtrl>());
const CTRL_TYPE_INTEGER64: u32 = 5;
const CTRL_WHICH_CUR_VAL: u32 = 0;

/// What values a control takes.
#[derive(Clone, Copy, Debug)]
pub struct Range {
    pub min: i64,
    pub max: i64,
    pub step: i64,
}

fn query(file: &File, id: u32) -> io::Result<QueryExtCtrl> {
    // SAFETY: all-zero is a valid QueryExtCtrl.
    let mut query: QueryExtCtrl = unsafe { std::mem::zeroed() };
    query.id = id;
    ioctl(file, VIDIOC_QUERY_EXT_CTRL, &mut query)?;
    Ok(query)
}

/// The range of control `id`; an error if the device has no such control.
pub fn range(file: &File, id: u32) -> io::Result<Range> {
    let query = query(file, id)?;
    Ok(Range {
        min: query.minimum,
        max: query.maximum,
        step: query.step.max(1) as i64,
    })
}

/// The current value of control `id`.
pub fn value(file: &File, id: u32) -> io::Result<i64> {
    let wide = query(file, id)?.kind == CTRL_TYPE_INTEGER64;
    let mut control = ExtControl {
        id,
        size: 0,
        reserved2: 0,
        value: [0; 8],
    };
    let mut controls = ExtControls {
        which: CTRL_WHICH_CUR_VAL,
        count: 1,
        error_idx: 0,
        request_fd: 0,
        reserved: 0,
        controls: &mut control,
    };
    ioctl(file, VIDIOC_G_EXT_CTRLS, &mut controls)?;
    let bytes = control.value;
    Ok(if wide {
        i64::from_le_bytes(bytes)
    } else {
        i32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]]) as i64
    })
}

pub fn set(file: &File, id: u32, value: i32) -> io::Result<()> {
    let mut control = Control { id, value };
    ioctl(file, VIDIOC_S_CTRL, &mut control)
}

const _: () = assert!(size_of::<SubdevFormat>() == 88);
const _: () = assert!(size_of::<QueryExtCtrl>() == 232);
const _: () = assert!(size_of::<ExtControl>() == 20);
const _: () = assert!(size_of::<ExtControls>() == 32);
