# Changelog

Every release of grav-db, newest first. Each is a `vX.Y.Z` tag with a GitHub
release carrying its section; the `grav` line in `grav.toml` says which
compiler versions it builds with.

## Unreleased

## 0.3.0 (2026-12-11)

### Requirements

- Needs grav 1.17.0 or later (for `Context` and tracing).

### Deadlines and cancellation

- `Pool.acquire(ctx)` and `Pool.with(ctx, body)`: waiting for a connection ends
  when the context does, and `with` checks the context before every statement
  `body` runs, throwing its `CancelledError` or `TimeoutError` instead of
  running the statement. A transaction left open is rolled back when the
  connection comes back, as before.
- `Connection.within(ctx, body)`: the same check on a connection of your own.

### Tracing

- Inside a span of `Tracer.global()`, statements are OpenTelemetry client spans
  (`SELECT mysql`, `INSERT sqlite`) with `db.system.name`, `db.operation.name`,
  `db.query.text` (never the arguments), rows returned, and the batch size of
  `executeMany`; failures carry the database's error code.
- `Connection.operation(sql)`: a statement's first word, upper-cased.

## 0.2.2 (2026-12-10)

- A transaction the database ended itself (a MySQL deadlock, 1213; a lost
  connection, 2006/2013; on SQLite, anything that rolled it back) reaches the
  caller as that error. Inside nested transactions the rollback to a savepoint
  used to fail first, with "SAVEPOINT grav_sp1 does not exist", and that error
  replaced the deadlock, so a retry on deadlocks never saw one. The enclosing
  levels' rollbacks then send nothing, and a commit after the error was caught
  throws, saying the transaction was rolled back, instead of reporting success.

## 0.2.1 (2026-11-27)

### Fixes

- A MySQL, MariaDB or PostgreSQL connection the server dropped while it sat idle (MySQL's
  `wait_timeout`, 8 hours by default; a restart; a proxy's or firewall's idle limit;
  PostgreSQL's `idle_session_timeout`) reconnects on its next use instead of failing every
  query with "server has gone away". After `checkIdleMs` (30 s) without use, the next query
  pings the server first; a connection in a transaction never reconnects (the transaction
  would be lost without a word), and statements made before keep working (PostgreSQL ones
  are prepared again). `reconnects` counts how often it happened.

## 0.2.0 (2026-11-20)

### Requirements

- Needs grav 1.9.0 or later, and uses the 0.2.0 releases of the packages it
  depends on.

## 0.1.1 (2026-11-19)

### Performance

- `quote()` skips escaping a name that holds no quote character (nearly all).

## 0.1.0 (2026-11-19)

The first tagged release. Needs grav 1.7.0 or newer.

Databases for [Grav](https://github.com/venomous-maker/grav): connections, prepared statements with `?` placeholders, results, transactions with savepoints, batched inserts, and a connection pool for threads. The drivers are **SQLite**, **MySQL/MariaDB** and **PostgreSQL**, behind the same API, so code written against one moves to the others. It is the base for an ORM: rows fill objects through Grav's reflection (`reflect(User).fields()`).
