$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$dono = New-Object System.Windows.Forms.Form -Property @{
    TopMost = $true; ShowInTaskbar = $false; Opacity = 0; StartPosition = 'CenterScreen'; Width = 1; Height = 1
}
$dono.Show()
$dono.Activate()
try {
    Add-Type -TypeDefinition $env:ORQUESTRA_SELETOR_CS
    $caminho = [SeletorDePasta]::Escolher($dono.Handle, $env:ORQUESTRA_INICIAL, 'Escolha a pasta do projeto')
} catch {
    $dialogo = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialogo.Description = 'Escolha a pasta do projeto'
    $dialogo.SelectedPath = $env:ORQUESTRA_INICIAL
    $caminho = if ($dialogo.ShowDialog($dono) -eq 'OK') { $dialogo.SelectedPath } else { '' }
}
$dono.Close()
[Console]::Out.Write($caminho)
