# Implementation Plan: Model Listing Site

## Overview

Back-end in Python (FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL, boto3, pytest + Hypothesis) under `backend/`. Front-end in TypeScript (Next.js App Router, Tailwind, Vitest + fast-check + React Testing Library, Playwright) under `frontend/`. The back-end is built bottom-up (config, schema, auth, storage, services, routers). The front-end follows (libs, public pages, admin pages). All code, identifiers, routes and field names are in English.

## Tasks

- [x] 1. Back-end foundation
  - [x] 1.1 Scaffold the back-end project, settings, database session and app factory
    - Create `backend/` with `pyproject.toml`/`requirements.txt` (fastapi, uvicorn, sqlalchemy, alembic, psycopg, pydantic-settings, python-jose or pyjwt, bcrypt, boto3, python-multipart, pytest, hypothesis)
    - Implement `app/config.py` (`Settings` with all required variables, optional `ACCESS_TOKEN_EXPIRE_MINUTES` default 60, error naming each missing variable)
    - Implement `app/db.py` (engine, `SessionLocal`, `get_db`) and `app/main.py` (app factory, CORS limited to `CORS_ORIGINS`)
    - Add `.env.example`
    - _Requirements: 13.1, 13.2, 13.4_

  - [x] 1.2 Write property test for missing configuration
    - **Property 18: Missing configuration is reported**
    - **Validates: Requirements 13.4**

  - [x] 1.3 Write CORS example test
    - Allowed origin receives the CORS header, disallowed origin does not
    - _Requirements: 13.2_

- [x] 2. Database schema
  - [x] 2.1 Implement SQLAlchemy models and the initial Alembic migration
    - `app/models.py`: `Girl`, `GirlPhoto`, `User` (table `user_account`) as in the design
    - Configure Alembic and `alembic/versions/0001_initial.py` creating the three tables, unique `username`, FK `ON DELETE CASCADE`
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7_

  - [x] 2.2 Write migration smoke test
    - After `alembic upgrade head`, tables and columns exist and `user_account.username` is unique
    - _Requirements: 6.1, 6.2, 6.3, 6.6_

- [x] 3. Authentication
  - [x] 3.1 Implement security helpers, admin dependency, login endpoint and seed script
    - `app/security.py`: `hash_password`, `verify_password` (bcrypt), `create_access_token` (claims `sub`, `exp`, `iat`), `decode_access_token`
    - `app/deps.py`: `get_current_admin` (Bearer token, 401 otherwise)
    - `app/routers/auth.py`: `POST /api/auth/login` with identical 401 body for all failures
    - `app/seed.py`: idempotent creation of the initial admin from environment variables
    - No endpoint that creates users
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 13.3_

  - [x] 3.2 Write property tests for authentication and seed
    - **Property 6: Authentication**
    - **Validates: Requirements 8.1, 8.2, 13.3**
    - **Property 8: Seed idempotence**
    - **Validates: Requirements 8.3**

- [x] 4. Photo storage
  - [x] 4.1 Implement the `PhotoStorage` protocol, S3 implementation and in-memory fake
    - `app/storage.py`: `PhotoStorage`, `S3PhotoStorage` (keys `photos/<uuid4>.<ext>`, URL to key helper), `StorageError`
    - Test helper `FakeStorage` in `backend/tests/` with failure injection for the i-th upload
    - _Requirements: 13.6, 10.6_

  - [x] 4.2 Write property test for unique storage keys
    - **Property 17: Unique storage keys**
    - **Validates: Requirements 13.6**

- [x] 5. Listing services and API endpoints
  - [x] 5.1 Implement schemas, file validation and the create-listing service
    - `app/schemas.py`: request/response models (price as decimal number or null)
    - `app/services/listings.py`: `validate_files` (JPEG/PNG/WebP by content type and magic bytes, 10 MB, 20 files), `create_listing` (upload, insert, cover selection, compensating S3 delete, 502 on storage failure)
    - _Requirements: 7.4, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6_

  - [x] 5.2 Implement update and delete services
    - `update_listing` following the design algorithm (validate first, upload, apply changes, positions 0..n-1, cover resolution, commit, rollback with S3 cleanup, post-commit S3 delete of removed photos, `clear_price`, `updated_at`)
    - `delete_listing` (collect keys, delete row, commit, delete S3 objects)
    - _Requirements: 6.5, 6.7, 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.8, 11.9, 11.10, 12.1, 12.2_

  - [x] 5.3 Implement public router
    - `app/routers/public.py`: `GET /api/listings` (active only, newest first), `GET /api/listings/{id}` (404 if inactive or missing, ordered photo URLs)
    - _Requirements: 7.1, 7.2, 7.3, 7.4_

  - [x] 5.4 Implement admin router and register all routers
    - `app/routers/admin.py`: list, show, multipart create (201), multipart PATCH, DELETE (204), all behind `get_current_admin`
    - Map errors: validation 422, auth 401, not found 404, `StorageError` 502
    - Register public, auth and admin routers in `app/main.py`
    - _Requirements: 8.4, 9.1, 9.2, 9.3, 10.1, 11.1, 12.1, 12.2_

  - [x] 5.5 Write tests for public endpoints and API surface
    - **Property 4: Public visibility**
    - **Validates: Requirements 7.1, 7.2, 7.3**
    - **Property 5: Price round trip**
    - **Validates: Requirements 6.4, 7.4, 11.2**
    - Example test: no user-creation route in the OpenAPI schema
    - _Requirements: 8.5_

  - [x] 5.6 Write property tests for admin read and create
    - **Property 7: Admin endpoints require a valid token**
    - **Validates: Requirements 8.4**
    - **Property 9: Admin view includes everything**
    - **Validates: Requirements 9.1, 9.2, 9.3**
    - **Property 10: Create persists photos in submitted order**
    - **Validates: Requirements 10.1**
    - **Property 12: Invalid requests change nothing**
    - **Validates: Requirements 10.3, 10.4, 10.5, 11.8, 11.10**
    - **Property 13: Storage failure leaves no residue**
    - **Validates: Requirements 10.6**

  - [x] 5.7 Write property tests for update and delete
    - **Property 11: Photo position and cover invariants**
    - **Validates: Requirements 10.2, 11.3, 11.5, 11.6, 11.7, 11.8**
    - **Property 14: Partial update**
    - **Validates: Requirements 11.1, 6.7**
    - **Property 15: Photo removal deletes stored files**
    - **Validates: Requirements 11.4**
    - **Property 16: Delete removes everything**
    - **Validates: Requirements 6.5, 12.1**
    - Example tests: 404 for unknown id on update and delete
    - _Requirements: 11.9, 12.2_

- [x] 6. Checkpoint - Back-end complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 7. Front-end foundation
  - [x] 7.1 Scaffold the Next.js app, layout and Footer
    - Create `frontend/` (Next.js App Router, TypeScript, Tailwind, Vitest, fast-check, React Testing Library)
    - `lib/config.ts` (`NEXT_PUBLIC_API_URL`, site WhatsApp number, site email), `app/layout.tsx` with `overflow-x-hidden`, `components/Footer.tsx` (logo slot `/logo-placeholder.svg`, description, WhatsApp and `mailto:` links) rendered in the root layout
    - Add `public/logo-placeholder.svg` and a 44 px touch-target utility class
    - _Requirements: 4.1, 4.2, 4.3, 5.1, 5.2, 5.3_

  - [x] 7.2 Implement front-end library modules
    - `lib/whatsapp.ts` (`buildWhatsappLink`), `lib/price.ts` (`formatPrice`, "To be negotiated" for null), `lib/auth.ts` (`getToken`, `setToken`, `clearToken`, `isTokenExpired`), `lib/api.ts` (typed fetch wrapper, bearer token, on admin 401 clear token and redirect to `/admin/login`)
    - _Requirements: 1.4, 3.3, 3.4, 3.5, 4.2, 8.9_

  - [x] 7.3 Write property tests for lib functions
    - **Property 1: WhatsApp link construction**
    - **Validates: Requirements 1.4, 3.3, 4.2**
    - **Property 2: Price formatting**
    - **Validates: Requirements 3.4, 3.5**

- [x] 8. Public pages
  - [x] 8.1 Implement ListingGrid and the Listings page
    - `components/ListingGrid.tsx` (`grid-cols-2 sm:grid-cols-3 lg:grid-cols-4`, links to `/listings/[id]`, name and cover photo, loading, empty "No listings available", error with retry)
    - `app/listings/page.tsx`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6_

  - [x] 8.2 Implement PhotoStack and the Model page
    - `components/PhotoStack.tsx` (vertical, API order, `w-full h-auto`)
    - `app/listings/[id]/page.tsx` showing name, description, height, location, phone as WhatsApp link, price or "To be negotiated", and "Model not found" for 404
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [x] 8.3 Implement the Home page
    - `app/page.tsx` with title, description, "View listings" button (to `/listings`) and "Advertise" button (to the WhatsApp link of the site number)
    - _Requirements: 1.1, 1.2, 1.3, 1.4_

  - [x] 8.4 Write property test for listing rendering
    - **Property 3: Listing rendering contains required data**
    - **Validates: Requirements 2.1, 3.1, 3.2**

  - [x] 8.5 Write example tests for public pages
    - Home content and navigation, grid empty and error/retry states, model not found, Footer on every page
    - _Requirements: 1.1, 1.2, 1.3, 2.5, 2.6, 3.6, 4.3_

- [x] 9. Admin pages
  - [x] 9.1 Implement the Login page
    - `app/admin/login/page.tsx`: submit credentials, store token and redirect to `/admin`, show error and stay on failure
    - _Requirements: 8.6, 8.7_

  - [x] 9.2 Implement the guarded Management page with list and delete
    - `components/AdminTable.tsx` (inactive badge), `components/ConfirmDialog.tsx`, `app/admin/page.tsx` (redirect to login without a valid token, list all listings, confirm before delete, remove row on success)
    - _Requirements: 8.8, 9.4, 12.3, 12.4_

  - [x] 9.3 Implement ListingForm for create and edit
    - `components/ListingForm.tsx`: all fields, photo selection, cover choice; edit mode pre-filled with remove, add, reorder, cover, active toggle and clear price controls; builds multipart payload (`remove_photo_ids`, `photo_order`, `cover`, `clear_price`); shows 422 errors; integrate into `app/admin/page.tsx` and show the new or updated listing in the list
    - _Requirements: 10.7, 10.8, 11.11_

  - [x] 9.4 Write example tests for admin pages
    - Login success, failure and redirect, route guard, 401 handling, delete confirmation, edit form prefill, inactive marking
    - _Requirements: 8.6, 8.7, 8.8, 8.9, 9.4, 11.11, 12.3, 12.4_

- [x] 10. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

  - [x] 10.1 Write Playwright responsive tests
    - Widths 320, 639, 640 and 1920 px: no horizontal scroll, grid column counts, 44 px touch targets
    - _Requirements: 2.2, 2.3, 5.1, 5.2, 5.3_

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Property tests are tagged `Feature: model-listing-site, Property N: <title>` and run at least 100 examples
- Requirement 13.5 is enforced by Pydantic schemas, SQLAlchemy parameterized queries and code review

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "7.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.1", "4.1", "7.2"] },
    { "id": 2, "tasks": ["2.2", "3.1", "4.2", "5.1", "7.3", "8.1", "8.2", "8.3", "9.1"] },
    { "id": 3, "tasks": ["3.2", "5.2", "5.3", "8.4", "8.5", "9.2"] },
    { "id": 4, "tasks": ["5.4", "9.3"] },
    { "id": 5, "tasks": ["5.5", "5.6", "5.7", "9.4"] },
    { "id": 6, "tasks": ["10.1"] }
  ]
}
```
