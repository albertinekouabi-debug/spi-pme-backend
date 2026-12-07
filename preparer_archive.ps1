<#
.SYNOPSIS
    Packaging SPI-PME : produit une archive ZIP propre du backend Django et de l'application Android.

.DESCRIPTION
    - Racine backend  : dossier de ce script ($PSScriptRoot).
    - Racine Android  : dossier voisin "spi_pme_android" (meme dossier parent que le backend).
    - Un projet obligatoire absent ou invalide arrete TOUT avant toute ecriture (code de sortie 1).
    - Exclut secrets, bases locales, environnements virtuels, caches, builds, anciennes archives.
    - N'ecrase jamais une archive existante, ne supprime jamais rien en dehors de ses dossiers temporaires.
    - Verifie chaque ZIP (structure, tailles, relecture complete, absence de fichiers sensibles,
      recherche de marqueurs de secrets) AVANT de le publier dans le dossier de sortie.
    - N'affiche jamais le contenu d'un fichier : uniquement des chemins relatifs et des compteurs.
    - N'utilise pas Git (aucun commit, push, stash ou reset).

.PARAMETER OutputDir
    Dossier de sortie (defaut : <racine backend>\archives_spi_pme). Toujours exclu des archives.

.PARAMETER BackendRoot
    Surcharge de la racine backend (tests). Defaut : dossier du script.

.PARAMETER AndroidRoot
    Surcharge de la racine Android (tests). Defaut : <parent du backend>\spi_pme_android.

.PARAMETER Horodatage
    Surcharge de l'horodatage du nom d'archive (tests / reproductibilite). Defaut : yyyyMMdd_HHmmss.

.PARAMETER FichiersSuspectsAutorises
    Chemins relatifs (separateur /) de fichiers sources revus a la main dont un faux positif de la
    recherche de secrets est accepte.

.PARAMETER ExclureModelesEnv
    Exclut aussi .env.example / .env.sample / .env.template / .env.dist (inclus par defaut car sans secret).

.NOTES
    Compatible Windows PowerShell 5.1 et PowerShell 7+.
    Codes de sortie : 0 = tout est OK ; 1 = au moins une erreur (aucune archive douteuse n'est publiee).
#>
[CmdletBinding()]
param(
    [string]$OutputDir,
    [string]$BackendRoot,
    [string]$AndroidRoot,
    [string]$Horodatage,
    [string[]]$FichiersSuspectsAutorises = @(),
    [switch]$ExclureModelesEnv
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# ==============================================================================
# REGLES D'EXCLUSION
# ==============================================================================

# Dossiers exclus (nom exact, insensible a la casse, a n'importe quelle profondeur).
$script:DossiersExclus = @(
    '.git', '.gradle', '.idea', '.kotlin', 'build', 'node_modules', '__pycache__',
    '.venv', 'venv', '.virtualenv',
    '.pytest_cache', '.mypy_cache', '.ruff_cache', '.tox', 'htmlcov',
    '.cxx', '.externalNativeBuild', 'staticfiles',
    'archives_spi_pme'
)
$script:SetDossiersExclus = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
foreach ($d in $script:DossiersExclus) { [void]$script:SetDossiersExclus.Add($d) }

# Modeles d'environnement sans secret, inclus sauf si -ExclureModelesEnv.
$script:ModelesEnv = @('.env.example', '.env.sample', '.env.template', '.env.dist')
$script:ExclureModelesEnv = [bool]$ExclureModelesEnv

# Fichiers exclus (motifs -like, insensibles a la casse, appliques au NOM du fichier).
# Les motifs "credentials" sont volontairement restreints a des fichiers de donnees
# afin de ne pas exclure du code source (ex. CredentialsRepository.kt).
$script:ReglesFichiers = @(
    @{ Raison = 'secret'; Motifs = @(
        '.env*', '*.env',
        'local.properties', 'keystore.properties', 'signing.properties',
        '*.jks', '*.keystore', '*.p12', '*.pfx', '*.pem', '*.key', '*.p8', '*.ppk',
        '*.crt', '*.cer', '*.der',
        'id_rsa*', 'id_dsa*', 'id_ecdsa*', 'id_ed25519*',
        'credentials', 'credentials.json', 'credentials.*.json', 'credentials.yml', 'credentials.yaml',
        'credentials.xml', 'credentials.ini', 'credentials.txt', '*.credentials', '.credentials',
        '.git-credentials', 'gha-creds-*.json', 'application_default_credentials.json',
        'client_secret*.json', 'service-account*.json', 'serviceaccount*.json',
        'secrets.json', 'secrets.yml', 'secrets.yaml', 'secrets.toml', 'secrets.env', '*.secret', '*.secrets',
        '.netrc', '.pgpass', '.htpasswd'
    ) },
    @{ Raison = 'base-de-donnees'; Motifs = @(
        '*.db', '*.sqlite', '*.sqlite3',
        '*.db-journal', '*.db-wal', '*.db-shm', '*.sqlite-journal', '*.sqlite-wal', '*.sqlite-shm', '*.sqlite3-journal',
        '*.dump'
    ) },
    @{ Raison = 'ancienne-archive'; Motifs = @(
        '*.zip', '*.7z', '*.rar', '*.tar', '*.tar.gz', '*.tgz', '*.gz', '*.tar.bz2', '*.bz2'
    ) },
    @{ Raison = 'temporaire'; Motifs = @(
        '*.tmp', '*.temp', '*.bak', '*.bak-*', '*.bak_*', '*.orig', '*.rej', '*.swp', '*.swo', '*~',
        '*.log', '*.pyc', '*.pyo', '.DS_Store', '.coverage', '*.hprof', '*.pid'
    ) },
    @{ Raison = 'artefact-de-build'; Motifs = @(
        '*.apk', '*.aab', '*.ap_', '*.class', '*.dex'
    ) }
)

# Recherche de marqueurs de secrets dans le contenu (jamais affiches : seul le nom de la regle l'est).
$script:ReglesContenu = @(
    @{ Nom = 'cle-privee';        Motif = '-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----' },
    @{ Nom = 'cle-acces-aws';     Motif = 'AKIA[0-9A-Z]{16}' },
    @{ Nom = 'jeton-github';      Motif = 'gh[pousr]_[A-Za-z0-9]{36,}' },
    @{ Nom = 'jeton-slack';       Motif = 'xox[baprs]-[A-Za-z0-9-]{10,}' }
)
$script:ExtensionsBinaires = @(
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.jar', '.aar', '.so', '.ttf', '.otf', '.woff', '.woff2',
    '.pdf', '.docx', '.xlsx', '.pptx', '.mp3', '.mp4', '.ogg', '.wav', '.webm', '.pyd', '.dll', '.exe', '.bin'
)
$script:TailleMaxScan = 1MB

function Get-RaisonExclusionFichier {
    # Retourne la raison d'exclusion d'un NOM de fichier, ou $null s'il doit etre inclus.
    param([string]$Nom)
    if ($script:ModelesEnv -contains $Nom) {
        if ($script:ExclureModelesEnv) { return 'secret' }
        return $null
    }
    foreach ($regle in $script:ReglesFichiers) {
        foreach ($motif in $regle.Motifs) {
            if ($Nom -like $motif) { return $regle.Raison }
        }
    }
    return $null
}

# ==============================================================================
# OUTILS
# ==============================================================================

function Get-CheminComplet {
    param([string]$Chemin)
    $abs = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Chemin)
    $abs = [System.IO.Path]::GetFullPath($abs)
    $racine = [System.IO.Path]::GetPathRoot($abs)
    if ($abs.Length -gt $racine.Length) { $abs = $abs.TrimEnd('\', '/') }
    return $abs
}

function Test-Imbrique {
    # $true si $Enfant est identique a $Parent ou situe dessous.
    param([string]$Parent, [string]$Enfant)
    $p = $Parent.TrimEnd('\', '/')
    $e = $Enfant.TrimEnd('\', '/')
    if ($e.Equals($p, [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    $sep = [System.IO.Path]::DirectorySeparatorChar
    return $e.StartsWith($p + $sep, [System.StringComparison]::OrdinalIgnoreCase)
}

function Test-CheminDansListe {
    # $true si $Chemin est egal (casse ignoree) a l'un des chemins de $Liste.
    param([string]$Chemin, [string[]]$Liste)
    $c = $Chemin.TrimEnd('\', '/')
    foreach ($l in $Liste) {
        if ($c.Equals($l.TrimEnd('\', '/'), [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Test-RacineProjet {
    # Retourne un message d'erreur, ou $null si le dossier est un projet valide.
    param([string]$Nom, [string]$Chemin, [string[]]$Marqueurs)
    if (-not (Test-Path -LiteralPath $Chemin)) {
        return ('{0} : dossier introuvable : {1}' -f $Nom, $Chemin)
    }
    if (-not (Test-Path -LiteralPath $Chemin -PathType Container)) {
        return ('{0} : le chemin n''est pas un dossier : {1}' -f $Nom, $Chemin)
    }
    foreach ($m in $Marqueurs) {
        if (Test-Path -LiteralPath (Join-Path $Chemin $m) -PathType Leaf) { return $null }
    }
    return ('{0} : dossier non reconnu comme projet (fichier attendu : {1}) : {2}' -f $Nom, ($Marqueurs -join ' ou '), $Chemin)
}

function Get-CheminLibre {
    # Premier chemin inexistant : Base.ext, Base_2.ext, Base_3.ext ... (n'ecrase jamais).
    param([string]$Dossier, [string]$Base, [string]$Extension)
    $candidat = Join-Path $Dossier ($Base + $Extension)
    $n = 2
    while (Test-Path -LiteralPath $candidat) {
        $candidat = Join-Path $Dossier ('{0}_{1}{2}' -f $Base, $n, $Extension)
        $n++
        if ($n -gt 999) { throw 'Trop de collisions de noms d''archive.' }
    }
    return $candidat
}

function Format-Taille {
    param([long]$Octets)
    if ($Octets -ge 1MB) { return ('{0:N1} Mo' -f ($Octets / 1MB)) }
    if ($Octets -ge 1KB) { return ('{0:N1} Ko' -f ($Octets / 1KB)) }
    return ('{0} o' -f $Octets)
}

function Remove-DossierTemporaire {
    # Ne supprime QUE un dossier cree par ce script (prefixe spi_pme_pack_).
    param([string]$Chemin)
    if ([string]::IsNullOrEmpty($Chemin)) { return }
    $nom = Split-Path -Leaf $Chemin
    if (-not $nom.StartsWith('spi_pme_pack_')) { return }
    if (Test-Path -LiteralPath $Chemin) {
        try {
            Remove-Item -LiteralPath $Chemin -Recurse -Force -ErrorAction Stop
        } catch {
            Write-Host ('   Avertissement : nettoyage du dossier temporaire impossible : {0}' -f $Chemin) -ForegroundColor DarkYellow
        }
    }
}

# ==============================================================================
# INVENTAIRE (parcours explicite : on ne descend jamais dans un dossier exclu)
# ==============================================================================

function Get-InventaireProjet {
    param(
        [string]$Racine,
        [string[]]$SortiesExclues
    )
    $inclus = [System.Collections.Generic.SortedDictionary[string, object]]::new([System.StringComparer]::Ordinal)
    $exclus = New-Object 'System.Collections.Generic.List[object]'
    $reparse = [System.IO.FileAttributes]::ReparsePoint

    $pile = New-Object 'System.Collections.Generic.Stack[object]'
    $pile.Push(@{ Info = (New-Object System.IO.DirectoryInfo($Racine)); Rel = '' })

    while ($pile.Count -gt 0) {
        $courant = $pile.Pop()
        $dir = $courant.Info
        $relDir = $courant.Rel

        foreach ($sub in $dir.GetDirectories()) {
            if ($relDir -eq '') { $rel = $sub.Name } else { $rel = $relDir + '/' + $sub.Name }
            $raison = $null
            if (($sub.Attributes -band $reparse) -ne 0) {
                $raison = 'lien-symbolique'
            } elseif (Test-CheminDansListe -Chemin $sub.FullName -Liste $SortiesExclues) {
                $raison = 'dossier-de-sortie'
            } elseif ($script:SetDossiersExclus.Contains($sub.Name)) {
                $raison = 'dossier-exclu'
            } elseif ([System.IO.File]::Exists((Join-Path $sub.FullName 'pyvenv.cfg'))) {
                $raison = 'environnement-virtuel'
            }
            if ($raison) {
                $exclus.Add([pscustomobject]@{ Rel = $rel; Type = 'D'; Raison = $raison })
            } else {
                $pile.Push(@{ Info = $sub; Rel = $rel })
            }
        }

        foreach ($f in $dir.GetFiles()) {
            if ($relDir -eq '') { $rel = $f.Name } else { $rel = $relDir + '/' + $f.Name }
            $raison = $null
            if (($f.Attributes -band $reparse) -ne 0) {
                $raison = 'lien-symbolique'
            } else {
                $raison = Get-RaisonExclusionFichier -Nom $f.Name
            }
            if ($raison) {
                $exclus.Add([pscustomobject]@{ Rel = $rel; Type = 'F'; Raison = $raison })
            } else {
                $inclus.Add($rel, [pscustomobject]@{ Rel = $rel; FullName = $f.FullName; Length = [long]$f.Length })
            }
        }
    }

    return [pscustomobject]@{ Inclus = @($inclus.Values); Exclus = $exclus.ToArray() }
}

# ==============================================================================
# VERIFICATION DU ZIP (avant publication)
# ==============================================================================

function Test-ArchiveFinale {
    # Retourne la liste des problemes (tableau vide = archive saine). Ne lit rien d'autre que le ZIP.
    param(
        [string]$CheminZip,
        [object[]]$Inclus,
        [string[]]$Autorises
    )
    $problemes = New-Object 'System.Collections.Generic.List[string]'
    $attendus = @{}
    foreach ($i in $Inclus) { $attendus[$i.Rel] = $i.Length }

    $za = [System.IO.Compression.ZipFile]::OpenRead($CheminZip)
    try {
        if ($za.Entries.Count -ne $Inclus.Count) {
            $problemes.Add(('Nombre d''entrees incorrect : {0} dans le ZIP pour {1} attendues.' -f $za.Entries.Count, $Inclus.Count))
        }
        $vus = @{}
        $tampon = New-Object byte[] 81920
        foreach ($e in $za.Entries) {
            $nom = $e.FullName
            if ($nom.Contains('\') -or $nom.StartsWith('/') -or $nom.Contains(':') -or (@($nom.Split('/')) -contains '..')) {
                $problemes.Add(('Nom d''entree invalide : {0}' -f $nom)); continue
            }
            if ($vus.ContainsKey($nom)) { $problemes.Add(('Entree en double : {0}' -f $nom)); continue }
            $vus[$nom] = $true
            if (-not $attendus.ContainsKey($nom)) { $problemes.Add(('Entree non prevue : {0}' -f $nom)); continue }
            if ($e.Length -ne $attendus[$nom]) {
                $problemes.Add(('Taille differente (fichier modifie pendant l''archivage ?) : {0}' -f $nom))
            }

            # Controle independant des exclusions : meme regle appliquee aux entrees du ZIP.
            $segments = @($nom.Split('/'))
            $feuille = $segments[$segments.Count - 1]
            $raison = Get-RaisonExclusionFichier -Nom $feuille
            if ($raison) { $problemes.Add(('Fichier interdit ({0}) present dans l''archive : {1}' -f $raison, $nom)) }
            for ($k = 0; $k -lt ($segments.Count - 1); $k++) {
                if ($script:SetDossiersExclus.Contains($segments[$k])) {
                    $problemes.Add(('Dossier interdit ({0}) present dans l''archive : {1}' -f $segments[$k], $nom)); break
                }
            }

            # Relecture complete (decompression) + recherche de marqueurs de secrets.
            $ext = [System.IO.Path]::GetExtension($feuille).ToLowerInvariant()
            $scanner = ($e.Length -le $script:TailleMaxScan) -and ($script:ExtensionsBinaires -notcontains $ext)
            $flux = $e.Open()
            try {
                if ($scanner) {
                    $ms = New-Object System.IO.MemoryStream
                    try {
                        $flux.CopyTo($ms)
                        $total = $ms.Length
                        $texte = [System.Text.Encoding]::UTF8.GetString($ms.ToArray())
                    } finally { $ms.Dispose() }
                    foreach ($regle in $script:ReglesContenu) {
                        if ([regex]::IsMatch($texte, $regle.Motif)) {
                            if ($Autorises -contains $nom) { continue }
                            $problemes.Add(('Marqueur de secret suspect ({0}) dans : {1}' -f $regle.Nom, $nom))
                        }
                    }
                    $texte = $null
                } else {
                    $total = 0L
                    while (($n = $flux.Read($tampon, 0, $tampon.Length)) -gt 0) { $total += $n }
                }
            } finally { $flux.Dispose() }
            if ($total -ne $e.Length) { $problemes.Add(('Relecture incomplete : {0}' -f $nom)) }
        }
        foreach ($cle in $attendus.Keys) {
            if (-not $vus.ContainsKey($cle)) { $problemes.Add(('Entree manquante dans le ZIP : {0}' -f $cle)) }
        }
    } finally { $za.Dispose() }
    return $problemes.ToArray()
}

# ==============================================================================
# CREATION D'UNE ARCHIVE
# ==============================================================================

function New-ArchiveProjet {
    param(
        [string]$NomArchive,
        [string]$Racine,
        [string]$DossierSortie,
        [string]$Horodatage,
        [string[]]$Autorises,
        [string[]]$SortiesExclues
    )
    $work = Join-Path ([System.IO.Path]::GetTempPath()) ('spi_pme_pack_' + [guid]::NewGuid().ToString('N'))
    $resultat = $null
    try {
        [void](New-Item -ItemType Directory -Path $work)

        Write-Host ('-> {0} : analyse de {1}' -f $NomArchive, $Racine) -ForegroundColor Yellow
        $inv = Get-InventaireProjet -Racine $Racine -SortiesExclues $SortiesExclues
        $inclus = @($inv.Inclus)
        $exclus = @($inv.Exclus)
        if ($inclus.Count -eq 0) { throw ('Aucun fichier a archiver dans : {0}' -f $Racine) }

        # 1) Creation dans le dossier temporaire unique (jamais directement dans le dossier de sortie).
        $zipTemp = Join-Path $work ($NomArchive + '.zip')
        $fs = New-Object System.IO.FileStream($zipTemp, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
        try {
            $zip = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Create, $false)
            try {
                foreach ($f in $inclus) {
                    [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f.FullName, $f.Rel, [System.IO.Compression.CompressionLevel]::Optimal)
                }
            } finally { $zip.Dispose() }
        } finally { $fs.Dispose() }

        # 2) Verification complete du ZIP temporaire.
        Write-Host '   Verification de l''archive (structure, relecture, secrets)...' -ForegroundColor DarkGray
        $problemes = @(Test-ArchiveFinale -CheminZip $zipTemp -Inclus $inclus -Autorises $Autorises)
        if ($problemes.Count -gt 0) {
            $liste = ($problemes | Select-Object -First 20) -join [Environment]::NewLine
            throw ('Archive refusee ({0} probleme(s)), aucune archive publiee :{1}{2}' -f $problemes.Count, [Environment]::NewLine, $liste)
        }
        $hashTemp = (Get-FileHash -LiteralPath $zipTemp -Algorithm SHA256).Hash

        # 3) Publication sans ecrasement, puis controle d'identite.
        $base = '{0}_{1}' -f $NomArchive, $Horodatage
        $zipFinal = Get-CheminLibre -Dossier $DossierSortie -Base $base -Extension '.zip'
        [System.IO.File]::Copy($zipTemp, $zipFinal, $false)
        $hashFinal = (Get-FileHash -LiteralPath $zipFinal -Algorithm SHA256).Hash
        if ($hashFinal -ne $hashTemp) {
            throw ('Copie finale alteree (SHA-256 different) : {0}. Le fichier suspect est conserve pour examen, ne l''utilisez pas.' -f $zipFinal)
        }
        $taille = (New-Object System.IO.FileInfo($zipFinal)).Length
        $octetsSources = [long]0
        foreach ($f in $inclus) { $octetsSources += $f.Length }

        # 4) Rapport (noms et compteurs uniquement, jamais de contenu).
        $exclusFichiers = @($exclus | Where-Object { $_.Type -eq 'F' })
        $exclusDossiers = @($exclus | Where-Object { $_.Type -eq 'D' })
        $sensibles = @($exclusFichiers | Where-Object { $_.Raison -eq 'secret' -or $_.Raison -eq 'base-de-donnees' })
        $lignes = New-Object 'System.Collections.Generic.List[string]'
        $lignes.Add('RAPPORT D''ARCHIVAGE SPI-PME')
        $lignes.Add(('Projet               : {0}' -f $NomArchive))
        $lignes.Add(('Source               : {0}' -f $Racine))
        $lignes.Add(('Archive              : {0}' -f $zipFinal))
        $lignes.Add(('Taille archive       : {0}' -f (Format-Taille $taille)))
        $lignes.Add(('SHA-256              : {0}' -f $hashFinal))
        $lignes.Add(('Fichiers inclus      : {0} ({1} avant compression)' -f $inclus.Count, (Format-Taille $octetsSources)))
        $lignes.Add(('Fichiers exclus      : {0}' -f $exclusFichiers.Count))
        $lignes.Add(('Dossiers exclus      : {0} (leur contenu n''est pas parcouru ni compte)' -f $exclusDossiers.Count))
        $lignes.Add('')
        $lignes.Add('Fichiers exclus par raison :')
        foreach ($g in @($exclusFichiers | Group-Object -Property Raison | Sort-Object -Property Name)) {
            $lignes.Add(('  {0,-20} {1}' -f $g.Name, $g.Count))
        }
        $lignes.Add('Dossiers exclus par raison :')
        foreach ($g in @($exclusDossiers | Group-Object -Property Raison | Sort-Object -Property Name)) {
            $lignes.Add(('  {0,-20} {1}' -f $g.Name, $g.Count))
        }
        $lignes.Add('')
        $lignes.Add('Fichiers sensibles exclus (noms uniquement) :')
        if ($sensibles.Count -eq 0) { $lignes.Add('  (aucun)') }
        foreach ($s in @($sensibles | Sort-Object -Property Rel)) { $lignes.Add(('  [{0}] {1}' -f $s.Raison, $s.Rel)) }
        $lignes.Add('Dossiers exclus :')
        foreach ($s in @($exclusDossiers | Sort-Object -Property Rel)) { $lignes.Add(('  [{0}] {1}' -f $s.Raison, $s.Rel)) }
        $lignes.Add('')
        $lignes.Add('Controles : structure du ZIP, relecture complete, absence de fichiers sensibles, marqueurs de secrets : OK.')

        $cheminRapport = Get-CheminLibre -Dossier $DossierSortie -Base ([System.IO.Path]::GetFileNameWithoutExtension($zipFinal) + '.rapport') -Extension '.txt'
        [System.IO.File]::WriteAllLines($cheminRapport, $lignes.ToArray(), (New-Object System.Text.UTF8Encoding($true)))

        $resultat = [pscustomobject]@{
            Nom = $NomArchive; Archive = $zipFinal; Rapport = $cheminRapport; Sha256 = $hashFinal; Taille = $taille
            Inclus = $inclus.Count; ExclusFichiers = $exclusFichiers.Count; ExclusDossiers = $exclusDossiers.Count
            Sensibles = @($sensibles | ForEach-Object { $_.Rel })
        }
    } finally {
        Remove-DossierTemporaire -Chemin $work
    }
    return $resultat
}

# ==============================================================================
# PROGRAMME PRINCIPAL
# ==============================================================================

function Invoke-Packaging {
    param(
        [string]$RacineScript,
        [string]$BackendRoot,
        [string]$AndroidRoot,
        [string]$OutputDir,
        [string]$Horodatage,
        [string[]]$Autorises
    )

    Write-Host '=== SPI-PME : preparation des archives ZIP propres ===' -ForegroundColor Cyan

    try {
        # --- Chemins (aucun chemin code en dur) ---
        if ([string]::IsNullOrWhiteSpace($BackendRoot)) {
            if ([string]::IsNullOrWhiteSpace($RacineScript)) {
                throw 'Impossible de determiner le dossier du script ($PSScriptRoot vide) : lancez-le depuis le fichier .ps1.'
            }
            $BackendRoot = $RacineScript
        }
        $racineBackend = Get-CheminComplet -Chemin $BackendRoot
        if ([string]::IsNullOrWhiteSpace($AndroidRoot)) {
            $parent = Split-Path -Parent $racineBackend
            if ([string]::IsNullOrWhiteSpace($parent)) { throw ('Dossier parent introuvable pour : {0}' -f $racineBackend) }
            $AndroidRoot = Join-Path $parent 'spi_pme_android'
        }
        $racineAndroid = Get-CheminComplet -Chemin $AndroidRoot
        if ([string]::IsNullOrWhiteSpace($OutputDir)) { $OutputDir = Join-Path $racineBackend 'archives_spi_pme' }
        $sortie = Get-CheminComplet -Chemin $OutputDir

        if ([string]::IsNullOrWhiteSpace($Horodatage)) { $Horodatage = Get-Date -Format 'yyyyMMdd_HHmmss' }
        if ($Horodatage -notmatch '^[A-Za-z0-9_-]+$') { throw 'Horodatage invalide (lettres, chiffres, _ et - uniquement).' }

        # --- Verification prealable des deux projets obligatoires : rien n'est ecrit si l'un manque ---
        $erreurs = @()
        $e1 = Test-RacineProjet -Nom 'Backend (Django)' -Chemin $racineBackend -Marqueurs @('manage.py')
        if ($e1) { $erreurs += $e1 }
        $e2 = Test-RacineProjet -Nom 'Android' -Chemin $racineAndroid -Marqueurs @('settings.gradle.kts', 'settings.gradle')
        if ($e2) { $erreurs += $e2 }
        if (-not $e1 -and -not $e2) {
            if ((Test-Imbrique -Parent $racineBackend -Enfant $racineAndroid) -or (Test-Imbrique -Parent $racineAndroid -Enfant $racineBackend)) {
                $erreurs += 'Les dossiers backend et Android ne doivent pas etre imbriques.'
            }
        }
        if (Test-Path -LiteralPath $sortie) {
            if (-not (Test-Path -LiteralPath $sortie -PathType Container)) { $erreurs += ('Le dossier de sortie est un fichier : {0}' -f $sortie) }
        }
        if ($erreurs.Count -gt 0) {
            foreach ($m in $erreurs) { Write-Host ('x ERREUR : {0}' -f $m) -ForegroundColor Red }
            Write-Host 'Aucune archive creee.' -ForegroundColor Red
            return 1
        }

        Write-Host ('   Backend : {0}' -f $racineBackend) -ForegroundColor DarkGray
        Write-Host ('   Android : {0}' -f $racineAndroid) -ForegroundColor DarkGray
        Write-Host ('   Sortie  : {0}' -f $sortie) -ForegroundColor DarkGray

        if (-not (Test-Path -LiteralPath $sortie)) { [void](New-Item -ItemType Directory -Path $sortie) }

        Add-Type -AssemblyName System.IO.Compression
        Add-Type -AssemblyName System.IO.Compression.FileSystem

        $projets = @(
            @{ Nom = 'backend_spi_pme'; Racine = $racineBackend },
            @{ Nom = 'android_spi_pme'; Racine = $racineAndroid }
        )
        $resultats = @()
        $echecs = 0
        foreach ($p in $projets) {
            try {
                $r = New-ArchiveProjet -NomArchive $p.Nom -Racine $p.Racine -DossierSortie $sortie -Horodatage $Horodatage -Autorises $Autorises -SortiesExclues @($sortie)
                $resultats += $r
                Write-Host ('   OK : {0}' -f $r.Archive) -ForegroundColor Green
            } catch {
                $echecs++
                Write-Host ('x ECHEC {0} : {1}' -f $p.Nom, $_.Exception.Message) -ForegroundColor Red
            }
        }

        Write-Host ''
        Write-Host '=== BILAN ===' -ForegroundColor Cyan
        foreach ($r in $resultats) {
            Write-Host ('{0} : {1} fichiers inclus, {2} fichiers et {3} dossiers exclus, {4}' -f $r.Nom, $r.Inclus, $r.ExclusFichiers, $r.ExclusDossiers, (Format-Taille $r.Taille)) -ForegroundColor White
            Write-Host ('   SHA-256 : {0}' -f $r.Sha256) -ForegroundColor DarkGray
            Write-Host ('   Rapport : {0}' -f $r.Rapport) -ForegroundColor DarkGray
            if ($r.Sensibles.Count -gt 0) {
                Write-Host ('   Fichiers sensibles exclus : {0} (voir le rapport)' -f $r.Sensibles.Count) -ForegroundColor DarkGray
            }
        }
        if ($echecs -gt 0) {
            Write-Host ('{0} archive(s) en echec : aucune archive douteuse n''a ete publiee.' -f $echecs) -ForegroundColor Red
            return 1
        }
        Write-Host '=== Operation terminee ===' -ForegroundColor Cyan
        return 0
    } catch {
        Write-Host ('x ERREUR : {0}' -f $_.Exception.Message) -ForegroundColor Red
        return 1
    }
}

# Execution uniquement si le script est lance (pas lorsqu'il est charge par "." pour les tests).
if ($MyInvocation.InvocationName -ne '.') {
    $codeSortie = Invoke-Packaging -RacineScript $PSScriptRoot -BackendRoot $BackendRoot -AndroidRoot $AndroidRoot `
        -OutputDir $OutputDir -Horodatage $Horodatage -Autorises $FichiersSuspectsAutorises
    exit ([int](@($codeSortie)[-1]))
}
