# Ticketing NetObserv bundle

Apply app-scoped NetObserv resources for the Ticketing OCP demo.

## Deploy

```bash
chmod +x netobserv-ticketing.sh
./netobserv-ticketing.sh deploy mytickets
```

Assumptions:

- App namespace: `mytickets`
- DB namespace: `mytickets-db`
- NetObserv namespace: `netobserv`

Override NetObserv namespace:

```bash
./netobserv-ticketing.sh deploy mytickets openshift-netobserv
```

## Delete

```bash
./netobserv-ticketing.sh delete mytickets
```

## Skip FlowCollector patch

```bash
PATCH_FLOWCOLLECTOR=false ./netobserv-ticketing.sh deploy mytickets
```

## Resources created

- `FlowCollectorSlice/ticketing-app-slice`
- `FlowCollectorSlice/ticketing-db-slice`
- `FlowMetric/ticketing-dns-failures`
- `FlowMetric/ticketing-packet-drops`
- `FlowMetric/ticketing-db-rtt`
