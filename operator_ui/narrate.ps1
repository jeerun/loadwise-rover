param([Parameter(Mandatory)][string]$Capture)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$scenes = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $Capture 'capture.json') | ConvertFrom-Json).scenes
$speech = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $speech.SelectVoice('Microsoft Zira Desktop')
    for ($i = 0; $i -lt $scenes.Count; $i++) {
        $file = Join-Path $Capture ('speech-{0:D2}.wav' -f $i)
        $speech.Rate = 1
        do {
            $speech.SetOutputToWaveFile($file)
            $speech.Speak([string]$scenes[$i].caption)
            $speech.SetOutputToNull()
            $length = (Get-Item -LiteralPath $file).Length
            # SAPI's default file is mono 22.05 kHz, 16 bit PCM. The encoder checks actual frames.
            if (($length - 44) / 44100 -lt ([double]$scenes[$i].seconds - 0.15)) { break }
            $speech.Rate += 1
        } while ($speech.Rate -lt 7)
    }
} finally { $speech.Dispose() }
