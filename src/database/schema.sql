-- AI Inventory Management Agent - SQLite Schema

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    product_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sku                 TEXT    NOT NULL UNIQUE,
    name                TEXT    NOT NULL,
    category            TEXT    NOT NULL,
    price               REAL    NOT NULL,
    cost                REAL    NOT NULL,
    min_stock_threshold INTEGER NOT NULL DEFAULT 20,
    supplier            TEXT,
    created_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS inventory (
    product_id   INTEGER PRIMARY KEY,
    current_stock INTEGER NOT NULL DEFAULT 0,
    last_updated TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales (
    sale_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    quantity   INTEGER NOT NULL,
    unit_price REAL    NOT NULL,
    sale_date  TEXT    NOT NULL,
    channel    TEXT    DEFAULT 'web',
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reorder_history (
    rec_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id       INTEGER NOT NULL,
    recommended_qty  INTEGER NOT NULL,
    reason           TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    status           TEXT    DEFAULT 'suggested',
    FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
);

-- LLM settings managed from the Settings page (database wins over .env).
CREATE TABLE IF NOT EXISTS llm_providers (
    provider_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    base_url    TEXT    NOT NULL,
    api_key     TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS llm_models (
    model_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id INTEGER NOT NULL,
    model_name  TEXT    NOT NULL UNIQUE,
    label       TEXT,
    is_default  INTEGER NOT NULL DEFAULT 0,
    enabled     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (provider_id) REFERENCES llm_providers(provider_id) ON DELETE CASCADE
);

-- Persistent chat history and multi-model comparison records.
CREATE TABLE IF NOT EXISTS chat_conversations (
    conversation_id TEXT    PRIMARY KEY,
    title           TEXT    NOT NULL DEFAULT 'New conversation',
    mode            TEXT    NOT NULL DEFAULT 'single',
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT    NOT NULL,
    request_id      TEXT    NOT NULL,
    role            TEXT    NOT NULL,
    content         TEXT    NOT NULL DEFAULT '',
    model           TEXT,
    provider        TEXT,
    status          TEXT    NOT NULL DEFAULT 'success',
    latency_ms      REAL,
    steps           INTEGER,
    tools_json      TEXT    NOT NULL DEFAULT '[]',
    charts_json     TEXT    NOT NULL DEFAULT '[]',
    tokens_in       INTEGER,
    tokens_out      INTEGER,
    tokens_total    INTEGER,
    token_source    TEXT    NOT NULL DEFAULT 'missing',
    cost_usd        REAL,
    error           TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (conversation_id) REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sales_product_date ON sales(product_id, sale_date);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_llm_models_provider ON llm_models(provider_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation ON chat_messages(conversation_id, message_id);
CREATE INDEX IF NOT EXISTS idx_chat_messages_request ON chat_messages(request_id);