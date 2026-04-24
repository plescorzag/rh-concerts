# Ticketing OCP RH demo walkthrough

## Deploy

```bash
./deploy.sh deploy mytickets
```

The script creates:

- `mytickets`: frontend and backend namespace
- `mytickets-db`: PostgreSQL namespace
- OpenShift S2I `BuildConfig` objects, using `registry.redhat.io/ubi9/python-311`
- runtime images published to OpenShift `ImageStream` objects
- PostgreSQL using `registry.redhat.io/rhel9/postgresql-15`
- default-deny `NetworkPolicy` resources with only required traffic allowed

No Docker CLI is used.

## Demo buttons

Open the Route printed by the deploy script.

Use these buttons:

1. **Buy tickets**: writes a ticket sale through frontend → backend → DB.
2. **Slow request**: same path, but backend waits before DB insert.
3. **Test backend health from frontend**: validates frontend → backend service path.
4. **Test DB DNS from backend**: validates backend DNS lookup for PostgreSQL service.
5. **Test DB TCP from backend**: validates backend → DB TCP/5432.
6. **Test backend API + DB write**: validates backend can query the DB.
7. **Trigger DNS failure**: intentionally resolves a fake name for DNS failure flow/metric demo.
8. **Frontend direct DB TCP, expected blocked**: shows frontend cannot bypass backend to reach DB directly with default NetworkPolicy.
9. **Show network targets**: displays useful service names and manual debug command.

## Manual network tools

The frontend and backend deployments include a Red Hat `rhel9/support-tools` sidecar. It shares the same pod network namespace, so it is useful for checking connectivity from the app replica.

Frontend pod network namespace:

```bash
oc -n mytickets rsh -c nettools deploy/ticketing-frontend
```

Backend pod network namespace:

```bash
oc -n mytickets rsh -c nettools deploy/ticketing-backend
```

Example checks:

```bash
curl -s http://ticketing-backend:8080/api/health
getent hosts ticketing-postgres.mytickets-db.svc.cluster.local
nc -vz ticketing-postgres.mytickets-db.svc.cluster.local 5432
ip route
ss -tanp
```

## Simulate traffic

```bash
ROUTE="http://$(oc -n mytickets get route ticketing-frontend -o jsonpath='{.spec.host}')"
python3 simulate_activity.py "$ROUTE" --requests 300 --concurrency 20 --slow-ratio 0.25 --test-ratio 0.15 --timeout 45
```

## Delete

```bash
./deploy.sh delete mytickets
```
