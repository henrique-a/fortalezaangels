# Requirements Document

## Introduction

The Model Listing Site is a responsive web site for advertising models. Visitors browse a grid of active profiles and open a detail page for each model. Contact happens through WhatsApp. An administrator authenticates and manages profiles (view, add, edit, delete) from a management page. The front-end uses Next.js (React, TypeScript). The back-end uses Python FastAPI with SQLAlchemy, Alembic migrations and PostgreSQL. Photos are uploaded through the back-end and stored on AWS S3, and the database stores the S3 URLs.

All code, identifiers, API paths and field names are in English.

## Glossary

- **Web_App**: The Next.js front-end application that renders public and admin pages.
- **API**: The FastAPI back-end application that exposes HTTP endpoints.
- **Database**: The PostgreSQL database accessed through SQLAlchemy and versioned with Alembic.
- **Profile**: The database table and entity that represents one model profile.
- **Profile_Photo**: The database table that stores one photo of a Profile, linked by foreign key to Profile, with an explicit sort position.
- **User**: The database table and entity that represents an administrator account (username, password hash).
- **Admin**: An authenticated User who manages profiles.
- **Visitor**: Any person browsing the public pages without authentication.
- **Profile**: A Profile record together with its Profile_Photo records.
- **Active_Profile**: A Profile whose `active` flag is true.
- **Cover_Photo**: The single image URL of a Profile shown in the profiles grid and as the first image on the model page.
- **Price**: An optional decimal value per session. A null Price means "to be negotiated".
- **Photo_Storage**: The AWS S3 bucket that holds uploaded photo files.
- **Access_Token**: A JWT issued by the API after successful Admin authentication.
- **WhatsApp_Link**: A `https://wa.me/<number>` URL for a given phone number.
- **Site_Whatsapp_Number**: The site-wide WhatsApp number configured through an environment variable.
- **Site_Email**: The site-wide contact email configured through an environment variable.
- **Home_Page**: The public page at `/`.
- **Profiles_Page**: The public page that shows the grid of Active_Profiles.
- **Model_Page**: The public page that shows the details of one Active_Profile.
- **Login_Page**: The page where an Admin enters username and password.
- **Management_Page**: The Admin-only page for viewing, adding, editing and deleting Profiles.
- **Footer**: The page footer shown on every page.

## Assumptions

- The maximum accepted size of one uploaded photo is 10 MB, and accepted formats are JPEG, PNG and WebP.
- The maximum number of photos per Profile is 20.
- Access_Token lifetime defaults to 60 minutes and is configurable by environment variable.
- Passwords are stored as bcrypt hashes.
- Configuration (database URL, JWT secret, S3 bucket, region, AWS credentials, Site_Whatsapp_Number, Site_Email, initial admin username and password, allowed CORS origins) is supplied through environment variables.
- The first Admin is created by a seed script that reads the initial admin username and password from environment variables. No public registration exists.
- The Profiles_Page shows all Active_Profiles without pagination.
- The Profile table includes the extra fields `phone`, `created_at` and `updated_at`.
- Profiles are ordered by `created_at` descending on the Profiles_Page.
- The Footer logo is a placeholder image slot that can be replaced by a static asset.

## Requirements

### Requirement 1: Home Page

**User Story:** As a Visitor, I want a home page that explains the site and offers clear next steps, so that I can browse profiles or advertise.

#### Acceptance Criteria

1. THE Home_Page SHALL display a title and a description of the site.
2. THE Home_Page SHALL display a button labeled "View profiles" and a button labeled "Advertise".
3. WHEN a Visitor activates the "View profiles" button, THE Web_App SHALL navigate to the Profiles_Page.
4. WHEN a Visitor activates the "Advertise" button, THE Web_App SHALL redirect the browser to the WhatsApp_Link built from the Site_Whatsapp_Number.

### Requirement 2: Profiles Grid

**User Story:** As a Visitor, I want to see a grid of cover photos, so that I can quickly find a model I like.

#### Acceptance Criteria

1. WHEN a Visitor opens the Profiles_Page, THE Web_App SHALL request the Active_Profiles from the API and display one Cover_Photo and the name per Active_Profile in a grid.
2. WHILE the viewport width is below 640 px, THE Web_App SHALL display the grid with 1 or 2 columns.
3. WHILE the viewport width is 640 px or above, THE Web_App SHALL display the grid with 3 or more columns.
4. WHEN a Visitor activates a grid item, THE Web_App SHALL navigate to the Model_Page of that Profile.
5. IF the API returns zero Active_Profiles, THEN THE Web_App SHALL display the message "No profiles available".
6. IF the request for Active_Profiles fails, THEN THE Web_App SHALL display an error message and a retry control.

### Requirement 3: Model Detail Page

**User Story:** As a Visitor, I want a detail page for each model, so that I can see all photos and contact details.

#### Acceptance Criteria

1. WHEN a Visitor opens the Model_Page of an Active_Profile, THE Web_App SHALL display the photos of the Profile stacked vertically in their stored sort order.
2. THE Model_Page SHALL display the name, description, height, location and phone number of the Profile.
3. THE Model_Page SHALL display the phone number as a link to its WhatsApp_Link.
4. WHERE the Price of the Profile is not null, THE Model_Page SHALL display the Price as the price per session.
5. WHERE the Price of the Profile is null, THE Model_Page SHALL display the text "To be negotiated" as the price per session.
6. IF the requested Profile does not exist or is inactive, THEN THE Web_App SHALL display a "Model not found" message.

### Requirement 4: Footer

**User Story:** As a Visitor, I want a footer on every page, so that I can learn about the site and contact its owners.

#### Acceptance Criteria

1. THE Footer SHALL display a logo slot and a description of the site.
2. THE Footer SHALL display a contact section with the Site_Whatsapp_Number as a WhatsApp_Link and the Site_Email as a `mailto:` link.
3. THE Web_App SHALL render the Footer on the Home_Page, Profiles_Page, Model_Page, Login_Page and Management_Page.

### Requirement 5: Responsive Layout

**User Story:** As a Visitor on any device, I want pages that adapt to my screen, so that I can use the site on mobile.

#### Acceptance Criteria

1. THE Web_App SHALL render every page without horizontal scrolling at viewport widths from 320 px to 1920 px.
2. THE Web_App SHALL size interactive controls to a minimum touch target of 44 by 44 CSS pixels.
3. THE Web_App SHALL render images scaled to the width of their container while preserving aspect ratio.

### Requirement 6: Database Schema

**User Story:** As a Database owner, I want a normalized schema with migrations, so that profiles and photos are stored reliably.

#### Acceptance Criteria

1. THE Database SHALL contain a Profile table with the columns id, name, description, height, location, price, cover_photo_url, phone, active, created_at and updated_at.
2. THE Database SHALL contain a Profile_Photo table with the columns id, profile_id, url and position, where profile_id is a foreign key to Profile.id.
3. THE Database SHALL contain a User table with the columns id, username and password_hash, where username is unique.
4. THE Profile.price column SHALL accept a decimal value or null.
5. WHEN a Profile row is deleted, THE Database SHALL delete the Profile_Photo rows that reference the Profile row.
6. THE API repository SHALL contain Alembic migrations that create all three tables.
7. WHEN a Profile row is updated, THE API SHALL set updated_at to the current UTC time.

### Requirement 7: Public API Endpoints

**User Story:** As a Visitor, I want public endpoints for profiles, so that the site can show models.

#### Acceptance Criteria

1. WHEN a client sends a list request without credentials, THE API SHALL return the id, name and cover_photo_url of every Active_Profile.
2. WHEN a client sends a show request without credentials for an Active_Profile id, THE API SHALL return the id, name, description, height, location, price, phone, cover_photo_url and the ordered list of photo URLs.
3. IF a client sends a show request without credentials for an inactive or nonexistent id, THEN THE API SHALL respond with HTTP status 404.
4. THE API SHALL return Price as a decimal number or null.

### Requirement 8: Admin Authentication

**User Story:** As an Admin, I want to sign in securely, so that only I can manage profiles.

#### Acceptance Criteria

1. WHEN a client submits a valid username and password to the authentication endpoint, THE API SHALL return an Access_Token.
2. IF a client submits an unknown username or an incorrect password, THEN THE API SHALL respond with HTTP status 401 without indicating which value was wrong.
3. WHEN the seed script runs and no User with the configured initial username exists, THE API SHALL create the User with a bcrypt password hash.
4. WHEN a request to an Admin endpoint lacks a valid, unexpired Access_Token, THE API SHALL respond with HTTP status 401.
5. THE API SHALL provide no endpoint that creates a User.
6. WHEN an Admin submits valid credentials on the Login_Page, THE Web_App SHALL store the Access_Token and redirect to the Management_Page.
7. IF authentication fails on the Login_Page, THEN THE Web_App SHALL display an error message and remain on the Login_Page.
8. IF a Visitor without a valid Access_Token opens the Management_Page, THEN THE Web_App SHALL redirect to the Login_Page.
9. IF the API responds with HTTP status 401 to an Admin request, THEN THE Web_App SHALL discard the stored Access_Token and redirect to the Login_Page.

### Requirement 9: Admin Profile View

**User Story:** As an Admin, I want to view all profiles, including inactive ones, so that I can manage them.

#### Acceptance Criteria

1. WHEN an authenticated Admin requests the Admin list endpoint, THE API SHALL return every Profile, active and inactive, with id, name, cover_photo_url and active.
2. WHEN an authenticated Admin requests the Admin show endpoint for an existing id, THE API SHALL return all fields of the Profile including active, created_at, updated_at and the ordered photos with their ids.
3. IF an authenticated Admin requests the Admin show endpoint for a nonexistent id, THEN THE API SHALL respond with HTTP status 404.
4. THE Management_Page SHALL display all Profiles in a table or card list, with each inactive Profile visibly marked as inactive.

### Requirement 10: Create Profile

**User Story:** As an Admin, I want to add a profile with photos, so that new models appear on the site.

#### Acceptance Criteria

1. WHEN an authenticated Admin submits a multipart create request with name, description, height, location, phone, optional price, active and one or more image files, THE API SHALL upload each file to the Photo_Storage, create the Profile row and Profile_Photo rows with the resulting S3 URLs and positions in submitted order, and return the created Profile with HTTP status 201.
2. WHEN the create request is processed, THE API SHALL set cover_photo_url to the URL of the first photo unless the request designates another submitted photo as the cover.
3. IF a required field (name, description, height, location, phone) is missing or empty, THEN THE API SHALL respond with HTTP status 422 and create no rows.
4. IF an uploaded file is not JPEG, PNG or WebP, exceeds 10 MB, or the request has more than 20 files, THEN THE API SHALL respond with HTTP status 422 and create no rows.
5. IF a create request includes no image files, THEN THE API SHALL respond with HTTP status 422 and create no rows.
6. IF an upload to the Photo_Storage fails, THEN THE API SHALL respond with HTTP status 502, create no rows and delete any files already uploaded in that request.
7. THE Management_Page SHALL provide a form to add a Profile with the fields of acceptance criterion 1 and a control to choose the cover photo.
8. WHEN the API returns success for a create request, THE Management_Page SHALL show the new Profile in the list.

### Requirement 11: Edit Profile

**User Story:** As an Admin, I want to edit a profile and its photos, so that I can keep information current.

#### Acceptance Criteria

1. WHEN an authenticated Admin submits an update request for an existing id, THE API SHALL update the supplied fields among name, description, height, location, phone, price and active.
2. WHEN an update request sets price to null, THE API SHALL store a null Price.
3. WHEN an update request includes new image files, THE API SHALL upload them to the Photo_Storage and append Profile_Photo rows after the existing positions.
4. WHEN an update request lists photo ids to remove, THE API SHALL delete those Profile_Photo rows and delete the corresponding files from the Photo_Storage.
5. WHEN an update request supplies a photo order, THE API SHALL set the position of each Profile_Photo to match the supplied order.
6. WHEN an update request designates a cover photo, THE API SHALL set cover_photo_url to the URL of that photo.
7. IF an update request removes the Cover_Photo without designating a replacement, THEN THE API SHALL set cover_photo_url to the URL of the first remaining photo.
8. IF an update request would leave the Profile with zero photos, THEN THE API SHALL respond with HTTP status 422 and change no data.
9. IF an update request targets a nonexistent id, THEN THE API SHALL respond with HTTP status 404.
10. IF a field or file in an update request violates the validation rules of Requirement 10, THEN THE API SHALL respond with HTTP status 422 and change no data.
11. THE Management_Page SHALL provide an edit form pre-filled with the current values of the Profile, including controls to remove photos, add photos, reorder photos, choose the cover photo, toggle active and clear the price.

### Requirement 12: Delete Profile

**User Story:** As an Admin, I want to delete a profile, so that outdated models are removed.

#### Acceptance Criteria

1. WHEN an authenticated Admin submits a delete request for an existing id, THE API SHALL delete the Profile row, its Profile_Photo rows and the corresponding files from the Photo_Storage, and respond with HTTP status 204.
2. IF a delete request targets a nonexistent id, THEN THE API SHALL respond with HTTP status 404.
3. WHEN an Admin activates the delete control on the Management_Page, THE Web_App SHALL ask for confirmation before sending the delete request.
4. WHEN the API returns success for a delete request, THE Management_Page SHALL remove the Profile from the list.

### Requirement 13: Configuration and Security

**User Story:** As an operator, I want secure and configurable behavior, so that the system is safe to deploy.

#### Acceptance Criteria

1. THE API SHALL read all secrets and deployment settings from environment variables.
2. THE API SHALL allow cross-origin requests only from the origins listed in the CORS environment variable.
3. THE API SHALL sign Access_Tokens with the JWT secret from the environment and include an expiry claim.
4. IF a required environment variable is missing at startup, THEN THE API SHALL terminate with an error message naming the missing variable.
5. THE API SHALL validate all request inputs with typed schemas and access the Database through parameterized SQLAlchemy queries.
6. THE API SHALL generate unique S3 object keys for uploaded files so that uploads never overwrite existing objects.
