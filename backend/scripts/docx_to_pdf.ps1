# Chuyển các .docx sinh từ hợp đồng mẫu/thử (legal-agent contracts render) sang PDF bằng Word.
# Chỉ chạy trên Windows có Microsoft Word. Dùng một phiên Word RIÊNG chạy ẩn; nếu COM bám nhầm
# vào phiên Word bạn đang mở thì dừng ngay, không đóng tài liệu nào của bạn.
#
#   powershell -ExecutionPolicy Bypass -File backend\scripts\docx_to_pdf.ps1
#   powershell -ExecutionPolicy Bypass -File backend\scripts\docx_to_pdf.ps1 -Long   # long\*.docx -> long\pdf
param([switch] $Long)
$root = Join-Path $PSScriptRoot "..\..\data\processed\contracts" | Resolve-Path
if ($Long) { $root = Join-Path $root "long" }
$out = Join-Path $root "pdf"
New-Item -ItemType Directory -Force $out | Out-Null

$word = New-Object -ComObject Word.Application
if ($word.Documents.Count -gt 0) {
    Write-Output "Stop: COM returned the Word instance you are using - close Word and retry"
    exit 1
}
$word.Visible = $false
$word.DisplayAlerts = 0
$count = 0
try {
    $sources = if ($Long) { @(Join-Path $root "*.docx") } else {
        @((Join-Path $root "templates\*.docx"), (Join-Path $root "test\*.docx"))
    }
    $files = Get-ChildItem $sources |
        Where-Object { $_.Name -notlike '~$*' }
    foreach ($f in $files) {
        $doc = $word.Documents.Open($f.FullName, $false, $true)   # ConfirmConversions, ReadOnly
        $doc.SaveAs([ref] (Join-Path $out ($f.BaseName + ".pdf")), [ref] 17)   # 17 = wdFormatPDF
        $doc.Close($false)
        $count++
    }
} finally {
    $word.Quit()
}
Write-Output "Converted $count files to $out"
