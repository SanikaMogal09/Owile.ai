//! A loopback-only API and object store. No real accounts or local sessions.
use super::*;
use serde_json::json;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpListener;

#[test]
fn reject_unverified_completion() {
    assert!(verify_completion(&json!({"upload_status":"uploaded","verified_size":7}), 8).is_err());
    assert!(verify_completion(&json!({"verified_size":8}), 8).is_err());
}

#[test]
fn resume_across_process_state_after_second_part_fails() {
    let id = uuid::Uuid::new_v4().to_string();
    let path = std::env::temp_dir().join(&id);
    fs::create_dir(&path).unwrap();
    let track = json!({"sample_rate":16000,"channels":1,"format":"pcm16le"});
    let meta = json!({"id":id,"started_at":1,"ended_at":2,"status":"completed","paused_ms":0,
                      "sys_is_loopback":true,"sys":track,"mic":track});
    fs::write(path.join("meta.json"), meta.to_string()).unwrap();
    fs::write(path.join("key"), [0u8; 32]).unwrap();
    fs::write(path.join("sys.bin"), [1; 32]).unwrap();
    fs::write(path.join("mic.bin"), vec![2; PART_SIZE as usize + 17]).unwrap();
    fs::write(path.join("DONE"), []).unwrap();

    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let api = format!("http://{}", listener.local_addr().unwrap());
    let base = api.clone();
    let server = std::thread::spawn(move || {
        for (i, suffix) in [
            "meetings",
            "s/upload-plan",
            "system",
            "s/complete",
            "m/upload-plan",
            "one",
            "two",
            "s/upload-plan",
            "m/upload-plan",
            "two",
            "m/complete",
        ]
        .iter()
        .enumerate()
        {
            let (mut socket, _) = listener.accept().unwrap();
            socket
                .set_read_timeout(Some(Duration::from_secs(10)))
                .unwrap();
            let mut reader = BufReader::new(&socket);
            let mut line = String::new();
            reader.read_line(&mut line).unwrap();
            assert!(line.split_whitespace().nth(1).unwrap().ends_with(suffix));
            let mut length = 0;
            loop {
                line.clear();
                assert_ne!(reader.read_line(&mut line).unwrap(), 0);
                if line == "\r\n" {
                    break;
                }
                if let Some(size) = line.to_lowercase().strip_prefix("content-length:") {
                    length = size.trim().parse().unwrap();
                }
            }
            let mut body = vec![0; length];
            reader.read_exact(&mut body).unwrap();
            let response = match i {
                0 => json!({"id":"meeting","recordings":[{"track":"system","id":"s"},{"track":"mic","id":"m"}]}),
                1 => json!({"upload_id":"a","n_parts":1,"urls":{"1":format!("{base}/system")}}),
                3 | 7 => json!({"upload_status":"uploaded","verified_size":32}),
                4 | 8 => {
                    if i == 8 { assert_eq!(serde_json::from_slice::<serde_json::Value>(&body).unwrap()["upload_id"],"b"); }
                    json!({"upload_id":"b","n_parts":2,"urls":{"1":format!("{base}/one"),"2":format!("{base}/two")}})
                },
                10 => {
                    let payload: serde_json::Value = serde_json::from_slice(&body).unwrap();
                    assert_eq!(payload["etags"],json!({"1":"part5","2":"part9"}));
                    json!({"upload_status":"uploaded","verified_size":PART_SIZE+17})
                },
                _ => {
                    assert_eq!(length,match i {2=>32,5=>PART_SIZE as usize,_=>17});
                    json!({})
                }
            }.to_string();
            let status = if i == 6 { "503 Interrupted" } else { "200 OK" };
            write!(socket,"HTTP/1.1 {status}\r\nConnection: close\r\nContent-Length: {}\r\nETag: \"part{i}\"\r\n\r\n{response}",response.len()).unwrap();
        }
    });

    let upload = |progress| {
        let auth = AuthInfo {
            email: "synthetic@example.invalid".into(),
            access_token: "synthetic".into(),
        };
        tauri::async_runtime::block_on(transfer(
            path.to_string_lossy().into_owned(),
            auth,
            api.clone(),
            progress,
        ))
    };
    let progress = std::cell::Cell::new(0);
    let report = |p: UploadProgress| progress.set(p.percent);
    assert!(upload(report).is_err());
    let state = load_state(&path).unwrap();
    assert_eq!(state.uploads["mic"].etags.len(), 1);
    assert!(!state.uploads["mic"].needs_part(1));
    assert!(state.uploads["mic"].needs_part(2));
    assert_eq!(upload(report).unwrap().tracks, ["system", "mic"]);
    assert_eq!(progress.get(), 100);
    server.join().unwrap();
    assert!(path.join("mic.bin").exists());
    fs::write(state_path(&path), "{").unwrap();
    assert!(load_state(&path).is_err());
    fs::remove_dir_all(path).unwrap();
}
