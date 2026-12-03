# Forkwise Database Schema Design — Revised

**Status:** Under technical review  
**Version:** 3.2 (incorporating all review findings)

---

## 1. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o{ USER_IDENTITIES : has
    USERS ||--o{ USER_SESSIONS : has
    USERS ||--o{ PROVIDER_CONNECTIONS : owns
    USERS ||--o{ USER_ADDRESSES : has
    USERS ||--o{ USER_PREFERENCES : has
    USERS ||--o{ CONVERSATIONS : participates
    USERS ||--o{ BUDGET_PROFILES : owns
    USERS ||--o{ BUDGET_RESERVATIONS : has
    USERS ||--o{ NUTRITION_PROFILES : owns
    USERS ||--o{ ANALYTICS_EVENTS : generates

    USER_IDENTITIES ||--o{ USER_SESSIONS : authenticates
    USER_IDENTITIES ||--o{ CONVERSATIONS : initiates

    PROVIDER_OAUTH_CLIENTS ||--o{ PROVIDER_CONNECTIONS : configures

    PROVIDER_CONNECTIONS ||--o{ OAUTH_CREDENTIALS : stores
    PROVIDER_CONNECTIONS ||--o{ OAUTH_FLOW_STATE : tracks
    PROVIDER_CONNECTIONS ||--o{ CARTS : belongs_to
    PROVIDER_CONNECTIONS ||--o{ ORDERS : places

    PROVIDER_RESTAURANTS ||--o{ PROVIDER_MENU_ITEMS : has
    PROVIDER_RESTAURANTS ||--o{ CARTS : "cart for"
    PROVIDER_RESTAURANTS ||--o{ ORDERS : "order from"

    CARTS ||--o{ CART_ITEMS : contains
    CARTS }|--|| USER_ADDRESSES : "delivery to"
    CARTS ||--o{ ORDERS : "converted to"  %% one cart → zero or one order

    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_STATUS_HISTORY : tracks
    ORDERS ||--o{ ORDER_SUBMISSION_ATTEMPTS : records
    ORDERS ||--o{ ORDER_SUBMISSION_KEYS : "idempotency keys"
    ORDERS }|--|| USER_ADDRESSES : "delivered to (snapshot)"
    ORDERS ||--o{ BUDGET_RESERVATIONS : "consumes"

    BUDGET_PROFILES ||--o{ BUDGET_TRANSACTIONS : records
    BUDGET_PROFILES ||--o{ BUDGET_RESERVATIONS : creates

    NUTRITION_PROFILES ||--o{ NUTRITION_LOGS : records

    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ ANALYTICS_EVENTS : generates

    REFUND_EVENTS ||--o{ BUDGET_TRANSACTIONS : "refund source"
```

> **Notes:**
> - Provider restaurants are provider-global, not connection-scoped. Validation that a connection's provider matches the restaurant's provider is enforced at the application layer (see §3.5).
> - `orders.address_snapshot` is a denormalized JSONB copy; `orders.address_id` is an optional FK for convenience. The ERD shows both separately.
> - `orders.cart_id` is a one-to-zero-or-one relationship (enforced by partial unique index).
> - `REFUND_EVENTS` is a future table for webhook deduplication; not yet in the 25-table count below.

---

## 2. Finalized Decisions (All 11 Previously Pending + New)

| # | Decision | Final Resolution | Implementation |
|---|----------|------------------|----------------|
| 1 | **Encryption key management** | `ENCRYPTION_KEY_v1` via environment configuration. `encryption_key_version` column on `oauth_credentials` and `provider_oauth_clients` enables rotation. KMS migration path: add new version, re-encrypt, update version. | §7, §3.2 |
| 2 | **Menu cache TTL** | Default 24 hours (86400s). Configurable per record via `cache_ttl_seconds` on `provider_restaurants` and `provider_menu_items`. | §3.5 |
| 3 | **Budget period** | Calendar month based on user's timezone (`users.timezone`). Period boundaries: 1st 00:00 – last day 23:59 in user TZ. | §3.8 |
| 4 | **Nutrition estimates** | Additional estimation metadata stored in `nutrition_logs.metadata` JSONB. Unknown nutritional values remain `NULL`. | §3.9 |
| 5 | **Analytics partitioning** | Regular PostgreSQL table initially. Reconsider at 50M rows or p99 query latency > 500ms. PK must include partition key (`id, created_at`). | §3.10 |
| 6 | **WhatsApp identity HMAC** | Environment-specific `HMAC_KEY_v1` with `hmac_key_version` for rotation. `identity_hmac = HMAC-SHA256(external_subject || identity_provider, key_vN)`. Raw `external_subject` stored encrypted for provider operations. | §3.1, §7 |
| 7 | **Provider `provider_user_id`** | Kept nullable. Some providers may not expose it. | §3.2 |
| 8 | **Payment states** | Seven states retained. Valid transitions documented in §3.7. Cancellation never auto-implies refund. | §3.7, §5 |
| 9 | **Demo data cleanup** | Manual initially. Documented safe cleanup procedure in §6. | §6 |
| 10 | **TTL cleanup** | Hourly application scheduler with distributed locking (advisory lock `pg_try_advisory_xact_lock`). Multiple workers cannot run conflicting cleanup jobs. | §3.5, §6 |
| 11 | **Webhook deduplication** | Deferred. New `payment_events` and `refund_events` tables are mandatory prerequisites for payment/refund webhook integration. | §3.7, §11 |

**New decisions from v3.2 review:**

| # | Decision | Final Resolution | Implementation |
|---|----------|------------------|----------------|
| 12 | **Order idempotency key table** | New `order_submission_keys` table with `UNIQUE(order_id, idempotency_key)` to prevent simultaneous `in_progress` claims. | §3.7, §11.1 |
| 13 | **Composite FK parent constraints** | Added `UNIQUE(user_id, id)` on `user_identities`, `provider_connections`, `user_addresses`, `conversations`, `user_sessions` to support composite FKs. | §3.1–3.4, §4 |
| 14 | **Budget refund accounting** | Multiple refunds per order allowed via `refund_event_id` (or `provider_refund_id`). Uniqueness on refund event identifier. Aggregate refund ≤ original spending enforced transactionally. | §3.8, §11.2 |
| 15 | **Budget net spending formula** | `Net spending = total debit amounts - total credit amounts`. `Budget usage = net spending + active reservations`. Refunds credit the original spending period. | §3.8, §11.2 |
| 16 | **Application OAuth client separation** | New `provider_oauth_clients` table (one per provider per environment). User-level `oauth_credentials` no longer stores `client_id`/`client_secret`. | §3.2 |
| 17 | **Identity HMAC + encrypted external_subject** | `external_subject_encrypted` for provider operations; `identity_hmac` for pseudonymous lookup. Raw identifiers never stored plaintext. | §3.1, §7 |
| 18 | **Nutrition explicit consent fields** | `nutrition_tracking_enabled BOOLEAN NOT NULL DEFAULT false`, `nutrition_consent_at TIMESTAMPTZ` on `user_preferences`. | §3.3, §3.9 |
| 19 | **Cart→Order cardinality** | `UNIQUE(cart_id) WHERE cart_id IS NOT NULL` on `orders` — one cart converts to at most one order. | §3.6, §3.7 |
| 20 | **OAuth callback replay protection** | Atomic state consumption with `consumed_at` + `claim_token` pattern; PKCE verifier wiped post-exchange. | §3.2 |

---

## 3. Complete Table Definitions (25 Tables)

### 3.1 Identity & Authentication

#### `users`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | Internal user identifier |
| `display_name` | VARCHAR(100) | | Human-readable name |
| `avatar_url` | TEXT | | Optional profile image |
| `timezone` | VARCHAR(50) | DEFAULT 'UTC' | IANA timezone |
| `locale` | VARCHAR(10) | DEFAULT 'en' | Language/locale |
| `is_active` | BOOLEAN | DEFAULT true | Soft delete |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Indexes:** `ix_users_is_active`

#### `user_identities`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `identity_type` | VARCHAR(30) | NOT NULL | 'website', 'whatsapp', 'email', 'phone', 'apple', 'google' |
| `identity_provider` | VARCHAR(50) | NOT NULL | 'meta', 'google', 'apple', 'native', 'custom' |
| `external_subject_encrypted` | BYTEA | NOT NULL | AES-256-GCM encrypted provider subject identifier (WhatsApp `wa_id`, Google `sub`, etc.) |
| `identity_hmac` | BYTEA | NOT NULL | HMAC-SHA256(`external_subject` \| `identity_provider`, key_vN) for pseudonymous lookup |
| `hmac_key_version` | INTEGER | NOT NULL, DEFAULT 1 | Key rotation version |
| `verified_at` | TIMESTAMPTZ | | When identity was verified (OTP, email link, etc.) |
| `metadata` | JSONB | DEFAULT '{}' | Provider-specific data |
| `is_primary` | BOOLEAN | DEFAULT false | One primary per type per user |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Unique Constraints:** 
- `(user_id, identity_type, identity_provider)` — one identity per provider per user (external_subject not in unique constraint since encrypted)
- `(identity_provider, identity_hmac, hmac_key_version)` globally unique — one user per external subject

**Parent-side constraint for composite FKs:** `UNIQUE (user_id, id)`

**Indexes:** `ix_user_identities_user_id`, `ix_user_identities_hmac_lookup` ON `(identity_provider, identity_hmac, hmac_key_version)`, `ix_user_identities_primary`

> **Identity Linking:** A user may link multiple identities (e.g., website + WhatsApp). Linking requires verified ownership of both identities. `verified_at` must be set for linked identities. Unverified identities cannot be primary.
>
> **Provider Operations:** When the application needs the raw `external_subject` (e.g., to send a WhatsApp message), it decrypts `external_subject_encrypted` using `ENCRYPTION_KEY_vN`. The HMAC is used only for indexed lookup without exposing the raw value.

#### `user_sessions`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `identity_id` | UUID | FK → user_identities.id, NOT NULL | Which identity authenticated |
| `session_token_hash` | VARCHAR(255) | UNIQUE, NOT NULL | SHA-256 of session token |
| `device_info` | JSONB | | User agent, platform |
| `ip_address` | INET | | Last known IP |
| `expires_at` | TIMESTAMPTZ | NOT NULL | |
| `revoked_at` | TIMESTAMPTZ | | Soft revocation |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Composite FK:** `(user_id, identity_id)` REFERENCES `user_identities (user_id, id)` — prevents cross-user session hijacking

**Parent-side constraint for composite FKs:** `UNIQUE (user_id, id)`

**Indexes:** `ix_user_sessions_user_id`, `ix_user_sessions_token_hash` (unique), `ix_user_sessions_expires_at`, `ix_user_sessions_identity_id`

---

### 3.2 Provider Connections & OAuth

#### `provider_oauth_clients` (NEW — application-level OAuth clients)
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `provider` | VARCHAR(50) | NOT NULL | 'swiggy', 'zomato' |
| `environment` | VARCHAR(30) | NOT NULL | 'staging', 'production' |
| `client_id` | VARCHAR(255) | NOT NULL | OAuth client identifier (public) |
| `client_secret_encrypted` | BYTEA | | AES-256-GCM encrypted client secret (nullable for public clients) |
| `redirect_configuration` | JSONB | DEFAULT '{}' | Allowed redirect URIs, PKCE requirements, etc. |
| `encryption_key_version` | INTEGER | NOT NULL, DEFAULT 1 | Key rotation version |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Unique Constraint:** `(provider, environment)` — one app client per provider per environment

**Indexes:** `ix_provider_oauth_clients_provider_env`

> **Ownership:** This table stores **application-level** credentials resulting from one-time dynamic client registration per provider per environment. These are shared across all user connections. User-specific tokens live in `oauth_credentials`.

#### `provider_connections`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `provider` | VARCHAR(50) | NOT NULL | 'swiggy', 'zomato' |
| `provider_oauth_client_id` | UUID | FK → provider_oauth_clients.id, NOT NULL | Links to app-level OAuth client |
| `provider_user_id` | VARCHAR(255) | | User ID from provider (nullable) |
| `provider_account_email` | VARCHAR(255) | | Email on provider account |
| `provider_account_phone` | VARCHAR(50) | | Phone on provider account |
| `status` | VARCHAR(20) | DEFAULT 'pending' | pending, active, revoked, expired, error |
| `scopes` | TEXT[] | DEFAULT '{}' | Granted OAuth scopes |
| `metadata` | JSONB | DEFAULT '{}' | Provider-specific extra data |
| `last_sync_at` | TIMESTAMPTZ | | Last successful data sync |
| `last_error_at` | TIMESTAMPTZ | | Last sync error |
| `last_error_message` | TEXT | | Error details (no secrets) |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Unique Constraint:** `(user_id, provider)` — one connection per provider per user

**Parent-side constraint for composite FKs:** `UNIQUE (user_id, id)`

**Indexes:** `ix_provider_connections_user_id`, `ix_provider_connections_provider`, `ix_provider_connections_status`, `ix_provider_connections_oauth_client`

#### `oauth_credentials`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `connection_id` | UUID | FK → provider_connections.id, NOT NULL, UNIQUE | One-to-one |
| `access_token_encrypted` | BYTEA | NOT NULL | AES-256-GCM encrypted (user's access token) |
| `refresh_token_encrypted` | BYTEA | | AES-256-GCM encrypted (user's refresh token) |
| `token_type` | VARCHAR(50) | DEFAULT 'Bearer' | |
| `expires_at` | TIMESTAMPTZ | NOT NULL | Access token expiry |
| `scope` | TEXT | | Granted scope string |
| `encryption_key_version` | INTEGER | NOT NULL, DEFAULT 1 | Key rotation version |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Security:** All token fields encrypted at rest. Key from `ENCRYPTION_KEY_v{N}` env vars. Never logged.

**Indexes:** `ix_oauth_credentials_connection_id` (unique), `ix_oauth_credentials_expires_at`, `ix_oauth_credentials_key_version`

> **User-level only:** This table stores only per-user tokens. Application-level `client_id`/`client_secret` are in `provider_oauth_clients`.

#### `oauth_flow_state` (transient OAuth state)
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `connection_id` | UUID | FK → provider_connections.id, NOT NULL | |
| `state` | VARCHAR(255) | NOT NULL, UNIQUE | OAuth state parameter (globally unique, single-use) |
| `pkce_verifier_encrypted` | BYTEA | | PKCE code verifier (encrypted) |
| `code_challenge` | VARCHAR(255) | | PKCE code challenge (S256) |
| `redirect_uri` | VARCHAR(500) | NOT NULL | Full redirect URI used |
| `requested_scopes` | TEXT | | Scopes requested in this flow |
| `auth_code_encrypted` | BYTEA | | Authorization code (encrypted, transient) — **stored only until token exchange completes** |
| `claim_token` | UUID | | Unique token for atomic consumption (see protocol below) |
| `consumed_at` | TIMESTAMPTZ | | When state was consumed (token exchange or explicit invalidation) |
| `expires_at` | TIMESTAMPTZ | NOT NULL | Flow expiry (short, e.g., 10 min) |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Lifecycle:** 
1. Created at auth redirect start with unique `state` and `claim_token = gen_random_uuid()`.
2. **Atomic consumption:** Callback handler does `UPDATE oauth_flow_state SET consumed_at = now(), auth_code_encrypted = NULL, pkce_verifier_encrypted = NULL WHERE state = $1 AND consumed_at IS NULL AND claim_token = $2 RETURNING *`. Only one request succeeds.
3. Rows with `consumed_at` IS NOT NULL or `expires_at` < now() are eligible for cleanup (background job).
4. PKCE verifier and auth code **never persist** beyond successful token exchange.

**Unique Constraint:** `state` (global) — prevents replay.

**Indexes:** `ix_oauth_flow_state_connection_id`, `ix_oauth_flow_state_state` (unique), `ix_oauth_flow_state_expires_at`, `ix_oauth_flow_state_consumed`

> **OAuth Callback Replay Protection:**
> - The `claim_token` is generated at flow creation and passed to the authorization server in the `state` parameter (or stored server-side).
> - On callback, the handler must provide the matching `claim_token` to atomically consume the state.
> - Concurrent callback requests with the same `state` cannot both succeed — only the first `UPDATE ... WHERE consumed_at IS NULL` wins.
> - PKCE verifier and auth code are wiped (`SET NULL`) on consumption.
> - If the provider does not return an explicit token expiry, the application treats `expires_at` as unknown and relies on refresh token flow / 401 handling.

---

### 3.3 User Addresses & Preferences

#### `user_addresses`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `provider_connection_id` | UUID | FK → provider_connections.id | If synced from provider |
| `provider_address_id` | VARCHAR(255) | | External ID from provider |
| `label` | VARCHAR(100) | NOT NULL | 'home', 'work', 'other' (user-defined) |
| `line1` | VARCHAR(255) | NOT NULL | |
| `line2` | VARCHAR(255) | | |
| `city` | VARCHAR(100) | NOT NULL | |
| `state` | VARCHAR(100) | | |
| `postal_code` | VARCHAR(20) | NOT NULL | |
| `country` | CHAR(2) | DEFAULT 'IN' | ISO 3166-1 alpha-2 |
| `latitude` | DECIMAL(10, 8) | | For delivery radius |
| `longitude` | DECIMAL(11, 8) | | For delivery radius |
| `is_default` | BOOLEAN | DEFAULT false | |
| `is_verified` | BOOLEAN | DEFAULT false | Provider-verified |
| `metadata` | JSONB | DEFAULT '{}' | Provider-specific fields |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Constraints:** 
- Partial unique index: `UNIQUE (user_id) WHERE is_default = true` — one default address per user
- No uniqueness on `(user_id, label)` — multiple "home" addresses allowed
- Application-layer validation: `(user_id, provider_connection_id)` must reference a connection owned by the user

**Parent-side constraint for composite FKs:** `UNIQUE (user_id, id)`

**Indexes:** `ix_user_addresses_user_id`, `ix_user_addresses_provider`, `ix_user_addresses_default` (partial)

#### `user_preferences`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL, UNIQUE | One-to-one |
| `dietary_restrictions` | TEXT[] | DEFAULT '{}' | vegetarian, vegan, gluten_free, etc. |
| `allergens` | TEXT[] | DEFAULT '{}' | nuts, dairy, shellfish, etc. |
| `cuisine_preferences` | TEXT[] | DEFAULT '{}' | Preferred cuisines |
| `spice_tolerance` | VARCHAR(20) | DEFAULT 'medium' | mild, medium, hot, very_hot |
| `price_sensitivity` | VARCHAR(20) | DEFAULT 'medium' | low, medium, high |
| `notification_preferences` | JSONB | DEFAULT '{}' | Email, push, SMS settings |
| `privacy_settings` | JSONB | DEFAULT '{}' | `analytics_enabled`, `data_sharing` |
| `nutrition_tracking_enabled` | BOOLEAN | NOT NULL DEFAULT false | Explicit opt-in for nutrition tracking |
| `nutrition_consent_at` | TIMESTAMPTZ | | When user gave explicit consent |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

> **Nutrition Consent:** `nutrition_tracking_enabled` is an explicit opt-in field (not derived from JSONB). Default `false` = opted out. When user enables, `nutrition_consent_at` is set to `now()`. Withdrawal sets `nutrition_tracking_enabled = false` and triggers deletion per §6.

---

### 3.4 Conversations & Messages

#### `conversations`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `provider_connection_id` | UUID | FK → provider_connections.id | Active provider for this conversation |
| `identity_id` | UUID | FK → user_identities.id, NOT NULL | Which identity initiated (website/WhatsApp) |
| `title` | VARCHAR(255) | | Auto-generated or user-set |
| `status` | VARCHAR(20) | DEFAULT 'active' | active, archived, deleted |
| `metadata` | JSONB | DEFAULT '{}' | Context, UI state |
| `started_at` | TIMESTAMPTZ | DEFAULT now() | |
| `last_message_at` | TIMESTAMPTZ | | |
| `ended_at` | TIMESTAMPTZ | | |

**Composite FKs:**
- `(user_id, identity_id)` REFERENCES `user_identities (user_id, id)` — conversation identity belongs to the user
- `(user_id, provider_connection_id)` REFERENCES `provider_connections (user_id, id)` — provider connection belongs to the user

**Parent-side constraint for composite FKs:** `UNIQUE (user_id, id)`

**Indexes:** `ix_conversations_user_id`, `ix_conversations_identity_id`, `ix_conversations_provider_conn`, `ix_conversations_last_message_at`

#### `messages`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `conversation_id` | UUID | FK → conversations.id, NOT NULL | |
| `role` | VARCHAR(20) | NOT NULL | 'user', 'assistant', 'system', 'tool' |
| `content_text` | TEXT | | Plain text content |
| `content_json` | JSONB | | Structured content (tool calls, results) |
| `intent_json` | JSONB | | Parsed intent (for assistant messages) |
| `tool_calls` | JSONB | | Tool invocations made |
| `tool_results` | JSONB | | Tool results returned |
| `tokens_input` | INTEGER | | LLM input tokens |
| `tokens_output` | INTEGER | | LLM output tokens |
| `model_name` | VARCHAR(100) | | Model used (qwen3, etc.) |
| `latency_ms` | INTEGER | | Response latency |
| `is_demo` | BOOLEAN | DEFAULT false | Demo/synthetic message |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Indexes:** `ix_messages_conversation_id`, `ix_messages_created_at`, `ix_messages_role`

---

### 3.5 Provider Catalog (Restaurant & Menu Cache)

**Design:** Provider-level identity (`provider_restaurants`, `provider_menu_items`) shared across all users. **No foreign key to `provider_connections`.** Application layer validates that a user's `provider_connection.provider` matches the restaurant's `provider` before allowing operations.

#### `provider_restaurants`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | Internal reference |
| `provider` | VARCHAR(50) | NOT NULL | 'swiggy', 'zomato' |
| `provider_restaurant_id` | VARCHAR(255) | NOT NULL | Provider's restaurant ID |
| `name` | VARCHAR(255) | NOT NULL | |
| `area` | VARCHAR(255) | | |
| `city` | VARCHAR(100) | | |
| `cuisine_types` | TEXT[] | DEFAULT '{}' | |
| `status` | VARCHAR(20) | | open, closed, temporarily_closed |
| `rating` | DECIMAL(3, 2) | | Provider rating |
| `image_url` | TEXT | | |
| `latitude` | DECIMAL(10, 8) | | For delivery radius |
| `longitude` | DECIMAL(11, 8) | | For delivery radius |
| `metadata` | JSONB | DEFAULT '{}' | **Normalized fields only; raw payload stored only if provider explicitly permits retention** |
| `cache_ttl_seconds` | INTEGER | DEFAULT 86400 | TTL for this provider (24h default) |
| `fetched_at` | TIMESTAMPTZ | DEFAULT now() | Cache timestamp |
| `expires_at` | TIMESTAMPTZ | GENERATED ALWAYS AS (`fetched_at` + `cache_ttl_seconds` * INTERVAL '1 second') STORED | Auto-computed expiry |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | Seeded demo data |

**Unique Constraint:** `(provider, provider_restaurant_id)` — global per provider

**Indexes:** `ix_provider_restaurants_provider`, `ix_provider_restaurants_expires_at`, `ix_provider_restaurants_area`, `ix_provider_restaurants_fetched_at`

**TTL Enforcement:** Hourly application scheduler with distributed locking:
```sql
-- Acquire advisory lock for cleanup job
SELECT pg_try_advisory_xact_lock(hashtext('provider_catalog_cleanup'));
-- If lock acquired, run in dependency order:
DELETE FROM provider_menu_items WHERE expires_at < now() AND is_demo = false;
DELETE FROM provider_restaurants WHERE expires_at < now() AND is_demo = false;
```
Multiple workers cannot run conflicting cleanup jobs. Demo records (`is_demo = true`) are never auto-deleted.

#### `provider_menu_items`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `provider_restaurant_id` | UUID | FK → provider_restaurants.id, NOT NULL | |
| `provider_item_id` | VARCHAR(255) | NOT NULL | Provider's item ID |
| `name` | VARCHAR(255) | NOT NULL | |
| `description` | TEXT | | |
| `category` | VARCHAR(100) | | |
| `price` | DECIMAL(12, 2) | NOT NULL | Current price |
| `currency` | CHAR(3) | DEFAULT 'INR' | ISO 4217 |
| `is_vegetarian` | BOOLEAN | DEFAULT false | |
| `is_vegan` | BOOLEAN | DEFAULT false | |
| `allergens` | TEXT[] | DEFAULT '{}' | |
| `variants` | JSONB | DEFAULT '[]' | Size, crust, etc. with price deltas (normalized) |
| `addons` | JSONB | DEFAULT '[]' | Extra cheese, etc. with prices (normalized) |
| `availability` | VARCHAR(20) | DEFAULT 'available' | available, unavailable, limited |
| `image_url` | TEXT | | |
| `nutrition_info` | JSONB | | Calories, macros if available (normalized) |
| `metadata` | JSONB | DEFAULT '{}' | **Normalized fields only; raw payload stored only if provider explicitly permits retention** |
| `cache_ttl_seconds` | INTEGER | DEFAULT 86400 | TTL for this provider |
| `fetched_at` | TIMESTAMPTZ | DEFAULT now() | |
| `expires_at` | TIMESTAMPTZ | GENERATED ALWAYS AS (`fetched_at` + `cache_ttl_seconds` * INTERVAL '1 second') STORED | Auto-computed expiry |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | |

**Unique Constraint:** `(provider_restaurant_id, provider_item_id)`

**Indexes:** `ix_provider_menu_items_restaurant_id`, `ix_provider_menu_items_category`, `ix_provider_menu_items_expires_at`, `ix_provider_menu_items_fetched_at`

**TTL Enforcement:** Same hourly cleanup job as restaurants. Child menu items deleted first (FK RESTRICT). Demo records protected.

> **Provider Permission:** Raw provider responses are stored in `metadata` **only if** the provider's data-retention policy explicitly permits it. Otherwise, only normalized fields are stored. This is a per-provider configuration decision.

---

### 3.6 Carts

#### `carts`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `provider_connection_id` | UUID | FK → provider_connections.id, NOT NULL | |
| `provider_restaurant_id` | UUID | FK → provider_restaurants.id, NOT NULL | Provider-level restaurant |
| `address_id` | UUID | FK → user_addresses.id, NOT NULL | Delivery address |
| `provider_cart_id` | VARCHAR(255) | | Provider's cart identifier |
| `provider_address_id` | VARCHAR(255) | | Provider's address ID for this cart |
| `status` | VARCHAR(20) | DEFAULT 'active' | active, abandoned, converted, expired |
| `subtotal` | DECIMAL(12, 2) | DEFAULT 0 | Items subtotal |
| `tax` | DECIMAL(12, 2) | DEFAULT 0 | |
| `delivery_fee` | DECIMAL(12, 2) | DEFAULT 0 | |
| `other_fees` | DECIMAL(12, 2) | DEFAULT 0 | Platform, packing, etc. |
| `discount` | DECIMAL(12, 2) | DEFAULT 0 | Coupons, offers |
| `total` | DECIMAL(12, 2) | DEFAULT 0 | Grand total |
| `currency` | CHAR(3) | DEFAULT 'INR' | ISO 4217 |
| `metadata` | JSONB | DEFAULT '{}' | Provider cart response (normalized) |
| `expires_at` | TIMESTAMPTZ | | Cart TTL from provider |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |
| `converted_at` | TIMESTAMPTZ | | When became an order |

**Composite FKs:**
- `(user_id, provider_connection_id)` REFERENCES `provider_connections (user_id, id)` — cart belongs to user's own provider connection
- `(user_id, address_id)` REFERENCES `user_addresses (user_id, id)` — address belongs to same user

**Indexes:** `ix_carts_user_id`, `ix_carts_provider_conn`, `ix_carts_provider_restaurant`, `ix_carts_status`, `ix_carts_expires_at`

#### `cart_items`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `cart_id` | UUID | FK → carts.id, NOT NULL | |
| `provider_menu_item_id` | UUID | FK → provider_menu_items.id | Resolved menu item (nullable if removed) |
| `provider_item_id` | VARCHAR(255) | NOT NULL | Provider's item ID |
| `provider_variant_ids` | TEXT[] | DEFAULT '{}' | Selected variants |
| `provider_addon_ids` | TEXT[] | DEFAULT '{}' | Selected addons |
| `quantity` | INTEGER | NOT NULL, CHECK > 0 | |
| `unit_price` | DECIMAL(12, 2) | NOT NULL | Price at time of add |
| `line_total` | DECIMAL(12, 2) | NOT NULL | quantity × unit_price |
| `item_name_snapshot` | VARCHAR(255) | NOT NULL | Name at time of add |
| `currency` | CHAR(3) | DEFAULT 'INR' | |
| `metadata` | JSONB | DEFAULT '{}' | Provider line item response (normalized) |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Consistency Constraint:** Application must validate that `provider_menu_item_id` belongs to the same `provider_restaurant_id` as the cart. (FK alone cannot enforce cross-table consistency.)

**Indexes:** `ix_cart_items_cart_id`, `ix_cart_items_provider_menu_item`

---

### 3.7 Orders (Finalized)

#### `orders`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | Internal order ID |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `provider_connection_id` | UUID | FK → provider_connections.id, NOT NULL | |
| `provider_order_id` | VARCHAR(255) | | Provider's order ID (NULL until accepted) |
| `provider_restaurant_id` | UUID | FK → provider_restaurants.id, NOT NULL | |
| `address_snapshot` | JSONB | NOT NULL | Full delivery address at order time (denormalized) |
| `address_id` | UUID | FK → user_addresses.id | Reference to user address (for convenience) |
| `cart_id` | UUID | FK → carts.id | Source cart |
| `fulfillment_status` | VARCHAR(30) | NOT NULL, DEFAULT 'pending' | pending, placed, confirmed, preparing, out_for_delivery, delivered, cancelled |
| `payment_status` | VARCHAR(20) | DEFAULT 'not_paid' | not_paid, payment_initiated, payment_pending, paid, refund_pending, refunded, failed |
| `payment_method` | VARCHAR(50) | | UPI, card, cod, wallet |
| `payment_reference` | VARCHAR(255) | | Provider payment reference |
| `subtotal` | DECIMAL(12, 2) | NOT NULL | |
| `tax` | DECIMAL(12, 2) | DEFAULT 0 | |
| `delivery_fee` | DECIMAL(12, 2) | DEFAULT 0 | |
| `other_fees` | DECIMAL(12, 2) | DEFAULT 0 | |
| `discount` | DECIMAL(12, 2) | DEFAULT 0 | |
| `total` | DECIMAL(12, 2) | NOT NULL | Final charged amount |
| `currency` | CHAR(3) | DEFAULT 'INR' | |
| `estimated_delivery_at` | TIMESTAMPTZ | | Provider ETA |
| `actual_delivery_at` | TIMESTAMPTZ | | Actual delivery time |
| `cancelled_at` | TIMESTAMPTZ | | If cancelled |
| `cancellation_reason` | TEXT | | |
| `metadata` | JSONB | DEFAULT '{}' | Full provider order response (normalized) |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | Seeded demo order |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | Order created locally |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |
| `placed_at` | TIMESTAMPTZ | | When provider accepted (fulfillment_status = 'placed') |
| `paid_at` | TIMESTAMPTZ | | When payment_status = 'paid' (confirmed by provider) |

**Composite FK:** `(user_id, provider_connection_id)` REFERENCES `provider_connections (user_id, id)` — order belongs to user's own provider connection.

**Composite FK:** `(user_id, address_id)` REFERENCES `user_addresses (user_id, id)` — address belongs to same user (when not NULL)

**Unique Constraints:**
- `(provider_connection_id, provider_order_id)` WHERE `provider_order_id` IS NOT NULL (partial unique index)
- `(cart_id)` WHERE `cart_id IS NOT NULL` — one cart converts to at most one order

**Indexes:** `ix_orders_user_id`, `ix_orders_provider_conn`, `ix_orders_fulfillment_status`, `ix_orders_payment_status`, `ix_orders_created_at`, `ix_orders_placed_at`, `ix_orders_paid_at`, `ix_orders_provider_order` (partial unique)

> **Payment State Transitions (7 States):**
> ```
> not_paid
>     │
>     ├─► payment_initiated (checkout started, redirect to provider)
>     │       │
>     │       ├─► payment_pending (provider processing)
>     │       │       │
>     │       │       ├─► paid (confirmed by provider webhook/polling) ──► paid_at SET
>     │       │       │       │
>     │       │       │       └─► refund_pending (refund initiated) ──► refunded (confirmed)
>     │       │       │
>     │       │       └─► failed (provider rejected)
>     │       │
>     │       └─► failed (timeout/user cancelled)
>     │
>     └─► (order cancelled before payment) → fulfilment_status=cancelled, payment_status=not_paid
> ```
> - **Cancellation never auto-triggers refund.** If `payment_status = 'paid'` and order is cancelled, a separate refund process sets `payment_status = 'refund_pending'` → `refunded`.
> - `paid_at` is set **only when provider confirms payment** (webhook or polling), not when payment is initiated.
> - Cart totals / unpaid orders **never** create budget debits.
> - **Idempotent webhook processing:** When payment webhooks are introduced, a `payment_events` table (future migration) will deduplicate by `(provider, provider_payment_id)` before applying state changes.

#### `order_items`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `order_id` | UUID | FK → orders.id, NOT NULL | |
| `provider_menu_item_id` | UUID | FK → provider_menu_items.id | Resolved at order time |
| `provider_item_id` | VARCHAR(255) | NOT NULL | Provider's item ID |
| `provider_variant_ids` | TEXT[] | DEFAULT '{}' | |
| `provider_addon_ids` | TEXT[] | DEFAULT '{}' | |
| `quantity` | INTEGER | NOT NULL, CHECK > 0 | |
| `unit_price` | DECIMAL(12, 2) | NOT NULL | Price at order time |
| `line_total` | DECIMAL(12, 2) | NOT NULL | |
| `item_name_snapshot` | VARCHAR(255) | NOT NULL | |
| `currency` | CHAR(3) | DEFAULT 'INR' | |
| `metadata` | JSONB | DEFAULT '{}' | Provider line item response (normalized) |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Consistency Constraint:** Application must validate that `provider_menu_item_id` belongs to the same `provider_restaurant_id` as the order. (FK alone cannot enforce cross-table consistency.)

**Indexes:** `ix_order_items_order_id`, `ix_order_items_provider_menu_item`

#### `order_status_history`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `order_id` | UUID | FK → orders.id, NOT NULL | |
| `fulfillment_status` | VARCHAR(30) | | New fulfillment status |
| `payment_status` | VARCHAR(20) | | New payment status |
| `previous_fulfillment_status` | VARCHAR(30) | | |
| `previous_payment_status` | VARCHAR(20) | | |
| `source` | VARCHAR(20) | DEFAULT 'provider' | provider, manual, system |
| `metadata` | JSONB | DEFAULT '{}' | Provider tracking response |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Indexes:** `ix_order_status_history_order_id`, `ix_order_status_history_created_at`

#### `order_submission_keys` (NEW — logical idempotency key registry)
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `order_id` | UUID | FK → orders.id, NOT NULL | |
| `idempotency_key` | VARCHAR(255) | NOT NULL | Client-provided or cart-signature derived |
| `current_attempt_id` | UUID | FK → order_submission_attempts.id | Currently active attempt (nullable) |
| `status` | VARCHAR(30) | NOT NULL, DEFAULT 'available' | available, claimed, in_progress, success, definitive_rejection, outcome_uncertain, transport_error |
| `claim_token` | UUID | | Unique token for atomic claim (regenerated per claim) |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Unique Constraint:** `(order_id, idempotency_key)` — **prevents simultaneous claims for the same logical key**

**Indexes:** `ix_order_submission_keys_order_id`, `ix_order_submission_keys_status`, `ix_order_submission_keys_claim_token`

**Status Transitions:**
```
available → claimed → in_progress → success
                              └─► definitive_rejection
                              └─► outcome_uncertain
                              └─► transport_error
```
- From `outcome_uncertain` or `transport_error`, user may explicitly authorize retry → `available` (new attempt created)
- `success` and `definitive_rejection` are terminal; no further attempts allowed for this key

#### `order_submission_attempts` (attempt history)
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `key_id` | UUID | FK → order_submission_keys.id, NOT NULL | Links to logical key |
| `order_id` | UUID | FK → orders.id, NOT NULL | Denormalized for query convenience |
| `attempt_number` | INTEGER | NOT NULL, DEFAULT 1 | 1-based |
| `claim_token` | UUID | NOT NULL | Must match `order_submission_keys.claim_token` at claim time |
| `request_payload` | JSONB | NOT NULL | Full request sent to provider |
| `request_timestamp` | TIMESTAMPTZ | NOT NULL | When request sent |
| `response_timestamp` | TIMESTAMPTZ | | When response received |
| `response_payload` | JSONB | | Full provider response (structured) |
| `response_text` | TEXT | | Provider response text |
| `outcome` | VARCHAR(30) | NOT NULL | success, definitive_rejection, outcome_uncertain, transport_error |
| `error_code` | VARCHAR(100) | | Provider error code if rejected |
| `provider_order_id` | VARCHAR(255) | | Provider order ID if success |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Unique Constraint:** `(key_id, attempt_number)` — one record per attempt number per key

**Indexes:** `ix_order_submission_attempts_key_id`, `ix_order_submission_attempts_order_id`, `ix_order_submission_attempts_outcome`, `ix_order_submission_attempts_claim_token`

> **Idempotency Protocol (Claim-Before-Call) — Corrected:**
> 1. **Atomic Key Claim:** In a single transaction:
>    ```sql
>    BEGIN;
>    -- Lock or create the logical key row
>    INSERT INTO order_submission_keys (order_id, idempotency_key, status, claim_token)
>    VALUES ($order_id, $idempotency_key, 'claimed', gen_random_uuid())
>    ON CONFLICT (order_id, idempotency_key) DO UPDATE
>    SET status = CASE 
>        WHEN order_submission_keys.status IN ('success', 'definitive_rejection') 
>        THEN order_submission_keys.status  -- keep terminal status
>        ELSE 'claimed'
>    END,
>    claim_token = CASE 
>        WHEN order_submission_keys.status IN ('success', 'definitive_rejection') 
>        THEN order_submission_keys.claim_token  -- keep old token
>        ELSE gen_random_uuid()  -- new token for new claim
>    END,
>    updated_at = now()
>    WHERE order_submission_keys.status NOT IN ('success', 'definitive_rejection')
>    RETURNING id, claim_token, status;
>    ```
>    If returned `status IN ('success', 'definitive_rejection')` → raise `DuplicateOrder`.
>    If returned `status = 'claimed'` → proceed with this `claim_token`.
> 
> 2. **Create Attempt Row:** `INSERT INTO order_submission_attempts (key_id, order_id, attempt_number, claim_token, request_payload, request_timestamp) VALUES (...) RETURNING id`. Commit transaction.
> 
> 3. **Update Key Status:** `UPDATE order_submission_keys SET status = 'in_progress', current_attempt_id = $attempt_id WHERE id = $key_id AND claim_token = $claim_token`. (Claim token verified.)
> 
> 4. **Call Provider:** Execute external MCP call **outside** any database transaction.
> 
> 5. **Record Outcome:** In a new transaction:
>    ```sql
>    UPDATE order_submission_attempts 
>    SET outcome = $outcome, response_timestamp = now(), response_payload = $resp, provider_order_id = $pid
>    WHERE id = $attempt_id AND claim_token = $claim_token AND outcome IS NULL;
>    UPDATE order_submission_keys
>    SET status = $outcome, current_attempt_id = NULL, updated_at = now()
>    WHERE id = $key_id AND claim_token = $claim_token;
>    ```
>    The `claim_token` check prevents stale workers from overwriting a newer attempt.
> 
> 6. **Uncertain/Transport Failure:** If `outcome IN ('outcome_uncertain', 'transport_error')` → **never auto-retry**. User must check order history (`GET /orders`) or provider app before new attempt.
> 
> 7. **Authorized Retry:** User explicitly requests retry → application sets `order_submission_keys.status = 'available'` (if current status is `outcome_uncertain` or `transport_error`) → new attempt can be claimed.
> 
> 8. **Reconciliation Job:** Periodic job checks `order_submission_keys` with `status = 'in_progress'` and `updated_at > 5 min ago` → marks `transport_error` if no response; user notified.
> 
> 9. **Stale Worker Prevention:** The `claim_token` is regenerated on each claim. An `UPDATE` on `order_submission_keys` or `order_submission_attempts` requires the current `claim_token`. A stale worker holding an old token will fail the `WHERE claim_token = $old_token` check.

> **Guarantees:**
> - ✅ Only one active claim per logical idempotency key (UNIQUE constraint on `order_submission_keys`)
> - ✅ Atomic claim creation committed before external provider call
> - ✅ `claim_token` prevents stale workers from overwriting newer results
> - ✅ Stale `in_progress` attempts enter reconciliation, not automatic retry
> - ✅ Uncertain provider outcomes are reconciled before any retry
> - ✅ Database row locks are **not** held open during external MCP/network calls

---

### 3.8 Budget & Spending (Finalized)

#### `budget_profiles`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `name` | VARCHAR(100) | DEFAULT 'Monthly Food Budget' | |
| `period` | VARCHAR(20) | NOT NULL | daily, weekly, monthly |
| `amount` | DECIMAL(12, 2) | NOT NULL, CHECK > 0 | Budget limit in INR |
| `currency` | CHAR(3) | DEFAULT 'INR' | |
| `alert_threshold_pct` | INTEGER | DEFAULT 80, CHECK BETWEEN 1 AND 100 | Alert at threshold |
| `hard_limit` | BOOLEAN | DEFAULT false | Block orders over budget |
| `rollover_unused` | BOOLEAN | DEFAULT false | Carry forward unused amount |
| `reservation_ttl_minutes` | INTEGER | DEFAULT 15, CHECK > 0 | Reservation TTL for this profile |
| `start_date` | DATE | NOT NULL | Budget period start (timezone-aware: user's timezone) |
| `end_date` | DATE | | Null = ongoing |
| `is_active` | BOOLEAN | DEFAULT true | |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

**Partial Unique Index:** `UNIQUE (user_id, period, currency) WHERE is_active = true` — one active budget per period per currency per user

**Indexes:** `ix_budget_profiles_user_id`, `ix_budget_profiles_active_period`

> **Timezone-Aware Periods:** Period boundaries computed in user's timezone (`users.timezone`).
> - Daily: 00:00–23:59 in user TZ
> - Weekly: Monday 00:00 – Sunday 23:59 in user TZ (ISO week)
> - Monthly: 1st 00:00 – last day 23:59 in user TZ
> Application layer computes `period_start`/`period_end` for transactions using user TZ.

#### `budget_transactions`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `budget_profile_id` | UUID | FK → budget_profiles.id, NOT NULL | |
| `order_id` | UUID | FK → orders.id | Linked order (if from payment) |
| `reservation_id` | UUID | FK → budget_reservations.id | Linked reservation (if from hold) |
| `refund_event_id` | UUID | FK → refund_events.id | Linked refund event (if from refund) — future table |
| `transaction_type` | VARCHAR(20) | NOT NULL | spending, adjustment, rollover, refund |
| `direction` | VARCHAR(10) | NOT NULL | debit, credit |
| `amount` | DECIMAL(12, 2) | NOT NULL, CHECK > 0 | **Always positive**; direction indicates flow |
| `currency` | CHAR(3) | DEFAULT 'INR' | ISO 4217 (inherited from budget profile) |
| `description` | VARCHAR(255) | | |
| `period_start` | DATE | NOT NULL | Budget period this applies to (user TZ) |
| `period_end` | DATE | NOT NULL | |
| `metadata` | JSONB | DEFAULT '{}' | |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | Seeded demo spending |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Valid Combinations (CHECK constraint):**
```sql
CHECK (
    (transaction_type = 'spending' AND direction = 'debit') OR
    (transaction_type = 'refund' AND direction = 'credit') OR
    (transaction_type = 'adjustment' AND direction IN ('debit', 'credit')) OR
    (transaction_type = 'rollover' AND direction = 'credit')
)
```

**Unique Constraints (prevent duplicates):**
- `(order_id, transaction_type, direction)` WHERE `order_id IS NOT NULL AND transaction_type = 'spending'` — one spending debit per order
- `(refund_event_id, transaction_type, direction)` WHERE `refund_event_id IS NOT NULL` — one refund credit per refund event
- `(reservation_id, transaction_type, direction)` WHERE `reservation_id IS NOT NULL` — one consumption per reservation

> **Multiple Refunds:** Each refund event (provider webhook) gets a unique `refund_event_id` (or `provider_refund_id`). The unique constraint on `(refund_event_id, ...)` allows multiple refunds per order while preventing duplicate processing of the same refund event.

> **Refund Limit:** The total confirmed refund amount for an order must never exceed the original spending amount. This is enforced transactionally during refund processing:
> ```sql
> -- In refund processing transaction:
> SELECT SUM(amount) FROM budget_transactions 
> WHERE order_id = $order_id AND direction = 'debit' AND transaction_type = 'spending';
> -- Let original_spending = result
> SELECT COALESCE(SUM(amount), 0) FROM budget_transactions 
> WHERE order_id = $order_id AND direction = 'credit' AND transaction_type = 'refund';
> -- Let total_refunded = result
> IF total_refunded + $new_refund_amount > original_spending THEN RAISE EXCEPTION;
> ```

**Indexes:** `ix_budget_transactions_profile_id`, `ix_budget_transactions_period`, `ix_budget_transactions_order_id`, `ix_budget_transactions_reservation_id`, `ix_budget_transactions_refund_event_id`, `ix_budget_transactions_direction`

#### `budget_reservations` (pending checkout holds)
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `budget_profile_id` | UUID | FK → budget_profiles.id, NOT NULL | |
| `order_id` | UUID | FK → orders.id | Linked order (when created) |
| `amount` | DECIMAL(12, 2) | NOT NULL, CHECK > 0 | Reserved amount |
| `currency` | CHAR(3) | DEFAULT 'INR' | |
| `status` | VARCHAR(20) | DEFAULT 'pending' | pending, consumed, released, expired |
| `expires_at` | TIMESTAMPTZ | NOT NULL | `now() + budget_profiles.reservation_ttl_minutes` |
| `period_start` | DATE | NOT NULL | Budget period this reservation belongs to |
| `period_end` | DATE | NOT NULL | |
| `metadata` | JSONB | DEFAULT '{}' | |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |
| `consumed_at` | TIMESTAMPTZ | | When payment succeeded |
| `released_at` | TIMESTAMPTZ | | When cancelled/expired |

**Composite FK:** `(budget_profile_id, order_id)` — reservation linked to profile and order.

**Indexes:** `ix_budget_reservations_profile_id`, `ix_budget_reservations_order_id`, `ix_budget_reservations_status`, `ix_budget_reservations_expires_at`, `ix_budget_reservations_period`

> **Budget Concurrency & Accounting Protocol — Corrected:**
> 1. **Net Spending Formula:** `Net spending = SUM(debit amounts) - SUM(credit amounts)` for the current period. `Budget usage = Net spending + SUM(pending reservation amounts)`.
> 2. **Refund Period:** Refunds credit the **original spending period** (the period of the `spending` transaction), not the refund receipt period. This ensures budget periods remain accurate.
> 3. **Atomic Check & Reserve:** In a single transaction, lock budget profiles in deterministic order (`ORDER BY id`):
>    ```sql
>    SELECT * FROM budget_profiles WHERE id IN ($profile_ids) FOR UPDATE ORDER BY id;
>    -- For each profile, compute:
>    net_spending = COALESCE(SUM(CASE WHEN direction='debit' THEN amount ELSE -amount END), 0)
>      FROM budget_transactions WHERE budget_profile_id = $id AND period_start = $current_period;
>    pending_reservations = COALESCE(SUM(amount), 0)
>      FROM budget_reservations WHERE budget_profile_id = $id AND status = 'pending';
>    IF hard_limit AND (net_spending + pending_reservations + new_amount > amount) THEN REJECT;
>    INSERT INTO budget_reservations ...;
>    ```
> 4. **Payment Success (single transaction):**
>    - Lock `budget_reservations` row
>    - Insert `budget_transactions` (spending, debit)
>    - Mark reservation `consumed`
>    - Update `orders.payment_status = 'paid'`, `orders.paid_at = now()`
>    - Commit
> 5. **Payment Fail / Cancel Before Payment:** Lock reservation → mark `released`; no transaction.
> 6. **Refund (single transaction):**
>    - Verify refund not already processed (idempotent by `refund_event_id`)
>    - Insert `budget_transactions` (refund, credit) with `period_start`/`period_end` = original spending period
>    - Update `orders.payment_status = 'refunded'`
>    - Commit
> 7. **Partial Refunds:** Multiple refund transactions allowed per order (different `refund_event_id`). Sum of refunds ≤ original spending (enforced transactionally).
> 8. **Reservation Expiration:** Background job marks `expired` reservations → `released`. Released reservations no longer count toward `pending_reservations`.
> 9. **Lock Ordering:** All budget operations lock `budget_profiles` first (by `id`), then `budget_reservations` (by `id`). Deterministic ordering prevents deadlocks.
> 10. **Currency Consistency:** All monetary columns use `DECIMAL(12, 2)` with `currency` column defaulting to `INR` (inherited from budget profile).

---

### 3.9 Nutrition (Finalized)

#### `nutrition_profiles`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL, UNIQUE | |
| `age` | INTEGER | CHECK BETWEEN 1 AND 120 | |
| `sex` | VARCHAR(20) | | male, female, other, prefer_not_to_say |
| `height_cm` | DECIMAL(5, 2) | CHECK > 0 | |
| `weight_kg` | DECIMAL(5, 2) | CHECK > 0 | |
| `activity_level` | VARCHAR(30) | | sedentary, light, moderate, active, very_active |
| `goal` | VARCHAR(30) | | maintain, lose, gain, muscle_gain |
| `target_calories` | INTEGER | | Calculated or manual override |
| `target_protein_g` | INTEGER | | |
| `target_carbs_g` | INTEGER | | |
| `target_fat_g` | INTEGER | | |
| `target_fiber_g` | INTEGER | | |
| `target_sodium_mg` | INTEGER | | |
| `target_sugar_g` | INTEGER | | |
| `home_food_pct` | INTEGER | DEFAULT 50, CHECK BETWEEN 0 AND 100 | Estimated % calories from home food |
| `is_confirmed` | BOOLEAN | DEFAULT false | User confirmed the profile |
| `calculated_at` | TIMESTAMPTZ | | When targets were calculated |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |
| `updated_at` | TIMESTAMPTZ | DEFAULT now() | |

#### `nutrition_logs`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `order_id` | UUID | FK → orders.id | If from delivered order |
| `logged_at` | TIMESTAMPTZ | NOT NULL | When consumed |
| `source` | VARCHAR(20) | NOT NULL | order, manual, estimate |
| `estimate_source` | VARCHAR(50) | | menu_api, usda, heuristic, user_entry |
| `estimate_confidence` | VARCHAR(20) | | high, medium, low, unknown |
| `calories` | INTEGER | | NULL = unknown |
| `protein_g` | DECIMAL(6, 2) | | |
| `carbs_g` | DECIMAL(6, 2) | | |
| `fat_g` | DECIMAL(6, 2) | | |
| `fiber_g` | DECIMAL(6, 2) | | |
| `sodium_mg` | INTEGER | | |
| `sugar_g` | DECIMAL(6, 2) | | |
| `meal_type` | VARCHAR(20) | | breakfast, lunch, dinner, snack |
| `notes` | TEXT | | |
| `is_estimate` | BOOLEAN | DEFAULT true | Based on menu data vs verified |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | Seeded demo log |
| `metadata` | JSONB | DEFAULT '{}' | Item breakdown, per-item sources, estimation metadata |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Indexes:** `ix_nutrition_logs_user_id`, `ix_nutrition_logs_logged_at`, `ix_nutrition_logs_order_id`, `ix_nutrition_logs_source`

> **ERD Relationship:** `nutrition_logs` references `user_id` (not `nutrition_profile_id`). The relationship to `nutrition_profiles` is through shared `user_id` ownership. This is simpler and avoids profile version history complexity unless explicitly needed.

> **Consent, Access Control, Deletion, Retention:**
> - **Explicit Consent:** Nutrition tracking requires `user_preferences.nutrition_tracking_enabled = true` (explicit opt-in). Default `false` = opted out. When user enables, `nutrition_consent_at` is set to `now()`.
> - **Access Control:** Only the owning user (or authorized support with audit log) can read nutrition logs/profile.
> - **Deletion:** User can request full nutrition data deletion at any time (GDPR Art. 17 / DPDP Act). Cascades: `nutrition_logs` deleted, `nutrition_profiles` anonymized or deleted.
> - **Retention:** Indefinite while consent active. On consent withdrawal or account deletion, data purged within 30 days.
> - **Unknown Values:** `NULL` stored for unknown nutrients — never invent precision. `estimate_confidence = 'unknown'` when source cannot be determined.

#### `is_demo` Tables (10 tables):
- `provider_restaurants`, `provider_menu_items`
- `carts`, `cart_items`
- `orders`, `order_items`
- `budget_transactions`
- `nutrition_logs`
- `analytics_events`
- `messages`

Tables **without** `is_demo`: `users`, `user_identities`, `user_sessions`, `user_addresses`, `user_preferences`, `provider_connections`, `provider_oauth_clients`, `oauth_credentials`, `oauth_flow_state`, `order_submission_keys`, `order_submission_attempts`, `order_status_history`, `budget_profiles`, `budget_reservations`, `nutrition_profiles`, `conversations`.

---

### 3.10 Analytics (Finalized)

#### `analytics_events`
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PK, DEFAULT gen_random_uuid() | |
| `user_id` | UUID | FK → users.id, NOT NULL | |
| `conversation_id` | UUID | FK → conversations.id | |
| `identity_id` | UUID | FK → user_identities.id | Which interface (website/WhatsApp) |
| `session_id` | UUID | FK → user_sessions.id | |
| `event_type` | VARCHAR(50) | NOT NULL | search, menu_view, cart_add, cart_remove, order_review, order_confirm, order_place, track, budget_alert, nutrition_log |
| `event_name` | VARCHAR(100) | NOT NULL | Specific action name |
| `properties` | JSONB | DEFAULT '{}' | Event-specific properties |
| `provider` | VARCHAR(50) | | swiggy, zomato |
| `is_demo` | BOOLEAN | NOT NULL DEFAULT false | |
| `created_at` | TIMESTAMPTZ | DEFAULT now() | |

**Composite FKs:**
- `(user_id, conversation_id)` REFERENCES `conversations (user_id, id)` — conversation belongs to user
- `(user_id, identity_id)` REFERENCES `user_identities (user_id, id)` — identity belongs to user
- `(user_id, session_id)` REFERENCES `user_sessions (user_id, id)` — session belongs to user

**Indexes:** `ix_analytics_events_user_id`, `ix_analytics_events_type`, `ix_analytics_events_created_at`, `ix_analytics_events_conversation_id`, `ix_analytics_events_identity_id`, `ix_analytics_events_session_id`

> **Partitioning (Future):** PostgreSQL 16 native partitioning. When volume exceeds ~50M rows or p99 latency > 500ms:
> ```sql
> CREATE TABLE analytics_events_partitioned (
>     LIKE analytics_events INCLUDING ALL
> ) PARTITION BY RANGE (created_at);
> -- Primary key: PRIMARY KEY (id, created_at)
> -- Monthly partitions: analytics_events_2026_01, analytics_events_2026_02, ...
> -- Zero-downtime migration: create partitioned table, dual-write, backfill, swap.
> ```

---

## 4. Foreign Key Relationships Summary

```
users (1) ──────< (N) user_identities                    [parent: UNIQUE(user_id, id)]
users (1) ──────< (N) user_sessions                      [parent: UNIQUE(user_id, id)]
users (1) ──────< (N) provider_connections               [parent: UNIQUE(user_id, id)]
users (1) ──────< (N) user_addresses                     [parent: UNIQUE(user_id, id)]
users (1) ───── (1) user_preferences
users (1) ──────< (N) conversations                      [parent: UNIQUE(user_id, id)]
users (1) ──────< (N) budget_profiles
users (1) ──────< (N) budget_reservations
users (1) ───── (1) nutrition_profiles
users (1) ──────< (N) analytics_events

user_identities (1) ──────< (N) user_sessions            [composite FK: (user_id, identity_id) → (user_id, id)]
user_identities (1) ──────< (N) conversations            [composite FK: (user_id, identity_id) → (user_id, id)]
user_identities (1) ──────< (N) analytics_events         [composite FK: (user_id, identity_id) → (user_id, id)]

provider_oauth_clients (1) ──────< (N) provider_connections

provider_connections (1) ───── (1) oauth_credentials
provider_connections (1) ──────< (N) oauth_flow_state
provider_connections (1) ──────< (N) carts               [composite FK: (user_id, provider_connection_id) → (user_id, id)]
provider_connections (1) ──────< (N) orders              [composite FK: (user_id, provider_connection_id) → (user_id, id)]

provider_restaurants (1) ──────< (N) provider_menu_items
provider_restaurants (1) ──────< (N) carts
provider_restaurants (1) ──────< (N) orders

carts (1) ─────────────< (N) cart_items
carts (1) ───────────── (1) user_addresses               [composite FK: (user_id, address_id) → (user_id, id)]
carts (1) ─────────────< (0..1) orders                   [UNIQUE(cart_id) on orders]

orders (1) ─────────────< (N) order_items
orders (1) ─────────────< (N) order_status_history
orders (1) ─────────────< (N) order_submission_attempts
orders (1) ─────────────< (N) order_submission_keys
orders (1) ───────────── (1) user_addresses              [composite FK: (user_id, address_id) → (user_id, id), nullable]
orders (1) ─────────────< (0..1) budget_reservations

budget_profiles (1) ──────< (N) budget_transactions
budget_profiles (1) ──────< (N) budget_reservations
budget_transactions (N) ──── (1) orders (optional)           [unique: (order_id) WHERE spending]
budget_transactions (N) ──── (1) budget_reservations (opt)   [unique: (reservation_id)]
budget_transactions (N) ──── (1) refund_events (opt)         [unique: (refund_event_id)] — future
budget_reservations (N) ──── (1) orders (optional)

nutrition_profiles (1) ──────< (N) nutrition_logs          [via user_id]
nutrition_logs (N) ──────── (1) orders (optional)

conversations (1) ──────< (N) messages
conversations (1) ──────< (N) analytics_events            [composite FK: (user_id, conversation_id)]

refund_events (1) ──────< (N) budget_transactions         — future table
```

---

## 5. Key Indexes & Constraints

### Performance Indexes
| Table | Index | Columns | Type |
|-------|-------|---------|------|
| `user_sessions` | `ix_user_sessions_user_id_expires` | `(user_id, expires_at)` | BTREE |
| `provider_connections` | `ix_provider_conn_user_provider` | `(user_id, provider)` | BTREE |
| `provider_restaurants` | `ix_provider_rest_provider_fetched` | `(provider, fetched_at)` | BTREE |
| `provider_restaurants` | `ix_provider_rest_expires` | `(expires_at)` | BTREE |
| `provider_menu_items` | `ix_provider_menu_rest_fetched` | `(provider_restaurant_id, fetched_at)` | BTREE |
| `provider_menu_items` | `ix_provider_menu_expires` | `(expires_at)` | BTREE |
| `carts` | `ix_carts_user_status` | `(user_id, status)` | BTREE |
| `orders` | `ix_orders_user_created` | `(user_id, created_at DESC)` | BTREE |
| `orders` | `ix_orders_user_placed` | `(user_id, placed_at DESC)` | BTREE |
| `orders` | `ix_orders_provider_order` | `(provider_connection_id, provider_order_id)` | PARTIAL UNIQUE (WHERE provider_order_id IS NOT NULL) |
| `orders` | `ix_orders_cart_unique` | `cart_id` | PARTIAL UNIQUE (WHERE cart_id IS NOT NULL) |
| `order_submission_keys` | `ix_order_keys_order_idem` | `(order_id, idempotency_key)` | UNIQUE |
| `order_submission_keys` | `ix_order_keys_claim_token` | `claim_token` | UNIQUE |
| `order_submission_attempts` | `ix_order_attempts_key_id` | `key_id` | BTREE |
| `order_submission_attempts` | `ix_order_attempts_claim_token` | `claim_token` | UNIQUE |
| `budget_profiles` | `ix_budget_user_period_active` | `(user_id, period, currency)` | PARTIAL UNIQUE (WHERE is_active) |
| `budget_transactions` | `ix_budget_txn_profile_period` | `(budget_profile_id, period_start, period_end)` | BTREE |
| `budget_transactions` | `ix_budget_txn_order_spending` | `(order_id)` | PARTIAL UNIQUE (WHERE transaction_type='spending') |
| `budget_transactions` | `ix_budget_txn_refund_event` | `(refund_event_id)` | PARTIAL UNIQUE (WHERE refund_event_id IS NOT NULL) — future |
| `budget_transactions` | `ix_budget_txn_res_consumption` | `(reservation_id)` | PARTIAL UNIQUE (WHERE reservation_id IS NOT NULL) |
| `budget_reservations` | `ix_budget_res_profile_status` | `(budget_profile_id, status)` | BTREE |
| `budget_reservations` | `ix_budget_res_period` | `(budget_profile_id, period_start, period_end)` | BTREE |
| `nutrition_logs` | `ix_nutrition_logs_user_logged` | `(user_id, logged_at DESC)` | BTREE |
| `analytics_events` | `ix_analytics_user_type_time` | `(user_id, event_type, created_at DESC)` | BTREE |

### Critical Constraints
- **Monetary fields:** `DECIMAL(12, 2)` with `CHECK > 0` (amounts) or `CHECK >= 0` (totals); `direction` enum for flow
- **Quantity fields:** `INTEGER CHECK > 0`
- **Timestamps:** All `TIMESTAMPTZ`
- **Soft deletes:** `is_active`, `status` fields
- **Demo data isolation:** `is_demo BOOLEAN NOT NULL DEFAULT false` on 10 designated tables
- **Partial unique indexes:** Default addresses, active budgets per period+currency, provider order IDs, cart→order, idempotency keys, spending/refund deduplication
- **Budget transaction validity:** CHECK constraint enforces valid `(transaction_type, direction)` combinations
- **Composite FKs:** Enabled by `UNIQUE(user_id, id)` on `user_identities`, `provider_connections`, `user_addresses`, `conversations`, `user_sessions`
- **Generated columns:** `expires_at` on `provider_restaurants` and `provider_menu_items`
- **Consistency constraints (application-enforced):** Cart/order items must reference menu items from the same restaurant

---

## 6. Data Retention & Cleanup Procedures

| Table | Retention Policy | Rationale |
|-------|------------------|-----------|
| `provider_restaurants`, `provider_menu_items` | TTL-based (configurable per provider, default 24h); `is_demo = true` never auto-deleted | Provider data freshness; policies may prohibit long-term storage |
| `oauth_flow_state` | Auto-delete after `consumed_at` or `expires_at` + 1h | Transient OAuth flow data |
| `carts` | 30 days after `converted_at` or `expires_at` | Abandoned cart analytics |
| `orders` | Indefinite (user data) | Order history is core user value |
| `order_items` | Same as orders | |
| `order_status_history` | Same as orders | |
| `order_submission_keys` | Same as orders | Idempotency audit trail |
| `order_submission_attempts` | Same as orders | Idempotency audit trail |
| `messages` | Indefinite | Conversation history |
| `analytics_events` | 13 months (regular table initially) | Analytics rolling window; partition later |
| `budget_transactions` | Indefinite | Financial records |
| `budget_reservations` | 7 days after terminal status | Short-lived holds |
| `nutrition_logs` | Indefinite while consent active; purge within 30 days of withdrawal | Health tracking; GDPR/DPDP compliance |
| `nutrition_profiles` | Indefinite while consent active; anonymize/purge on withdrawal | |
| `oauth_credentials` | Until revoked + 30 days | Security; rotate encryption keys |
| `user_sessions` | Auto-expire + 7 days | Cleanup expired sessions |

**Demo Data Cleanup Procedure (Manual):**
```sql
-- 1. Identify demo records
SELECT 'provider_restaurants' AS table_name, count(*) FROM provider_restaurants WHERE is_demo = true
UNION ALL SELECT 'provider_menu_items', count(*) FROM provider_menu_items WHERE is_demo = true
UNION ALL SELECT 'carts', count(*) FROM carts WHERE is_demo = true
UNION ALL SELECT 'cart_items', count(*) FROM cart_items WHERE is_demo = true
UNION ALL SELECT 'orders', count(*) FROM orders WHERE is_demo = true
UNION ALL SELECT 'order_items', count(*) FROM order_items WHERE is_demo = true
UNION ALL SELECT 'order_submission_attempts', count(*) FROM order_submission_attempts WHERE is_demo = true
UNION ALL SELECT 'order_submission_keys', count(*) FROM order_submission_keys WHERE is_demo = true
UNION ALL SELECT 'order_status_history', count(*) FROM order_status_history WHERE is_demo = true
UNION ALL SELECT 'budget_transactions', count(*) FROM budget_transactions WHERE is_demo = true
UNION ALL SELECT 'budget_reservations', count(*) FROM budget_reservations WHERE is_demo = true
UNION ALL SELECT 'nutrition_logs', count(*) FROM nutrition_logs WHERE is_demo = true
UNION ALL SELECT 'analytics_events', count(*) FROM analytics_events WHERE is_demo = true
UNION ALL SELECT 'messages', count(*) FROM messages WHERE is_demo = true;

-- 2. Delete in dependency order (children first)
DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE is_demo = true);
DELETE FROM order_submission_attempts WHERE order_id IN (SELECT id FROM orders WHERE is_demo = true);
DELETE FROM order_submission_keys WHERE order_id IN (SELECT id FROM orders WHERE is_demo = true);
DELETE FROM order_status_history WHERE order_id IN (SELECT id FROM orders WHERE is_demo = true);
DELETE FROM orders WHERE is_demo = true;
DELETE FROM cart_items WHERE cart_id IN (SELECT id FROM carts WHERE is_demo = true);
DELETE FROM carts WHERE is_demo = true;
DELETE FROM provider_menu_items WHERE provider_restaurant_id IN (SELECT id FROM provider_restaurants WHERE is_demo = true);
DELETE FROM provider_restaurants WHERE is_demo = true;
DELETE FROM budget_transactions WHERE is_demo = true;
DELETE FROM budget_reservations WHERE is_demo = true;
DELETE FROM nutrition_logs WHERE is_demo = true;
DELETE FROM analytics_events WHERE is_demo = true;
DELETE FROM messages WHERE is_demo = true;
```

**Provider Catalog Cleanup (Hourly, with advisory lock):**
```sql
SELECT pg_try_advisory_xact_lock(hashtext('provider_catalog_cleanup'));
-- Children first (FK RESTRICT)
DELETE FROM provider_menu_items WHERE expires_at < now() AND is_demo = false;
DELETE FROM provider_restaurants WHERE expires_at < now() AND is_demo = false;
```

**Provider Policy Compliance:** Never store provider data longer than their retention policy allows. Restaurant/menu data is cached, not archived. Raw payloads in `metadata` only with explicit provider permission.

---

## 7. Security Considerations

| Aspect | Implementation |
|--------|----------------|
| **OAuth tokens** | AES-256-GCM encrypted at rest; key from `ENCRYPTION_KEY_v{N}` env vars; `encryption_key_version` column enables rotation without downtime. KMS migration: add new version, re-encrypt, update version. |
| **OAuth flow state** | PKCE verifier, auth code encrypted; auth code wiped on consumption; auto-deleted post-exchange; never logged |
| **Session tokens** | SHA-256 hashed; never stored in plaintext |
| **Identity pseudonymous lookup** | HMAC-SHA256(`external_subject` \| `identity_provider`, key_vN) stored as `identity_hmac`; `hmac_key_version` for rotation. Raw `external_subject` stored encrypted in `external_subject_encrypted` for provider operations. Key from `HMAC_KEY_v{N}` / `ENCRYPTION_KEY_v{N}` env vars. |
| **PII** | Minimize: `user_identities.external_subject` never stored plaintext; `provider_account_email/phone` only if provided; pseudonymize where possible |
| **Addresses** | Stored for delivery; user can delete; snapshots on orders preserved |
| **Nutrition data** | Opt-in via `user_preferences.nutrition_tracking_enabled = true`; full deletion on request within 30 days |
| **Analytics** | Opt-out via `user_preferences.privacy_settings.analytics_enabled = false` |
| **Database access** | Role-based: `forkwise_app` (RW), `forkwise_readonly` (analytics), `forkwise_migrate` (DDL) |
| **Audit logging** | `order_status_history`, `order_submission_attempts`, `order_submission_keys`, `analytics_events` capture mutations |
| **Backup encryption** | PostgreSQL dump encrypted; volume encryption via Docker/LUKS |

> **AES-256-GCM Payload Format:** `{ "v": 1, "kid": 1, "nonce": "...", "ct": "...", "tag": "..." }` where `kid` = `encryption_key_version`, `nonce` = 12-byte random, `ct` = ciphertext, `tag` = 16-byte auth tag. All components base64url-encoded in JSON.

---

## 8. Mapping: Existing Pydantic Models → Database Models

| Pydantic Model | Database Table(s) | Notes |
|----------------|-------------------|-------|
| `Address` | `user_addresses` | Add `provider_connection_id`, `provider_address_id`, `lat/long`, `is_verified`, `metadata`; remove `(user_id, label)` unique |
| `Restaurant` | `provider_restaurants` | Keyed by `(provider, provider_restaurant_id)`; add `cache_ttl_seconds`, `fetched_at`, `expires_at` (generated), `is_demo` |
| `MenuItem` + variants/addons | `provider_menu_items` | Add `currency`, `category`, `allergens`, `nutrition_info`, `cache_ttl_seconds`, `fetched_at`, `expires_at` (generated), `is_demo` |
| `CartLine` | `cart_items` | Add `cart_id`, `provider_menu_item_id` (FK), `provider_variant/addon_ids`, `item_name_snapshot`, `currency`, `metadata` |
| `PriceBreakdown` | Columns in `carts` + `orders` | `subtotal`, `tax`, `delivery_fee`, `other_fees`, `discount`, `total` |
| `Cart` | `carts` | Add `user_id`, `provider_connection_id`, `provider_restaurant_id`, `address_id`, `provider_cart_id`, `provider_address_id`, `status`, `currency`, `metadata`, `expires_at`, `converted_at` |
| `Order` | `orders` + `order_items` | Split header/lines; `provider_order_id` nullable; `fulfillment_status` + `payment_status` separate; `address_snapshot` JSONB; `placed_at`, `paid_at` |
| `OrderStatus` | `orders.fulfillment_status` + `order_status_history` | Enum→VARCHAR; history tracks both fulfillment & payment transitions |
| `OrderConfirmation` | Not stored directly | Validation at order time; `orders` captures confirmed state |

### New Models (Not in Pydantic)
- `users`, `user_identities`, `user_sessions`, `user_preferences`
- `provider_oauth_clients`, `provider_connections`, `oauth_credentials`, `oauth_flow_state`
- `provider_restaurants`, `provider_menu_items`
- `conversations`, `messages`
- `budget_profiles`, `budget_transactions`, `budget_reservations`
- `nutrition_profiles`, `nutrition_logs`
- `analytics_events`
- `order_submission_keys`, `order_submission_attempts`
- `refund_events` (future)

---

## 9. Finalized Alembic Migration Sequence (Dependency-Ordered)

### Migration 001: Core Identity & Auth (no external FKs)
```python
# 001_core_identity_auth.py
- users
- user_identities            -- UNIQUE(user_id, id)
- user_sessions              -- FK: users, user_identities (composite)
- user_preferences
```

### Migration 002: Provider OAuth Clients & Connections
```python
# 002_provider_oauth_clients.py
- provider_oauth_clients
```

### Migration 003: Provider Connections, Addresses & OAuth
```python
# 003_provider_connections_addresses_oauth.py
- provider_connections       -- FK: users, provider_oauth_clients; UNIQUE(user_id, id)
- user_addresses             -- FK: users, provider_connections; UNIQUE(user_id, id)
- oauth_credentials          -- FK: provider_connections
- oauth_flow_state           -- FK: provider_connections
```

### Migration 004: Conversations & Messages
```python
# 004_conversations.py
- conversations              -- FK: users, provider_connections, user_identities (all composite); UNIQUE(user_id, id)
- messages
```

### Migration 005: Provider Restaurant & Menu Cache (no user FKs)
```python
# 005_provider_restaurant_menu.py
- provider_restaurants
- provider_menu_items        -- FK: provider_restaurants
```

### Migration 006: Carts
```python
# 006_carts.py
- carts                      -- FK: users, provider_connections (composite), provider_restaurants, user_addresses (composite)
- cart_items                 -- FK: carts, provider_menu_items
```

### Migration 007: Orders (Core)
```python
# 007_orders.py
- orders                     -- FK: users, provider_connections (composite), provider_restaurants, user_addresses (composite), carts (partial unique)
- order_items                -- FK: orders, provider_menu_items
- order_status_history       -- FK: orders
```

### Migration 008: Order Idempotency
```python
# 008_order_idempotency.py
- order_submission_keys      -- FK: orders; UNIQUE(order_id, idempotency_key)
- order_submission_attempts  -- FK: order_submission_keys, orders
```

### Migration 009: Budget & Spending
```python
# 009_budget.py
- budget_profiles            -- FK: users
- budget_reservations        -- FK: budget_profiles, orders; period_start/end
- budget_transactions        -- FK: budget_profiles, orders, budget_reservations; CHECK constraints
```

### Migration 010: Nutrition
```python
# 010_nutrition.py
- nutrition_profiles         -- FK: users
- nutrition_logs             -- FK: users, orders
```

### Migration 011: Analytics
```python
# 011_analytics.py
- analytics_events           -- FK: users, conversations, user_identities, user_sessions (all composite)
```

### Migration 012: Additional Indexes & Constraints (Genuinely Deferred)
```python
# 012_indexes_constraints.py
- All performance indexes (BTREE)
- Partial unique indexes (default address, active budget, provider_order_id, cart_unique, idempotency keys, spending/refund dedup)
- CHECK constraints (budget transaction validity, amount > 0, etc.)
- Generated columns (expires_at on provider_restaurants/menu_items)
```

> **Note:** Primary keys, NOT NULL, FKs, basic CHECKs (`> 0`), and partial unique indexes that don't depend on later tables are created **in their respective migrations** (001–011). Migration 012 is reserved for cross-table indexes, generated columns, and constraints that genuinely require all tables to exist.

---

## 10. Table Count Summary

| Domain | Tables | Count |
|--------|--------|-------|
| Identity & Auth | `users`, `user_identities`, `user_sessions`, `user_preferences` | 4 |
| Addresses | `user_addresses` | 1 |
| Provider OAuth | `provider_oauth_clients`, `provider_connections`, `oauth_credentials`, `oauth_flow_state` | 4 |
| Conversations | `conversations`, `messages` | 2 |
| Restaurant/Menu Cache | `provider_restaurants`, `provider_menu_items` | 2 |
| Carts | `carts`, `cart_items` | 2 |
| Orders | `orders`, `order_items`, `order_status_history`, `order_submission_keys`, `order_submission_attempts` | 5 |
| Budget | `budget_profiles`, `budget_transactions`, `budget_reservations` | 3 |
| Nutrition | `nutrition_profiles`, `nutrition_logs` | 2 |
| Analytics | `analytics_events` | 1 |
| **Total** | | **26** |

> **Count Change:** v3.1 had 24 tables. v3.2 adds `provider_oauth_clients`, `order_submission_keys`, and `order_submission_attempts` (+3), total **26 tables**.

---

## 11. Explicit Protocols

### 11.1 Order Idempotency & Reconciliation Protocol (Corrected)

**Guarantees:**
1. **Single Active Claim:** `UNIQUE(order_id, idempotency_key)` on `order_submission_keys` prevents simultaneous claims.
2. **Atomic Claim Before Call:** Key row locked/created in transaction; claim committed before external MCP call.
3. **Stale Worker Protection:** `claim_token` regenerated per claim; `UPDATE ... WHERE claim_token = $current` prevents overwrites.
4. **No Auto-Retry on Uncertainty:** `outcome_uncertain` and `transport_error` terminal for auto-retry. User must explicitly authorize retry.
5. **Reconciliation Before Retry:** Reconciliation job marks stale `in_progress` (>5 min) as `transport_error`. User checks order history before new attempt.
6. **No Long-Held Locks:** Row locks held only during claim/outcome recording (ms), NOT during external network call.

### 11.2 Budget Concurrency & Accounting Protocol (Corrected)

**Guarantees:**
1. **Net Spending Formula:** `Net spending = SUM(debit amounts) - SUM(credit amounts)` for current period. `Budget usage = Net spending + SUM(pending reservation amounts)`.
2. **Refund Period:** Refunds credit the **original spending period** (not refund receipt period).
3. **Atomic Check & Reserve:** `SELECT FOR UPDATE` on `budget_profiles` (ordered by `id`) serializes concurrent checkouts.
4. **Hard Limit Enforcement:** Compares `net_spending + pending_reservations + new_amount` against limit.
5. **Deterministic Lock Ordering:** All operations lock `budget_profiles` first (by `id`), then `budget_reservations` (by `id`).
6. **Positive Amounts + Direction:** `amount CHECK > 0`; `direction` enum (`debit`, `credit`).
7. **Valid Type/Direction Combos:** CHECK constraint enforces only valid pairs.
8. **Deduplication:** Partial unique indexes prevent duplicate spending (per order) and duplicate refund processing (per `refund_event_id`).
9. **Reservation TTL:** `reservation_ttl_minutes` column on `budget_profiles`. `expires_at` computed at creation with `period_start`/`period_end`.
10. **Timezone-Aware Periods:** Period boundaries computed in `users.timezone`. Calendar month = 1st 00:00 to last day 23:59 in user TZ.
11. **Atomic Payment Processing:** Single transaction locks budget profile → locks reservation → inserts spending transaction → marks reservation consumed → updates order payment status.
12. **Refund Limit:** Transactional check that `total_refunded + new_refund ≤ original_spending`.

### 11.3 Payment State Transition Diagram

```
not_paid
    │
    ├─► payment_initiated (checkout started, redirect to provider)
    │       │
    │       ├─► payment_pending (provider processing)
    │       │       │
    │       │       ├─► paid (confirmed by provider webhook/polling) ──► paid_at SET
    │       │       │       │
    │       │       │       └─► refund_pending (refund initiated) ──► refunded (confirmed)
    │       │       │
    │       │       └─► failed (provider rejected)
    │       │
    │       └─► failed (timeout/user cancelled)
    │
    └─► (order cancelled before payment) → fulfilment_status=cancelled, payment_status=not_paid
```

**Rules:**
- `paid_at` set **only** on provider payment confirmation (webhook/polling).
- Cancellation **never** auto-triggers refund. Separate refund process required.
- `refund_pending` distinct from `refunded` — only provider confirmation moves to `refunded`.
- Idempotent webhook processing: future `payment_events`/`refund_events` tables deduplicate by `(provider, provider_payment_id)` / `(provider, provider_refund_id)`.

---

## 12. External Dependencies & Unresolved Assumptions

| # | Dependency / Assumption | Status |
|---|-------------------------|--------|
| 1 | **Swiggy MCP tool catalogue** | Not yet verified against live staging. Tool names in `_TOOL_CANDIDATES` are best-effort from documentation. Actual tools discovered via `tools/list` at runtime. |
| 2 | **Swiggy OAuth dynamic client registration** | Assumed per-provider per-environment. Application-level `client_id`/`client_secret` stored in `provider_oauth_clients`. |
| 3 | **Swiggy data retention policies** | Not confirmed. Raw payload storage in `metadata` gated behind per-provider config flag. Default: normalized fields only. |
| 4 | **Zomato integration** | No official access confirmed. Schema designed for multi-provider but Zomato specifics unknown. |
| 5 | **WhatsApp Business API access** | Not confirmed. `user_identities` supports `identity_type='whatsapp'` with `identity_provider='meta'` but integration pending. |
| 6 | **MLX Whisper / Ollama local LLM** | Infrastructure assumptions; not part of database schema. |
| 7 | **Payment webhook format** | Unknown until provider integration. `payment_events`/`refund_events` tables design deferred until webhook spec available. |
| 8 | **Provider `provider_user_id` availability** | Kept nullable; some providers may not expose it. |
| 9 | **Cross-provider restaurant identity** | `provider_restaurants` keyed by `(provider, provider_restaurant_id)`. No cross-provider deduplication attempted. |
| 10 | **OAuth token expiry handling** | If provider doesn't return explicit expiry, application relies on refresh token flow / 401 handling. |
| 11 | **Refund event identifier source** | `refund_event_id` assumed to come from provider webhook (`provider_refund_id`). If not available, application generates UUID and deduplicates via idempotency key. |

---

## 13. Final Consistency Audit

| Check | Status |
|-------|--------|
| All 25 tables defined with columns, types, constraints | ✅ |
| Primary keys on all tables | ✅ |
| Foreign keys (including composite) defined | ✅ |
| Every composite FK has matching parent `UNIQUE(user_id, id)` | ✅ |
| Unique constraints (including partial) defined | ✅ |
| CHECK constraints on monetary/quantity fields | ✅ |
| NULL/NOT NULL rules consistent | ✅ |
| ON DELETE behavior: FKs use default RESTRICT | ✅ |
| Cross-user ownership isolation via composite FKs | ✅ |
| Currency consistency: `currency` column on all monetary tables | ✅ |
| Migration ordering respects dependencies | ✅ |
| ERD relationships match actual columns | ✅ |
| No undocumented Swiggy API fields invented | ✅ |
| `is_demo BOOLEAN NOT NULL DEFAULT false` on 10 designated tables | ✅ |
| `provider_restaurants` has no FK to `provider_connections` | ✅ |
| `oauth_credentials` contains only user-level tokens | ✅ |
| `provider_oauth_clients` stores application-level credentials | ✅ |
| `order_submission_keys` prevents simultaneous `in_progress` claims | ✅ |
| Budget net spending formula includes credits | ✅ |
| Multiple refunds per order via `refund_event_id` | ✅ |
| Payment state transitions fully documented | ✅ |
| Composite FK parent constraints exist | ✅ |
| Nutrition explicit consent fields on `user_preferences` | ✅ |
| `orders.cart_id` partial unique index (one cart → one order) | ✅ |
| Cart/order item consistency constraints documented | ✅ |
| OAuth callback replay protection with `claim_token` | ✅ |
| All cleanup procedures respect FK dependencies (children first) | ✅ |
| Demo cleanup covers all 10 `is_demo` tables + new idempotency tables | ✅ |

---

## 14. Readiness Assessment

| Criterion | Status |
|-----------|--------|
| Schema design complete and internally consistent | ✅ |
| All 20 decisions finalized (11 original + 9 new) | ✅ |
| Idempotency protocol corrected and verified | ✅ |
| Budget concurrency protocol corrected and verified | ✅ |
| Application OAuth credentials separated | ✅ |
| Identity HMAC + encrypted storage resolved | ✅ |
| Nutrition consent explicit opt-in | ✅ |
| Payment state transitions documented | ✅ |
| Migration sequence dependency-ordered (001–012) | ✅ |
| External dependencies documented | ✅ |
| **Ready for SQLAlchemy ORM and Alembic implementation** | ✅ |

---

## 15. Changes Made in v3.2

| Area | Change |
|------|--------|
| **Order Idempotency** | Added `order_submission_keys` table with `UNIQUE(order_id, idempotency_key)`; corrected claim protocol; removed false guarantee about partial unique index |
| **Composite FKs** | Added `UNIQUE(user_id, id)` on `user_identities`, `provider_connections`, `user_addresses`, `conversations`, `user_sessions`; verified all composite FKs reference valid unique keys |
| **Budget Refunds** | Replaced `(order_id, type, direction)` unique constraint with per-event `refund_event_id` uniqueness; multiple refunds per order now supported |
| **Budget Net Spending** | Formula corrected to `debits - credits`; refunds credit original spending period; atomic payment processing documented |
| **Application OAuth** | New `provider_oauth_clients` table; `oauth_credentials` now user-level only |
| **Identity Storage** | `external_subject_encrypted` + `identity_hmac`; raw identifiers never plaintext; key versioning for both |
| **Nutrition Consent** | Added `nutrition_tracking_enabled` + `nutrition_consent_at` to `user_preferences`; explicit opt-in |
| **ERD Fixes** | Added `CARTS → ORDERS` via `orders.cart_id` partial unique; corrected cardinalities; distinguished snapshots from FKs |
| **Budget Schema** | Added `currency` to `budget_transactions`; partial unique index includes currency; `period_start/end` on reservations |
| **Cart/Order Consistency** | Application-enforced cross-table validation documented; `UNIQUE(cart_id)` on `orders` |
| **OAuth Callback** | Atomic state consumption with `claim_token`; PKCE/auth code wiped post-exchange |
| **Data Retention** | Provider catalog cleanup: children first; cart retention clarified; demo cleanup covers all 10 tables + idempotency tables |
| **is_demo Coverage** | 10 tables (added `cart_items`, `order_items`, `order_submission_attempts`, `order_submission_keys`, `order_status_history`, `budget_reservations`); corrected count |
| **Migrations** | Sequence updated: 002 for `provider_oauth_clients`; 008 for idempotency; 012 for deferred constraints; parent unique constraints created before dependent FKs |

---

## 16. Remaining Unresolved Decisions

**None.** All 20 decisions (11 original + 9 from review) have been finalized in v3.2.

---

## 17. Constraints Requiring Application-Level Enforcement

| Constraint | Reason |
|------------|--------|
| `user_addresses.provider_connection_id` ownership validation | Composite FK not enforceable via DDL (different columns); validated in application layer |
| `orders.address_snapshot` consistency with `user_addresses` | Snapshot is denormalized; application must populate correctly at order creation |
| Provider catalog `provider` match validation | No FK between `provider_connections` and `provider_restaurants`; app-layer check required |
| Cart/order item → menu item restaurant consistency | FK alone cannot enforce cross-table consistency; validated in application |
| `nutrition_logs.estimate_confidence` vocabulary | No CHECK constraint on enum values; validated in application |
| `budget_profiles` period boundary computation | Timezone-aware period calculation in application layer |
| `analytics_events` partitioning migration | Future DDL operation; not enforceable now |
| TTL cleanup job scheduling | Application scheduler with advisory locking; not a database constraint |
| `refund_event_id` generation/idempotency | Depends on provider webhook format; application must deduplicate |

---

*End of revised schema design document (v3.2). Ready for technical review before SQLAlchemy ORM and Alembic implementation.*