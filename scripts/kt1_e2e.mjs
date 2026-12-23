// Run from the CTC root. Only local development with SMTP disabled.
import { createRequire } from "node:module";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
const { chromium, expect } = createRequire(resolve("client/package.json"))(
    "@playwright/test",
);
const id = randomUUID().replaceAll("-", "");
const password = "Kt1!" + randomUUID();
const email = (role) => "kt1-" + role + "-" + id + "@example.com";
const baseURL = "http://127.0.0.1:8080";
function fixtures(clean) {
    const source = `
from datetime import date
from sqlalchemy import select
from ctc_engine import create_app
from ctc_engine.database import get_database
from ctc_engine.models.user import User
from ctc_engine.services.passwords import hash_password,verify_password
app=create_app()
config=app.extensions['ctc_settings']
if config.environment not in ('development','testing') or config.smtp is not None:
    raise SystemExit('Potreban lokalni development bez SMTP servera.')
password='${password}'
with app.app_context(),get_database().session_factory.begin() as s:
    for role in ('author','admin'):
        mail='kt1-'+role+'-${id}@example.com'
        user=s.scalar(select(User).where(User.email==mail))
        if ${clean ? "True" : "False"}:
            if user:
                if not verify_password(password,user.password_hash):
                    raise SystemExit('Nalog ne pripada ovom testu.')
                s.delete(user)
        elif user:
            raise SystemExit('Testni nalog postoji.')
        elif role=='admin':
            s.add(User(email=mail,password_hash=hash_password(password),role='admin',first_name='Test',last_name='Admin',date_of_birth=date(1998,1,1),gender='male',country='Srbija',street='Test',street_number='1'))
`;
    execFileSync(
        "docker",
        ["compose", "exec", "-T", "engine", "python", "-X", "utf8", "-"],
        { input: source, stdio: ["pipe", "inherit", "inherit"] },
    );
}
const button = (p, name) => p.getByRole("button", { name, exact: true });
const link = (p, name) => p.getByRole("link", { name, exact: true });
async function login(p, role) {
    await p.goto("/login");
    await p.getByLabel("Email adresa").fill(email(role));
    await p.getByLabel("Lozinka").fill(password);
    await button(p, "Prijavi se").click();
    await expect(p.getByText("Uspešno ste prijavljeni.")).toBeVisible();
}
async function logout(p) {
    await button(p, "Odjava").click();
    await expect(p.getByRole("heading", { name: "Prijava" })).toBeVisible();
}
const browser = await chromium.launch({
    headless: !process.argv.includes("--show"),
});
let seeded = false;
try {
    const p = await browser.newPage({ baseURL });
    const admin = await browser.newPage({ baseURL });
    for (const tab of [p, admin]) tab.setDefaultTimeout(12000);
    fixtures(false);
    seeded = true;
    await p.goto("/register");
    for (const [key, value] of Object.entries({
        Ime: "Pavle",
        Prezime: "Provera",
        "Email adresa": email("author"),
        "Datum rođenja": "1998-01-01",
        Država: "Srbija",
        Ulica: "Dunavska",
        Broj: "12",
        Lozinka: password,
        "Potvrda lozinke": password,
    })) {
        await p.getByLabel(key, { exact: true }).fill(value);
    }
    await p.getByLabel("Pol").selectOption("male");
    await button(p, "Registruj se").click();
    await expect(
        p.getByRole("heading", { name: "Nalog je kreiran" }),
    ).toBeVisible();
    await login(p, "author");
    await link(p, "Lokacije").click();
    await expect(
        p.getByRole("heading", { name: "Ribolovne lokacije" }),
    ).toBeVisible();
    await expect(p.getByText("+ Nova lokacija")).toHaveCount(0);
    console.log("OK 1/6 Registracija i prijava ribolovca");
    await link(p, "Profil").click();
    await button(p, "Zatraži ulogu autora").click();
    await expect(p.getByText(/čeka odluku administratora/)).toBeVisible();
    await login(admin, "admin");
    await link(admin, "Profil").click();
    await link(admin, "Zahtevi za ulogu autora").click();
    const entry = admin
        .getByRole("listitem")
        .filter({ has: admin.getByText(email("author"), { exact: true }) });
    await entry.getByRole("button", { name: /Odobri zahtev/ }).click();
    await expect(
        admin.getByText("Zahtev korisnika Pavle Provera je odobren."),
    ).toBeVisible();
    console.log("OK 2/6 Zahtev i odobrenje administratora");
    await link(p, "Lokacije").click();
    await p.getByText("+ Nova lokacija").click();
    const name = "Provera " + id;
    const field = (k) => p.locator('[name="' + k + '"]');
    for (const [key, value] of Object.entries({
        name,
        water_type: "Reka",
        latitude: "91",
        longitude: "19.85",
        target_fish: "Som, Šaran",
        season: "Leto",
        time_of_day: "Jutro",
        duration_minutes: "120",
        angler_count: "2",
        equipment: "Fider",
        bait: "Kukuruz",
        technique: "Zabaciti uz obalu",
        tags: "Provera",
    }))
        await field(key).fill(value);
    await button(p, "Sačuvaj").click();
    if (!(await field("latitude").evaluate((el) => el.validity.rangeOverflow)))
        throw Error("Koordinata nije odbijena");
    await field("latitude").fill("45.23");
    await field("image").setInputFiles({
        name: "test.png",
        mimeType: "image/png",
        buffer: Buffer.from(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=",
            "base64",
        ),
    });
    await button(p, "Sačuvaj").click();
    await expect(p.getByRole("heading", { name, exact: true })).toBeVisible();
    const image = p.getByRole("img", { name: "Slika lokacije" });
    await expect
        .poll(() => image.evaluate((el) => el.naturalWidth))
        .toBeGreaterThan(0);
    console.log("OK 3/6 Validacija, kreiranje i prikaz slike");
    await button(p, "Izmeni").click();
    await field("name").fill(name + " izmena");
    await button(p, "Sačuvaj").click();
    await expect(
        p.getByRole("heading", { name: name + " izmena" }),
    ).toBeVisible();
    await link(admin, "Lokacije").click();
    await admin.getByText(name + " izmena", { exact: true }).click();
    await expect(
        admin.getByRole("heading", { name: name + " izmena" }),
    ).toBeVisible();
    await expect(button(admin, "Izmeni")).toHaveCount(0);
    await expect(button(admin, "Obriši")).toHaveCount(0);
    console.log("OK 4/6 Izmena i pregled sa drugog naloga bez prava izmene");
    await button(p, "Obriši").click();
    await button(p, "Odustani").click();
    await expect(button(p, "Potvrdi brisanje")).toHaveCount(0);
    await button(p, "Obriši").click();
    await button(p, "Potvrdi brisanje").click();
    await expect(
        p.getByRole("heading", { name: "Ribolovne lokacije" }),
    ).toBeVisible();
    await expect(p.getByText(name + " izmena")).toHaveCount(0);
    console.log("OK 5/6 Otkazivanje i potvrda brisanja");
    await logout(p);
    await logout(admin);
    console.log("OK 6/6 Odjava oba naloga");
} finally {
    try {
        await browser.close();
    } finally {
        if (seeded) {
            fixtures(true);
            console.log("Testni nalozi uklonjeni.");
        }
    }
}
console.log("KT1 E2E: 6/6 OK");
