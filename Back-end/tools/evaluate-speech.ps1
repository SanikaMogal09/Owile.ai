param([switch]$Long, [switch]$Live, [switch]$FixtureOnly)
if ($Long -and $Live) { throw 'Run the live and long checks separately.' }
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voices = @('Microsoft David Desktop', 'Microsoft Zira Desktop')
$lines = @(
    'Good morning everyone. Our next product launch is scheduled for Monday morning.'
    'Thanks for the update. I will prepare the marketing slides and send them to the team.'
    'Please include the customer feedback from our research meeting last Friday.'
    'Of course. I will also share the final report before lunch tomorrow.'
)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $clips = for ($i = 0; $i -lt $lines.Count; $i++) {
        $stream = New-Object System.IO.MemoryStream
        $synth.SelectVoice($voices[$i % 2])
        $synth.SetOutputToWaveStream($stream)
        $synth.Speak($lines[$i])
        $synth.SetOutputToNull()
        @{speaker = [string]($i % 2); text = $lines[$i]; wav = [Convert]::ToBase64String($stream.ToArray())}
        $stream.Dispose()
    }
} finally {
    $synth.Dispose()
}
if ($FixtureOnly) {
    ConvertTo-Json -InputObject $clips -Depth 3 -Compress
    return
}
Push-Location "$PSScriptRoot/.."
try {
    if ($Live) {
        # Exercise the same private stdin protocol as the desktop without opening audio devices.
        $packets = for ($i=0; $i -lt 5; $i++) {
            $wav = [Convert]::FromBase64String($clips[$i % 4].wav)
            $start = [Text.Encoding]::ASCII.GetString($wav).IndexOf('data') + 8
            if ($start -lt 8 -or [BitConverter]::ToInt32($wav,24) -ne 22050) { throw 'Unexpected WAV.' }
            $size = [BitConverter]::ToInt32($wav, $start-4)
            @{system=($i -lt 4); ms=6000*$i; rate=22050; channels=1
              pcm=[Convert]::ToBase64String($wav, $start, $size)} | ConvertTo-Json -Compress
        }
        $packets += '{"question":"When is the product launch?"}'
        $packets += '{"question":"What is the weather in Antarctica?"}'
        $elapsed = [Diagnostics.Stopwatch]::StartNew()
        $events = $packets | docker --context desktop-linux run --rm -i --pull never --network none --log-driver none -v owlie_models:/models:ro owlie-live:local | ForEach-Object {
            $eventData = $_ | ConvertFrom-Json
            if ($eventData.ready) { Write-Host "Ready after $($elapsed.Elapsed.TotalSeconds) s" }
            $eventData
        }
        if ($LASTEXITCODE -or !$events[0].voices -or !$events[0].notes) { throw 'Live models unavailable.' }
        $captions = @($events | Where-Object { $_.row })
        $answers = @($events | Where-Object { $_.PSObject.Properties['answer'] })
        $turns = @($captions | ForEach-Object { $_.row.speaker } | Get-Unique)
        if (($turns -join ',') -ne 'Speaker 1,Speaker 2,Speaker 1,Speaker 2,Microphone') {
            throw "Unexpected live speaker sequence: $turns"
        }
        if (!$captions[-1].actions.Count -or !$captions[-1].summary.Count -or
            $answers.Count -ne 2 -or !$answers[0].answer.Count -or $answers[1].answer.Count -or
            $captions[$answers[0].answer[0]].row.text -notmatch 'Monday') {
            throw 'Expected action, summary, cited launch date and abstention.'
        }
        Write-Host "Passed synthetic A-B-A-B plus microphone, highlights, action and two questions in $($elapsed.Elapsed.TotalSeconds) s"
        return
    }
    docker compose cp tools/evaluate_speech.py worker:/tmp/evaluate_speech.py
    if ($LASTEXITCODE) { throw 'Could not copy the evaluator.' }
    $fixture = @{long = $Long.IsPresent; clips = $clips} | ConvertTo-Json -Depth 4 -Compress
    $fixture | docker compose exec -T -e HF_HUB_OFFLINE=1 -e PYTHONPATH=/service -e OMP_NUM_THREADS=4 worker python /tmp/evaluate_speech.py
    if ($LASTEXITCODE) { throw 'Speech evaluation failed. See worker output above.' }
} finally {
    Pop-Location
}
