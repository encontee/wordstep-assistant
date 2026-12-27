-- Wordstep schema.  All timestamps are Unix epoch milliseconds.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT NOT NULL,
    word_key TEXT NOT NULL UNIQUE,
    phonetic TEXT NOT NULL DEFAULT '',
    pos TEXT NOT NULL DEFAULT '',
    meaning TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'learning', 'mastered')),
    correct INTEGER NOT NULL DEFAULT 0 CHECK (correct >= 0),
    wrong INTEGER NOT NULL DEFAULT 0 CHECK (wrong >= 0),
    created_at INTEGER NOT NULL,
    last_seen INTEGER
);

CREATE TABLE IF NOT EXISTS days (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number INTEGER NOT NULL UNIQUE,
    created_at INTEGER NOT NULL,
    completed_at INTEGER,
    score_correct INTEGER,
    score_total INTEGER,
    wrong_ids TEXT NOT NULL DEFAULT '[]',
    retry_correct INTEGER,
    retry_total INTEGER,
    retry_at INTEGER
);

CREATE TABLE IF NOT EXISTS day_words (
    day_id INTEGER NOT NULL REFERENCES days(id) ON DELETE CASCADE,
    word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    PRIMARY KEY (day_id, word_id),
    UNIQUE (word_id)
);

CREATE TABLE IF NOT EXISTS quizzes (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL CHECK (mode IN ('main', 'retry')),
    day_id INTEGER,
    source_quiz_id TEXT,
    review_word_ids TEXT NOT NULL,
    questions TEXT NOT NULL,
    answers TEXT NOT NULL DEFAULT '[]',
    started_at INTEGER,
    finished_at INTEGER,
    correct INTEGER,
    total INTEGER,
    result TEXT
);

CREATE INDEX IF NOT EXISTS idx_day_words_day ON day_words(day_id, position);
CREATE INDEX IF NOT EXISTS idx_quizzes_day ON quizzes(day_id);
