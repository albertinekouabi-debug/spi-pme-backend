# ==============================================================================
# Script de packaging automatique SPI-PME (Version Corrigée & Sécurisée)
# ==============================================================================

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "=== SPI-PME : Préparation de l'archive ZIP propre ===" -ForegroundColor Cyan

# Chemins par défaut détectés sur votre poste
$backendPath = "C:\Users\khond\spi_pme_backend"
$androidPath = "C:\Android\spi_pme_android"
$outputDir   = "$PSScriptRoot\archives_spi_pme"

# Création du dossier de destination des archives s'il n'existe pas
if (!(Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir | Out-Null
}

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"

function Zipper-ProjetPropre {
    param(
        [string]$SourcePath,
        [string]$NomProjet
    )
    
    if (Test-Path $SourcePath) {
        $zipFile = Join-Path $outputDir "$NomProjet`_$timestamp.zip"
        Write-Host "-> Compression de $NomProjet depuis : $SourcePath" -ForegroundColor Yellow
        
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        
        $tempDir = Join-Path $env:TEMP "spi_pme_temp_$timestamp`_$NomProjet"
        if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
        New-Item -ItemType Directory -Path $tempDir | Out-Null

        Write-Host "   Filtrage des fichiers superflus (build, venv, git)..." -ForegroundColor DarkGray
        
        # Copie sélective en excluant les dossiers lourds et artefacts de compilation
        Get-ChildItem -Path $SourcePath -Recurse | Where-Object {
            $_.FullName -notmatch '\\(\.git|\.gradle|build|\.venv|__pycache__|\.idea|app\\build|sqlite3|.*\.db)\\+'
        } | ForEach-Object {
            $targetPath = $_.FullName.Replace($SourcePath, $tempDir)
            if ($_.PSIsContainer) {
                New-Item -ItemType Directory -Path $targetPath -Force | Out-Null
            } else {
                $parent = Split-Path $targetPath -Parent
                if (!(Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
                Copy-Item $_.FullName -Destination $targetPath -Force
            }
        }

        if (Test-Path $zipFile) { Remove-Item $zipFile -Force }
        [System.IO.Compression.ZipFile]::CreateFromDirectory($tempDir, $zipFile)
        Remove-Item $tempDir -Recurse -Force
        
        Write-Host "-> Archive créée avec succès : $zipFile" -ForegroundColor Green
    } else {
        Write-Host "x Chemin introuvable : $SourcePath (ignoré)" -ForegroundColor DarkYellow
    }
}

# Exécution pour les deux environnements
Zipper-ProjetPropre -SourcePath $backendPath -NomProjet "backend_spi_pme"
Zipper-ProjetPropre -SourcePath $androidPath -NomProjet "android_spi_pme"

Write-Host "=== Opération terminée ! ===" -ForegroundColor Cyan
Write-Host "Les archives sont prêtes dans : $outputDir" -ForegroundColor White
Write-Host "Vous pouvez glisser-déposer le fichier .zip souhaité directement dans notre conversation." -ForegroundColor Yellow