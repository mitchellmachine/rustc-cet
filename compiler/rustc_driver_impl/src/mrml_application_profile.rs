use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};

use rustc_middle::ty::TyCtxt;
use serde_json::json;
use sha2::{Digest, Sha256};

pub(crate) struct Profile {
    artifact: PathBuf,
    report: PathBuf,
    target: String,
}

impl Profile {
    pub(crate) fn parse(args: &[String]) -> Result<Self, String> {
        // Accept only inputs for which the pilot can describe the compilation boundaries.
        let mut options = crate::getopts::Options::new();
        for option in ["edition", "crate-name", "crate-type", "emit", "target"] {
            options.optopt("", option, "", "VALUE");
        }
        options.optopt("o", "", "", "FILE");
        options.optmulti("Z", "", "", "FLAG");
        let requested = options.parse(args).map_err(|error| {
            format!("unsupported MRML application profile command line: {error}")
        })?;

        if requested.free.len() != 1
            || requested.free[0] == "-"
            || requested.opt_str("edition").as_deref() != Some("2024")
            || requested.opt_str("crate-type").as_deref() != Some("bin")
            || !matches!(requested.opt_str("emit").as_deref(), None | Some("link"))
            || requested.opt_strs("Z") != ["mrml-application-profile"]
        {
            return Err(
                "the MRML application profile requires one source file, Rust 2024, and a linked binary"
                    .into(),
            );
        }

        let target = requested.opt_str("target").filter(|target| {
            matches!(target.as_str(), "x86_64-unknown-linux-gnu" | "x86_64-pc-windows-gnullvm")
        });
        let target =
            target.ok_or("the MRML application profile requires an explicit supported target")?;
        let artifact = requested
            .opt_str("o")
            .filter(|path| path != "-" && !path.is_empty())
            .map(PathBuf::from)
            .ok_or("the MRML application profile requires a file output specified with -o")?;

        let mut report = artifact.as_os_str().to_owned();
        report.push(".mrml-profile.json");
        let report = PathBuf::from(report);
        for output in [&artifact, &report] {
            match fs::symlink_metadata(output) {
                Ok(_) => {
                    return Err(format!(
                        "the MRML application profile output already exists: {}",
                        output.display()
                    ));
                }
                Err(error) if error.kind() == io::ErrorKind::NotFound => {}
                Err(error) => {
                    return Err(format!(
                        "cannot check profile output {}: {error}",
                        output.display()
                    ));
                }
            }
        }
        Ok(Self { artifact, report, target })
    }

    pub(crate) fn check_features(&self, tcx: TyCtxt<'_>) {
        let features = tcx.features();
        if !features.enabled_lang_features().is_empty()
            || !features.enabled_lib_features().is_empty()
        {
            tcx.dcx()
                .fatal("unstable crate features are unsupported in the MRML application profile");
        }
    }

    pub(crate) fn write_report(&self) -> io::Result<()> {
        let report = json!({
            "format": 1,
            "profile": "mrml-application-v1",
            "compiler_commit": option_env!("CFG_VER_HASH"),
            "target": self.target,
            "artifact_sha256": sha256(&self.artifact)?,
            "application_unsafe_code": "forbidden",
            "application_native_unsafe_ffi": "forbidden",
            "dependency_scope": "compiler-sysroot-only",
            "versioned_service_imports": null,
        });
        let mut file = OpenOptions::new().write(true).create_new(true).open(&self.report)?;
        let result = (|| {
            serde_json::to_writer(&mut file, &report)?;
            file.write_all(b"\n")?;
            file.sync_all()
        })();
        if result.is_err() {
            drop(file);
            let _ = fs::remove_file(&self.report);
        }
        result
    }
}

fn sha256(path: &Path) -> io::Result<String> {
    let file = File::open(path)?;
    if !file.metadata()?.is_file() {
        return Err(io::Error::new(io::ErrorKind::InvalidInput, "output is not a regular file"));
    }
    let mut reader = io::BufReader::new(file);
    let mut hash = Sha256::new();
    let mut bytes = [0; 64 * 1024];
    loop {
        let count = reader.read(&mut bytes)?;
        if count == 0 {
            break;
        }
        hash.update(&bytes[..count]);
    }
    Ok(format!("{:x}", hash.finalize()))
}
