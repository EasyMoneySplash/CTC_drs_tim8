# CTC — Catch Trade Connect

Timski projekat iz predmeta DRS, tim 8.

## Tehnoloska osnova

| Komponenta | Tehnologija |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python 3.13, Flask, Gunicorn |
| Baza podataka | PostgreSQL 17 |
| Cache | Redis 8.2 |
| Gateway | Nginx |
| Infrastruktura | Docker Compose |
| CI | GitHub Actions |

## Struktura projekta

- client/ - Frontend aplikacija i browser testovi.
- engine/ - Backend aplikacija i testovi.
- infra/ - Infrastrukturna konfiguracija.
- scripts/ - Razvojni i infrastrukturni alati.
- .github/workflows/ - CI pipeline.

## Preduslovi

- Git
- Python 3.13
- Node.js 24.14.1
- npm 11.11.0
- Docker Desktop sa WSL 2 backendom
- Visual Studio Code

## Python okruzenje

Iz korena repozitorijuma:

    py -3.13 -m venv engine/.venv

    $python = ".\engine\.venv\Scripts\python.exe"

    & $python -m pip install --only-binary=:all: --no-deps -r engine/requirements-runtime.windows-py313.txt -r engine/requirements-dev.windows-py313.txt

    & $python -m pip check

## Frontend okruzenje

    cd client
    npm ci
    npm run e2e:install
    cd ..

## Lokalna konfiguracija

    if (-not (Test-Path ".env")) {
        Copy-Item ".env.example" ".env"
    }

Datoteka .env ne sadrzi lozinke.

## Inicijalizacija tajni na Windows-u

Sledece komande koristiti samo pri prvoj instalaciji,
kada direktorijum .secrets jos ne postoji.

    & {
        if (Test-Path ".secrets") {
            Write-Host "Existing secrets directory. Verify permissions."
            return
        }

        New-Item -ItemType Directory ".secrets" | Out-Null

        $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value

        icacls ".secrets" /grant:r "*${sid}:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"

        if ($LASTEXITCODE -ne 0) {
            return
        }

        icacls ".secrets" /inheritance:r

        if ($LASTEXITCODE -ne 0) {
            return
        }

        & ".\engine\.venv\Scripts\python.exe" scripts/init_secrets.py
    }

Generator ne menja prethodno generisane ispravne tajne.

## Pokretanje aplikacije

    docker compose config --quiet
    docker compose up -d --build --wait
    docker compose ps

Aplikacija: http://127.0.0.1:8080

Health endpoint-i:

- /health/gateway
- /health/live
- /health/ready

Zaustavljanje bez brisanja podataka:

    docker compose down

Opcija --volumes brise podatke i ne koristi se pri redovnom radu.

## Kreiranje administratora

Administrator ne nastaje javnom registracijom. Prvo se registruj kroz
aplikaciju, a zatim postojecem nalogu dodeli ulogu administratora:

    docker compose exec engine flask --app "ctc_engine:create_app()" promote-admin admin@example.com

Posle ponovne prijave administrator na stranici Profil vidi dugme
"Upravljanje korisnicima" (/admin/users). Administratorski nalozi se ne mogu
obrisati kroz aplikaciju.

## Zahtevi za ulogu autora

Ribolovac na stranici Profil salje zahtev za ulogu autora. Administrator
zahteve na cekanju vidi uzivo na stranici "Zahtevi za ulogu autora"
(/admin/author-requests), bez osvezavanja. Zahtev odobrava ili odbija uz
obavezan razlog, a korisnik o odluci dobija email.

Bez SMTP podesavanja email se samo upisuje u log Engine servisa, sto je
dovoljno za lokalni razvoj. Za stvarno slanje u .env popuni CTC_SMTP_HOST,
CTC_SMTP_PORT, CTC_SMTP_SECURITY (starttls, ssl ili none) i CTC_SMTP_SENDER.
Ako server trazi prijavu, popuni CTC_SMTP_USERNAME, upisi lozinku u zaseban
fajl, na primer .secrets/smtp_password, i postavi CTC_SMTP_PASSWORD_FILE na
taj fajl. Lozinka se nikad ne upisuje u .env. Posle izmene:

    docker compose up -d --wait engine

## Backend validacija

Iz direktorijuma engine/:

    & ".\.venv\Scripts\python.exe" -m ruff check .
    & ".\.venv\Scripts\python.exe" -m ruff format --check .
    & ".\.venv\Scripts\python.exe" -m mypy ctc_engine tests gunicorn_config.py
    & ".\.venv\Scripts\python.exe" -m bandit -r ctc_engine gunicorn_config.py
    & ".\.venv\Scripts\python.exe" -m pytest --cov=ctc_engine --cov-branch --cov-fail-under=90

## Frontend validacija

Iz direktorijuma client/:

    npm run check
    npm run test:coverage
    npm run e2e

## Generator tajni

Iz korena repozitorijuma:

    & ".\engine\.venv\Scripts\python.exe" -m unittest discover -s scripts/tests -p "test_*.py" -v

## Timski Git workflow

    git switch main
    git pull --ff-only origin main
    git switch -c feature/naziv-zadatka

Svaki clan radi na posebnoj grani.

Merge u main zahteva pull request i uspesne obavezne CI provere.

## CI quality gates

- Backend Linux i Windows.
- Frontend Linux i Windows.
- Ruff, Mypy, Bandit i dependency audit.
- Pytest i Vitest.
- Minimalna pokrivenost aplikativnog koda: 90%.
- Playwright: Chromium, Firefox, WebKit.
- Docker integration test.
- Zajednicki zavrsni Quality gate.

## Bezbednosna pravila

- Ne commit-ovati .env, .secrets ili privatne kljuceve.
- PostgreSQL, Redis i Engine nemaju objavljene host portove.
- Gateway je dostupan preko loopback adrese.
- HTTP bez TLS-a namenjen je iskljucivo lokalnom razvoju.
- Ne brisati aktivne tajne ili volume-e bez odobrenja i rezervne kopije.
- Nakon prekinute inicijalizacije pre objavljivanja tajni ponovo pokrenuti generator.
- Ako generator prijavi neispravan aktivni skup, zaustaviti postupak i obnoviti odgovarajuci skup iz zasticene rezervne kopije.
- Lokalni Compose runtime verifikovan je na Windows Docker Desktop-u.
- Linux CI koristi zasebne privremene kredencijale.

## Nadogradnja postojece PostgreSQL baze

Promene bezbednosne politike vaze i za vec inicijalizovan
`postgres_data` volume. Inicijalizaciona skripta sluzi za kreiranje nove
baze, dok jednokratni servis `postgres-upgrade` izvrsava zajednicku
transakcionu, idempotentnu SQL migraciju i nad postojecom bazom.

Pre nadogradnje sacuvati rezervnu kopiju vaznih podataka i lokalnih
kredencijala na bezbednom mestu. Iz korena repozitorijuma:

```powershell
docker compose stop gateway engine
docker compose up -d --build --wait --wait-timeout 180
docker compose ps -a
```

Ocekivano stanje: `postgres-upgrade` je `Exited (0)`, a preostali
servisi su `healthy`. Engine ne treba pokretati mimo Compose zavisnosti
ako migracija nije uspesna. Ako nadogradnja ne uspe, pregledati:

```powershell
docker compose logs postgres-upgrade
```

Migracija ne rotira kredencijale, ne brise tabele i ne zahteva brisanje
volume-a. Ne koristiti `docker compose down --volumes` za glavni
razvojni projekat. HBA politika se ucitava iz verzionisanog,
read-only konfiguracionog fajla; time se izbegava oslanjanje na stari
`pg_hba.conf` u persistentnom direktorijumu. Za primenu nove Compose
konfiguracije koristiti `up`, ne samo `restart`.

CI proverava stvarni legacy initializer, neuspesnu migraciju sa
rollback-om i blokiranjem Engine-a, uspesnu nadogradnju uz ocuvanje
podataka i kredencijala, ponovljenu migraciju i cistu instalaciju.
Regresioni test pokrece samo izolovane, nasumicno imenovane Compose
projekte sa privremenim kredencijalima i brise samo njihove volume-e.
