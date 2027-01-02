---
title: Install the Server
description: Running BastNexus with Docker Compose or on Kubernetes, updating it, and backing it up
audience:
  - users
  - administrators
tags:
  - getting-started
  - deployment
---

# Install the Server

BastNexus runs in a container on a 64-bit Intel or AMD machine, and keeps everything in a PostgreSQL database. Use Docker Compose for a single machine, or Helm for a Kubernetes cluster.

The commands below install version 0.1.0. Use the number of the [newest release](https://github.com/endavis/bastnexus/releases) instead.

## Docker Compose

1. Get the two files:

    ```bash
    mkdir bastnexus && cd bastnexus
    base=https://raw.githubusercontent.com/endavis/bastnexus/v0.1.0/deploy/compose
    curl -fsSLO "$base/compose.yaml"
    curl -fsSL "$base/.env.example" -o .env
    ```

2. Open `.env` and fill in `BASTNEXUS_DATABASE_PASSWORD` and `BASTNEXUS_SECRET_KEY`. The file says how to make each one. Also set `BASTNEXUS_VERSION=0.1.0`, so that updates happen only when you want them.
3. Start it, and read the setup code from the log:

    ```bash
    docker compose up -d
    docker compose logs server | grep "setup code"
    ```

4. Open `http://<the machine>:8000` and [create the first account](../usage/accounts.md).

Keep the database on a local disk, not on a network share.

## Kubernetes

The chart never makes passwords itself, so create a Secret first:

```bash
kubectl create namespace bastnexus
kubectl create secret generic bastnexus-secrets --namespace bastnexus \
  --from-literal=database-password="$(openssl rand -hex 24)" \
  --from-literal=secret-key="$(openssl rand -base64 32)"
```

Then install the chart, here with its own small PostgreSQL and an Ingress. `games.example.com` and `games-tls` stand for your host name and the TLS Secret for it:

```bash
helm install bastnexus oci://ghcr.io/endavis/charts/bastnexus --version 0.1.0 \
  --namespace bastnexus \
  --set existingSecret=bastnexus-secrets \
  --set postgresql.bundled=true \
  --set ingress.enabled=true \
  --set ingress.host=games.example.com \
  --set ingress.tlsSecret=games-tls
```

Read the setup code from the log, then [create the first account](../usage/accounts.md):

```bash
kubectl logs --namespace bastnexus deployment/bastnexus | grep "setup code"
```

- **Your own PostgreSQL:** leave out `postgresql.bundled`, and set `database.host`. The Secret's `database-password` is then the password of the user `bastnexus` there, and the database `bastnexus` must exist.
- **Without an Ingress:** `--set service.type=NodePort` opens a port on every node.
- **All settings:** `helm show values oci://ghcr.io/endavis/charts/bastnexus --version 0.1.0`

## HTTPS

BastNexus works over plain HTTP, but then Chrome and Edge ask for permission every time you start a game. For HTTPS, put a reverse proxy in front of it. The proxy must pass on the `Host` header and set `X-Forwarded-Proto`, which most do by default.

## Keep the secret key

`BASTNEXUS_SECRET_KEY` (`secret-key` on Kubernetes) encrypts the sign-ins to stores. Keep a copy somewhere else. If you lose it, your library stays, but the stores and IGDB have to be set up again.

## Back up

Everything is in the database, including covers. With Docker Compose:

```bash
docker compose exec -T postgres pg_dump -U bastnexus -Fc bastnexus > bastnexus.dump
```

To restore it, also into a new installation with the same secret key:

```bash
docker compose stop server
docker compose exec -T postgres pg_restore -U bastnexus -d bastnexus --clean --if-exists < bastnexus.dump
docker compose start server
```

With the chart's own PostgreSQL, run the same `pg_dump` in its pod:

```bash
kubectl exec --namespace bastnexus bastnexus-postgresql-0 -- \
  pg_dump -U bastnexus -Fc bastnexus > bastnexus.dump
```

## Update

Back up first. The server updates its database when it starts, and an older version can't use it afterwards.

- **Docker Compose:** change `BASTNEXUS_VERSION` in `.env`, then run `docker compose up -d`.
- **Kubernetes:** run `helm upgrade` with the new `--version` and `--reuse-values`.
