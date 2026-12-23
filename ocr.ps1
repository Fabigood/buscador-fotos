# Lee el texto de imagenes con el OCR que trae Windows (sin descargas, sin red).
# Entrada: archivo UTF-8 con una ruta por linea. Salida: una linea JSON {"r":ruta,"t":texto} por imagen.
# Mantener este archivo en ASCII (PowerShell 5.1).
param([Parameter(Mandatory)][string]$Lista)

[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-Op($op, [type]$tipo) {
    $tarea = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op))
    $tarea.Wait()
    $tarea.Result
}

# Primero el motor en espanol (lee bien tambien el ingles); si no esta, el del perfil.
$motor = $null
$idioma = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object { $_.LanguageTag -like 'es*' } | Select-Object -First 1
if ($idioma) { $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($idioma) }
if (-not $motor) { $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $motor) { [Console]::Error.WriteLine('Windows no tiene ningun idioma de OCR instalado.'); exit 1 }

foreach ($ruta in Get-Content -LiteralPath $Lista -Encoding UTF8) {
    $texto = ''
    $flujo = $null
    $mapa = $null
    try {
        $archivo = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ruta)) ([Windows.Storage.StorageFile])
        $flujo = Wait-Op ($archivo.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $deco = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($flujo)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $mapa = Wait-Op ($deco.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $resultado = Wait-Op ($motor.RecognizeAsync($mapa)) ([Windows.Media.Ocr.OcrResult])
        $texto = ($resultado.Lines | ForEach-Object { $_.Text }) -join ' '
    } catch {
        # Formato sin codec o imagen demasiado grande: queda sin texto.
    } finally {
        if ($mapa) { $mapa.Dispose() }
        if ($flujo) { $flujo.Dispose() }
    }
    [Console]::Out.WriteLine((ConvertTo-Json @{ r = [string]$ruta; t = [string]$texto } -Compress))
}
