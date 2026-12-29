use sevenz_rust::{Password, SevenZReader};
use std::io::{BufWriter, Seek, SeekFrom};
use std::{
    ffi::{c_char, CStr, CString},
    fs::{self, File},
    io::{Read, Write},
    path::PathBuf,
};
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
type Emit = extern "C" fn(usize, *const c_char, u64, bool, *const u8, usize) -> bool;
struct Stream {
    ctx: usize,
    emit: Emit,
    total: u64,
    count: usize,
    buf: Vec<u8>,
}
impl Stream {
    fn read(&mut self, name: &str, size: u64, dir: bool, r: &mut dyn Read) -> Result<()> {
        self.count += 1;
        if self.count > 500000 || size > (1u64 << 36) - self.total || dir && size != 0 {
            return Err("limit".into());
        }
        self.total += size;
        let name = CString::new(name)?;
        if !(self.emit)(self.ctx, name.as_ptr(), size, dir, std::ptr::null(), 0) {
            return Err("entry".into());
        }
        let mut left = size;
        loop {
            let n = r.read(&mut self.buf)?;
            if n == 0 {
                break;
            }
            if n as u64 > left
                || !(self.emit)(self.ctx, std::ptr::null(), 0, false, self.buf.as_ptr(), n)
            {
                return Err("write".into());
            }
            left -= n as u64;
        }
        if left != 0 {
            return Err("short".into());
        }
        Ok(())
    }
}
fn decode(path: &str, pw: &str, seven: bool, mode: i32, s: &mut Stream) -> Result<i32> {
    if seven {
        let file = File::open(path)?;
        let len = file.metadata()?.len();
        let source = std::io::BufReader::with_capacity(128 * 1024, file);
        let mut z = match SevenZReader::new(source, len, Password::from(pw)) {
            Ok(z) => z,
            Err(sevenz_rust::Error::PasswordRequired) => return Ok(2),
            Err(e) => return Err(e.into()),
        };
        if pw.is_empty() {
            let locked = z
                .archive()
                .folders
                .iter()
                .flat_map(|f| &f.coders)
                .any(|c| c.decompression_method_id() == [6, 241, 7, 1]);
            if locked {
                return Ok(2);
            }
            // Decode COPY and LZMA streams here so folder CRCs are always checked.
            // Leave other unencrypted codecs and filter chains to libarchive.
            use sevenz_rust::SevenZMethod as M;
            if z.archive().folders.iter().flat_map(|f| &f.coders).any(|c| {
                ![M::ID_COPY, M::ID_LZMA, M::ID_LZMA2].contains(&c.decompression_method_id())
            }) {
                return Ok(0);
            }
            if mode == 0 {
                for e in &z.archive().files {
                    if e.size > (1u64 << 36) - s.total || s.count >= 500000 {
                        return Err("limit".into());
                    }
                    s.count += 1;
                    s.total += e.size;
                    let name = CString::new(e.name.as_str())?;
                    if !(s.emit)(
                        s.ctx,
                        name.as_ptr(),
                        e.size,
                        e.is_directory,
                        std::ptr::null(),
                        0,
                    ) {
                        return Err("entry".into());
                    }
                }
                return Ok(1);
            }
        }
        z.for_each_entries(|e, r| {
            if e.is_anti_item
                || e.windows_attributes & 0x400 != 0
                || (e.windows_attributes >> 16) & 0xf000 == 0xa000
            {
                return Err(sevenz_rust::Error::other("unsupported entry"));
            }
            s.read(&e.name, e.size, e.is_directory, r)
                .map_err(|_| sevenz_rust::Error::other("read failed"))?;
            Ok(true)
        })?;
    } else {
        let mut z = zip::ZipArchive::new(File::open(path)?)?;
        if z.len() > 500000 {
            return Err("limit".into());
        }
        for i in 0..z.len() {
            let mut f = z.by_index_decrypt(i, pw.as_bytes())?;
            if f.is_symlink() {
                return Err("link".into());
            }
            let name = f.name()?.into_owned();
            s.read(&name, f.size(), f.is_dir(), &mut f)?;
        }
    }
    Ok(1)
}
// Return 0 for system reader, 1 for complete, 2 for password, -1 for error.
#[no_mangle]
pub unsafe extern "C" fn heme_decode(
    path: *const c_char,
    pass: *const c_char,
    seven: bool,
    mode: i32,
    ctx: usize,
    emit: Emit,
) -> i32 {
    std::panic::catch_unwind(|| -> Result<i32> {
        decode(
            CStr::from_ptr(path).to_str()?,
            CStr::from_ptr(pass).to_str()?,
            seven,
            mode,
            &mut Stream {
                ctx,
                emit,
                total: 0,
                count: 0,
                buf: vec![0; 131072],
            },
        )
    })
    .ok()
    .and_then(|x| x.ok())
    .unwrap_or(-1)
}
use sevenz_rust::{lzma::LZMA2Options, AesEncoderOptions, SevenZArchiveEntry, SevenZWriter};

// Only store a large member if three independent samples all resist compression.
// Sampled bytes are read again by the normal stream and covered by its CRC.
fn prefer_copy(file: &mut File, size: u64) -> Result<bool> {
    const N: usize = 128 * 1024;
    if size < 2 * 1024 * 1024 {
        return Ok(false);
    }
    let mut sample = vec![0; N];
    let last = size - N as u64;
    let mut store = true;
    for offset in [0, last / 2, last] {
        file.seek(SeekFrom::Start(offset))?;
        file.read_exact(&mut sample)?;
        let mut trial = flate2::write::DeflateEncoder::new(Vec::new(), flate2::Compression::fast());
        trial.write_all(&sample)?;
        if trial.finish()?.len() < N * 99 / 100 {
            store = false;
            break;
        }
    }
    file.rewind()?;
    Ok(store)
}

type SevenWriter = SevenZWriter<BufWriter<File>>;
fn configure(z: &mut SevenWriter, pw: &str, store: bool) {
    // Generate independent AES parameters for each stream and the header.
    let mut methods = Vec::new();
    if !pw.is_empty() {
        let mut aes = AesEncoderOptions::new(pw.into());
        // Explicit 7Z password work factor. Never lower it for performance tests.
        aes.num_cycles_power = 19;
        methods.push(aes.into());
    }
    if store {
        methods.push(sevenz_rust::SevenZMethod::COPY.into());
    } else {
        methods.push(LZMA2Options::with_preset(0).into());
    }
    z.set_content_methods(methods);
    z.set_encrypt_header(!pw.is_empty());
}

fn seven_entry(path: &std::path::Path, name: &str) -> SevenZArchiveEntry {
    let mut entry = SevenZArchiveEntry::from_path(path, name.to_owned());
    // libarchive needs the Unix directory execute bits to traverse extracted folders.
    entry.has_windows_attributes = true;
    entry.windows_attributes = if entry.is_directory {
        (0o40755 << 16) | 0x8010
    } else {
        (0o100644 << 16) | 0x8020
    };
    entry
}

enum Writer {
    Zip(zip::ZipWriter<File>),
    Seven(SevenWriter),
}

fn pack(paths: Vec<PathBuf>, dest: &str, pw: &str, seven: bool) -> Result<()> {
    let file = File::create_new(dest)?;
    let mut writer = if seven {
        Writer::Seven(SevenZWriter::new(BufWriter::with_capacity(
            256 * 1024,
            file,
        ))?)
    } else {
        Writer::Zip(zip::ZipWriter::new(file))
    };
    let mut total = 0u64;
    let mut count = 0;
    let mut stack: Vec<_> = paths
        .into_iter()
        .map(|p| {
            let root = p.parent().unwrap().to_owned();
            (p, root)
        })
        .collect();
    while let Some((path, base)) = stack.pop() {
        count += 1;
        let meta = fs::symlink_metadata(&path)?;
        let name = path.strip_prefix(&base)?.to_str().ok_or("path")?;
        if count > 500000
            || name
                .chars()
                .any(|c| c.is_control() || c == '\\' || c == ':')
        {
            return Err("limit".into());
        }
        let opts = zip::write::SimpleFileOptions::default();
        if meta.is_dir() {
            match &mut writer {
                Writer::Zip(z) => {
                    z.add_directory(name, opts)?;
                }
                Writer::Seven(z) => {
                    let entry = seven_entry(&path, name);
                    z.push_archive_entry::<File>(entry, None)?;
                }
            }
            for e in fs::read_dir(path)? {
                stack.push((e?.path(), base.clone()))
            }
        } else if meta.is_file() && meta.len() <= (1u64 << 36) - total {
            total += meta.len();
            let mut f = File::options()
                .read(true)
                .custom_flags(libc::O_NOFOLLOW)
                .open(&path)?;
            let store = seven && prefer_copy(&mut f, meta.len())?;
            let mut input = f.take(meta.len() + 1);
            let written = match &mut writer {
                Writer::Zip(z) => {
                    z.start_file(
                        name,
                        opts.large_file(meta.len() >= 0xf0000000)
                            .with_aes_encryption(zip::AesMode::Aes256, pw),
                    )?;
                    std::io::copy(&mut input, z)?
                }
                Writer::Seven(z) => {
                    configure(z, pw, store);
                    let entry = seven_entry(&path, name);
                    z.push_archive_entry(entry, if meta.len() == 0 { None } else { Some(input) })?
                        .size
                }
            };
            if written != meta.len() {
                return Err("changed".into());
            }
        } else {
            return Err("unsupported".into());
        }
    }
    match writer {
        Writer::Zip(z) => z.finish()?.flush()?,
        Writer::Seven(mut z) => {
            configure(&mut z, pw, false);
            z.finish()?.flush()?;
            if !pw.is_empty() && SevenZReader::open(dest, Password::empty()).is_ok() {
                return Err("archive header was not protected".into());
            }
        }
    }
    Ok(())
}
use std::os::unix::fs::OpenOptionsExt;
#[no_mangle]
pub unsafe extern "C" fn heme_pack(
    paths: *const *const c_char,
    n: usize,
    out: *const c_char,
    pass: *const c_char,
    seven: bool,
) -> bool {
    std::panic::catch_unwind(|| -> Result<()> {
        let mut files = Vec::new();
        for p in std::slice::from_raw_parts(paths, n) {
            files.push(PathBuf::from(CStr::from_ptr(*p).to_str()?))
        }
        pack(
            files,
            CStr::from_ptr(out).to_str()?,
            CStr::from_ptr(pass).to_str()?,
            seven,
        )
    })
    .is_ok_and(|r| r.is_ok())
}
