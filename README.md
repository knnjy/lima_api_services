# LiMa: AI-based Livestock Management

LiMa is a FastAPI service organized by business feature, with each feature
separated into application layers.

## Tech Stack

- **Python** — programming language
- **FastAPI** — API framework
- **Supabase Auth** — authentication and access-token verification
- **Supabase** — application data storage
- **Uvicorn** — ASGI server
- **Pydantic** — request and response data validation
- **python-dotenv** — environment variable loading
- **HTTPX** — HTTP client

## Project Architecture

The application uses a feature-based layered architecture. Business features
own their controllers, services, data-access code, schemas, and feature-specific
dependencies. Shared infrastructure and cross-feature dependencies live under
`app/common`.

```text
app/
├── Authentication/
│   ├── controllers/       # Authentication HTTP routes
│   ├── schemas/           # Authentication request/response models
│   ├── services/          # Supabase Auth operations
│   └── dependencies.py    # Verified-user authentication dependency
├── LivestockRegistry/
│   ├── controllers/       # Farm and livestock HTTP handlers
│   ├── dao/               # Supabase data-access repositories
│   ├── dto/               # Request and response schemas
│   ├── router/            # Feature HTTP route registration
│   ├── services/          # Feature business logic
│   └── utils/             # Feature dependency providers
├── common/
│   ├── config.py          # Application settings
│   ├── db/                # Shared Supabase client setup
│   └── dependencies/      # Reusable cross-feature dependencies
└── main.py                # FastAPI app and router registration
```

### Layer responsibilities

- **Controllers** define HTTP routes, receive dependencies, and translate
  service errors into HTTP responses. They should not contain database queries.
- **Services** implement feature-level operations and coordinate with the
  data-access layer.
- **DAO/repositories** own database queries and translate database failures
  into data-access errors.
- **Dependencies** construct and provide services or reusable request context.
  Authentication verifies the bearer token first; the shared farm-access
  dependency then loads the verified user's active memberships.
- **Common** contains infrastructure and dependencies shared across feature
  modules. It should not become a home for feature-specific business logic.

For example, `GET /me/farms` is served by the LivestockRegistry controller,
which calls the membership service; that service delegates the
`farm_membership` query to its repository. The shared dependency in
`app/common/dependencies/farm_access.py` exposes an authenticated user together
with typed `{farm_id, role_id}` membership pairs for other protected endpoints.

## Configuration

Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `app/.env` or in the
process environment. Do not use a Supabase `service_role` key for user sign-in
or token verification. Email invitations require `BREVO_API_KEY`, `EMAIL_FROM`,
and `FRONTEND_URL` in the repository-root `.env` or process environment. The
sender address in `EMAIL_FROM` must be verified in Brevo.
Browser requests are allowed only from the origin derived from `FRONTEND_URL`;
its scheme, hostname, and port must match the browser's `Origin` header.

Farm invitation token retrieval and creation also require
`FARM_INVITATION_ENCRYPTION_KEY`, a Fernet key. Generate one with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
and store it securely in the repository-root `.env` or process environment.
Keep this key stable; rotating it requires re-encrypting stored invitation
tokens. Apply
[`resources/database/migration/07_Add_Encrypted_Farm_Invitation_Token.sql`](./resources/database/migration/07_Add_Encrypted_Farm_Invitation_Token.sql)
to add encrypted token storage. Tokens created before this migration cannot be
retrieved from storage.

## Authentication API

The authentication router is registered by `app/main.py`.

Send `POST /auth/sign-in` with an email and password to sign in:

```json
{"email": "user@example.com", "password": "your-password"}
```

A successful response includes access and refresh tokens plus the user's ID
and email. Invalid credentials return `401`; Supabase availability errors
return `503`.

Send the access token in an `Authorization: Bearer` header to
`GET /auth/verify`. A valid token returns `valid`, the Supabase user ID, and
email. Missing or invalid tokens return `401`; Supabase availability errors
return `503`.

When an access token expires, send the saved refresh token to
`POST /auth/refresh`:

```json
{"refresh_token": "your-refresh-token"}
```

The response contains a new access token and refresh token. Replace both saved
tokens with the returned values. If the refresh token is expired or invalid,
the endpoint returns `401` and the user must sign in again.

## Chat API

`POST /chatbot` accepts a prompt and returns a JSON automatic response. The
older `POST /chat` path remains available for compatibility. Both endpoints
require the same bearer token as the other protected API endpoints:

```json
{"prompt": "Hello"}
```

```json
{"response": "Hello! How can I help you with your livestock farm?"}
```

The chatbot does not call an external AI provider. English and Tagalog
responses are loaded from
`resources/datasets/chatbotStaticResponses/chatResponse.json`; set
`CHATBOT_RESPONSES_PATH` to use another JSON file. The JSON file must contain a
`default` response and may contain `responses` and `responses_tl`, lists of
English and Tagalog keyword/response entries. Entries may include `questions`
as example question phrases and `keywords` as additional matching terms.
Optional `priority` values resolve overlaps between topics; otherwise, the
longest matching phrase is used. Unmatched prompts receive a language-appropriate
default response. The bundled responses cover common livestock care and LiMa
record-keeping topics; they are general information, not veterinary diagnosis
or treatment advice. Prompts must be 1–4000 characters.

## Farm Membership API

Use `GET /me/farms` with the same bearer token to retrieve the authenticated
user's active `farm_membership` rows, ordered by `joined_at`. The repository
filters by the verified user's ID and `status = "active"` so it returns only
that user's active memberships.

Farm owners can use
`GET /me/farms/{farm_id}/memberships` to list active members and pending
invitations for a farm. The response includes the active-member count and
member names. Active members include a `membership_id` for removal. Active-
member email and phone are `null` because those values are stored in Supabase
Auth and this API does not expose other users' auth records; pending invitations
include their `invitation_id` and contact details from the invitation records.
Owners can remove an active non-owner member with
`DELETE /me/farms/{farm_id}/memberships/{membership_id}`. Removal sets the
membership status to `removed`; owner memberships and the caller's own
membership cannot be removed through this endpoint.
Apply
[`resources/database/migration/18_Remove_Farm_Membership_Rpc.sql`](./resources/database/migration/18_Remove_Farm_Membership_Rpc.sql)
to enable the owner-checked database operation.

The shared authenticated farm context preserves each farm and role as a pair;
it does not combine them into separate ID lists, which would lose the
farm-to-role association.

## Farm Invitation API

Farm owners can create, list, and cancel invitations under
`/farms/{farm_id}/invitations`. The create response includes a one-time
`invitation_token`. For invitations with an email address, the service sends an
email with the token and assigned role ID; phone-only invitations still require
the caller to deliver the token. The response includes
`email_delivery_status` (`accepted_by_provider` or `not_requested`) and, when
accepted by Brevo, `email_message_id` for lookup in Brevo's transactional logs.
Provider acceptance does not confirm inbox delivery. The token is stored only
as a hash.

An authenticated invitee accepts an invitation with
`POST /invitations/accept`:

```json
{"invitation_token": "the-one-time-token"}
```

Acceptance requires the authenticated account's email or phone to match the
invitation. A successful response contains the accepted invitation and creates
the invitee's active farm membership. Apply
[`resources/database/accept_farm_invitation.sql`](./resources/database/accept_farm_invitation.sql)
to Supabase before using this endpoint; the function validates the token and
JWT contact, then accepts the invitation and creates membership in one
transaction. Invalid tokens return `404`, contact mismatches return `403`,
expired or already-used invitations return `422`, and database errors return
`503`.

An authenticated invitee declines an invitation with
`POST /invitations/decline` using the same invitation token payload:

```json
{"invitation_token": "the-one-time-token"}
```

The decline response contains the invitation with status `declined`. It uses
the same contact matching and error behavior as acceptance. Apply
[`resources/database/migration/08_Decline_Farm_Invitation.sql`](./resources/database/migration/08_Decline_Farm_Invitation.sql)
before using this endpoint. Also apply
[`resources/database/migration/19_Add_Declined_Farm_Invitation_Status.sql`](./resources/database/migration/19_Add_Declined_Farm_Invitation_Status.sql)
to allow the `declined` status in the invitation table constraint.

## Farm API

Farm CRUD uses `GET /farms` and `POST /farms`, plus
`GET /farms/{farm_id}`, `PATCH /farms/{farm_id}`, and
`DELETE /farms/{farm_id}`. These routes require authentication and operate only
on farms where the user has an active membership. Creating a farm assigns the
authenticated user as its creator and creates an owner membership. Only an
owner (`role_id = 1`) may update or delete a farm; workers receive `403` for
those operations.

`GET /farms` returns the first 20 accessible farms in a `data` array, with each
farm's location and the signed-in user's membership role nested in the item.
The `meta` object includes `page`, `page_size`, `total`, and `total_pages`.

`DELETE /farms/{farm_id}` soft-deletes the farm: it sets `is_deleted` and
deactivates the farm without removing its records. Active memberships are marked
removed and pending invitations are cancelled. Apply
[`resources/database/migration/10_SOFT_DELETE_FARM.sql`](./resources/database/migration/10_SOFT_DELETE_FARM.sql)
before using this endpoint.
