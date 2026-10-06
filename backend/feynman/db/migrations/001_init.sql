CREATE TABLE courses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    exam_date TEXT,
    default_mode TEXT NOT NULL DEFAULT 'have_to' CHECK (default_mode IN ('have_to', 'want_to')),
    has_materials INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    short_name TEXT NOT NULL,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_count INTEGER,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'ready', 'failed')),
    progress TEXT,
    error TEXT,
    extraction_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE pages (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER NOT NULL,
    text TEXT NOT NULL,
    image_path TEXT NOT NULL,
    is_figure_heavy INTEGER NOT NULL DEFAULT 0,
    figure_description TEXT,
    links_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE (document_id, page_no)
);

CREATE VIRTUAL TABLE pages_fts USING fts5(
    page_id UNINDEXED,
    text,
    figure_description,
    tokenize = 'porter unicode61'
);

CREATE TABLE harvested_questions (
    id INTEGER PRIMARY KEY,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    concept_id INTEGER REFERENCES concepts(id) ON DELETE SET NULL
);

CREATE TABLE concepts (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL CHECK (source IN ('pdf', 'web', 'llm', 'learner')),
    position INTEGER NOT NULL,
    reviewed_by_learner INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE concept_pages (
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
    PRIMARY KEY (concept_id, page_id)
);

CREATE TABLE concept_sources (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title TEXT
);

CREATE TABLE prerequisites (
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    prereq_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    PRIMARY KEY (concept_id, prereq_id),
    CHECK (concept_id != prereq_id)
);

CREATE TABLE external_prereqs (
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    PRIMARY KEY (concept_id, name)
);

CREATE TABLE concept_state (
    concept_id INTEGER PRIMARY KEY REFERENCES concepts(id) ON DELETE CASCADE,
    mastery TEXT NOT NULL DEFAULT 'unseen' CHECK (mastery IN ('unseen', 'learning', 'passed_once', 'mastered')),
    passed_once_session_id INTEGER,
    passed_once_at TEXT,
    fsrs_card_json TEXT,
    due_at TEXT,
    last_review_at TEXT
);

CREATE TABLE rubrics (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    key_ideas_json TEXT NOT NULL,
    misconceptions_json TEXT NOT NULL,
    source_page_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    mode TEXT NOT NULL CHECK (mode IN ('have_to', 'want_to')),
    proposed_plan_json TEXT NOT NULL,
    chosen_plan_json TEXT,
    current_index INTEGER NOT NULL DEFAULT 0,
    started_at TEXT,
    ended_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE checks (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('quiz', 'explain_back', 'diagnostic')),
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL,
    attempt_no INTEGER NOT NULL,
    final INTEGER NOT NULL DEFAULT 0,
    score REAL NOT NULL,
    passed INTEGER NOT NULL,
    rubric_id INTEGER REFERENCES rubrics(id) ON DELETE SET NULL,
    rubric_hits_json TEXT NOT NULL DEFAULT '[]',
    misconceptions_json TEXT NOT NULL DEFAULT '[]',
    failure_type TEXT CHECK (failure_type IS NULL OR failure_type IN
        ('wrong_model', 'procedural_slip', 'missed_framing', 'forgot_fact', 'shaky_claim')),
    feedback TEXT,
    judge_model TEXT NOT NULL,
    prior_state_json TEXT,
    learner_override INTEGER,
    override_reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE errors (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    check_id INTEGER REFERENCES checks(id) ON DELETE CASCADE,
    failure_type TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE router_log (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    failure_type TEXT NOT NULL,
    response TEXT NOT NULL,
    check_id_before INTEGER NOT NULL REFERENCES checks(id) ON DELETE CASCADE,
    check_id_after INTEGER REFERENCES checks(id) ON DELETE SET NULL,
    resolved INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE tangents (
    id INTEGER PRIMARY KEY,
    session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'logged' CHECK (status IN ('logged', 'promoted', 'dismissed')),
    concept_id INTEGER REFERENCES concepts(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE session_events (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    channel TEXT NOT NULL CHECK (channel IN ('main', 'side')),
    type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE sidechat_messages (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    message_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE llm_calls (
    id INTEGER PRIMARY KEY,
    purpose TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    latency_ms INTEGER,
    error TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX idx_pages_document ON pages(document_id);
CREATE INDEX idx_concepts_course ON concepts(course_id, position);
CREATE INDEX idx_checks_concept ON checks(concept_id, created_at);
CREATE INDEX idx_events_session ON session_events(session_id, id);
