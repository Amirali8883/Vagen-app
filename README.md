# Vågen-match

Vågen-match er en sosial webapplikasjon for elever på Vågen videregående
skole. Elever kan opprette en konto, lage en profil, oppdage andre elever og
sende private meldinger.

Applikasjonen er laget som en prototype. Målet har vært å vise en tydelig
brukerflyt, server-side validering, sikker passordlagring og en løsning som
kan kjøres med PostgreSQL i Docker.

## Funksjonalitet

Brukere kan:

- registrere seg med et unikt brukernavn og passord
- logge inn og ut
- redigere profilbilde, bildegalleri, linje og trinn eller avgangsår
- velge om kjønn skal vises og legge til en kort bio, interesser og hva de ser etter
- forhåndsvise profilkortet mens de redigerer
- endre brukernavn og passord, eller sette profilen på pause i Oppdag
- se andre profiler i Oppdag ut fra egne private preferanser
- åpne en privat chat med en annen bruker
- hente tidligere meldinger og motta nye meldinger i sanntid

Profilen vises til andre innloggede brukere i Oppdag, avhengig av synlighet
og preferanser. Brukeren kan se sin egen profil under «Forhåndsvisning».

## Teknologier

- **Python 3.12**
- **Flask** for HTTP-ruter og HTML-rendering
- **Flask-SocketIO** for sanntidsmeldinger
- **Jinja** for dynamisk innhold i malene
- **PostgreSQL** for brukere, profiler, profilbilder og meldinger
- **psycopg** for tilkobling til PostgreSQL
- **Pillow** for behandling av profilbilder
- **HTML, CSS og JavaScript** for brukergrensesnittet
- **Docker Compose** for lokal kjøring med webserver og database

Passord lagres ikke i klartekst. `werkzeug.security` brukes til å lage og
kontrollere passord-hasher.

## Prosjektstruktur

```text
.
├── app.py                 # Flask-applikasjon, ruter, validering og databasekall
├── profile_data.py        # Profilvalg, validering og bildebehandling
├── migrations/            # Versjonerte PostgreSQL-migreringer
├── templates/             # Jinja-maler for sidene
│   ├── base.html          # Felles HTML-ramme for forsiden
│   └── _navbar.html       # Felles navigasjonsmeny
├── static/
│   ├── css/               # Felles og sidespesifikke stilark
│   └── js/                # Klientkode for blant annet profiler og chat
├── Dockerfile             # Image for webapplikasjonen
├── docker-compose.yml     # Web- og PostgreSQL-tjeneste
└── pyproject.toml         # Python-avhengigheter og prosjektmetadata
```

### Stilark

`static/css/style.css` inneholder felles tema, navigasjon, bunntekst og kontroller.
Forsiden bruker `home.css` og `swipe-preview.css`. Oppdag, informasjon, konto
og chat bruker henholdsvis `discover.css`, `information.css`, `account.css` og
`chat.css`. Min profil bruker i tillegg `profile.css`. Mobilregler ligger
sammen med stilene de tilpasser.

Hver sidemal angir egne stilark i `page_styles`. `templates/_page_styles.html`
laster det felles stilarket først.

## Kom i gang med Docker

### Forutsetninger

- Docker Desktop med Docker Compose
- Git, hvis prosjektet skal klones

Noen sentrale deler er:

- `register()` håndterer oppretting av brukere.
- `login()` kontrollerer brukernavn og passord.
- `profile()` viser og lagrer profilinformasjon.
- `discover()` finner og viser andre profiler.
- `get_db()` åpner en PostgreSQL-tilkobling, og `init_db()` kjører migreringer.

Flask-ruter bestemmer hvilken funksjon som skal kjøre når brukeren besøker en bestemt adresse, for eksempel `/login`, `/profile` eller `/discover`.

## Felles navigasjonsmeny

Navigasjonsmenyen ligger i [`templates/_navbar.html`](./templates/_navbar.html).
Den er laget som en egen Jinja-partial, slik at menyen bare trenger å
vedlikeholdes på ett sted. Når en lenke skal legges til eller endres, gjøres
endringen derfor i `_navbar.html`, ikke i hver enkelt side.

Alle sidene bruker mal-arv:

```jinja
{% extends "base.html" %}
```

`base.html` inkluderer navigasjonsmenyen og bunnteksten:

```jinja
{% include "_navbar.html" %}
{% include "_footer.html" %}
```

Menyen bruker Flask/Jinja-verdier til å tilpasse seg siden og brukeren:

- `request.endpoint` markerer siden som vises med `aria-current="page"`.
- Innloggede brukere får «Min side» og «Logg ut».
- Flask-rutene håndterer innlogging når en side krever det. I `DEV_MODE` er
  Oppdag tilgjengelig for forhåndsvisning.

Det betyr at sidene deler både samme markup, samme lenker og samme
innloggingslogikk. Hvis en ny side skal ha menyen, kan den enten arve
`base.html` eller inkludere `{% include "_navbar.html" %}` dersom siden har
sin egen HTML-struktur.

## 7. Validering og brukerfeedback

En viktig del av appen er at brukeren får beskjed når noe er feil. Eksempler på validering er:

- navn kan ikke være tomt eller lengre enn 60 tegn
- alder må være mellom 16 og 67 år
- linjen må være valgt fra listen over gyldige linjer
- et egendefinert kjønn krever en beskrivelse på opptil 60 tegn
- brukernavn må være unikt

Innlogging bruker Flask `flash()` for feilmeldinger. Min profil viser
meldinger ved feltene som må rettes.

## 8. Design og brukeropplevelse

Designet bruker en lys bakgrunn med rosa detaljer. Dette gir appen et vennlig og sosialt uttrykk.

Jeg har lagt vekt på:

- enkel navigasjon
- tydelige knapper
- korte skjemaer
- god avstand mellom elementene
- et språk som er lett å forstå
- et design som fungerer på både store og små skjermer

Målet er at brukeren skal forstå hva appen gjør uten å måtte lese mye informasjon først.

### Animasjonsregler

- Nye flater starter på skala `0.97` og opasitet `0`. Ved trykk går knapper til `scale: 0.97` med `150ms ease-out`.
- Ved avvist innlogging blir passordfeltet rødt og ristes horisontalt over `360ms` med avstandene `0, -10, 10, -6, 6, -3, 0px`.
- Skyv inn neste eller forrige steg fra retningen brukeren beveger seg i. Bruk `transform` til bevegelse og `interpolate-size: allow-keywords` for høydeoverganger til `auto` i trekkspill.
- Slå av overganger med `.theme-switching` under temabytte. Vent før første verktøytips, og vis de neste umiddelbart mens verktøytipsene er aktive.
- Bruk slippfarten som startfart i en dempet fjær ved sveip og dra. La motstanden øke gradvis forbi begge ender av en karusell.
- Respekter `prefers-reduced-motion` for bevegelse og animasjoner. Vis fortsatt feilmeldinger og andre tilstander.

Foto på forsiden:

- Kantina, foto av Ole Harald Dale for [Bygg.no](https://byggeprosjekter.bygg.no/2010-bildekarusell-prosjekter/vagen-vgs/2443351).
- Passasjen, foto fra [Sandnes kulturskole](https://www.sandneskulturskole.no/om-oss/her-finner-du-oss/).
- Skolebygget ved vannet, foto av Hyperfox246 på [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:V%C3%A5gen_VGS.jpg) (CC0).

## 9. Hva som fungerer bra

Det som fungerer bra i løsningen er:

- brukerflyten er enkel å følge
- registrering og innlogging fungerer sammen
- brukeren kan lagre og oppdatere profilen sin
- bare innloggede brukere får tilgang til profil- og discover-sidene
- passord blir hashet før lagring
- profilene blir presentert på en oversiktlig måte
- løsningen er lett å videreutvikle

## 10. Begrensninger ved prototypen

Siden dette er en prototype, har løsningen noen begrensninger:

- Oppdag har kjønnsbaserte preferanser, med søk og flere filtre som mulige utvidelser
- det finnes ikke e-postbekreftelse eller glemt passord
- løsningen har ikke et ferdig system for rapportering eller blokkering
- sikkerhet og personvern må styrkes før appen kan brukes i produksjon

## 11. Mulig videreutvikling

Hvis jeg skulle jobbet videre med prosjektet, ville jeg prioritert:

1. Legge til søk og filtrering på linje, trinn og interesser.
2. Lage funksjoner for å blokkere og rapportere brukere.
3. Forbedre tilgjengelighet, blant annet tastaturnavigasjon og tydeligere kontraster.

## 12. Avslutning

Vågen-match er en enkel prototype som viser hvordan en webapplikasjon kan hjelpe elever med å bli kjent med andre på skolen.

Løsningen har validering på serveren og bruker PostgreSQL til kontoer, profiler, bilder og meldinger.

## 13. Kjør med Docker Compose og PostgreSQL

Appen bruker PostgreSQL når den kjører med Docker Compose. `web`-containeren
kobler til `db`-containeren gjennom `DATABASE_URL` og kjører databasemigreringer
ved oppstart. Data ligger i Docker-volumet `postgres_data`.

Lag en lokal fil som heter `secret.env`. Filen skal ikke committes eller deles:

```env
SECRET_KEY=generer-en-lang-tilfeldig-verdi
DB_PASSWORD=generer-en-annen-lang-tilfeldig-verdi
```

Bruk en egen, tilfeldig `SECRET_KEY` med minst 32 tegn. For en ny database kan
du generere to ulike verdier ved å kjøre kommandoen nedenfor to ganger. Bruk
det eksisterende databasepassordet hvis `postgres_data` allerede er opprettet.

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Start webapplikasjonen og PostgreSQL.

```bash
docker compose --env-file secret.env up -d --build
```

Åpne [http://localhost:5000](http://localhost:5000). Webtjenesten kjører med
Gunicorn. Bruk samme `SECRET_KEY` ved omstart. Ved drift over HTTPS setter du
`SESSION_COOKIE_SECURE=1` i `secret.env` for å sende øktkaken bare over HTTPS.

Ved oppgradering fra versjonen med brukernavn som databasenøkkel, stopp den
gamle webtjenesten og ta en databasebackup før du bygger og starter den nye.
Migrering `001` bevarer kontoer, profiler og meldinger. Alle brukere må logge
inn på nytt én gang etter oppgraderingen.

Nyttige kommandoer:

```bash
docker compose --env-file secret.env ps
docker compose --env-file secret.env logs -f web
docker compose --env-file secret.env down
```

`docker compose down` stopper og fjerner containerne, men beholder normalt
volumet. Bruk `docker compose down -v` bare hvis databasen og alle dataene
skal slettes.

## Lokal utvikling på Windows

Kjør din lokale `run.bat` hvis du har den, eller bruk disse PowerShell-kommandoene
fra prosjektmappen med [uv](https://docs.astral.sh/uv/) installert.

```powershell
$env:DEV_MODE = '1'
$env:DEBUG = '1'
uv run --locked app.py
```

Åpne [http://127.0.0.1:5000](http://127.0.0.1:5000). Serveren lytter bare lokalt.
`DEBUG=1` slår på automatisk omlasting ved kodeendringer. Bruk Oppdag og «Send
melding» for å se eksempelprofiler og en chat-forhåndsvisning. «Min profil»
lar deg prøve redigering og forhåndsvisning med eksempeldata. Bruk Docker
Compose for å teste registrering, innlogging, lagring av profiler og ekte chat.

## Brukerflyt

1. På forsiden velger brukeren registrering eller innlogging.
2. Ved registrering må brukernavnet være ledig og ha 3–30 tegn. Nye passord må
   ha 15–128 tegn.
3. Under «Min profil» kan brukeren redigere bilder, profilopplysninger,
   interesser og preferanser. «Forhåndsvisning» viser hvordan endringene vil
   se ut etter lagring.
4. Under «Konto og sikkerhet» kan brukeren sjekke om et brukernavn er ledig,
   endre brukernavn eller passord og sette profilen på pause i Oppdag.
5. Oppdag viser synlige profiler etter brukerens private preferanser. Et
   kjønnsfilter viser bare profiler som har valgt å vise det valgte kjønnet.
6. Fra en profil kan brukeren åpne «Send melding». Meldinger på mellom 1 og
   2000 tegn lagres i PostgreSQL og sendes til chatten i sanntid.
7. «Logg ut» fjerner innloggingsøkten og sender brukeren tilbake til forsiden.

## Hvordan koden er bygget opp

Hovedlogikken ligger i [`app.py`](./app.py):

- `/` viser forsiden.
- `/register` håndterer registrering.
- `/login` håndterer innlogging og oppretter en Flask-session.
- `/user` viser siden for innloggede brukere.
- `/profile` viser og lagrer profilinformasjon, og har faner for forhåndsvisning og konto.
- `/account/username`, `/account/password` og `/account/discovery` lagrer kontoendringer.
- `/api/account/username-availability` sjekker om et brukernavn er ledig.
- `/profile-photos/<photo_id>` leverer bilder etter en tilgangssjekk.
- `/discover` henter andre profiler.
- `/chat/by-id/<user_id>` viser privat chat. Eldre brukernavnlenker slår opp gjeldende brukernavn.
- `/api/conversations/by-id/<user_id>` returnerer tidligere meldinger som JSON.
- `POST /logout` avslutter økten.
- Socket.IO-hendelsene `join_room` og `send_private_message` håndterer
  private rom og nye meldinger.

Ved oppstart oppretter `init_db()` basistabellene ved behov og kjører
versjonerte SQL-migreringer i en transaksjon. Konto-ID-er knytter brukere,
profiler og meldinger sammen når et brukernavn endres. En konto som slettes
tar med seg tilhørende profil, bilder og meldinger gjennom `ON DELETE CASCADE`.

Profilbilder behandles til JPEG uten originalens metadata og lagres i
PostgreSQL. Portalen støtter ett profilbilde og opptil fem galleribilder.

### Tester

Kjør `uv run --locked python -m unittest discover -s tests -v`. Sett
`PORTAL_TEST_DATABASE_URL` til en separat PostgreSQL-testdatabase for å
inkludere integrasjonstestene. De oppretter og rydder opp i et eget skjema.

## Begrensninger og videreutvikling

Dette er fortsatt en prototype. Før produksjonsbruk bør prosjektet blant annet:

- få funksjoner for rapportering og blokkering
- få profilsøk og flere filtre
- få e-postbekreftelse og funksjon for glemt passord
- få bedre tilgjengelighet og flere automatiserte tester
- få en plan for sikkerhetskopiering, overvåking og databasevedlikehold

`SECRET_KEY`, `DB_PASSWORD` og andre hemmeligheter skal alltid komme fra
miljøvariabler eller en lokal hemmelighetsfil. Hemmeligheter som har blitt
delt eller committet må roteres.

## Sikkerhetskopiering

Ta sikkerhetskopi av PostgreSQL før vedlikehold eller produksjonsendringer:

```bash
docker compose --env-file secret.env exec -T db \
  pg_dump -U vagen_user -d vagen_match > vagen_match.sql
```

Sikkerhetskopien inkluderer profilbilder og andre personopplysninger og må
behandles konfidensielt.
hilsen Amir og Andreas!
