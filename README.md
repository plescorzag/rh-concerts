# Ticketing OCP RH demo

Full OpenShift demo application using Red Hat images and OpenShift-native build resources.

This package avoids Docker CLI and Dockerfiles. It uses:

- `BuildConfig` with Source-to-Image strategy
- `ImageStream`
- `Deployment`
- `Service`
- `Route`
- `Secret`
- `PVC`
- `NetworkPolicy`

Images:

- Application builder: `registry.redhat.io/ubi9/python-311`
- PostgreSQL: `registry.redhat.io/rhel9/postgresql-15`
- Network tools sidecar: `registry.redhat.io/rhel9/support-tools`

## Deploy

```bash
./deploy.sh deploy mytickets
```

## Delete

```bash
./deploy.sh delete mytickets
```

## Why this version fixes the Docker issue

The build is performed by OpenShift BuildConfig using S2I. The script calls:

```bash
oc start-build ticketing-frontend --from-dir=frontend --follow
oc start-build ticketing-backend --from-dir=backend --follow
```

There are no `docker build`, `podman build`, or Dockerfile dependencies.
