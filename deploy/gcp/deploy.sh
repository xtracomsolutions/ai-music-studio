#!/usr/bin/env bash
# Create or update the AI Music Studio server on Google Cloud (Compute Engine).
# Usage (from the repo root, with gcloud signed in to the right project):
#   GCP_PROJECT=my-project deploy/gcp/deploy.sh          # first deploy, or redeploy
# Optional: GCP_ZONE (us-central1-a), MACHINE_TYPE (e2-standard-2), LYRICS_PROVIDER (local).
set -euo pipefail

PROJECT="${GCP_PROJECT:?set GCP_PROJECT}"
ZONE="${GCP_ZONE:-us-central1-a}"
REGION="${ZONE%-*}"
VM="${VM_NAME:-ams-app}"
MACHINE_TYPE="${MACHINE_TYPE:-e2-standard-2}"
LYRICS_PROVIDER="${LYRICS_PROVIDER:-local}"
BUCKET="gs://${PROJECT}-ams-deploy"
SOURCE_URI="${BUCKET}/source.tar.gz"
g() { gcloud --project "$PROJECT" --quiet "$@"; }
cd "$(git rev-parse --show-toplevel)"

echo "-> Enabling APIs"
g services enable compute.googleapis.com storage.googleapis.com

echo "-> Uploading source bundle ($(git rev-parse --short HEAD))"
g storage buckets describe "$BUCKET" >/dev/null 2>&1 \
  || g storage buckets create "$BUCKET" --location="$REGION" --uniform-bucket-level-access
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
git archive --format=tar.gz -o "$tmp/source.tar.gz" HEAD
g storage cp "$tmp/source.tar.gz" "$SOURCE_URI"

echo "-> Static IP and firewall"
g compute addresses describe "$VM-ip" --region "$REGION" >/dev/null 2>&1 \
  || g compute addresses create "$VM-ip" --region "$REGION"
IP="$(g compute addresses describe "$VM-ip" --region "$REGION" --format='value(address)')"
DOMAIN="${APP_DOMAIN:-${IP//./-}.sslip.io}"
g compute firewall-rules describe ams-allow-web >/dev/null 2>&1 \
  || g compute firewall-rules create ams-allow-web --allow tcp:80,tcp:443,udp:443 \
       --target-tags ams-web --source-ranges 0.0.0.0/0

META="app-domain=${DOMAIN},source-uri=${SOURCE_URI},lyrics-provider=${LYRICS_PROVIDER}"
if g compute instances describe "$VM" --zone "$ZONE" >/dev/null 2>&1; then
  echo "-> Updating $VM (restarts it; about 2-5 minutes of downtime)"
  g compute instances add-metadata "$VM" --zone "$ZONE" --metadata "$META" \
    --metadata-from-file startup-script=deploy/gcp/startup.sh
  g compute instances reset "$VM" --zone "$ZONE"
else
  echo "-> Creating $VM ($MACHINE_TYPE)"
  g compute instances create "$VM" --zone "$ZONE" --machine-type "$MACHINE_TYPE" \
    --image-family debian-12 --image-project debian-cloud \
    --boot-disk-size 40GB --boot-disk-type pd-balanced \
    --address "$IP" --tags ams-web \
    --scopes storage-ro,logging-write,monitoring-write \
    --metadata "$META" --metadata-from-file startup-script=deploy/gcp/startup.sh
fi

echo
echo "Done. The first boot builds the app (about 10-15 minutes); later updates are faster."
echo "App:  https://${DOMAIN}"
echo "Logs: gcloud compute instances get-serial-port-output $VM --zone $ZONE --project $PROJECT"
