# Sintetiza localmente, usando apenas uma voz portuguesa já instalada no Windows.
param(
    [Parameter(Mandatory=$true)][string]$TextoArquivo,
    [Parameter(Mandatory=$true)][string]$Saida,
    [string]$Voz = ""
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -like "pt-*"
    })
    if ($Voz) {
        $voices = @($voices | Where-Object { $_.VoiceInfo.Name -eq $Voz })
    }
    if ($voices.Count -eq 0) {
        throw "Nenhuma voz em portugues instalada. Instale uma voz pt-BR nas configuracoes de Fala do Windows."
    }
    $preferidas = @($voices | Where-Object { $_.VoiceInfo.Culture.Name -eq "pt-BR" })
    $escolhida = if ($preferidas.Count -gt 0) { $preferidas[0] } else { $voices[0] }
    $synth.SelectVoice($escolhida.VoiceInfo.Name)
    $synth.Rate = 1
    $synth.Volume = 100
    $synth.SetOutputToWaveFile($Saida)
    $synth.Speak([IO.File]::ReadAllText($TextoArquivo, [Text.Encoding]::UTF8))
    $synth.SetOutputToNull()
} finally {
    $synth.Dispose()
}
