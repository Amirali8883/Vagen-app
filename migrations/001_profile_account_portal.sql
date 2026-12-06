ALTER TABLE users
    ADD COLUMN id BIGINT GENERATED ALWAYS AS IDENTITY,
    ADD COLUMN auth_version BIGINT NOT NULL DEFAULT 1 CHECK (auth_version >= 1),
    ADD COLUMN discovery_paused BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE profiles ADD COLUMN user_id BIGINT;
ALTER TABLE messages
    ADD COLUMN new_sender_id BIGINT,
    ADD COLUMN new_recipient_id BIGINT;

UPDATE profiles AS p SET user_id = u.id FROM users AS u WHERE p.username = u.username;
UPDATE messages AS m SET new_sender_id = u.id FROM users AS u WHERE m.sender_id = u.username;
UPDATE messages AS m SET new_recipient_id = u.id FROM users AS u WHERE m.recipient_id = u.username;

-- Enforce complete backfills before removing the original references.
ALTER TABLE profiles ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE messages
    ALTER COLUMN new_sender_id SET NOT NULL,
    ALTER COLUMN new_recipient_id SET NOT NULL;
ALTER TABLE profiles DROP COLUMN username;
ALTER TABLE messages DROP COLUMN sender_id, DROP COLUMN recipient_id;
ALTER TABLE messages RENAME COLUMN new_sender_id TO sender_id;
ALTER TABLE messages RENAME COLUMN new_recipient_id TO recipient_id;

ALTER TABLE users DROP CONSTRAINT users_pkey;
ALTER TABLE users
    ALTER COLUMN username SET NOT NULL,
    ADD PRIMARY KEY (id),
    ADD CONSTRAINT users_username_key UNIQUE (username);

ALTER TABLE profiles
    ADD PRIMARY KEY (user_id),
    ADD FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    ADD COLUMN education_year VARCHAR(4) CHECK (education_year ~ '^(Vg[123]|20[0-9]{2}|2100)$'),
    ADD CONSTRAINT profiles_gender_check CHECK (gender IN ('man', 'women', 'non_binary', 'other', 'custom')),
    ADD COLUMN custom_gender VARCHAR(60),
    ADD CONSTRAINT profiles_custom_gender_check CHECK (
        (gender = 'custom' AND custom_gender IS NOT NULL AND char_length(btrim(custom_gender)) BETWEEN 1 AND 60)
        OR (gender <> 'custom' AND custom_gender IS NULL)
    ),
    ADD COLUMN show_gender BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN bio VARCHAR(500) NOT NULL DEFAULT '',
    ADD COLUMN revision BIGINT NOT NULL DEFAULT 1 CHECK (revision >= 1),
    ADD COLUMN attraction_preferences TEXT[] NOT NULL DEFAULT '{}' CHECK (
        attraction_preferences <@ ARRAY['women', 'men', 'non_binary', 'everyone']::TEXT[]
        AND (NOT ('everyone' = ANY(attraction_preferences)) OR cardinality(attraction_preferences) = 1)
    ),
    ADD COLUMN connection_intents TEXT[] NOT NULL DEFAULT '{}' CHECK (
        connection_intents <@ ARRAY['date', 'meet_people']::TEXT[]
    ),
    ADD COLUMN interest_slugs TEXT[] NOT NULL DEFAULT '{}' CHECK (cardinality(interest_slugs) <= 12);

UPDATE profiles SET show_gender = TRUE;
UPDATE profiles
SET education_year = left(linje, 3), linje = substring(linje FROM 7)
WHERE linje IN (
    'Vg1 - Studiespesialisering', 'Vg2 - Studiespesialisering', 'Vg3 - Studiespesialisering',
    'Vg1 - Informasjonsteknologi og medieproduksjon', 'Vg2 - Informasjonsteknologi',
    'Vg2 - Medieproduksjon', 'Vg3 - IT-driftsfaget', 'Vg3 - Innholdsproduksjonsfaget',
    'Vg1 - Kunst, design og arkitektur', 'Vg2 - Kunst, design og arkitektur', 'Vg3 - Kunst, design og arkitektur',
    'Vg1 - Musikk, dans og drama', 'Vg2 - Musikk', 'Vg2 - Dans', 'Vg2 - Drama',
    'Vg3 - Musikk', 'Vg3 - Dans', 'Vg3 - Drama',
    'Vg1 - Elektro og datateknologi', 'Vg2 - Elenergi og ekom',
    'Vg1 - Teknologi- og industrifag', 'Vg2 - Industriteknologi',
    'Vg1 - Helse- og oppvekstfag', 'Vg2 - Barne- og ungdomsarbeiderfag',
    'Vg1 - Bygg- og anleggsteknikk', 'Vg1 - Salg, service og reiseliv'
);

ALTER TABLE messages
    ADD FOREIGN KEY (sender_id) REFERENCES users(id) ON DELETE CASCADE,
    ADD FOREIGN KEY (recipient_id) REFERENCES users(id) ON DELETE CASCADE,
    ADD CHECK (sender_id <> recipient_id);
CREATE INDEX messages_conversation_timestamp_idx ON messages (sender_id, recipient_id, timestamp, id);
CREATE INDEX messages_recipient_timestamp_idx ON messages (recipient_id, sender_id, timestamp, id);

CREATE TABLE profile_photos (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
    position SMALLINT NOT NULL CHECK (position BETWEEN 0 AND 5),
    caption VARCHAR(140) NOT NULL DEFAULT '',
    width SMALLINT NOT NULL CHECK (width BETWEEN 1 AND 1600),
    height SMALLINT NOT NULL CHECK (height BETWEEN 1 AND 1600),
    image_data BYTEA NOT NULL CHECK (octet_length(image_data) BETWEEN 1 AND 1048576),
    UNIQUE (user_id, position) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE account_rate_limits (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scope TEXT NOT NULL,
    window_started_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL CHECK (attempts >= 0),
    PRIMARY KEY (user_id, scope)
);
