fn main() {
    sevenz_rust::compress_to_path_encrypted("sample.txt", "locked.7z", "demo-pass".into()).unwrap();
    let mut z = sevenz_rust::SevenZWriter::create(std::path::Path::new("visible.7z")).unwrap();
    z.set_encrypt_header(false);
    z.set_content_methods(vec![
        sevenz_rust::AesEncoderOptions::new("demo-pass".into()).into(),
        sevenz_rust::SevenZMethod::LZMA2.into(),
    ]);
    let path = std::path::Path::new("sample.txt");
    z.push_archive_entry(
        sevenz_rust::SevenZArchiveEntry::from_path(path, "sample.txt".to_owned()),
        Some(std::fs::File::open(path).unwrap()),
    )
    .unwrap();
    z.finish().unwrap();
}
