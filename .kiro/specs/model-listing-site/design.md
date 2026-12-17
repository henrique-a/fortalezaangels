# Design Document

## Overview

The Model Listing Site has two deployable parts:

- **Web_App**: Next.js (App Router, React, TypeScript). Public pages (`/`, `/profiles`, `/profiles/[id]`) and admin pages (`/admin/login`, `/admin`).
- **API**: FastAPI with SQLAlchemy 2.x, Alembic and PostgreSQL. Photos are uploaded as multipart to the API, which stores them on AWS S3 (boto3) and persists the S3 URLs.

Key decisions:

| Decision | Choice | Reason |
|---|---|---|
| Photo upload | Multipart through API, not presigned URLs | Required by the spec. Lets the API validate type/size/count and keep DB and S3 consistent. |
| Photo ordering | Separate `profile_photo` table with integer `position` | Explicit order, cascade delete, simple reorder. |
| Auth | JWT bearer (HS256) stored in browser `localStorage` | Simple SPA flow. Token has `exp`. No registration endpoint. |
| Password hashing | bcrypt | Per assumptions. |
| Money | `Numeric(10,2)` in DB, `Decimal` in Python, serialized as JSON number | Req 7.4. |
| Config | `pydantic-settings`, fail fast at startup | Req 13.1, 13.4. |
| Consistency of DB and S3 | Upload first, DB commit second, compensating S3 delete on any failure; S3 deletes of removed files happen only after DB commit | Reqs 10.6, 11.x. |

All identifiers, routes and fields are in English.

## Architecture

```mermaid
flowchart LR
  V[Visitor browser] --> W[Next.js Web_App]
  A[Admin browser] --> W
  W -- REST JSON / multipart --> API[FastAPI API]
  API -- SQLAlchemy --> DB[(PostgreSQL)]
  API -- boto3 --> S3[(AWS S3 Photo_Storage)]
  V -- image GET --> S3
```

### Repository layout

```
backend/
  app/
    main.py              # app factory, CORS, routers
    config.py            # Settings (pydantic-settings)
    db.py                # engine, SessionLocal, get_db
    models.py            # Profile, ProfilePhoto, User
    schemas.py           # Pydantic request/response models
    security.py          # hash/verify password, create/decode JWT
    deps.py              # get_current_admin
    storage.py           # PhotoStorage protocol + S3PhotoStorage
    services/profiles.py # create/update/delete orchestration
    routers/public.py, auth.py, admin.py
    seed.py              # creates initial admin
  alembic/versions/0001_initial.py
  tests/
frontend/
  app/ (page.tsx, profiles/page.tsx, profiles/[id]/page.tsx, admin/login/page.tsx, admin/page.tsx, layout.tsx)
  components/ (Footer, ProfileGrid, PhotoStack, ProfileForm, AdminTable, ConfirmDialog)
  lib/ (api.ts, auth.ts, whatsapp.ts, price.ts, config.ts)
```

## Components and Interfaces

### Back-end modules

**Settings** (`config.py`): required variables `DATABASE_URL`, `JWT_SECRET`, `S3_BUCKET`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `SITE_WHATSAPP_NUMBER`, `SITE_EMAIL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `CORS_ORIGINS`. Optional: `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60). On a missing variable, startup raises an error whose message names the variable.

**PhotoStorage** (`storage.py`):

```python
class PhotoStorage(Protocol):
    def upload(self, data: bytes, content_type: str) -> tuple[str, str]:
        """Returns (key, public_url). Key is photos/<uuid4>.<ext>, never reused."""
    def delete(self, keys: list[str]) -> None: ...
```

The S3 key is derived from the URL by stripping the bucket base URL, so no extra column is needed. Tests inject a fake in-memory implementation.

**Security** (`security.py`): `hash_password`, `verify_password`, `create_access_token(sub, expires_minutes)` (claims `sub`, `exp`, `iat`), `decode_access_token`.

**Dependency** `get_current_admin`: reads `Authorization: Bearer <token>`, decodes, loads the User, otherwise raises 401.

**Profile service** (`services/profiles.py`):
- `validate_files(files)`: type in {image/jpeg, image/png, image/webp} (checked by content type and magic bytes), size <= 10 MB, count <= 20.
- `create_profile(db, storage, fields, files, cover_index)`
- `update_profile(db, storage, id, fields, new_files, remove_photo_ids, photo_order, cover)`
- `delete_profile(db, storage, id)`

### REST API

| Method | Path | Auth | Description | Req |
|---|---|---|---|---|
| GET | `/api/profiles` | none | Active profiles: `id, name, cover_photo_url`, newest first | 7.1 |
| GET | `/api/profiles/{id}` | none | Active profile detail, 404 if inactive/missing | 7.2, 7.3 |
| POST | `/api/auth/login` | none | JSON `{username, password}` returns `{access_token, token_type}`; 401 on failure | 8.1, 8.2 |
| GET | `/api/admin/profiles` | admin | All profiles: `id, name, cover_photo_url, active` | 9.1 |
| GET | `/api/admin/profiles/{id}` | admin | Full profile incl. photos with ids | 9.2, 9.3 |
| POST | `/api/admin/profiles` | admin | Multipart create, 201 | 10 |
| PATCH | `/api/admin/profiles/{id}` | admin | Multipart update | 11 |
| DELETE | `/api/admin/profiles/{id}` | admin | 204 | 12 |

**Create (multipart fields):** `name`, `description`, `height`, `location`, `phone`, `price` (optional), `active` (default true), `cover_index` (optional, index into `files`), `files` (1..20 parts).

**Update (multipart fields, all optional):** `name`, `description`, `height`, `location`, `phone`, `active`, `price`, `clear_price` (bool, sets null), `files` (new photos), `remove_photo_ids` (JSON array of ints), `photo_order` (JSON array of existing photo ids and the tokens `new:<i>` for new files), `cover` (an existing photo id or `new:<i>`). A multipart form cannot distinguish an omitted `price` from null, so `clear_price=true` is the explicit null signal (Req 11.2).

**Update algorithm** (single DB transaction):
1. Load profile, 404 if missing.
2. Validate scalar fields and files, validate that `remove_photo_ids` and `photo_order` reference photos of this profile. Compute the final photo set. If it is empty, 422. Any violation: 422 before any side effect.
3. Upload new files, collecting their keys.
4. Apply scalar updates, delete removed `ProfilePhoto` rows, insert new rows, set `position` to 0..n-1 following `photo_order` (default: remaining existing photos in current order, then new files in submitted order).
5. Resolve cover: designated photo if given, else keep current cover if its photo remains, else first photo by position. Set `cover_photo_url`.
6. Commit. On any exception: rollback and delete the keys uploaded in step 3.
7. After a successful commit: delete the removed photos' files from S3 (best effort, failures logged).

`updated_at` is set with a SQLAlchemy `onupdate=func.now()` (UTC) and also explicitly in the service on every update (Req 6.7).

**Create algorithm:** validate, upload files in order (on failure delete already uploaded keys, return 502), insert Profile and ProfilePhoto rows (position = submitted order), cover = `files[cover_index]` or the first, commit. On DB exception delete uploaded keys and re-raise as 500.

**Delete algorithm:** load (404), collect keys, delete the row (DB `ON DELETE CASCADE` removes photos), commit, delete the S3 objects, return 204.

**Error mapping:** validation → 422, auth → 401, not found → 404, storage upload failure (`StorageError`) → 502.

### Front-end

- `lib/api.ts`: typed fetch wrapper. Reads `NEXT_PUBLIC_API_URL`. Attaches the bearer token for admin calls. On 401 for an admin call, calls `clearToken()` and redirects to `/admin/login` (Req 8.9).
- `lib/auth.ts`: `getToken`, `setToken`, `clearToken`, `isTokenExpired(token)` (decodes `exp`).
- `lib/whatsapp.ts`: `buildWhatsappLink(number)` returns `https://wa.me/<digits only>`.
- `lib/price.ts`: `formatPrice(price: number | null)` returns the formatted amount, or `"To be negotiated"` for null.
- `components/Footer.tsx`: logo slot (`<img src="/logo-placeholder.svg">`), description, WhatsApp link, `mailto:` link. Rendered in the root `layout.tsx`, so it appears on every page (Req 4.3).
- `ProfileGrid`: Tailwind grid `grid-cols-2 sm:grid-cols-3 lg:grid-cols-4`, items are links to `/profiles/[id]`. Handles loading, empty ("No profiles available") and error with retry states.
- `PhotoStack`: vertical list of `<img class="w-full h-auto">` in API order.
- `/admin/page.tsx`: guarded client component. Without a valid token it redirects to login. Shows `AdminTable` with an "Inactive" badge, `ProfileForm` (create/edit), and `ConfirmDialog` for delete.
- Controls use a `min-h-[44px] min-w-[44px]` utility class (Req 5.2). The layout uses `overflow-x-hidden` safeguards and `max-w-full` images.

## Data Models

```mermaid
erDiagram
  PROFILE ||--o{ PROFILE_PHOTO : has
  PROFILE { int id PK
    string name
    text description
    string height
    string location
    numeric price "nullable, 10,2"
    string cover_photo_url
    string phone
    bool active
    timestamptz created_at
    timestamptz updated_at }
  PROFILE_PHOTO { int id PK
    int profile_id FK "ON DELETE CASCADE"
    string url
    int position }
  USER { int id PK
    string username UK
    string password_hash }
```

```python
class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    height: Mapped[str] = mapped_column(String(32))
    location: Mapped[str] = mapped_column(String(120))
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    cover_photo_url: Mapped[str] = mapped_column(String(1024))
    phone: Mapped[str] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    photos: Mapped[list["ProfilePhoto"]] = relationship(
        order_by="ProfilePhoto.position", cascade="all, delete-orphan", passive_deletes=True)

class ProfilePhoto(Base):
    __tablename__ = "profile_photo"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profile.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(1024))
    position: Mapped[int]

class User(Base):
    __tablename__ = "user_account"   # "user" is reserved in PostgreSQL
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(128))
```

The User entity maps to the table `user_account` because `user` is a reserved word in PostgreSQL. Height is stored as text (for example `"1.70 m"`) because the spec does not define a unit. Alembic `0001_initial.py` creates the three tables.

Invariants maintained by the service layer:
- I1: every Profile has at least one photo.
- I2: photo positions of a Profile are exactly 0..n-1 with no gaps or duplicates.
- I3: `cover_photo_url` equals the url of one of the Profile's photos.

## Error Handling

| Condition | Response | Side effects |
|---|---|---|
| Missing/empty required field, bad file type/size/count, no files | 422 | No rows created or changed, nothing left on S3 |
| Upload to S3 fails | 502 | Already uploaded keys deleted, no rows |
| DB failure after upload | 500 | Rollback, uploaded keys deleted |
| Unknown username or bad password | 401 (same body) | None |
| Missing, malformed or expired token | 401 | None |
| Unknown id (admin) / inactive or unknown id (public) | 404 | None |
| Missing env var at startup | Process exits, message names the variable | None |

Front-end: list fetch errors show a message and a retry button. Not-found shows "Model not found". Login failure shows an error and stays on the page. Admin 401 clears the token and redirects to login. Form validation errors from the API (422) are shown next to the form.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: WhatsApp link construction

For any phone number string containing at least one digit, `buildWhatsappLink` returns `https://wa.me/` followed by only the digits of that number. This applies to the Advertise button, the Model_Page phone link and the Footer.

**Validates: Requirements 1.4, 3.3, 4.2**

### Property 2: Price formatting

For any price that is a non-negative decimal, the formatted text contains the numeric value of the price. For a null price, the formatted text is exactly "To be negotiated".

**Validates: Requirements 3.4, 3.5**

### Property 3: Profile rendering contains required data

For any list of profiles, the grid renders exactly one item per profile, each containing the name and the cover photo URL. For any profile detail, the Model_Page renders name, description, height, location and phone, and renders photos in the same order as the API returned them.

**Validates: Requirements 2.1, 3.1, 3.2**

### Property 4: Public visibility

For any set of profiles with mixed `active` flags, the public list returns exactly the active ones, ordered by `created_at` descending, with the fields `id`, `name` and `cover_photo_url`. For any profile id, the public show endpoint returns the profile with the ordered photo URLs if it is active, and 404 if it is inactive or does not exist.

**Validates: Requirements 7.1, 7.2, 7.3**

### Property 5: Price round trip

For any price that is null or a decimal with at most two fractional digits, storing it through create or update and reading it back through the API returns an equal number, or null for null.

**Validates: Requirements 6.4, 7.4, 11.2**

### Property 6: Authentication

For any valid credentials, login returns a token that decodes with the JWT secret, whose `sub` identifies the user and which has an `exp` claim in the future. For any username/password pair that does not match a stored user, login returns 401 with a response body identical across all failure cases.

**Validates: Requirements 8.1, 8.2, 13.3**

### Property 7: Admin endpoints require a valid token

For any admin endpoint and any request whose token is absent, malformed, signed with another secret, or expired, the API responds 401 and changes no data.

**Validates: Requirements 8.4**

### Property 8: Seed idempotence

For any initial username and password, running the seed script once or several times results in exactly one User with that username, and its stored hash verifies the password and is not equal to the plaintext.

**Validates: Requirements 8.3**

### Property 9: Admin view includes everything

For any set of profiles with mixed `active` flags, the admin list returns all of them with `id`, `name`, `cover_photo_url` and `active`. For any existing id, admin show returns all fields with photos and photo ids in position order, and for any nonexistent id returns 404.

**Validates: Requirements 9.1, 9.2, 9.3**

### Property 10: Create persists photos in submitted order

For any valid create request with k files (1 <= k <= 20), the API returns 201, creates one Profile row and k Profile_Photo rows whose positions are 0..k-1 in submitted order, and each photo url is the url returned by storage for the matching file.

**Validates: Requirements 10.1**

### Property 11: Photo position and cover invariants

For any valid sequence of create and update operations on a profile, after each operation the profile has at least one photo, its photo positions are exactly 0..n-1 with no duplicates, and `cover_photo_url` equals the url of one of its photos. When a cover is designated, it equals that photo's url. When no cover is designated on create, it is the first photo's url. When an update removes the cover without a replacement, it is the url of the first remaining photo.

**Validates: Requirements 10.2, 11.3, 11.5, 11.6, 11.7, 11.8**

### Property 12: Invalid requests change nothing

For any create or update request that violates validation (empty or missing required field, file type outside JPEG/PNG/WebP, file over 10 MB, more than 20 files, no files on create, or an update that removes every photo), the API responds 422 and the database rows and the set of stored S3 objects are identical to those before the request.

**Validates: Requirements 10.3, 10.4, 10.5, 11.8, 11.10**

### Property 13: Storage failure leaves no residue

For any create request where the upload of the i-th file fails, the API responds 502, creates no rows, and the storage contains no objects from that request.

**Validates: Requirements 10.6**

### Property 14: Partial update

For any existing profile and any subset of the fields name, description, height, location, phone, price and active, an update changes exactly the supplied fields, leaves all others unchanged, and sets `updated_at` to a time not earlier than before the update.

**Validates: Requirements 11.1, 6.7**

### Property 15: Photo removal deletes stored files

For any profile with n >= 2 photos and any proper subset of photos to remove, after the update the removed rows no longer exist, their files are deleted from storage, and the remaining photos' files are still in storage.

**Validates: Requirements 11.4**

### Property 16: Delete removes everything

For any existing profile with any number of photos, delete responds 204, and afterwards the Profile row, all its Profile_Photo rows and all its files in storage no longer exist.

**Validates: Requirements 6.5, 12.1**

### Property 17: Unique storage keys

For any sequence of uploads, including uploads of identical file bytes and names, all generated storage keys are distinct.

**Validates: Requirements 13.6**

### Property 18: Missing configuration is reported

For any non-empty subset of required environment variables that is missing, loading settings fails with an error message containing the name of at least one missing variable (and with all missing names when several are absent).

**Validates: Requirements 13.4**

## Testing Strategy

**Dual approach:** example-based unit/integration tests plus property-based tests.

**Back-end (pytest + Hypothesis):**
- Test database: PostgreSQL (testcontainers or a CI service) with Alembic migrations applied. Storage: an in-memory `FakeStorage` implementing `PhotoStorage`, with configurable failure injection (fail the i-th upload) to test Property 13.
- API tests use FastAPI `TestClient` with dependency overrides.
- Properties 4 through 17 are tests against the API with Hypothesis strategies for profiles, price decimals, file sets (small generated byte payloads with valid or invalid content types/sizes; size limit tests use a lowered configurable limit or a few sampled boundary examples to keep tests fast), and update operation sequences (stateful test for Property 11).
- Property 18 uses Hypothesis to choose subsets of variables to unset with `monkeypatch`.
- Each property test runs at least 100 examples and is tagged `Feature: model-listing-site, Property N: <title>`.

**Front-end (Vitest + fast-check + React Testing Library):**
- Properties 1, 2, 3 on `buildWhatsappLink`, `formatPrice` and the rendering components, at least 100 runs each, same tag format.
- Example tests: Home page content and navigation (Req 1.1 to 1.3), grid empty and error/retry states (2.5, 2.6), not-found (3.6), login success, failure and redirect (8.6 to 8.9), admin route guard, delete confirmation (12.3, 12.4), edit form prefill (11.11), inactive marking (9.4), Footer on all pages (4.x).

**Example/smoke tests (not property-based):**
- Migration smoke test: after `alembic upgrade head`, the tables and columns exist, `user_account.username` is unique (6.1 to 6.3, 6.6).
- No user-creation route exists in the OpenAPI schema (8.5).
- CORS: allowed origin receives the CORS header, a disallowed origin does not (13.2).
- Responsive requirements (2.2, 2.3, 5.x) are verified with Playwright at 320, 639, 640 and 1920 px widths (no horizontal scroll, column counts, 44 px targets). They are visual and layout behavior, so they are not property-tested.

**Not covered by automated properties:** Requirement 13.5 (typed schemas and parameterized queries) is a design constraint enforced by code review and the use of Pydantic and SQLAlchemy.
