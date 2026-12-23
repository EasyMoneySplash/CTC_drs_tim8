# Ribolovne lokacije za KT1

Prijavljeni korisnici otvaraju /locations. Autor kreira lokaciju preko
/locations/new. Samo vlasnik sa ulogom autora može menjati ili brisati svoj unos.
Migracija 005 kreira tabelu locations, a 006 dodaje sliku. Primenjuje ih postgres-upgrade.

## API

Sve rute koriste Bearer token. GET /api/locations vraća listu pod ključem locations.
POST /api/locations kreira lokaciju. GET, PATCH i DELETE /api/locations/{id}
čitaju, menjaju i brišu jednu lokaciju. GET /api/locations/{id}/image vraća sliku.
Server određuje author_id na osnovu prijave. Za sliku se šalje multipart/form-data
sa JSON poljem payload i fajlom image (PNG, JPEG ili WEBP do 1 MiB).
Za uklanjanje slike pri izmeni pošalji remove_image=true uz payload sa podacima
lokacije. Izostavljanje slike čuva prethodnu.

## Lokalne provere

Iz korena projekta pokreni sledeće komande uz instalirane zavisnosti klijenta,
Playwright Chromium i pokrenut Docker Desktop. Koristi razvojnu bazu i prazan
CTC_SMTP_HOST. Za testove nisu potrebni postojeći nalozi.

```powershell
docker compose up -d --build --wait --wait-timeout 180
py -3.13 scripts/kt1_provera.py
node scripts/kt1_e2e.mjs --show
```

API skripta proverava dva autora i ribolovca, validaciju, slike i vlasništvo.
Na kraju poništava testnu PostgreSQL transakciju. Redis ključevi za opozvane
tokene ističu zasebno.

Playwright koristi lokalni gateway na http://127.0.0.1:8080 i dve odvojene
sesije. Pravi privremenog administratora, registruje ribolovca, šalje i odobrava
zahtev za autora, proverava unos, izmenu, prikaz slike, brisanje i odjavu.
Privremene naloge uklanja u završnom koraku. Prinudni prekid procesa može
ostaviti testne podatke. Bez --show test radi u pozadini.

Obe provere očekuju 6/6 OK. Pokreću se posebno od npm run e2e.
