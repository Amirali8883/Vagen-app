from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from PIL import Image
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from werkzeug.datastructures import FileStorage, MultiDict
from werkzeug.security import generate_password_hash

import profile_data

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ProfileValidationTests(unittest.TestCase):
    def test_custom_gender_and_exclusive_everyone(self):
        form = MultiDict([
            ("name", "Nora"), ("age", "17"), ("linje", "Musikk"), ("education_year", "Vg2"),
            ("gender", "custom"), ("custom_gender", "  "), ("attraction_preferences", "everyone"),
            ("attraction_preferences", "women"),
        ])
        _, errors = profile_data.validate_profile(form, ("Musikk",))
        self.assertEqual(set(errors), {"custom_gender", "attraction_preferences"})
        form.setlist("attraction_preferences", ["women", "non_binary"])
        form["custom_gender"] = "  Egen beskrivelse  "
        values, errors = profile_data.validate_profile(form, ("Musikk",))
        self.assertFalse(errors)
        self.assertEqual(values["custom_gender"], "Egen beskrivelse")
        self.assertFalse(values["show_gender"])
        self.assertFalse(profile_data.public_card(values, [])["gender_label"])
        form["gender"] = "non_binary"
        values, errors = profile_data.validate_profile(form, ("Musikk",))
        self.assertFalse(errors)
        self.assertIsNone(values["custom_gender"])

    def test_photo_content_is_reencoded_without_metadata(self):
        data = BytesIO()
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "Private metadata"
        Image.new("RGB", (40, 20)).save(data, "JPEG", exif=exif)
        result, width, height = profile_data.normalize_photo(FileStorage(BytesIO(data.getvalue()), "image.jpg"))
        with Image.open(BytesIO(result)) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (20, 40)))
            self.assertEqual((width, height), image.size)
            self.assertFalse(image.getexif())
        with self.assertRaises(ValueError):
            profile_data.normalize_photo(FileStorage(BytesIO(b"not an image"), "image.jpg"))


@unittest.skipUnless(os.environ.get("PORTAL_TEST_DATABASE_URL"), "Set PORTAL_TEST_DATABASE_URL to a disposable PostgreSQL database.")
class PortalDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database = os.environ["PORTAL_TEST_DATABASE_URL"]
        schema = f"portal_test_{uuid4().hex}"
        cls.connection = psycopg.connect(database, autocommit=True)
        cls.addClassCleanup(cls.connection.close)
        cls.connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        cls.addClassCleanup(cls.connection.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        cls.database_url = make_conninfo(database, options=f"-csearch_path={schema}")
        cls.old_password = "test"
        cls.valid_password = "Kveldssola over fjorden 26"
        cls.next_password = "Nye stier ved sjøen 27"
        old_hash = generate_password_hash(cls.old_password)
        with psycopg.connect(cls.database_url) as connection:
            connection.execute("""
                CREATE TABLE users (
                    username VARCHAR(30) PRIMARY KEY, password_hash TEXT NOT NULL, created_at DATE NOT NULL
                );
                CREATE TABLE profiles (
                    username VARCHAR(30) PRIMARY KEY REFERENCES users(username) ON DELETE CASCADE,
                    name VARCHAR(60) NOT NULL, age INTEGER NOT NULL CHECK (age BETWEEN 16 AND 67),
                    linje TEXT NOT NULL, gender VARCHAR(20) NOT NULL
                );
                CREATE TABLE messages (
                    id BIGSERIAL PRIMARY KEY,
                    sender_id VARCHAR(30) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
                    recipient_id VARCHAR(30) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
                    content TEXT NOT NULL CHECK (char_length(content) BETWEEN 1 AND 2000),
                    timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK (sender_id <> recipient_id)
                )
            """)
            connection.execute(
                "INSERT INTO users VALUES ('old_handle', %s, CURRENT_DATE), ('legacy_peer', %s, CURRENT_DATE)",
                (old_hash, old_hash),
            )
            connection.execute("""
                INSERT INTO profiles VALUES ('old_handle', 'Tidligere profil', 17, 'Vg2 - Musikk', 'women');
                INSERT INTO messages (sender_id, recipient_id, content) VALUES
                    ('old_handle', 'legacy_peer', 'Hei, du!'), ('legacy_peer', 'old_handle', 'Hei tilbake!')
            """)
        with patch.dict(os.environ, {
            "DEV_MODE": "0", "DATABASE_URL": cls.database_url, "SESSION_COOKIE_SECURE": "0",
            "SECRET_KEY": "portal-integration-tests-local-secret",
        }):
            spec = spec_from_file_location("profile_portal_under_test", PROJECT_ROOT / "app.py")
            cls.server = module_from_spec(spec)
            with patch.dict(sys.modules, {spec.name: cls.server}):
                spec.loader.exec_module(cls.server)
        cls.server.app.config["TESTING"] = True

    def csrf(self, client, path="/login"):
        html = client.get(path).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html)[1]

    def login(self, client, username, password):
        return client.post("/login", data={"name": username, "password": password, "csrf_token": self.csrf(client)})

    def register(self, client, username):
        response = client.post("/register", data={
            "name": username, "password": self.valid_password, "csrf_token": self.csrf(client, "/register"),
        })
        self.assertEqual(response.location, "/login")
        self.assertEqual(self.login(client, username, self.valid_password).location, "/user")

    def post(self, client, path, data, token=None, *, multipart=False):
        return client.post(path, data={**data, "csrf_token": token or self.csrf(client, "/profile")},
                           headers={"Accept": "application/json"},
                           content_type="multipart/form-data" if multipart else None)

    def test_legacy_chat_survives_rename_and_password_revokes_other_sessions(self):
        server = self.server
        server.init_db()
        owner, old_session, peer = (server.app.test_client() for _ in range(3))
        self.assertEqual(self.login(owner, "old_handle", self.old_password).location, "/user")
        self.login(old_session, "old_handle", self.old_password)
        self.login(peer, "legacy_peer", self.old_password)
        with server.get_db() as connection:
            people = {row["username"]: row["id"] for row in connection.execute("SELECT id, username FROM users")}
            old_account, peer_id = people["old_handle"], people["legacy_peer"]
            saved = connection.execute("SELECT * FROM profiles WHERE user_id = %s", (old_account,)).fetchone()
            self.assertEqual((saved["linje"], saved["education_year"], saved["show_gender"]), ("Musikk", "Vg2", True))

        self.assertEqual(owner.get("/api/account/username-availability?username=legacy_peer").json["status"], "taken")
        self.assertEqual(owner.post("/account/username", data={"username": "new_handle"},
                                    headers={"Accept": "application/json"}).status_code, 400)
        conflicting = self.post(owner, "/account/username", {"username": "legacy_peer", "current_password": self.old_password})
        self.assertEqual(conflicting.status_code, 409)
        owner_socket = server.socketio.test_client(
            server.app, flask_test_client=old_session, auth={"csrf_token": self.csrf(old_session, "/profile")},
        )
        peer_socket = server.socketio.test_client(
            server.app, flask_test_client=peer, auth={"csrf_token": self.csrf(peer, "/profile")},
        )
        self.assertTrue(owner_socket.emit("join_room", {"recipient_id": str(peer_id)}, callback=True)["ok"])
        self.assertTrue(peer_socket.emit("join_room", {"recipient_id": str(old_account)}, callback=True)["ok"])

        renamed = self.post(owner, "/account/username", {"username": "new_handle", "current_password": self.old_password})
        self.assertEqual(renamed.json["username"], "new_handle")
        self.assertEqual(peer.get("/chat/new_handle").location, f"/chat/by-id/{old_account}")
        self.assertEqual(peer.get("/api/conversations/new_handle").json[0]["sender_id"], "new_handle")
        history = peer.get(f"/api/conversations/by-id/{old_account}").json
        self.assertEqual([message["content"] for message in history], ["Hei, du!", "Hei tilbake!"])
        self.assertTrue(peer_socket.emit("send_private_message", {
            "recipient_id": str(old_account), "content": "Etter navnebytte",
        }, callback=True)["ok"])
        self.assertIn("private_message", [event["name"] for event in owner_socket.get_received()])

        changed = self.post(owner, "/account/password", {
            "current_password": self.old_password, "new_password": self.next_password, "confirm_password": self.next_password,
        })
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(old_session.get("/profile").location, "/login")
        self.assertTrue(peer_socket.emit("send_private_message", {
            "recipient_id": str(old_account), "content": "Etter passordbytte",
        }, callback=True)["ok"])
        self.assertEqual(owner_socket.get_received(), [])
        self.assertEqual(self.login(server.app.test_client(), "new_handle", self.old_password).location, "/login")
        self.assertEqual(self.login(server.app.test_client(), "new_handle", self.next_password).location, "/user")
        owner_socket.disconnect()
        peer_socket.disconnect()

    def test_profile_photos_and_privacy(self):
        owner, viewer, stranger = (self.server.app.test_client() for _ in range(3))
        self.register(owner, "photo_owner")
        self.register(viewer, "photo_viewer")
        profile = {
            "name": "Bildeeier", "age": "17", "linje": "Musikk", "education_year": "Vg2",
            "gender": "custom", "custom_gender": "Egen beskrivelse", "bio": "Spiller piano.",
            "attraction_preferences": "everyone", "connection_intents": ["date", "meet_people"],
            "interest_slugs": ["music", "climbing"], "revision": "0",
        }
        input_image = BytesIO()
        Image.new("RGB", (20, 10)).save(input_image, "PNG")
        raw_image = input_image.getvalue()
        foreign = self.post(owner, "/profile", {**profile, "photo_id_0": str(uuid4())}, multipart=True)
        self.assertEqual(foreign.status_code, 422)
        saved = self.post(owner, "/profile", {
            **profile, "photo_file_0": (BytesIO(raw_image), "primary.png"),
            "photo_file_1": (BytesIO(raw_image), "first.png"), "photo_caption_1": "Først",
            "photo_file_2": (BytesIO(raw_image), "second.png"), "photo_caption_2": "Sist",
        }, multipart=True)
        self.assertEqual(saved.status_code, 200, saved.json)
        stale = self.post(owner, "/profile", profile, multipart=True)
        self.assertEqual(stale.status_code, 409)

        with self.server.get_db() as connection:
            photos = connection.execute("SELECT id, position FROM profile_photos ORDER BY position").fetchall()
        primary, first, second = (row["id"] for row in photos)
        photo_url = f"/profile-photos/{primary}"
        image_response = viewer.get(photo_url)
        self.assertEqual(image_response.mimetype, "image/jpeg")
        self.assertIn("no-store", image_response.headers["Cache-Control"])
        self.assertEqual(stranger.get(photo_url).status_code, 404)
        discover = viewer.get("/discover").get_data(as_text=True)
        self.assertIn("Bildeeier", discover)
        self.assertIn("Leter etter en date", discover)
        self.assertNotIn("Egen beskrivelse", discover)

        swapped = self.post(owner, "/profile", {
            **profile, "revision": "1", "photo_id_0": str(primary),
            "photo_id_1": str(first), "photo_position_1": "2", "photo_caption_1": "Først",
            "photo_id_2": str(second), "photo_position_2": "1", "photo_caption_2": "Sist",
        }, multipart=True)
        self.assertEqual(swapped.status_code, 200, swapped.json)
        discover = viewer.get("/discover").get_data(as_text=True)
        self.assertLess(discover.index("Sist"), discover.index("Først"))
        malformed = self.post(owner, "/profile", {
            **profile, "revision": "2", "photo_id_0": str(primary),
            "photo_file_0": (BytesIO(b"invalid"), "bad.png"),
            "photo_id_1": str(second), "photo_id_2": str(first),
        }, multipart=True)
        self.assertEqual(malformed.status_code, 422, malformed.json)
        self.assertEqual(owner.get(photo_url).status_code, 200)
        self.assertEqual(self.post(owner, "/account/discovery", {"paused": "1"}).status_code, 200)
        self.assertEqual(viewer.get(photo_url).status_code, 404)
        self.assertEqual(owner.get(photo_url).status_code, 200)
        self.assertNotIn("Bildeeier", viewer.get("/discover").get_data(as_text=True))
        self.assertEqual(self.post(owner, "/account/discovery", {"paused": "0"}).status_code, 200)
        self.assertEqual(viewer.get(photo_url).status_code, 200)

        changed_photos = self.post(owner, "/profile", {
            **profile, "revision": "2", "photo_id_0": str(primary),
            "photo_file_0": (BytesIO(raw_image), "replacement.png"),
            "photo_id_1": str(second), "photo_remove_1": "1",
            "photo_id_2": str(first),
        }, multipart=True)
        self.assertEqual(changed_photos.status_code, 200, changed_photos.json)
        self.assertEqual(owner.get(photo_url).status_code, 404)
        self.assertEqual(owner.get(f"/profile-photos/{second}").status_code, 404)
        with self.server.get_db() as connection:
            stored = connection.execute("SELECT id, position FROM profile_photos ORDER BY position").fetchall()
        self.assertEqual(stored[1], {"id": first, "position": 1})
        photo_url = f"/profile-photos/{stored[0]['id']}"
        self.assertEqual(viewer.get(photo_url).status_code, 200)

        filtered = self.post(viewer, "/profile", {
            **profile, "name": "Besøkende", "gender": "man", "attraction_preferences": "women",
        }, multipart=True)
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(viewer.get(photo_url).status_code, 404)
        self.assertNotIn("Bildeeier", viewer.get("/discover").get_data(as_text=True))

    def test_migration_is_transactional(self):
        migration = (PROJECT_ROOT / "migrations/001_profile_account_portal.sql").read_text(encoding="utf-8")
        with psycopg.connect(self.database_url) as connection:
            with self.assertRaises(psycopg.errors.DuplicateColumn):
                with connection.transaction():
                    connection.execute("ALTER TABLE users ADD COLUMN portal_rollback_probe TEXT")
                    connection.execute(migration)
            probe = connection.execute(
                "SELECT 1 FROM pg_attribute WHERE attrelid = 'users'::regclass AND attname = 'portal_rollback_probe'",
            ).fetchone()
            self.assertIsNone(probe)

    def test_concurrent_username_claims_and_reverification_limit(self):
        owner, competitor = (self.server.app.test_client() for _ in range(2))
        self.register(owner, "claim_first")
        self.register(competitor, "claim_second")
        body = {"username": "unique_claim", "current_password": self.valid_password}
        tokens = [self.csrf(client, "/profile") for client in (owner, competitor)]
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(
                lambda item: self.post(item[0], "/account/username", body, token=item[1]),
                zip((owner, competitor), tokens),
            ))
        self.assertEqual(sorted(response.status_code for response in responses), [200, 409])
        losing_index = next(index for index, response in enumerate(responses) if response.status_code == 409)
        losing_client = (owner, competitor)[losing_index]
        token = tokens[losing_index]
        for _ in range(4):
            wrong = self.post(losing_client, "/account/username", {
                "username": "retry_claim", "current_password": "wrong",
            }, token=token)
            self.assertEqual(wrong.status_code, 422)
        limited = self.post(losing_client, "/account/username", body, token=token)
        self.assertEqual(limited.status_code, 429)
        self.assertGreater(int(limited.headers["Retry-After"]), 0)


if __name__ == "__main__":
    unittest.main()
