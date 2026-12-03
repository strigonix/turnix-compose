# Turnix Compose

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/github/v/tag/strigonix/turnix-compose?label=version" alt="Version"></a>
  <a href="https://github.com/strigonix/turnix-compose/actions/workflows/ci.yaml"><img src="https://github.com/strigonix/turnix-compose/actions/workflows/ci.yaml/badge.svg?event=pull_request" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-176349" alt="License: CC BY-NC-SA 4.0"></a>
  <a href="https://turnix.codigojose.com"><img src="https://img.shields.io/badge/website-Turnix-176349" alt="Turnix"></a>
</p>


Run [Turnix](https://github.com/strigonix/turnix), [Turnix Admin](https://github.com/strigonix/turnix-admin)
and MariaDB together. Use Docker Engine and Docker Compose.
[Leer en castellano](README.es.md)

The example pins public application tags in `versions.env.example` and
MariaDB to its stable `13.1` line in `compose.yaml`. Apply a future MariaDB
major upgrade manually after reviewing the upgrade and backing up the data.

## Choose a Compose release

Clone the repository once and check out an exact Compose release tag.
For the first release, use:

```sh
git clone https://github.com/strigonix/turnix-compose.git
cd turnix-compose
git switch --detach v0.5.0
```

## Prepare the environment files

Copy the included examples and keep the populated files private. The application repositories document optional settings beyond these deployment templates.

```sh
cp .env.example .env
cp versions.env.example versions.env
cp .env.mariadb.example .env.mariadb
cp .env.turnix.example .env.turnix
cp .env.turnix-migrate.example .env.turnix-migrate
cp .env.turnix-admin.example .env.turnix-admin
chmod 600 .env .env.mariadb .env.turnix .env.turnix-migrate .env.turnix-admin versions.env
```

| File | Used by | Required changes |
| --- | --- | --- |
| `.env` and `versions.env` | Compose interpolation | Select image tags and, if needed, adjust the published host ports or BOE volume. |
| `.env.mariadb` | MariaDB | Set a distinct root password and choose the schema name. |
| `.env.turnix` | Turnix runtime | Set `TURNIX_DB_HOST=db` and enter the DML-only account and password. Add an owner token for the public website if needed. |
| `.env.turnix-admin` | Turnix Admin | Set `TURNIX_ADMIN_DB_HOST=db`, `TURNIX_ADMIN_HOST=0.0.0.0` and `TURNIX_ADMIN_SECURE_COOKIE=true`. Set the separate database and console passwords. Keep the container port at `8010`. |
| `.env.turnix-migrate` | One-time Turnix migration | Set `TURNIX_DB_HOST=db` and enter the dedicated migration account and password. |

Use the same schema name across the four service files. Leave the Turnix
archive and static path overrides commented for this deployment. Quote
secret values containing a literal dollar sign, hash or spaces with single
quotes. A `_FILE` alternative requires mounting that file so it is readable
at the path specified inside the container.

The `--env-file` flags below load interpolation settings. Each service loads
its own settings from its `env_file` entry. The `turnix-migrate` startup
service receives only the migration configuration. Validate the configuration
without printing secret values using:

```sh
docker compose --env-file .env --env-file versions.env config --quiet
```

## Start the stack

Once the MariaDB accounts have been provisioned, start everything normally:

```sh
docker compose --env-file .env --env-file versions.env up -d
```

Compose waits for MariaDB to be healthy, then starts `turnix-migrate` using
the same Turnix image as the API. It applies pending schema and BOE revisions
using `.env.turnix-migrate` and exits. Both applications wait for successful
completion. If migration fails, inspect the startup job's logs, resolve the
error and run the same `up` command again.

### First installation with an empty database

1. Start MariaDB and connect with the database owner. Create the runtime and
   migration accounts following the
   [Turnix database account setup](https://github.com/strigonix/turnix#database-accounts).

   ```sh
   docker compose --env-file .env --env-file versions.env up -d --wait db
   docker compose --env-file .env --env-file versions.env exec db mariadb -u root -p
   ```

2. Start Turnix. Compose applies the schema and loads the bundled BOE
   archive automatically.

   ```sh
   docker compose --env-file .env --env-file versions.env up -d --wait turnix
   ```

3. Create Admin's database account and grant access to the tables now
   present, as shown in the
   [Turnix Admin README](https://github.com/strigonix/turnix-admin#database-privileges).
   Run the normal `up -d` command above to start the full stack.

The published ports bind to loopback. Serve Admin through a private HTTPS
reverse proxy for secure login cookies. To enable the public Turnix
website's price queries, issue an owner token from a private terminal, store
it as `TURNIX_SPA_API_TOKEN` in `.env.turnix` and recreate Turnix. Keep the
database and BOE archive volumes during upgrades.

## Optional BOE history publisher

The publisher opens a signed `migrations/*` PR against `development`
and squashes its confirmed BOE revisions after the required checks pass.
The standard stack starts with the publisher disabled. To enable it,
prepare its read-only MariaDB account, install the publisher App in the
target Turnix repository, and keep the App key and SSH signing key in
local secret files. Copy and complete its environment file:

```sh
cp .env.turnix-publisher.example .env.turnix-publisher
chmod 600 .env.turnix-publisher
```

In `.env`, set `TURNIX_PUBLISHER_APP_KEY` and
`TURNIX_PUBLISHER_SIGNING_KEY` to those local keys and uncomment:

```dotenv
COMPOSE_PROFILES=boe-publisher
```

Set `TURNIX_PUBLISHER_LOGIN` to the exact App bot login. The target
repository must reserve `migrations/*` for this App. Use the same startup
command in either mode:

```sh
docker compose --env-file .env --env-file versions.env up -d
```

To disable a publisher that is already running, stop and remove its
container before removing `COMPOSE_PROFILES=boe-publisher` from `.env`.

```sh
docker compose --env-file .env --env-file versions.env rm --stop --force turnix-boe-publisher
```

## Update an existing deployment

For a **Compose release**, fetch published tags and switch to the exact
tag you reviewed. Replace `v0.5.0` with the release you want to apply.
Keep the same checkout directory and retain the populated local files and
volumes. Review the changelog and copy any new example settings into your
local files as needed.

```sh
git fetch --tags origin
git switch --detach v0.5.0
docker compose --env-file .env --env-file versions.env config --quiet
docker compose --env-file .env --env-file versions.env up -d --build
```

For a **Turnix or Turnix Admin release**, change the corresponding
version in `versions.env` and keep the Compose checkout on its current
tag. The migration service uses the selected Turnix image and applies
pending revisions before the application containers start.

```sh
docker compose --env-file .env --env-file versions.env pull --ignore-buildable
docker compose --env-file .env --env-file versions.env up -d
```

## Development

Run `uvx --from pytest==9.2.0 pytest -q` for the release, approval and
deployment-event tests. With Docker running, execute
`python3 tests/smoke_release_stack.py` to start an isolated Compose project,
apply the schema, and check readiness for both applications. The smoke
test removes its disposable containers and volumes on exit.

`tests/smoke_compose.py` checks Turnix against a temporary MariaDB and exercises
BOE archive export and restoration. Run it with `httpx` installed, Docker
available, and `TURNIX_SOURCE` pointing to a Turnix checkout if it is not in
the sibling `turnix/` directory.


## Deployments requested by a release

The first production deployment is manual. The receiver accepts
`repository_dispatch` with event type `turnix-release` and a JSON payload
containing exactly `repository`, `component` and `version`. It validates the
configured GitHub App sender, the source repository and its version tag.
The image is derived from the verified source and version.

Configure a dedicated GitHub App with **Contents: read and write**,
installed only in this deployment repository. Set its exact bot login in
`TURNIX_DEPLOY_APP_LOGIN`. This App is separate from the shared release App
used for promoting and approving PRs.

Keep `TURNIX_DEPLOY_ENABLED` unset until the coordinated deployer has been
installed and validated. Once enabled, the workflow uses a `production`
environment restricted to `main`. Store the host, user, optional port,
private key and pinned host key there in the corresponding
`TURNIX_DEPLOY_*` secrets listed in `deploy.yaml`. The SSH account runs a
fixed `turnix-deploy-request` command and receives the verified JSON on
standard input. The VPS must provide that command through the coordinated
deployer before the workflow can update production.

## Branches and pull requests

- Open `feature/**` pull requests against `development` and merge with squash.
- For a release, run **Prepare release promotion** on `main`. The shared
  `strigonix-releases` App dates the changelog and opens a `release/<version>`
  pull request. Approve it on GitHub and use **Create a merge commit**.
  **Publish** checks the merged tree, creates the Compose version tag and uses
  the App to remove the published release branch. You can run **Publish**
  manually on `main` to retry the same commit.
- Open critical `hotfix/**` pull requests from this repository against
  `main` and merge with squash. Use a separate feature PR for the
  corresponding update to `development` if needed.
- The owner approves other contributors' PRs. Their own PRs pass the check
  automatically. Merge from GitHub after CI and CodeQL pass.

## License

[CC BY-NC-SA 4.0 International](LICENSE).
