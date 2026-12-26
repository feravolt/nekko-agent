fn main() {
    println!("cargo:rerun-if-env-changed=NEKKO_SETUP_VERSION");
    println!("cargo:rerun-if-changed=windows/nekko-setup.rc");
    println!("cargo:rerun-if-changed=windows/nekko-setup.manifest");
    println!("cargo:rerun-if-changed=../../apps/desktop/build/feravolt.ico");
    #[cfg(windows)]
    {
        let version = std::env::var("NEKKO_SETUP_VERSION").unwrap_or_else(|_| env!("CARGO_PKG_VERSION").to_owned());
        assert!(version.split('.').count() == 3 && version.split('.').all(|n| n.parse::<u16>().is_ok()));
        println!("cargo:rustc-env=NEKKO_SETUP_VERSION={version}");
        let mut parts: Vec<u32> = version.split(['.', '-', '+']).filter_map(|p| p.parse().ok()).take(3).collect();
        parts.resize(4, 0);
        let numeric = format!("SETUP_VERSION={}", parts.iter().map(u32::to_string).collect::<Vec<_>>().join(","));
        let text = format!("SETUP_VERSION_STR=\"{version}\"");
        embed_resource::compile("windows/nekko-setup.rc", [numeric.as_str(), text.as_str()])
            .manifest_required()
            .expect("embedding the setup icon and manifest");
    }
}
