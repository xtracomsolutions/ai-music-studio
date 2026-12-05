# Deploying online (Google Cloud)

One Compute Engine VM runs the same Docker Compose stack as local development, plus
[Caddy](https://caddyserver.com) for automatic HTTPS. Nothing in the app changes.

| Piece | Where it runs |
|---|---|
| Next.js frontend, FastAPI API, transcription worker | Docker on the VM |
| PostgreSQL 16, MinIO (audio files), Whisper models | Docker volumes on the VM disk |
| HTTPS certificate | Caddy + Let's Encrypt, for `<ip>.sslip.io` or your own domain |

Default size: `e2-standard-2` (2 vCPU, 8 GB RAM, 40 GB disk), about US$50/month, covered
by Google Cloud's $300 free trial credit. Use `MACHINE_TYPE=e2-medium` (4 GB) for a
smaller server without local Whisper (`LYRICS_PROVIDER=none` or `openai`).

## Deploy or update

```bash
gcloud auth login                       # or: gcloud auth activate-service-account --key-file key.json
GCP_PROJECT=your-project-id deploy/gcp/deploy.sh
```

The script enables the APIs, uploads the current commit to a Cloud Storage bucket,
reserves a static IP, opens ports 80/443, and creates the VM (or restarts it with the new
code). The first boot takes about 10-15 minutes while images build. It prints the URL.

Secrets (database password, JWT secret, MinIO key) are generated on the VM at first boot
and kept in `/opt/ams/.env`; they never leave the server.

## Own domain

Point an `A` record at the static IP, then run `APP_DOMAIN=studio.example.com deploy/gcp/deploy.sh`.

## Linking from a Google Site

Add a **Button** (Insert > Button) that links to the app URL. Embedding the app in an
iframe is not recommended: browsers block the login cookie and microphone in embedded
third-party frames, and the API sends `X-Frame-Options: DENY`.

## Troubleshooting

- Startup log: `gcloud compute instances get-serial-port-output ams-app --zone us-central1-a`
- Remove everything: delete the VM, the `ams-app-ip` address, the `ams-allow-web` firewall
  rule and the `<project>-ams-deploy` bucket (or delete the whole project).
