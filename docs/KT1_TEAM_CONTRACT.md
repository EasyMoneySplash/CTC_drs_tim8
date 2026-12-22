# CTC - KT1: zajednicka arhitektura i timski ugovor

Ovaj dokument definise predlog tehnickih ugovora za prve tri funkcionalne
celine iz specifikacije (autentifikacija, korisnici, ribolovne lokacije).
Pre pocetka rada tim treba da potvrdi tacan obim KT1 sa nastavnikom.

## Odgovornosti

| Clan | Modul | Isporuka |
| --- | --- | --- |
| Djordje | zajednicka osnova i kontrola kvaliteta | model, migracije, API ugovori, CI, review |
| Denis | autentifikacija | login, logout, JWT, Redis lockout/revocation, UI i testovi |
| Djuka | korisnici | registracija, profil, administracija, zahtev za ulogu, UI i testovi |
| Pavle | lokacije | CRUD, autorstvo, validacija, UI, testovi, zavrsna integracija i E2E testiranje |

WebSocket, imejl, slike, ocene, komentari i omiljene lokacije ulaze u konkretne
issue-e kada se potvrdi obim KT1. Ne predstavljati ih kao zavrsene samo zato sto
postoji ugovor za njih. Za ostale funkcionalnosti specifikacije predvideti naknadne issue-e.

## Zajednicki model i migracije

- SQLAlchemy 2.0 i `Database.session_factory` vec postoje.
- Jedini model korisnika je `ctc_engine.models.user.User`.
- Tabela `public.users` koristi UUID primarni kljuc.
- Role: `angler` (ribolovac), `author` (autor), `admin` (administrator).
- Pri registraciji server uvek dodeljuje `angler`; klijent ne bira ulogu.
- Email je kanonski lower-case, trimovan i jedinstven.
- Polje `password_hash` nikada ne ide u javni DTO, log ili HTTP odgovor.
- Dob, datum, adresa, obavezna polja i dozvoljeni domeni vrednosti validiraju se na serveru.
- `gender` je trenutno tekst do 32 znaka; team dogovara dozvoljene vrednosti u registraciji.
- `profile_image_key` je opcioni identifikator slike, ne proizvoljan javni URL.
- Administrator ne nastaje javnom registracijom; potreban je poseban kontrolisan bootstrap.
- Lozinka se unosi pri registraciji, iako je lista polja u specifikaciji ne navodi.
- Sva javna vremena su UTC; datum rodjenja je ISO datum bez vremenske zone.
- `updated_at` se azurira preko ORM-a; direkni SQL update mora ga eksplicitno azurirati.

Postojeci `postgres-upgrade` je jedina tacka primene schema migracija.
Migracija 001 je idempotentna politika privilegija; migracija 002 kreira tabelu
i belezi verziju u administratorskoj `ctc_meta.schema_migrations`.
Migracije su transakcione; app role dobija samo CRUD nad svojom tabelom.
Ne koristiti `Base.metadata.create_all()` iz Engine-a, ne vracati CREATE app ulozi
i ne dodavati Alembic paralelno sa ovim mehanizmom bez odluke tima.

Sledece migracije: jedna nova numerisana SQL datoteka po promeni seme,
evidentirana u istoj tabeli verzija. Djordje koordinira broj i redosled.
Vec primenjenu strukturnu migraciju ne menjati; dodati novu migraciju.

## Backend organizacija

Postojece `ctc_engine` pakete prosirivati po funkcionalnostima:
- models: ORM modeli;
- routes: Flask Blueprint-i, parsiranje zahteva i HTTP odgovori;
- services: poslovna pravila i transakcije;
- repositories (po potrebi): pristup podacima;
- tests: unit/integration/security testovi.

Koristiti `get_database().session_factory()` i eksplicitne transakcije.
Ne uvoditi drugi Flask app, drugi konekcioni pool ili direktne tajne u kod.

## REST API ugovor (predlog)

Javni prefix je `/api`, same-origin preko Nginx gateway-a. Pre implementacije
Blueprint-a proveriti da li gateway cuva prefix ili ga skida; javni URL ostaje isti.

| Metoda | Javni URL | Vlasnik |
| --- | --- | --- |
| POST | /api/auth/register | Djuka |
| POST | /api/auth/login | Denis |
| POST | /api/auth/logout | Denis |
| GET, PATCH | /api/users/me | Djuka |
| POST | /api/users/me/author-requests | Djuka |
| GET | /api/admin/users | Djuka |
| DELETE | /api/admin/users/{id} | Djuka |
| GET | /api/admin/author-requests | Djuka |
| PATCH | /api/admin/author-requests/{id} | Djuka |
| GET, POST | /api/locations | Pavle |
| GET, PATCH, DELETE | /api/locations/{id} | Pavle |

Zajednicki JSON ugovor za greske: `{"error":{"code":"invalid_input","message":"..."}}`.
Koristiti `ctc_engine.api_errors.api_error` za kontrolisane greske.
Statusi: 400 nevalidan zahtev, 401 nedostaje ili je nevalidna autentifikacija,
403 nema dozvole, 404 ne postoji ili nije vidljiv resurs, 409 konflikt,
429 ogranicenje prijave, 503 privremeno nedostupna infrastruktura.
Ne vracati detalje izuzetaka ili SQL poruke.
Dogovoriti payload-e i response modele u issue-u pre kodiranja.
Za zajednicki JSON klijent uspesne operacije vracaju JSON (ukljucujuci logout/delete);
ne koristiti 204 bez posebne obrade.

Auth ugovor: Denis obezbedjuje zajednicku validaciju Bearer JWT-a i pristup
proverenom identitetu. Role ne uzimati iz request body-ja. Djuka i Pavle
koriste isti mehanizam; provera vlasnistva i aktuelnih dozvola je na serveru.
Za token i password hash izabrati standardne biblioteke i usaglasiti lockfile
sa Djordjem. Ne cuvati JWT u localStorage kao podrazumevani pristup.
Redis kljucevi moraju koristiti dozvoljeni prefix `ctc:`; testirati konkurentne
neuspele prijave i istek blokade. Ako su potrebne dodatne Redis komande,
prosirenje ACL-a ide kroz review.

## Frontend organizacija

Jedna React aplikacija, moduli u `client/src/features/auth`,
`client/src/features/users`, `client/src/features/locations`.
Zajednicki HTTP klijent je `client/src/shared/api.ts`; validira rezultat
pomocu decoder funkcije, a ne slepe type assertion.
Dekoderi rade sa nepoznatim JSON vrednostima (`unknown` na granici).
Ne koristiti `any`. Token se dodaje kroz request headers na jednom mestu.

Rute dogovoriti: /login, /register, /profile, /admin/users, /locations,
/locations/{id}, /locations/new. Jedan zajednicki router i layout dodati
u prvom feature PR-u zajedno sa stvarnim stranicama; ne dodavati lazne
ekrane ili tri nezavisna routera. Postojeci minimalni App ostaje funkcionalan.
Vite development proxy koristi gateway na loopback portu 8080; Docker
build koristi relativne /api URL-ove.

## Redosled rada i integracija

1. Merge zajednicke osnove, posle zelenog CI-ja i nezavisnog odobrenja.
2. Svi kreiraju feature grane iz novog main-a.
3. Djuka priprema registraciju na zajednickom modelu; Denis dogovara
   password-hashing ugovor sa Djukom pre implementacije login-a.
4. Pavle razvija lokacije koristeci zajednicki korisnicki ID i ugovor
   autorizacije; stvarni auth middleware integrise posle prvog Auth PR-a.
5. Svaki modul isporucuje backend, UI, pozitivne i negativne testove.
6. Posle svakog merge-a ostali osvazavaju grane.
7. Pavle vodi zajednicku E2E proveru: registracija -> prijava -> zahtev za autora
   -> odobrenje -> nova lokacija -> drugi korisnik ne moze da je menja
   -> odjava -> opozvani token odbijen.
8. Finalna KT1 demonstracija i provera prema stvarnom kriterijumu asistenta.

Grane: `feat/kt1-auth`, `feat/kt1-users`, `feat/kt1-locations`.
Merge samo kroz PR, sve obavezne provere zelene, nezavisno odobrenje.
Djordje ne preuzima pisanje poslovnih funkcionalnosti kolega; pregleda ih.

## Definition of Done

- Zahtev iz specifikacije pokriven stvarnim UI-em i API-jem.
- Nevalidne vrednosti i neautorizovani pristup odbijeni.
- Testovi pokrivaju funkcionalno ponasanje, ne samo import modula.
- PostgreSQL schema migracija radi za novu i postojecu bazu.
- Dokumentovane nove konfiguracije, rute i proverljivi demo podaci.
- CI bez gresaka, nema tajni u Git-u, PR odobren.
