from contextlib import contextmanager
from datetime import date, timedelta
import importlib
import os
from pathlib import Path
import re
from secrets import compare_digest, token_hex
from uuid import uuid4

from flask import Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from flask_socketio import SocketIO, disconnect, emit, join_room

from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import generate_password_hash, check_password_hash

import profile_data

# DEV_MODE=1 skips the database entirely so you can work on HTML/CSS locally
# without needing a running PostgreSQL server.
DEV_MODE = os.environ.get("DEV_MODE", "0") == "1"

if __name__ == '__main__' and not DEV_MODE:
    raise SystemExit("Use Docker Compose for PostgreSQL or set DEV_MODE=1 for a local preview.")

RELOAD = os.environ.get("DEBUG", "0") == "1"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SECRET_KEY = token_hex(32) if DEV_MODE else os.environ.get("SECRET_KEY", "").strip()

if not DEV_MODE and len(SECRET_KEY) < 32:
    raise RuntimeError("Set SECRET_KEY to a randomly generated value of at least 32 characters.")
if not DEV_MODE and not DATABASE_URL:
    raise RuntimeError("Set DATABASE_URL before starting Vågen-match with PostgreSQL.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    DEBUG=False,
    TEMPLATES_AUTO_RELOAD=DEV_MODE,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1" and not DEV_MODE,
    MAX_CONTENT_LENGTH=512 * 1024,
    MAX_FORM_PARTS=100,
)
socketio = SocketIO(app)
app.jinja_env.globals["DEV_MODE"] = DEV_MODE

DEV_PREVIEW_PROFILES = [
    {
        "username": "demo_mina",
        "name": "Mina",
        "age": 17,
        "linje": "Vg2 - Studiespesialisering",
        "gender": "women",
    },
    {
        "username": "demo_noah",
        "name": "Noah",
        "age": 18,
        "linje": "Vg3 - Informasjonsteknologi",
        "gender": "man",
    },
    {
        "username": "demo_emilie",
        "name": "Emilie",
        "age": 16,
        "linje": "Vg1 - Kunst, design og arkitektur",
        "gender": "other",
    },
]
DEV_PREVIEW_USERNAMES = {profile["username"] for profile in DEV_PREVIEW_PROFILES}
DEV_PREVIEW_CHATS = [
    {"username": "demo_mina", "last_message": "Hei! Hvordan går det?"},
    {"username": "demo_noah", "last_message": "Vi sees på skolen!"},
    {"username": "demo_emilie", "last_message": "Det høres bra ut."},
]
DEV_PREVIEW_MESSAGES = [
    {"sender_id": "demo_mina", "content": "Hei! Hvordan går det?"},
    {"sender_id": "demo_you", "content": "Det går bra, takk!"},
    {"sender_id": "demo_mina", "content": "Så hyggelig å høre."},
]

# Load the optional database driver dynamically so editors that do not have
# the project's dependencies installed do not report a false missing import.
if not DEV_MODE:
    psycopg = importlib.import_module("psycopg")
    dict_row = importlib.import_module("psycopg.rows").dict_row


@contextmanager
def get_db():
    if DEV_MODE:
        raise RuntimeError("Database is disabled in DEV_MODE")
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connection:
        yield connection


def init_db():
    if DEV_MODE:
        print("DEV_MODE: skipping database init")
        return
    with get_db() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(716583210)")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        if connection.execute("SELECT 1 FROM schema_migrations WHERE version = 1").fetchone():
            return
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username VARCHAR(30) PRIMARY KEY,
                password_hash TEXT NOT NULL,
                created_at DATE NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                username VARCHAR(30) PRIMARY KEY REFERENCES users(username)
                    ON DELETE CASCADE,
                name VARCHAR(60) NOT NULL,
                age INTEGER NOT NULL CHECK (age BETWEEN 16 AND 67),
                linje TEXT NOT NULL,
                gender VARCHAR(20) NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id BIGSERIAL PRIMARY KEY,
                sender_id VARCHAR(30) NOT NULL REFERENCES users(username)
                    ON DELETE CASCADE,
                recipient_id VARCHAR(30) NOT NULL REFERENCES users(username)
                    ON DELETE CASCADE,
                content TEXT NOT NULL CHECK (char_length(content) BETWEEN 1 AND 2000),
                timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CHECK (sender_id <> recipient_id)
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS messages_conversation_timestamp_idx
            ON messages (sender_id, recipient_id, timestamp)
            """
        )
        migration = Path(__file__).with_name("migrations") / "001_profile_account_portal.sql"
        connection.execute(migration.read_text(encoding="utf-8"))
        connection.execute("INSERT INTO schema_migrations (version) VALUES (1)")


init_db()

LINJE_OPTIONS = [
       # Studiespesialisering
    "Vg1 - Studiespesialisering",
    "Vg2 - Studiespesialisering",
    "Vg3 - Studiespesialisering",

    # Informasjonsteknologi og medieproduksjon
    "Vg1 - Informasjonsteknologi og medieproduksjon",
    "Vg2 - Informasjonsteknologi",
    "Vg2 - Medieproduksjon",
    "Vg3 - IT-driftsfaget",
    "Vg3 - Innholdsproduksjonsfaget",

    # Kunst, design og arkitektur
    "Vg1 - Kunst, design og arkitektur",
    "Vg2 - Kunst, design og arkitektur",
    "Vg3 - Kunst, design og arkitektur",

    # Musikk, dans og drama
    "Vg1 - Musikk, dans og drama",
    "Vg2 - Musikk",
    "Vg2 - Dans",
    "Vg2 - Drama",
    "Vg3 - Musikk",
    "Vg3 - Dans",
    "Vg3 - Drama",

    # Other programmes (examples)
    "Vg1 - Elektro og datateknologi",
    "Vg2 - Elenergi og ekom",
    "Vg1 - Teknologi- og industrifag",
    "Vg2 - Industriteknologi",
    "Vg1 - Helse- og oppvekstfag",
    "Vg2 - Barne- og ungdomsarbeiderfag",
    "Vg1 - Bygg- og anleggsteknikk",
    "Vg1 - Salg, service og reiseliv",
    
]



PROGRAMMES = tuple(dict.fromkeys(option.split(" - ", 1)[1] for option in LINJE_OPTIONS))
USERNAME_PATTERN = re.compile(r"[a-z0-9_]{3,30}")
USERNAME_RULE = "Bruk 3–30 tegn med a–z, 0–9 eller understrek."
PASSWORD_RULE = "Bruk et passord på 15–128 tegn som er vanskelig å gjette."
COMMON_PASSWORDS = {
    "password", "passord", "passord123", "passord123456789", "password123456789",
    "123456789012345", "1234567890123456", "123456789123456789", "0123456789012345",
    "qwertyuiopasdfgh", "qwertyuiopasdfghjkl", "abcdefghijklmnopqrstuvwxyz",
    "correcthorsebatterystaple", "thisismypassword", "detteermittpassord",
    "letmeinletmeinletmein", "iloveyouiloveyou", "adminadminadmin",
    "changemechangeme", "passwordpassword", "passordpassordpassord",
}
MAX_BIGINT = (1 << 63) - 1
PROTECTED_PAGES = {"user", "profile", "discover", "chat", "chat_by_id", "logout",
                   "change_username", "change_password", "change_discovery"}
PRIVATE_RESPONSES = PROTECTED_PAGES | {
    "login", "register", "profile_photo", "username_availability",
    "conversation_history", "conversation_history_by_id",
}
DEMO_ACCOUNT = {"username": "demo_you", "discovery_paused": False}
DEMO_PROFILE = {
    "name": "Nora", "age": 17, "linje": "Medieproduksjon", "education_year": "Vg2",
    "gender": "women", "show_gender": False, "bio": "Jeg liker å ta bilder og dra på konserter.",
    "connection_intents": ["meet_people"], "attraction_preferences": ["everyone"],
    "interest_slugs": ["photo", "concerts", "board_games"], "revision": 0,
}


def username_value(value):
    return value.strip().lower()


def valid_legacy_username(username):
    return 1 <= len(username) <= 30 and "\x00" not in username


def password_error(password, username):
    if not 15 <= len(password) <= 128:
        return PASSWORD_RULE
    candidate = password.strip().casefold()
    common_word = re.sub(r"[\d\s!@#$._-]+$", "", candidate)
    if (
        candidate in COMMON_PASSWORDS
        or common_word in {"password", "passord", "qwerty", "administrator", "vågenmatch", "vagenmatch"}
        or candidate == username.casefold()
        or len(set(candidate)) < 3
        or candidate.isdecimal()
    ):
        return "Dette passordet er lett å gjette. Velg en lengre, unik passfrase."
    return None


def nonnegative_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,19}", value):
        return None
    number = int(value)
    return number if number <= MAX_BIGINT else None


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = token_hex(32)
    return session["csrf_token"]


def valid_csrf(value):
    expected = session.get("csrf_token")
    return bool(expected and isinstance(value, str) and value.isascii() and compare_digest(expected, value))


app.jinja_env.globals["csrf_token"] = csrf_token


def session_account(connection, *, lock=False):
    account_id = session.get("user_id")
    version = session.get("auth_version")
    if not isinstance(account_id, int) or not isinstance(version, int):
        return None
    lock_clause = " FOR NO KEY UPDATE" if lock else ""
    return connection.execute(
        "SELECT id, username, discovery_paused, auth_version FROM users "
        "WHERE id = %s AND auth_version = %s" + lock_clause,
        (account_id, version),
    ).fetchone()


def wants_json():
    return request.accept_mimetypes.best_match(("text/html", "application/json")) == "application/json"


def login_required_response():
    if wants_json() or request.path.startswith("/api/"):
        return jsonify(error="Logg inn på nytt for å fortsette."), 401
    return redirect(url_for("login"), code=303 if request.method == "POST" else 302)


@app.before_request
def load_account_and_protect_forms():
    g.account = None
    if request.endpoint == "static":
        return
    if not DEV_MODE and "user_id" in session:
        with get_db() as connection:
            g.account = session_account(connection)
        if g.account is None:
            session.clear()
    if not DEV_MODE and request.endpoint in PROTECTED_PAGES and g.account is None:
        return login_required_response()
    if request.method != "POST" or request.endpoint is None:
        return
    if request.endpoint == "profile":
        request.max_content_length = 50 * 1024 * 1024
    if valid_csrf(request.form.get("csrf_token")):
        return
    message = "Skjemaet har utløpt. Last inn siden på nytt og prøv igjen."
    if wants_json():
        return jsonify(error=message), 400
    if request.endpoint in {"login", "register"}:
        flash(message)
        return render_template(f"{request.endpoint}.html"), 400
    flash(message)
    tab = "account" if request.endpoint.startswith("change_") else "edit"
    return redirect(url_for("profile", tab=tab), code=303)


@app.after_request
def prevent_private_caching(response):
    if request.endpoint in PRIVATE_RESPONSES:
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.errorhandler(RequestEntityTooLarge)
def oversized_request(_error):
    message = "Opplastingen er for stor. Bruk bilder på maks 8 MB hver."
    if wants_json():
        return jsonify(error=message), 413
    if request.endpoint == "profile":
        return render_portal(errors={"photos": message}), 413
    return message, 413


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/informasjon")
def site_information():
    return render_template("information.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")
    if DEV_MODE:
        flash("Kontoer kan opprettes når appen er koblet til PostgreSQL.")
        return redirect(url_for("register"), code=303)

    username = username_value(request.form.get("name", ""))
    password = request.form.get("password", "")
    error = USERNAME_RULE if not USERNAME_PATTERN.fullmatch(username) else password_error(password, username)
    if error:
        flash(error)
        return redirect(url_for("register"), code=303)

    with get_db() as connection:
        inserted = connection.execute(
            """
            INSERT INTO users (username, password_hash, created_at)
            VALUES (%s, %s, %s) ON CONFLICT ON CONSTRAINT users_username_key DO NOTHING
            RETURNING id
            """,
            (username, generate_password_hash(password), date.today()),
        ).fetchone()
    if not inserted:
        flash("Brukernavnet er allerede i bruk.")
        return redirect(url_for("register"), code=303)
    flash("Kontoen din er opprettet! Du kan logge inn.", "success")
    return redirect(url_for("login"), code=303)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    if DEV_MODE:
        flash("Innlogging krever PostgreSQL. Du kan prøve Min profil i lokal forhåndsvisning.")
        return redirect(url_for("login"), code=303)
    username = username_value(request.form.get("name", ""))
    password = request.form.get("password", "")
    user = None
    if valid_legacy_username(username):
        with get_db() as connection:
            user = connection.execute(
                "SELECT id, password_hash, auth_version FROM users WHERE username = %s",
                (username,),
            ).fetchone()
    if user and check_password_hash(user["password_hash"], password):
        session.clear()
        session["user_id"] = user["id"]
        session["auth_version"] = user["auth_version"]
        return redirect(url_for("user"), code=303)
    flash("Feil brukernavn eller passord.", "invalid-credentials")
    return redirect(url_for("login"), code=303)


@app.route("/user")
def user():
    if not g.account:
        return login_required_response()
    return render_template("user.html", name=g.account["username"])


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"), code=303)


def use_rate_limit(connection, user_id, scope, maximum, window_seconds):
    row = connection.execute(
        """
        INSERT INTO account_rate_limits AS limits (user_id, scope, window_started_at, attempts)
        VALUES (%(user_id)s, %(scope)s, statement_timestamp(), 1)
        ON CONFLICT (user_id, scope) DO UPDATE SET
            attempts = CASE WHEN limits.window_started_at + %(window)s <= statement_timestamp()
                            THEN 1 ELSE least(limits.attempts + 1, %(maximum)s + 1) END,
            window_started_at = CASE WHEN limits.window_started_at + %(window)s <= statement_timestamp()
                                     THEN statement_timestamp() ELSE limits.window_started_at END
        RETURNING attempts, ceil(EXTRACT(EPOCH FROM (
            window_started_at + %(window)s - statement_timestamp()
        )))::int AS retry_after
        """,
        {"user_id": user_id, "scope": scope, "window": timedelta(seconds=window_seconds), "maximum": maximum},
    ).fetchone()
    return max(1, row["retry_after"]) if row["attempts"] > maximum else 0


@app.get("/api/account/username-availability")
def username_availability():
    if not g.account:
        return login_required_response()
    username = username_value(request.args.get("username", ""))
    with get_db() as connection:
        retry_after = use_rate_limit(connection, g.account["id"], "username_check", 30, 60)
        if retry_after:
            return jsonify(error="Vent litt før du sjekker flere brukernavn."), 429, {"Retry-After": str(retry_after)}
        if username == g.account["username"]:
            return jsonify(status="current", available=True)
        if not USERNAME_PATTERN.fullmatch(username):
            return jsonify(status="invalid", available=False)
        taken = connection.execute("SELECT 1 FROM users WHERE username = %s", (username,)).fetchone()
    return jsonify(status="taken" if taken else "available", available=not taken)


def account_failure(section, field, message, status=422, *, retry_after=0, username=""):
    if wants_json():
        response = jsonify(errors={field: message})
    else:
        response = app.make_response(render_portal(
            tab="account", account_errors={section: {field: message}}, attempted_username=username,
        ))
    response.status_code = status
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response


def credential_change(section):
    if DEV_MODE:
        return account_failure(section, "current_password", "Kontoendringer krever PostgreSQL.", 403)
    username = username_value(request.form.get("username", ""))
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    problem = None
    new_version = None
    retry_after = 0
    with get_db() as connection:
        account = session_account(connection, lock=True)
        if not account:
            return login_required_response()

        if section == "username" and username != account["username"] and not USERNAME_PATTERN.fullmatch(username):
            problem = ("username", USERNAME_RULE, 422)
        elif section == "password" and new_password != request.form.get("confirm_password", ""):
            problem = ("confirm_password", "Passordene må være like.", 422)
        elif section == "password" and (error := password_error(new_password, account["username"])):
            problem = ("new_password", error, 422)

        if not problem:
            retry_after = use_rate_limit(connection, account["id"], "verify_password", 5, 900)
            if retry_after:
                problem = ("current_password", "For mange forsøk. Vent før du prøver igjen.", 429)
            else:
                old_hash = connection.execute(
                    "SELECT password_hash FROM users WHERE id = %s", (account["id"],),
                ).fetchone()["password_hash"]
                if not check_password_hash(old_hash, current_password):
                    problem = ("current_password", "Det nåværende passordet er feil.", 422)
                elif section == "password":
                    if new_password == current_password:
                        problem = ("new_password", "Velg et annet passord enn det du bruker nå.", 422)
                    else:
                        row = connection.execute(
                            "UPDATE users SET password_hash = %s, auth_version = auth_version + 1 "
                            "WHERE id = %s RETURNING auth_version",
                            (generate_password_hash(new_password), account["id"]),
                        ).fetchone()
                        new_version = row["auth_version"]
                elif username != account["username"]:
                    try:
                        with connection.transaction():
                            connection.execute("UPDATE users SET username = %s WHERE id = %s", (username, account["id"]))
                    except psycopg.errors.UniqueViolation as exc:
                        if exc.diag.constraint_name != "users_username_key":
                            raise
                        problem = ("username", "Brukernavnet er allerede i bruk.", 409)

    if problem:
        field, message, status = problem
        return account_failure(section, field, message, status, retry_after=retry_after, username=username)
    if new_version is not None:
        session["auth_version"] = new_version
        session["csrf_token"] = token_hex(32)

    message = "Passordet er endret." if section == "password" else "Brukernavnet er lagret."
    if wants_json():
        return jsonify(message=message, username=username if section == "username" else None, csrf_token=csrf_token())
    flash(message, "success")
    return redirect(url_for("profile", tab="account"), code=303)


@app.post("/account/username")
def change_username():
    return credential_change("username")


@app.post("/account/password")
def change_password():
    return credential_change("password")


@app.post("/account/discovery")
def change_discovery():
    if DEV_MODE:
        return account_failure("discovery", "paused", "Kontoendringer krever PostgreSQL.", 403)
    paused = request.form.get("paused")
    if paused not in {"0", "1"}:
        return account_failure("discovery", "paused", "Velg om profilen skal vises i Oppdag.")
    with get_db() as connection:
        account = session_account(connection, lock=True)
        if not account:
            return login_required_response()
        connection.execute("UPDATE users SET discovery_paused = %s WHERE id = %s", (paused == "1", account["id"]))
    message = "Profilen er skjult i Oppdag." if paused == "1" else "Profilen kan vises i Oppdag."
    if wants_json():
        return jsonify(message=message, paused=paused == "1")
    flash(message, "success")
    return redirect(url_for("profile", tab="account"), code=303)



def private_room(account, recipient_id):
    return f'chat:{account["id"]}:{recipient_id}:v{account["auth_version"]}'


def previous_chats(connection, account_id):
    return connection.execute(
        """
        SELECT u.id, u.username, recent.content AS last_message
        FROM (
            SELECT DISTINCT ON (other_id) other_id, content, timestamp, id
            FROM (
                SELECT id, recipient_id AS other_id, content, timestamp FROM messages WHERE sender_id = %(id)s
                UNION ALL
                SELECT id, sender_id AS other_id, content, timestamp FROM messages WHERE recipient_id = %(id)s
            ) AS conversations
            ORDER BY other_id, timestamp DESC, id DESC
        ) AS recent
        JOIN users AS u ON u.id = recent.other_id
        ORDER BY recent.timestamp DESC, recent.id DESC
        """,
        {"id": account_id},
    ).fetchall()


@app.get("/chat/<username>")
def chat(username):
    if DEV_MODE and username in DEV_PREVIEW_USERNAMES:
        return render_template(
            "chat.html", current_id="demo_you", recipient_username=username,
            previous_chats=DEV_PREVIEW_CHATS, preview_messages=DEV_PREVIEW_MESSAGES, preview_mode=True,
        )
    if not g.account:
        return login_required_response()
    if not valid_legacy_username(username):
        return redirect(url_for("discover"))
    with get_db() as connection:
        recipient = connection.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    if not recipient or recipient["id"] == g.account["id"]:
        return redirect(url_for("discover"))
    return redirect(url_for("chat_by_id", user_id=recipient["id"]))


@app.get("/chat/by-id/<int:user_id>")
def chat_by_id(user_id):
    if not g.account:
        return login_required_response()
    if not 0 < user_id <= MAX_BIGINT or user_id == g.account["id"]:
        return redirect(url_for("discover"))
    with get_db() as connection:
        recipient = connection.execute("SELECT username FROM users WHERE id = %s", (user_id,)).fetchone()
        if not recipient:
            return redirect(url_for("discover"))
        chats = previous_chats(connection, g.account["id"])
    return render_template(
        "chat.html", current_id=str(g.account["id"]), recipient_id=user_id,
        recipient_username=recipient["username"], previous_chats=chats,
    )


def conversation_response(*, user_id=None, username=None):
    if not g.account:
        return login_required_response()
    if user_id is not None and not 0 < user_id <= MAX_BIGINT:
        return jsonify(error="Fant ikke brukeren."), 404
    if username is not None and not valid_legacy_username(username):
        return jsonify(error="Fant ikke brukeren."), 404
    with get_db() as connection:
        if username is None:
            recipient = connection.execute("SELECT id, username FROM users WHERE id = %s", (user_id,)).fetchone()
        else:
            recipient = connection.execute("SELECT id, username FROM users WHERE username = %s", (username,)).fetchone()
        current = g.account
        if not recipient or current["id"] == recipient["id"]:
            return jsonify(error="Fant ikke brukeren."), 404
        rows = connection.execute(
            """
            SELECT id, sender_id, recipient_id, content, timestamp
            FROM messages
            WHERE (sender_id = %s AND recipient_id = %s)
               OR (sender_id = %s AND recipient_id = %s)
            ORDER BY timestamp ASC, id ASC
            """,
            (current["id"], recipient["id"], recipient["id"], current["id"]),
        ).fetchall()
    if username is not None:
        names = {current["id"]: current["username"], recipient["id"]: recipient["username"]}
        return jsonify([{
            "sender_id": names[row["sender_id"]], "recipient_id": names[row["recipient_id"]],
            "content": row["content"], "timestamp": row["timestamp"].isoformat(),
        } for row in rows])
    return jsonify([message_payload(row) for row in rows])


@app.get("/api/conversations/<username>")
def conversation_history(username):
    return conversation_response(username=username)


@app.get("/api/conversations/by-id/<int:user_id>")
def conversation_history_by_id(user_id):
    return conversation_response(user_id=user_id)


def message_payload(row):
    return {
        "id": str(row["id"]), "sender_id": str(row["sender_id"]), "recipient_id": str(row["recipient_id"]),
        "content": row["content"], "timestamp": row["timestamp"].isoformat(),
    }


def socket_failure(message):
    emit("chat_error", {"message": message})
    return {"ok": False}


@socketio.on("connect")
def connect_chat(auth):
    if DEV_MODE or not isinstance(auth, dict) or not valid_csrf(auth.get("csrf_token")):
        return False
    with get_db() as connection:
        if session_account(connection) is None:
            return False


@socketio.on("join_room")
def handle_join_room(data):
    recipient_id = nonnegative_id(data.get("recipient_id")) if isinstance(data, dict) else None
    with get_db() as connection:
        current = session_account(connection)
        if not current:
            socket_failure("Logg inn på nytt for å fortsette samtalen.")
            disconnect()
            return {"ok": False}
        if not recipient_id or recipient_id == current["id"] or not connection.execute(
            "SELECT 1 FROM users WHERE id = %s", (recipient_id,),
        ).fetchone():
            return socket_failure("Fant ikke mottakeren.")
    join_room(private_room(current, recipient_id))
    return {"ok": True}


@socketio.on("send_private_message")
def handle_private_message(data):
    recipient_id = nonnegative_id(data.get("recipient_id")) if isinstance(data, dict) else None
    raw_content = data.get("content") if isinstance(data, dict) else None
    content = raw_content.strip() if isinstance(raw_content, str) else ""
    if not 1 <= len(content) <= 2000 or "\x00" in content:
        return socket_failure("Skriv en melding på 1–2000 gyldige tegn.")

    with get_db() as connection:
        current = session_account(connection, lock=True)
        if not current:
            socket_failure("Logg inn på nytt for å fortsette samtalen.")
            disconnect()
            return {"ok": False}
        if not recipient_id or recipient_id == current["id"]:
            return socket_failure("Fant ikke mottakeren.")
        recipient = connection.execute("SELECT id FROM users WHERE id = %s FOR KEY SHARE", (recipient_id,)).fetchone()
        if not recipient:
            return socket_failure("Fant ikke mottakeren.")
        row = connection.execute(
            """
            INSERT INTO messages (sender_id, recipient_id, content) VALUES (%s, %s, %s)
            RETURNING id, sender_id, recipient_id, content, timestamp
            """,
            (current["id"], recipient_id, content),
        ).fetchone()

    # Fetch and lock the active versions during fan-out so a revoked socket
    # cannot receive messages sent to a room from an earlier login version.
    with get_db() as connection:
        participants = connection.execute(
            "SELECT id, auth_version FROM users WHERE id = ANY(%s) ORDER BY id FOR SHARE",
            ([current["id"], recipient_id],),
        ).fetchall()
        for participant in participants:
            other_id = recipient_id if participant["id"] == current["id"] else current["id"]
            socketio.emit("private_message", message_payload(row), to=private_room(participant, other_id))
    return {"ok": True}



def photo_metadata(connection, user_ids):
    photos_by_user = {}
    if not user_ids:
        return photos_by_user
    rows = connection.execute(
        "SELECT id, user_id, position, caption, width, height FROM profile_photos "
        "WHERE user_id = ANY(%s) ORDER BY position",
        (user_ids,),
    ).fetchall()
    for row in rows:
        row["src"] = url_for("profile_photo", photo_id=row["id"])
        photos_by_user.setdefault(row["user_id"], []).append(row)
    return photos_by_user


def render_portal(*, tab="edit", draft=None, errors=None, account_errors=None, attempted_username="", photo_form=None):
    account = DEMO_ACCOUNT if DEV_MODE else g.account
    if not account:
        return login_required_response()
    photos = []
    if DEV_MODE:
        saved = DEMO_PROFILE
    else:
        with get_db() as connection:
            saved = connection.execute(
                "SELECT * FROM profiles WHERE user_id = %s", (account["id"],),
            ).fetchone() or {}
            photos = photo_metadata(connection, [account["id"]]).get(account["id"], [])
    editable = saved if draft is None else draft
    legacy_programme = saved.get("linje")
    programmes = PROGRAMMES
    if legacy_programme and legacy_programme not in programmes:
        programmes = (*programmes, legacy_programme)
    return render_template(
        "profile.html", tab=tab, account=account, profile=editable,
        card=profile_data.public_card(saved, photos), photo_slots=profile_data.PHOTO_SLOTS,
        photos_by_position={photo["position"]: photo for photo in photos},
        programmes=programmes, gender_options=profile_data.GENDERS,
        attraction_options=profile_data.ATTRACTION_OPTIONS,
        intent_options=profile_data.INTENT_OPTIONS, interest_groups=profile_data.INTEREST_GROUPS,
        max_interests=profile_data.MAX_INTERESTS, errors=errors or {},
        account_errors=account_errors or {}, attempted_username=attempted_username,
        photo_form=photo_form, reselect_photos=photo_form is not None and any(request.files.values()),
    )


def profile_failure(errors, draft, status=422):
    if wants_json():
        return jsonify(errors=errors), status
    return render_portal(draft=draft, errors=errors, photo_form=request.form), status


def save_photo_rows(connection, user_id, photos):
    keep_ids = [photo["id"] for photo in photos if "image" not in photo]
    connection.execute("DELETE FROM profile_photos WHERE user_id = %s AND NOT (id = ANY(%s::uuid[]))",
                       (user_id, keep_ids))
    ordered_photos = sorted(photos, key=lambda photo: photo["position"])
    next_gallery_position = 1
    for photo in ordered_photos:
        position = 0
        if photo["position"] > 0:
            position = next_gallery_position
            next_gallery_position += 1
        if "image" in photo:
            image, width, height = photo["image"]
            connection.execute(
                """
                INSERT INTO profile_photos (id, user_id, position, caption, width, height, image_data)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (uuid4(), user_id, position, photo["caption"], width, height, image),
            )
        else:
            connection.execute(
                "UPDATE profile_photos SET position = %s, caption = %s WHERE user_id = %s AND id = %s",
                (position, photo["caption"], user_id, photo["id"]),
            )


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if request.method == "GET":
        tab = request.args.get("tab", "edit")
        return render_portal(tab=tab if tab in {"edit", "preview", "account"} else "edit")
    if DEV_MODE:
        message = "Endringer lagres når appen er koblet til PostgreSQL."
        return profile_failure({"form": message}, DEMO_PROFILE, 403)

    with get_db() as connection:
        saved_profile = connection.execute(
            "SELECT linje, revision FROM profiles WHERE user_id = %s", (g.account["id"],),
        ).fetchone()
    programmes = PROGRAMMES
    if saved_profile and saved_profile["linje"] not in programmes:
        programmes = (*programmes, saved_profile["linje"])
    draft, errors = profile_data.validate_profile(request.form, programmes)
    revision = nonnegative_id(request.form.get("revision"))
    if revision is None:
        errors["form"] = "Last inn siden på nytt før du lagrer."
    draft["revision"] = revision if revision is not None else 0
    photos, submitted_ids, photo_errors = profile_data.parse_photos(request.form, request.files)
    errors.update(photo_errors)
    if errors:
        return profile_failure(errors, draft)
    stale_error = {"form": "Profilen er endret et annet sted. Last inn siden på nytt før du lagrer."}
    if revision != (saved_profile["revision"] if saved_profile else 0):
        return profile_failure(stale_error, draft, 409)

    errors = profile_data.normalize_photo_uploads(photos)
    if errors:
        return profile_failure(errors, draft)

    problem = None
    with get_db() as connection:
        account = session_account(connection, lock=True)
        if not account:
            return login_required_response()
        user_id = account["id"]
        latest = connection.execute("SELECT revision FROM profiles WHERE user_id = %s", (user_id,)).fetchone()
        if revision != (latest["revision"] if latest else 0):
            problem = (stale_error, 409)
        else:
            stored_ids = {row["id"] for row in connection.execute(
                "SELECT id FROM profile_photos WHERE user_id = %s", (user_id,),
            ).fetchall()}
            if submitted_ids - stored_ids:
                problem = ({"photos": "Et av bildene er ikke lenger tilgjengelig. Last inn siden på nytt."}, 422)
            else:
                connection.execute(
                    """
                    INSERT INTO profiles (user_id, name, age, linje, education_year, gender, custom_gender,
                        show_gender, attraction_preferences, connection_intents, interest_slugs, bio)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id) DO UPDATE SET
                        name = EXCLUDED.name, age = EXCLUDED.age, linje = EXCLUDED.linje,
                        education_year = EXCLUDED.education_year, gender = EXCLUDED.gender,
                        custom_gender = EXCLUDED.custom_gender, show_gender = EXCLUDED.show_gender,
                        attraction_preferences = EXCLUDED.attraction_preferences,
                        connection_intents = EXCLUDED.connection_intents, interest_slugs = EXCLUDED.interest_slugs,
                        bio = EXCLUDED.bio, revision = profiles.revision + 1
                    """,
                    (user_id, *(draft[key] for key in profile_data.PROFILE_FIELDS)),
                )
                save_photo_rows(connection, user_id, photos)
    if problem:
        return profile_failure(problem[0], draft, problem[1])

    flash("Profilen din er lagret.", "success")
    if wants_json():
        return jsonify(redirect_url=url_for("profile"))
    return redirect(url_for("profile"), code=303)


# The same visibility conditions govern cards and requests for their media.
DISCOVERY_MATCH = """
    NOT owner.discovery_paused AND (
        COALESCE(cardinality(viewer.attraction_preferences), 0) = 0
        OR 'everyone' = ANY(viewer.attraction_preferences)
        OR (person.show_gender AND
            CASE person.gender WHEN 'women' THEN 'women' WHEN 'man' THEN 'men'
                 WHEN 'non_binary' THEN 'non_binary' END = ANY(viewer.attraction_preferences))
    )
"""


@app.get("/profile-photos/<uuid:photo_id>")
def profile_photo(photo_id):
    if not g.account:
        abort(404)
    with get_db() as connection:
        photo = connection.execute(
            """
            SELECT photo.image_data FROM profile_photos AS photo
            JOIN profiles AS person ON person.user_id = photo.user_id
            JOIN users AS owner ON owner.id = person.user_id
            LEFT JOIN profiles AS viewer ON viewer.user_id = %(viewer_id)s
            WHERE photo.id = %(photo_id)s AND (owner.id = %(viewer_id)s OR (
            """ + DISCOVERY_MATCH + "))",
            {"viewer_id": g.account["id"], "photo_id": photo_id},
        ).fetchone()
    if not photo:
        abort(404)
    return Response(photo["image_data"], mimetype="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@app.get("/discover")
def discover():
    if DEV_MODE:
        cards = []
        for demo in DEV_PREVIEW_PROFILES:
            year, programme = demo["linje"].split(" - ", 1)
            cards.append(profile_data.public_card(dict(demo, linje=programme, education_year=year, show_gender=True), []))
        return render_template("discover.html", profiles=cards)

    with get_db() as connection:
        rows = connection.execute(
            """
            SELECT person.user_id, person.name, person.age, person.linje, person.education_year,
                   person.gender, person.custom_gender, person.show_gender, person.bio,
                   person.connection_intents, person.interest_slugs
            FROM profiles AS person
            JOIN users AS owner ON owner.id = person.user_id
            LEFT JOIN profiles AS viewer ON viewer.user_id = %(viewer_id)s
            WHERE person.user_id <> %(viewer_id)s AND
            """ + DISCOVERY_MATCH + " ORDER BY owner.username",
            {"viewer_id": g.account["id"]},
        ).fetchall()
        photos = photo_metadata(connection, [row["user_id"] for row in rows])
    profiles = [profile_data.public_card(row, photos.get(row["user_id"], [])) for row in rows]
    return render_template("discover.html", profiles=profiles)


if __name__ == "__main__":
    socketio.run(
        app,
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=RELOAD,
        allow_unsafe_werkzeug=True,
    )
