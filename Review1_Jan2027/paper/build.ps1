# Rebuild the paper: numbers and figures from ../results/summary.json, then the PDF.
Set-Location $PSScriptRoot
$py = "C:\Users\nitro\mp-env\Scripts\python.exe"
$bin = "C:\Users\nitro\AppData\Local\Programs\MiKTeX\miktex\bin\x64"
& $py make_tables.py
$tex = "$bin\pdflatex.exe"; $opt = "-interaction=nonstopmode", "-disable-installer", "main.tex"
& $tex @opt | Out-Null; & "$bin\bibtex.exe" main | Select-Object -Last 3; & $tex @opt | Out-Null; & $tex @opt | Out-Null
Select-String -Path main.log -Pattern "^!|Overfull|undefined|Output written" | ForEach-Object { $_.Line }
