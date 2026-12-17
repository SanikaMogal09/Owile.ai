use crate::upload::{Account, AuthInfo, api_base, save_auth};
use base64::{Engine, engine::general_purpose::URL_SAFE_NO_PAD};
use reqwest::{Client, Url};
use sha2::{Digest, Sha256};
use std::{
    sync::atomic::{AtomicBool, Ordering},
    time::Duration,
};
use tauri_plugin_opener::OpenerExt;
use tokio::{
    io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader},
    net::TcpListener,
    time::timeout,
};

const ADDRESS: &str = "127.0.0.1:43821";
const CALLBACK: &str = "/auth/callback";
static CANCELLED: AtomicBool = AtomicBool::new(false);

fn challenge(verifier: &str) -> String {
    URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()))
}

fn authorize(base: &str, verifier: &str) -> Result<Url, &'static str> {
    let mut url = Url::parse(base).map_err(|_| "Invalid Supabase configuration.")?;
    if url.scheme() != "https"
        || url.host_str().is_none()
        || url.query().is_some()
        || url.fragment().is_some()
    {
        return Err("Invalid Supabase configuration.");
    }
    url.set_path("/auth/v1/authorize");
    url.query_pairs_mut()
        .append_pair("provider", "google")
        .append_pair("redirect_to", &format!("http://{ADDRESS}{CALLBACK}"))
        .append_pair("code_challenge", &challenge(verifier))
        .append_pair("code_challenge_method", "s256")
        .append_pair("prompt", "select_account");
    Ok(url)
}

fn callback(request: &str) -> Option<Result<String, &'static str>> {
    let mut lines = request.lines();
    let target = lines
        .next()?
        .strip_prefix("GET ")?
        .strip_suffix(" HTTP/1.1")?;
    if !target.starts_with(&format!("{CALLBACK}?"))
        || !lines.any(|line| {
            line.split_once(':').is_some_and(|(key, value)| {
                key.eq_ignore_ascii_case("host") && value.trim() == ADDRESS
            })
        })
    {
        return None;
    }
    let url = Url::parse(&format!("http://{ADDRESS}{target}")).ok()?;
    let mut code = None;
    for (key, value) in url.query_pairs() {
        match key.as_ref() {
            "error" | "error_code" => {
                return Some(Err("Google sign-in was declined. Please try again."));
            }
            "code" if code.is_none() && !value.is_empty() && value.len() <= 1024 => {
                code = Some(value.into_owned())
            }
            "code" => return None,
            _ => {}
        }
    }
    code.map(Ok)
}

async fn wait_for_code(listener: &TcpListener) -> Result<String, &'static str> {
    loop {
        if CANCELLED.load(Ordering::Relaxed) {
            return Err("Sign-in cancelled.");
        }
        let Ok(accepted) = timeout(Duration::from_millis(250), listener.accept()).await else {
            continue;
        };
        let (mut stream, _) = accepted.map_err(|_| "Cannot receive the sign-in response.")?;
        let read_headers = async {
            let mut reader = BufReader::new((&mut stream).take(16384));
            let mut headers = String::new();
            while reader.read_line(&mut headers).await.ok()? > 0 {
                if headers.ends_with("\r\n\r\n") {
                    return callback(&headers);
                }
            }
            None
        };
        let Ok(Some(result)) = timeout(Duration::from_secs(2), read_headers).await else {
            continue;
        };
        let _ = stream.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\nReturn to Owlie.ai to check your sign-in. You can close this tab.").await;
        return result;
    }
}

#[tauri::command]
pub fn cancel_google_login() {
    CANCELLED.store(true, Ordering::Relaxed);
}

#[tauri::command]
pub async fn google_login(app: tauri::AppHandle) -> Result<Account, String> {
    let listener = TcpListener::bind(ADDRESS)
        .await
        .map_err(|_| "Sign-in port 43821 is busy. Close other sign-in attempts and retry.")?;
    CANCELLED.store(false, Ordering::Relaxed);
    let endpoint = format!("{}/api/v1/auth/oauth/google", api_base(&app));
    let url = Url::parse(&endpoint).map_err(|_| "Invalid API address.")?;
    if url.scheme() != "https" && !matches!(url.host_str(), Some("127.0.0.1" | "localhost")) {
        return Err("Sign-in requires HTTPS.".into());
    }
    let client = Client::builder()
        .timeout(Duration::from_secs(20))
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|_| "Cannot start sign-in.")?;
    #[derive(serde::Deserialize)]
    struct Config {
        supabase_url: String,
    }
    let config = client
        .get(&endpoint)
        .send()
        .await
        .map_err(|_| "Cannot reach the Owlie service.")?
        .json::<Config>()
        .await
        .map_err(|_| "Google sign-in is unavailable. Check the backend version.")?;
    let verifier = format!(
        "{}{}",
        uuid::Uuid::new_v4().simple(),
        uuid::Uuid::new_v4().simple()
    );
    let auth_url = authorize(&config.supabase_url, &verifier)?;
    if CANCELLED.load(Ordering::Relaxed) {
        return Err("Sign-in cancelled.".into());
    }
    app.opener()
        .open_url(auth_url.as_str(), None::<&str>)
        .map_err(|_| "Cannot open the default browser.")?;
    let result = timeout(Duration::from_secs(180), wait_for_code(&listener)).await;
    if CANCELLED.load(Ordering::Relaxed) {
        return Err("Sign-in cancelled.".into());
    }
    let _ = crate::show_main(&app);
    let code = result.map_err(|_| "Google sign-in timed out. Try again.")??;
    let auth = client
        .post(endpoint)
        .json(&serde_json::json!({"code":code,"code_verifier":verifier}))
        .send()
        .await
        .map_err(|_| "Cannot reach the Owlie service.")?
        .error_for_status()
        .map_err(|_| "Could not verify Google sign-in. Please try again.")?
        .json::<AuthInfo>()
        .await
        .map_err(|_| "Invalid sign-in response.")?;
    if CANCELLED.load(Ordering::Relaxed) {
        return Err("Sign-in cancelled.".into());
    }
    save_auth(&app, auth)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn browser_callback_over_loopback() {
        tauri::async_runtime::block_on(async {
            let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
            let addr = listener.local_addr().unwrap();
            let browser = tauri::async_runtime::spawn(async move {
                let mut socket = tokio::net::TcpStream::connect(addr).await.unwrap();
                let request =
                    format!("GET {CALLBACK}?code=synthetic HTTP/1.1\r\nHost: {ADDRESS}\r\n\r\n");
                socket.write_all(request.as_bytes()).await.unwrap();
                let mut page = String::new();
                socket.read_to_string(&mut page).await.unwrap();
                assert!(page.starts_with("HTTP/1.1 200"));
                assert!(!page.contains("synthetic"));
            });
            let code = timeout(Duration::from_secs(5), wait_for_code(&listener))
                .await
                .unwrap();
            assert_eq!(code, Ok("synthetic".to_owned()));
            browser.await.unwrap();
        });
    }
    #[test]
    fn pkce_rfc7636() {
        let verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
        let url = authorize("https://example.supabase.co", verifier).unwrap();
        assert!(!url.as_str().contains(verifier));
        assert!(
            url.as_str()
                .contains("code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
        );
        assert!(authorize("http://example.com", verifier).is_err());
    }
    #[test]
    fn only_accept_desktop_callback() {
        let request =
            |path: &str| callback(&format!("GET {path} HTTP/1.1\r\nHost: {ADDRESS}\r\n\r\n"));
        assert_eq!(request("/auth/callback?code=test"), Some(Ok("test".into())));
        assert!(request("/auth/callback?error=denied").unwrap().is_err());
        assert!(request("/favicon.ico?code=test").is_none());
        assert!(request("/auth/callback?code=a&code=b").is_none());
        assert!(
            callback("GET /auth/callback?code=test HTTP/1.1\r\nHost: example.com\r\n\r\n")
                .is_none()
        );
    }
}
