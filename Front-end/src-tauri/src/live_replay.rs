//! Real-time synthetic two-track evaluation. Never opens a device or connects to Supabase.
use super::*;
use std::time::{Duration, Instant};

fn words(text: &str) -> Vec<String> {
    text.split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|w| !w.is_empty())
        .map(str::to_ascii_lowercase)
        .collect()
}

fn edits(reference: &[String], actual: &[String]) -> usize {
    let mut row: Vec<_> = (0..=actual.len()).collect();
    for (i, word) in reference.iter().enumerate() {
        let mut previous = row[0];
        row[0] = i + 1;
        for (j, other) in actual.iter().enumerate() {
            let cost = (previous + usize::from(word != other)).min(1 + row[j].min(row[j + 1]));
            previous = std::mem::replace(&mut row[j + 1], cost);
        }
    }
    row[actual.len()]
}

fn overlap(start: u64, end: u64, slot: u64) -> u64 {
    end.min(slot + 6000).saturating_sub(start.max(slot))
}

#[test]
fn scoring_handles_missing_and_extra_words() {
    // ASR can start slightly before a turn boundary due to silence padding.
    assert!(overlap(5760, 7790, 6000) > overlap(5760, 7790, 0));
    assert_eq!(overlap(5760, 7790, 12000), 0);
    assert_eq!(edits(&words("Two, THREE."), &words("two three")), 0);
    assert_eq!(edits(&words("A B C D"), &words("A C E")), 2);
    assert_eq!(edits(&[], &words("extra")), 1);
}

#[test]
#[ignore = "two-minute Windows synthetic speech replay with local Docker inference"]
fn paced_live_replay() {
    const RATE: usize = 22050;
    const SLOT: usize = 6 * RATE;
    const TURNS: usize = 20;
    let fixture = Command::new("powershell.exe")
        .args([
            "-NoProfile",
            "-File",
            "../../Back-end/tools/evaluate-speech.ps1",
            "-FixtureOnly",
        ])
        .output()
        .unwrap();
    assert!(fixture.status.success());
    let clips: Vec<Value> = serde_json::from_slice(&fixture.stdout).unwrap();
    let mut tracks = [vec![0i16; SLOT * TURNS], vec![0i16; SLOT * TURNS]];
    let mut reference = [Vec::new(), Vec::new()];
    // Two remote voices alternate. Every fourth turn also has simultaneous mic speech.
    for turn in 0..TURNS {
        for track in 0..2 {
            if track == 1 && turn % 4 != 2 {
                continue;
            }
            let clip = &clips[if track == 0 { turn % 4 } else { 3 }];
            reference[track].extend(words(clip["text"].as_str().unwrap()));
            let wav = base64::engine::general_purpose::STANDARD
                .decode(clip["wav"].as_str().unwrap())
                .unwrap();
            let offset = wav.windows(4).position(|b| b == b"data").unwrap() + 4;
            let size = u32::from_le_bytes(wav[offset..offset + 4].try_into().unwrap()) as usize;
            assert!(size / 2 <= SLOT);
            for (i, pair) in wav[offset + 4..offset + 4 + size]
                .chunks_exact(2)
                .enumerate()
            {
                tracks[track][turn * SLOT + i] = i16::from_le_bytes([pair[0], pair[1]]);
            }
        }
    }

    let start_at = Instant::now();
    let (live, mut feed) = start("synthetic".into(), false);
    let mut seen = 0;
    let mut first = None;
    let mut delay = Vec::new();
    let mut after_speech = Vec::new();
    let mut ready = None;
    let mut observe = || {
        let o = live.output.lock().unwrap();
        assert!(!o.failed);
        let now = start_at.elapsed().as_millis() as u64;
        if o.ready {
            ready.get_or_insert(now);
        }
        for row in &o.rows[seen..] {
            first.get_or_insert(now);
            delay.push(now.saturating_sub(row["ms"].as_u64().unwrap()));
            after_speech.push(now.saturating_sub(row["end_ms"].as_u64().unwrap()));
        }
        seen = o.rows.len();
        o.answer.is_some()
    };
    for start in (0..SLOT * TURNS).step_by(2205) {
        let end = start + 2205;
        std::thread::sleep(
            Duration::from_millis((end * 1000 / RATE) as u64).saturating_sub(start_at.elapsed()),
        );
        for (i, track) in tracks.iter().enumerate() {
            feed.push(
                i,
                end as u64,
                RATE as u32,
                1,
                &track[start..end],
                end == SLOT * TURNS,
            );
        }
        observe();
    }
    let before_drain = live.output.lock().unwrap().rows.len();
    live.tx
        .try_send(Input::Question("When is the product launch?".into()))
        .unwrap();
    while !observe() {
        assert!(
            start_at.elapsed().as_secs() < 180,
            "assistant did not drain in time"
        );
        std::thread::sleep(Duration::from_millis(50));
    }
    let o = live.output.lock().unwrap();
    let dropped = live.dropped.load(std::sync::atomic::Ordering::Relaxed);
    delay.sort_unstable();
    after_speech.sort_unstable();
    assert!(!delay.is_empty());
    println!(
        "ready {ready:?} ms, first caption {first:?} ms, start-to-caption median {} ms p95 {} ms, rows at stop {before_drain}/{}, dropped {dropped}, drained at {:.2}s",
        delay[delay.len() / 2],
        delay[(delay.len() * 95).div_ceil(100) - 1],
        o.rows.len(),
        start_at.elapsed().as_secs_f32()
    );
    println!(
        "end-to-caption median {} ms p95 {} ms",
        after_speech[after_speech.len() / 2],
        after_speech[(after_speech.len() * 95).div_ceil(100) - 1]
    );
    let mut actual = [Vec::new(), Vec::new()];
    let mut turns = [None; TURNS];
    for row in &o.rows {
        let track = usize::from(row["speaker"] == "Microphone");
        let text = row["text"].as_str().unwrap();
        actual[track].extend(words(text));
        if track == 0 {
            let start = row["ms"].as_u64().unwrap();
            let end = row["end_ms"].as_u64().unwrap();
            let (best, ms) = (0..TURNS)
                .map(|i| (i, overlap(start, end, i as u64 * 6000)))
                .max_by_key(|(_, ms)| *ms)
                .unwrap();
            if ms > 0 && turns[best].is_none_or(|(duration, _)| duration < ms) {
                turns[best] = Some((ms, row["speaker"].as_str().unwrap()));
            }
        }
    }
    for i in 0..2 {
        println!(
            "track {i} word errors {}/{}",
            edits(&reference[i], &actual[i]),
            reference[i].len()
        );
    }
    let correct = turns
        .iter()
        .enumerate()
        .filter(|(i, t)| {
            t.is_some_and(|(_, speaker)| {
                speaker == if i % 2 == 0 { "Speaker 1" } else { "Speaker 2" }
            })
        })
        .count();
    println!("greatest overlap with expected speaker {correct}/{TURNS}");
    assert!(o.ready && o.notes && o.voices);
    assert_eq!(dropped, 0);
    assert!(actual.iter().all(|track| !track.is_empty()));
    assert!(
        o.answer
            .as_ref()
            .unwrap()
            .as_array()
            .unwrap()
            .iter()
            .any(|id| {
                o.rows[id.as_u64().unwrap() as usize]["text"]
                    .as_str()
                    .unwrap()
                    .to_lowercase()
                    .contains("monday")
            })
    );
}
