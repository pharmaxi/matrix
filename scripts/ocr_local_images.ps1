param(
 [Parameter(Mandatory=$true)][string]$PlanJson,
 [Parameter(Mandatory=$true)][string]$OutDir,
 [Parameter(Mandatory=$true)][string]$ApprovedRoot,
 [string]$LanguageTag='zh-Hans-CN'
)
$ErrorActionPreference='Stop'
$taskRoot=[IO.Path]::GetFullPath($ApprovedRoot).TrimEnd('\')+'\'
foreach($taskPath in @($PlanJson,$OutDir)) {
 if(-not [IO.Path]::GetFullPath($taskPath).StartsWith($taskRoot,[StringComparison]::OrdinalIgnoreCase)) { throw 'OCR path escapes approved workspace' }
}
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$taskAsTask=([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1)
function Await-Operation($taskOperation,[Type]$taskType) {
 $taskAwait=$taskAsTask.MakeGenericMethod($taskType).Invoke($null,@($taskOperation))
 $taskAwait.Wait()
 return $taskAwait.Result
}
$taskSupported=@([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object LanguageTag)
if($taskSupported -notcontains $LanguageTag) { throw 'Requested OCR language is not installed' }
$taskEngine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($LanguageTag))
if($null -eq $taskEngine) { throw 'Cannot create installed OCR engine' }
$taskPlan=Get-Content -LiteralPath $PlanJson -Raw -Encoding UTF8 | ConvertFrom-Json
if(-not $taskPlan.pages -or @($taskPlan.pages).Count -gt 128) {throw 'Provide between 1 and 128 explicit image inputs per run'}
foreach($taskInput in $taskPlan.pages) {
 if($taskInput.file_id -notmatch '^[A-Za-z0-9_-]+$') {throw 'Unsafe file ID'}
 if($taskInput.image_sha256 -notmatch '^[0-9a-f]{64}$' -or $taskInput.source_sha256 -notmatch '^[0-9a-f]{64}$') {throw 'Missing caller source/image SHA256'}
 if($taskInput.source_format -and $taskInput.source_format -notin @('pdf','doc','docx','xlsx')) {throw 'Unrecognized caller source format'}
}
if(Test-Path -LiteralPath $OutDir) { throw 'OCR output directory exists; choose a fresh run' }
$null=New-Item -ItemType Directory -Path $OutDir
$taskRecords=@()
foreach($taskPage in $taskPlan.pages) {
 $taskAbsolute=[IO.Path]::GetFullPath([string]$taskPage.image_path)
 if(-not $taskAbsolute.StartsWith($taskRoot,[StringComparison]::OrdinalIgnoreCase)) { throw 'Image outside approved workspace' }
 $taskHash=(Get-FileHash -LiteralPath $taskAbsolute -Algorithm SHA256).Hash.ToLowerInvariant()
 if($taskHash -ne $taskPage.image_sha256) { throw 'OCR input image hash changed' }
 $taskStream=$null;$taskBitmap=$null
 try {
  $taskFile=Await-Operation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($taskAbsolute)) ([Windows.Storage.StorageFile])
  $taskStream=Await-Operation ($taskFile.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $taskDecoder=Await-Operation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($taskStream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $taskBitmap=Await-Operation ($taskDecoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  if($taskBitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or $taskBitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) { throw 'OCR image exceeds engine maximum; render an explicit smaller input' }
  $taskResult=Await-Operation ($taskEngine.RecognizeAsync($taskBitmap)) ([Windows.Media.Ocr.OcrResult])
  $taskLines=@()
  foreach($taskLine in $taskResult.Lines) {
   $taskWords=@()
   foreach($taskWord in $taskLine.Words) {
    $taskBox=$taskWord.BoundingRect
    $taskWords+=@{text=$taskWord.Text;x=$taskBox.X;y=$taskBox.Y;width=$taskBox.Width;height=$taskBox.Height}
   }
   $taskLines+=@{text=$taskLine.Text;words=$taskWords}
  }
  $taskFormat=if($taskPage.source_format) {$taskPage.source_format} else {'pdf'}
  $taskPhysical=if($taskFormat -eq 'pdf') {$taskPage.pdf_physical_page} else {$null}
  $taskRecord=[ordered]@{file_id=$taskPage.file_id;source_sha256=$taskPage.source_sha256;source_metadata_relation='caller_declared; registered source binding is checked separately by reference_library';source_format=$taskFormat;pdf_physical_page=$taskPhysical;derived_pdf_page=$taskPage.derived_pdf_page;input_image=$taskAbsolute;input_image_sha256=$taskHash;engine='Windows.Media.Ocr';engine_language=$LanguageTag;available_languages=$taskSupported;source_language=$taskPage.source_language;source_language_model_match=$taskPage.source_language_model_match;text=$taskResult.Text;lines=$taskLines;pixel_width=$taskBitmap.PixelWidth;pixel_height=$taskBitmap.PixelHeight;confidence=$null;confidence_note='Windows OCR API does not expose confidence values';raw_result='unreviewed';medical_support='not_evaluated';human_approval=$false}
  if($taskPage.unit_suffix -and $taskPage.unit_suffix -notmatch '^[A-Za-z0-9_.-]+$') {throw 'Unsafe OCR unit suffix'}
  $taskName=if($taskPage.unit_suffix) {([string]$taskPage.file_id)+'-'+$taskPage.unit_suffix+'.json'} elseif($taskFormat -eq 'pdf') {([string]$taskPage.file_id)+'-p'+$taskPage.pdf_physical_page+'.json'} else {([string]$taskPage.file_id)+'-formula.json'}
  $taskRecord | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutDir $taskName) -Encoding UTF8
  $taskRecords+=@{file_id=$taskPage.file_id;page=$taskPage.pdf_physical_page;output=$taskName;text_characters=$taskResult.Text.Length;status='ocr_result_unreviewed'}
 } finally {
  if($null -ne $taskBitmap) { $taskBitmap.Dispose() }
  if($null -ne $taskStream) { $taskStream.Dispose() }
 }
}
@{method='local_Windows_Media_Ocr';engine_language=$LanguageTag;records=$taskRecords;human_approval=$false} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $OutDir 'run.json') -Encoding UTF8
Write-Output ('OCR_PAGES_PROCESSED='+$taskRecords.Count)
