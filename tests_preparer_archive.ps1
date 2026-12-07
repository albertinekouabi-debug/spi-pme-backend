<#
.SYNOPSIS
    Tests de preparer_archive.ps1 sur des projets FACTICES (dossier temporaire). Aucun depot reel n'est lu ni modifie.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\tests_preparer_archive.ps1

.NOTES
    Place ce fichier a cote de preparer_archive.ps1. Code de sortie : 0 si tous les tests passent, 1 sinon.
    Les valeurs "secretes" des fixtures sont des marqueurs aleatoires (canaris) : les tests verifient qu'ils
    n'apparaissent ni dans les archives ni dans la sortie console ni dans les rapports.
#>
$ErrorActionPreference = 'Continue'
Set-StrictMode -Version 2.0
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$scriptSource = Join-Path $PSScriptRoot 'preparer_archive.ps1'
if (-not (Test-Path -LiteralPath $scriptSource)) { Write-Host 'preparer_archive.ps1 introuvable a cote des tests.' -ForegroundColor Red; exit 1 }
$hote = (Get-Process -Id $PID).Path

$script:Reussis = 0
$script:Echecs = 0
$script:Details = New-Object 'System.Collections.Generic.List[string]'

function Verifier {
    param([string]$Nom, [bool]$Condition, [string]$Info = '')
    if ($Condition) {
        $script:Reussis++
        Write-Host ('  [OK]    {0}' -f $Nom) -ForegroundColor Green
    } else {
        $script:Echecs++
        Write-Host ('  [ECHEC] {0} {1}' -f $Nom, $Info) -ForegroundColor Red
        $script:Details.Add($Nom)
    }
}

function Ecrire {
    param([string]$Chemin, [string]$Contenu)
    $dir = Split-Path -Parent $Chemin
    if (-not (Test-Path -LiteralPath $dir)) { [void](New-Item -ItemType Directory -Path $dir -Force) }
    [System.IO.File]::WriteAllText($Chemin, $Contenu, (New-Object System.Text.UTF8Encoding($false)))
}

$canari = 'CANARI_' + [guid]::NewGuid().ToString('N')
$marqueurCle = '-----BEGIN ' + 'RSA PRIVATE KEY-----'

function Nouveau-Fixture {
    # Cree <racine>\spi_pme_backend et <racine>\spi_pme_android factices.
    param([string]$Racine, [bool]$AvecAndroid = $true)
    $be = Join-Path $Racine 'spi_pme_backend'
    $an = Join-Path $Racine 'spi_pme_android'
    Copy-Item -LiteralPath $scriptSource -Destination (Join-Path (New-Item -ItemType Directory -Path $be -Force).FullName 'preparer_archive.ps1')

    # --- Sources backend (doivent etre preservees) ---
    Ecrire (Join-Path $be 'manage.py') "print('manage')`n"
    Ecrire (Join-Path $be 'requirements.txt') "Django>=5.2`n"
    Ecrire (Join-Path $be 'apps\core\models.py') ("class A: pass # accents : e" + [char]0x00E9 + "a`n")
    Ecrire (Join-Path $be 'apps\core\migrations\0001_initial.py') "# migration`n"
    Ecrire (Join-Path $be 'apps\core\tests\test_a.py') "def test_a(): assert True`n"
    Ecrire (Join-Path $be 'docs\EVOLUTION_API.md') "# doc`n"
    Ecrire (Join-Path $be 'apps\accounts\CredentialsRepository.py') "# code source, pas un secret`n"
    Ecrire (Join-Path $be '.env.example') "SECRET_KEY=change-me`n"
    # --- Sensibles / a exclure ---
    Ecrire (Join-Path $be '.env') "SECRET_KEY=$canari`n"
    Ecrire (Join-Path $be '.env.production') "SECRET_KEY=$canari`n"
    Ecrire (Join-Path $be 'db.sqlite3') "SQLite format 3 $canari"
    Ecrire (Join-Path $be 'apps\data.db') "$canari"
    Ecrire (Join-Path $be 'cert.pem') "$canari"
    Ecrire (Join-Path $be 'server.key') "$canari"
    Ecrire (Join-Path $be 'sauvegarde.dump') "$canari"
    Ecrire (Join-Path $be '.venv\pyvenv.cfg') "home = x`n"
    Ecrire (Join-Path $be '.venv\Lib\site.py') "$canari"
    Ecrire (Join-Path $be 'venv_perso\pyvenv.cfg') "home = x`n"
    Ecrire (Join-Path $be 'venv_perso\x.py') "$canari"
    Ecrire (Join-Path $be '__pycache__\m.cpython-312.pyc') "$canari"
    Ecrire (Join-Path $be '.git\config') "$canari"
    Ecrire (Join-Path $be 'node_modules\pkg\index.js') "$canari"
    Ecrire (Join-Path $be 'BUILD\out.txt') "$canari"
    Ecrire (Join-Path $be 'Node_Modules\x.js') "$canari"
    Ecrire (Join-Path $be 'LOCAL.PROPERTIES') "sdk.dir=$canari"
    Ecrire (Join-Path $be 'Release.JKS') "$canari"
    Ecrire (Join-Path $be 'journal.log') "$canari"
    Ecrire (Join-Path $be 'old.py.bak-20261021') "$canari"
    # --- Anciennes archives ---
    Ecrire (Join-Path $be 'archives_spi_pme\backend_spi_pme_ANCIEN.zip') "ancienne archive $canari"
    Ecrire (Join-Path $be 'backend_spi_pme_perdue.zip') "archive a la racine $canari"

    if ($AvecAndroid) {
        Ecrire (Join-Path $an 'settings.gradle.kts') "rootProject.name = `"spi`"`n"
        Ecrire (Join-Path $an 'build.gradle.kts') "// racine`n"
        Ecrire (Join-Path $an 'gradlew') "#!/bin/sh`n"
        Ecrire (Join-Path $an 'app\build.gradle.kts') "// app`n"
        Ecrire (Join-Path $an 'app\src\main\java\com\spipme\app\Main.kt') ("package com.spipme.app // accents : " + [char]0x00E9 + [char]0x00E8 + "`n")
        Ecrire (Join-Path $an 'app\src\main\java\com\spipme\app\CredentialsStore.kt') "// code source`n"
        Ecrire (Join-Path $an 'app\src\test\java\com\spipme\app\MainTest.kt') "// test`n"
        Ecrire (Join-Path $an 'local.properties') "sdk.dir=$canari`n"
        Ecrire (Join-Path $an 'app\release.keystore') "$canari"
        Ecrire (Join-Path $an 'app\upload.jks') "$canari"
        Ecrire (Join-Path $an 'app\cert.p12') "$canari"
        Ecrire (Join-Path $an 'app\cert.pfx') "$canari"
        Ecrire (Join-Path $an 'app\build\outputs\app.apk') "$canari"
        Ecrire (Join-Path $an '.gradle\x.bin') "$canari"
        Ecrire (Join-Path $an '.idea\workspace.xml') "$canari"
        Ecrire (Join-Path $an 'app\local.sqlite') "$canari"
        Ecrire (Join-Path $an 'archives_spi_pme\android_spi_pme_ANCIEN.zip') "$canari"
    }
    return [pscustomobject]@{ Racine = $Racine; Backend = $be; Android = $an; Sortie = (Join-Path $be 'archives_spi_pme') }
}

function Lancer {
    param([string]$Backend, [string[]]$Arguments = @())
    $s = Join-Path $Backend 'preparer_archive.ps1'
    $sortie = & $hote -NoProfile -ExecutionPolicy Bypass -File $s @Arguments 2>&1 | Out-String
    return [pscustomobject]@{ Code = $LASTEXITCODE; Sortie = $sortie }
}

function Octets-Egaux {
    param([byte[]]$A, [byte[]]$B)
    if ($null -eq $A -or $null -eq $B) { return $false }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($A)) -eq [BitConverter]::ToString($sha.ComputeHash($B))) } finally { $sha.Dispose() }
}

function Get-Hash { param([string]$p) return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash }

function Get-Entrees {
    param([string]$Zip)
    $za = [System.IO.Compression.ZipFile]::OpenRead($Zip)
    try { return @($za.Entries | ForEach-Object { $_.FullName }) } finally { $za.Dispose() }
}

function Get-OctetsEntree {
    param([string]$Zip, [string]$Nom)
    $za = [System.IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        $e = $za.GetEntry($Nom)
        if ($null -eq $e) { return $null }
        $ms = New-Object System.IO.MemoryStream
        $s = $e.Open()
        try { $s.CopyTo($ms) } finally { $s.Dispose() }
        return , $ms.ToArray()
    } finally { $za.Dispose() }
}

function Get-ZipsNouveaux {
    param([string]$Dossier, [string]$Prefixe, [string[]]$Avant)
    if (-not (Test-Path -LiteralPath $Dossier)) { return @() }
    return @(Get-ChildItem -LiteralPath $Dossier -Filter ($Prefixe + '*.zip') -File | Where-Object { $Avant -notcontains $_.Name })
}

function Get-Temporaires { return @(Get-ChildItem -LiteralPath ([System.IO.Path]::GetTempPath()) -Directory -Filter 'spi_pme_pack_*' -ErrorAction SilentlyContinue).Count }

$racineTests = Join-Path ([System.IO.Path]::GetTempPath()) ('spi_pme_tests_' + [guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $racineTests)

try {
    # ==========================================================================
    Write-Host '== T1 : classification des noms (casse, faux positifs) ==' -ForegroundColor Cyan
    . $scriptSource
    $ErrorActionPreference = 'Continue'
    $script:ExclureModelesEnv = $false
    $doitEtreExclu = @('.env', '.ENV', '.env.local', '.env.production', 'prod.env', 'local.properties', 'LOCAL.PROPERTIES',
        'release.jks', 'Release.JKS', 'my.keystore', 'a.p12', 'a.pfx', 'a.pem', 'KEY.PEM', 'server.key', 'ca.crt', 'id_rsa', 'id_ed25519.pub',
        'credentials.json', 'client_secret_123.json', 'service-account-prod.json', 'secrets.yml',
        'db.sqlite3', 'a.sqlite', 'x.db', 'x.DB', 'x.db-wal', 'backup.dump',
        'old.zip', 'x.7z', 'x.tar.gz', 'a.log', 'a.bak', 'Nav.kt.bak-navigation-20261021', 'x.tmp', 'a.pyc', 'app-debug.apk')
    foreach ($n in $doitEtreExclu) { Verifier ('exclu : {0}' -f $n) ($null -ne (Get-RaisonExclusionFichier -Nom $n)) }
    $doitEtreInclus = @('.env.example', '.env.sample', 'manage.py', 'models.py', '0001_initial.py', 'test_a.py', 'README.md', 'EVOLUTION_API.md',
        'build.gradle.kts', 'settings.gradle.kts', 'gradlew', 'gradlew.bat', 'Dockerfile', 'docker-compose.yml', 'requirements.txt',
        'CredentialsRepository.kt', 'CredentialsStore.kt', 'secrets.py', 'preparer_archive.ps1', 'strings.xml', 'proguard-rules.pro', 'schema.json')
    foreach ($n in $doitEtreInclus) { Verifier ('inclus : {0}' -f $n) ($null -eq (Get-RaisonExclusionFichier -Nom $n)) }
    $script:ExclureModelesEnv = $true
    Verifier '-ExclureModelesEnv exclut .env.example' ($null -ne (Get-RaisonExclusionFichier -Nom '.env.example'))
    $script:ExclureModelesEnv = $false
    foreach ($d in @('.git', '.GIT', 'build', 'Build', 'BUILD', 'node_modules', 'Node_Modules', '__pycache__', '.venv', '.gradle', '.idea', 'archives_spi_pme')) {
        Verifier ('dossier exclu : {0}' -f $d) ($script:SetDossiersExclus.Contains($d))
    }
    foreach ($d in @('apps', 'migrations', 'tests', 'docs', 'src', 'app', 'spi_pme', '.github')) {
        Verifier ('dossier conserve : {0}' -f $d) (-not $script:SetDossiersExclus.Contains($d))
    }

    # ==========================================================================
    Write-Host '== T2 : deux projets presents, archives valides, sources preservees ==' -ForegroundColor Cyan
    $fx = Nouveau-Fixture -Racine (Join-Path $racineTests 't2')
    $avantB = @(Get-ChildItem -LiteralPath $fx.Sortie -File | ForEach-Object { $_.Name })
    $hashAncienne = Get-Hash (Join-Path $fx.Sortie 'backend_spi_pme_ANCIEN.zip')
    $hashSources = @{}
    foreach ($f in @('manage.py', 'apps\core\models.py', 'apps\core\migrations\0001_initial.py', '.env', 'db.sqlite3')) { $hashSources[$f] = Get-Hash (Join-Path $fx.Backend $f) }
    $tempAvant = Get-Temporaires
    $r = Lancer -Backend $fx.Backend -Arguments @('-Horodatage', 'T2')
    Verifier 'code de sortie 0' ($r.Code -eq 0) ('code=' + $r.Code + ' ' + $r.Sortie)
    $zb = Join-Path $fx.Sortie 'backend_spi_pme_T2.zip'
    $za = Join-Path $fx.Sortie 'android_spi_pme_T2.zip'
    Verifier 'archive backend creee' (Test-Path -LiteralPath $zb)
    Verifier 'archive android creee' (Test-Path -LiteralPath $za)
    Verifier 'rapports crees' ((Test-Path -LiteralPath (Join-Path $fx.Sortie 'backend_spi_pme_T2.rapport.txt')) -and (Test-Path -LiteralPath (Join-Path $fx.Sortie 'android_spi_pme_T2.rapport.txt')))
    Verifier 'aucun dossier temporaire residuel' ((Get-Temporaires) -eq $tempAvant)

    $eb = Get-Entrees $zb
    $ea = Get-Entrees $za
    Verifier 'ZIP backend lisible et non vide' ($eb.Count -gt 0)
    Verifier 'ZIP android lisible et non vide' ($ea.Count -gt 0)
    Verifier 'noms d''entree sans antislash' ((@($eb + $ea | Where-Object { $_.Contains('\') })).Count -eq 0)
    foreach ($n in @('manage.py', 'requirements.txt', 'apps/core/models.py', 'apps/core/migrations/0001_initial.py', 'apps/core/tests/test_a.py',
            'docs/EVOLUTION_API.md', 'apps/accounts/CredentialsRepository.py', '.env.example', 'preparer_archive.ps1')) {
        Verifier ('backend : source conservee : {0}' -f $n) ($eb -contains $n)
    }
    foreach ($n in @('settings.gradle.kts', 'build.gradle.kts', 'gradlew', 'app/build.gradle.kts', 'app/src/main/java/com/spipme/app/Main.kt',
            'app/src/main/java/com/spipme/app/CredentialsStore.kt', 'app/src/test/java/com/spipme/app/MainTest.kt')) {
        Verifier ('android : source conservee : {0}' -f $n) ($ea -contains $n)
    }
    $o1 = Get-OctetsEntree $zb 'apps/core/models.py'
    $o2 = [System.IO.File]::ReadAllBytes((Join-Path $fx.Backend 'apps\core\models.py'))
    Verifier 'contenu d''une source identique (octet par octet)' (Octets-Egaux ([byte[]]$o1) ([byte[]]$o2))
    $oa1 = Get-OctetsEntree $za 'app/src/main/java/com/spipme/app/Main.kt'
    $oa2 = [System.IO.File]::ReadAllBytes((Join-Path $fx.Android 'app\src\main\java\com\spipme\app\Main.kt'))
    Verifier 'accents Kotlin preserves (octet par octet)' (Octets-Egaux ([byte[]]$oa1) ([byte[]]$oa2))

    # --- fichiers sensibles / bases / caches ---
    $interdits = @('.env', '.env.production', 'db.sqlite3', 'apps/data.db', 'cert.pem', 'server.key', 'sauvegarde.dump', 'LOCAL.PROPERTIES', 'Release.JKS',
        'journal.log', 'old.py.bak-20261021', 'backend_spi_pme_perdue.zip', 'local.properties', 'app/release.keystore', 'app/upload.jks', 'app/cert.p12',
        'app/cert.pfx', 'app/local.sqlite')
    $tousEntrees = @($eb + $ea)
    foreach ($n in $interdits) { Verifier ('absent de l''archive : {0}' -f $n) (-not ($tousEntrees -contains $n)) }
    $motifsDossiers = @('.venv/', 'venv_perso/', '__pycache__/', '.git/', 'node_modules/', 'build/', 'BUILD/', 'Node_Modules/', 'archives_spi_pme/', '.gradle/', '.idea/')
    foreach ($m in $motifsDossiers) {
        Verifier ('aucune entree sous : {0}' -f $m) ((@($tousEntrees | Where-Object { $_.StartsWith($m, [System.StringComparison]::OrdinalIgnoreCase) -or $_.ToLowerInvariant().Contains('/' + $m.ToLowerInvariant()) })).Count -eq 0)
    }
    Verifier 'aucune ancienne archive incluse' ((@($tousEntrees | Where-Object { $_ -like '*.zip' })).Count -eq 0)

    # --- le canari secret n'existe nulle part ---
    $trouveCanari = $false
    foreach ($z in @($zb, $za)) {
        $zip = [System.IO.Compression.ZipFile]::OpenRead($z)
        try {
            foreach ($e in $zip.Entries) {
                $ms = New-Object System.IO.MemoryStream; $s = $e.Open()
                try { $s.CopyTo($ms) } finally { $s.Dispose() }
                if ([System.Text.Encoding]::UTF8.GetString($ms.ToArray()).Contains($canari)) { $trouveCanari = $true }
            }
        } finally { $zip.Dispose() }
    }
    Verifier 'aucun secret (canari) dans les archives' (-not $trouveCanari)
    $rapports = (Get-Content -LiteralPath (Join-Path $fx.Sortie 'backend_spi_pme_T2.rapport.txt') -Raw) + (Get-Content -LiteralPath (Join-Path $fx.Sortie 'android_spi_pme_T2.rapport.txt') -Raw)
    Verifier 'aucun secret dans la sortie console ni les rapports' (-not ($r.Sortie.Contains($canari) -or $rapports.Contains($canari)))
    Verifier 'le rapport indique des compteurs' ($rapports -match 'Fichiers inclus' -and $rapports -match 'Fichiers exclus')

    # --- sources et anciennes archives intactes ---
    $intact = $true
    foreach ($k in $hashSources.Keys) { if ((Get-Hash (Join-Path $fx.Backend $k)) -ne $hashSources[$k]) { $intact = $false } }
    Verifier 'fichiers sources/locaux du projet non modifies par le script' $intact
    Verifier 'ancienne archive conservee et inchangee' ((Get-Hash (Join-Path $fx.Sortie 'backend_spi_pme_ANCIEN.zip')) -eq $hashAncienne)
    Verifier 'ancienne archive Android conservee' (Test-Path -LiteralPath (Join-Path $fx.Android 'archives_spi_pme\android_spi_pme_ANCIEN.zip'))

    # ==========================================================================
    Write-Host '== T3 : pas d''ecrasement (meme horodatage) ==' -ForegroundColor Cyan
    $h1 = Get-Hash $zb
    $r = Lancer -Backend $fx.Backend -Arguments @('-Horodatage', 'T2')
    Verifier 'deuxieme execution reussie' ($r.Code -eq 0)
    Verifier 'premiere archive inchangee' ((Get-Hash $zb) -eq $h1)
    Verifier 'nouvelle archive suffixee _2 (backend)' (Test-Path -LiteralPath (Join-Path $fx.Sortie 'backend_spi_pme_T2_2.zip'))
    Verifier 'nouvelle archive suffixee _2 (android)' (Test-Path -LiteralPath (Join-Path $fx.Sortie 'android_spi_pme_T2_2.zip'))
    $e2 = Get-Entrees (Join-Path $fx.Sortie 'backend_spi_pme_T2_2.zip')
    Verifier 'la 2e archive n''embarque pas la 1ere' ((@($e2 | Where-Object { $_ -like '*.zip' })).Count -eq 0)
    Verifier 'reproductible : memes entrees entre les deux archives' (($e2 -join '|') -eq ($eb -join '|'))

    # ==========================================================================
    Write-Host '== T4 : projet Android absent ==' -ForegroundColor Cyan
    $fx4 = Nouveau-Fixture -Racine (Join-Path $racineTests 't4') -AvecAndroid $false
    $avant = @(Get-ChildItem -LiteralPath $fx4.Sortie -File | ForEach-Object { $_.Name })
    $r = Lancer -Backend $fx4.Backend -Arguments @('-Horodatage', 'T4')
    Verifier 'code de sortie 1' ($r.Code -eq 1) ('code=' + $r.Code)
    Verifier 'message explicite (spi_pme_android)' ($r.Sortie -match 'spi_pme_android|Android')
    Verifier 'aucune archive creee (pas meme celle du backend)' ((Get-ZipsNouveaux -Dossier $fx4.Sortie -Prefixe '' -Avant $avant).Count -eq 0)

    Write-Host '== T4b : Android present mais n''est pas un dossier / projet invalide ==' -ForegroundColor Cyan
    Ecrire $fx4.Android 'je suis un fichier'
    $r = Lancer -Backend $fx4.Backend -Arguments @('-Horodatage', 'T4b')
    Verifier 'chemin Android = fichier : code 1' ($r.Code -eq 1)
    Remove-Item -LiteralPath $fx4.Android -Force
    [void](New-Item -ItemType Directory -Path $fx4.Android)
    $r = Lancer -Backend $fx4.Backend -Arguments @('-Horodatage', 'T4c')
    Verifier 'dossier Android vide (pas un projet) : code 1' ($r.Code -eq 1)

    # ==========================================================================
    Write-Host '== T5 : marqueur de cle privee dans un fichier source ==' -ForegroundColor Cyan
    $fx5 = Nouveau-Fixture -Racine (Join-Path $racineTests 't5')
    Ecrire (Join-Path $fx5.Backend 'notes.txt') ("fuite accidentelle`n" + $marqueurCle + "`n$canari`n")
    $avant = @(Get-ChildItem -LiteralPath $fx5.Sortie -File | ForEach-Object { $_.Name })
    $r = Lancer -Backend $fx5.Backend -Arguments @('-Horodatage', 'T5')
    Verifier 'code de sortie 1' ($r.Code -eq 1)
    Verifier 'aucune archive backend publiee' ((Get-ZipsNouveaux -Dossier $fx5.Sortie -Prefixe 'backend_spi_pme_T5' -Avant $avant).Count -eq 0)
    Verifier 'le fichier fautif est nomme, sans son contenu' ($r.Sortie.Contains('notes.txt') -and -not $r.Sortie.Contains($canari))
    Verifier 'l''archive Android saine est quand meme produite' (Test-Path -LiteralPath (Join-Path $fx5.Sortie 'android_spi_pme_T5.zip'))
    $r = Lancer -Backend $fx5.Backend -Arguments @('-Horodatage', 'T5b', '-FichiersSuspectsAutorises', 'notes.txt')
    Verifier 'avec autorisation explicite : code 0' ($r.Code -eq 0) $r.Sortie

    # ==========================================================================
    Write-Host '== T6 : erreur de compression (fichier verrouille) ==' -ForegroundColor Cyan
    $fx6 = Nouveau-Fixture -Racine (Join-Path $racineTests 't6')
    $verrou = Join-Path $fx6.Backend 'apps\core\verrouille.py'
    Ecrire $verrou 'x = 1'
    $avant = @(Get-ChildItem -LiteralPath $fx6.Sortie -File | ForEach-Object { $_.Name })
    $tempAvant = Get-Temporaires
    $fsVerrou = New-Object System.IO.FileStream($verrou, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    try {
        $r = Lancer -Backend $fx6.Backend -Arguments @('-Horodatage', 'T6')
    } finally { $fsVerrou.Dispose() }
    Verifier 'code de sortie 1' ($r.Code -eq 1) ('code=' + $r.Code)
    Verifier 'aucune archive backend partielle publiee' ((Get-ZipsNouveaux -Dossier $fx6.Sortie -Prefixe 'backend_spi_pme_T6' -Avant $avant).Count -eq 0)
    Verifier 'dossier temporaire nettoye apres echec' ((Get-Temporaires) -eq $tempAvant)
    Verifier 'ancienne archive intacte apres echec' (Test-Path -LiteralPath (Join-Path $fx6.Sortie 'backend_spi_pme_ANCIEN.zip'))
    Verifier 'message d''echec affiche' ($r.Sortie -match 'ECHEC')

    # ==========================================================================
    Write-Host '== T7 : -OutputDir personnalise, hors du projet ==' -ForegroundColor Cyan
    $fx7 = Nouveau-Fixture -Racine (Join-Path $racineTests 't7')
    $sortie7 = Join-Path $racineTests 't7_sortie'
    $r = Lancer -Backend $fx7.Backend -Arguments @('-Horodatage', 'T7', '-OutputDir', $sortie7)
    Verifier 'code 0' ($r.Code -eq 0)
    Verifier 'archives dans le dossier demande' ((Test-Path -LiteralPath (Join-Path $sortie7 'backend_spi_pme_T7.zip')) -and (Test-Path -LiteralPath (Join-Path $sortie7 'android_spi_pme_T7.zip')))

    # ==========================================================================
    Write-Host '== T8 : dossier de sortie a l''interieur du projet (exclu) ==' -ForegroundColor Cyan
    $fx8 = Nouveau-Fixture -Racine (Join-Path $racineTests 't8')
    $sortie8 = Join-Path $fx8.Backend 'sortie_perso'
    $r1 = Lancer -Backend $fx8.Backend -Arguments @('-Horodatage', 'T8a', '-OutputDir', $sortie8)
    $r2 = Lancer -Backend $fx8.Backend -Arguments @('-Horodatage', 'T8b', '-OutputDir', $sortie8)
    $e8 = Get-Entrees (Join-Path $sortie8 'backend_spi_pme_T8b.zip')
    Verifier 'le dossier de sortie n''est pas archive (2e passage)' ((@($e8 | Where-Object { $_ -like 'sortie_perso/*' })).Count -eq 0)

    # ==========================================================================
    Write-Host '== T9 : le script ne manipule pas Git ==' -ForegroundColor Cyan
    $src = Get-Content -LiteralPath $scriptSource -Raw
    $codeSansCommentaires = [regex]::Replace($src, '(?s)<#.*?#>', '')
    $codeSansCommentaires = [regex]::Replace($codeSansCommentaires, '(?m)^\s*#.*$', '')
    Verifier 'aucune commande git executee' (-not ($codeSansCommentaires -match '(?im)^\s*&?\s*git(\.exe)?\s+(commit|push|reset|stash|add|checkout|clean)'))
    Verifier 'aucun Remove-Item hors dossier temporaire protege' (([regex]::Matches($codeSansCommentaires, 'Remove-Item')).Count -eq 1)
} finally {
    try { Remove-Item -LiteralPath $racineTests -Recurse -Force -ErrorAction Stop } catch { Write-Host ('Nettoyage manuel requis : {0}' -f $racineTests) -ForegroundColor DarkYellow }
}

Write-Host ''
Write-Host ('RESULTAT : {0} reussis, {1} en echec' -f $script:Reussis, $script:Echecs) -ForegroundColor $(if ($script:Echecs -eq 0) { 'Green' } else { 'Red' })
if ($script:Echecs -gt 0) { foreach ($d in $script:Details) { Write-Host ('  - {0}' -f $d) -ForegroundColor Red }; exit 1 }
exit 0
