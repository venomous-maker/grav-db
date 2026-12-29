# Changelog

Every release of grav-db, newest first. Each is a `vX.Y.Z` tag with a GitHub
release carrying its section; the `grav` line in `grav.toml` says which
compiler versions it builds with.

## Unreleased

## 0.6.0 (2026-12-29)

### Added

- `insertMany(doc, doc...)` on a `MongoCollection`: documents one after the other, besides a list.

### Changed

- Floats with many digits (`1.0 / 3.0`) go to MySQL and PostgreSQL about twice as fast, and
  documents with floats become JSON 4 times as fast: their text is the standard library's now.
  It is the same text for every value.
- MySQL: the client library is started as part of loading it (`GravDynTable.start`). If it will
  not start, the error names the library.
- Needs grav 1.25.0 or later.

## 0.5.0 (2026-12-29)

- **MongoDB** (3.6 and later), with no client library: `MongoClient.open("mongodb://...")`,
  databases, collections, cursors, aggregation, indexes and `runCommand`; SCRAM-SHA-256 and
  SCRAM-SHA-1, TLS, write concerns and read preferences, and a client that threads share.
  What the server refuses is a `MongoError` (a `DbError`), with `isDuplicateKey()`.
- **MongoDB sessions and transactions:** `client.startSession()`, `session.withTransaction(fn)`,
  `startTransaction`, `commitTransaction` and `abortTransaction`; every operation takes a `session:`. A
  transaction that met another, or a new primary, is run again, and a commit whose answer was
  lost is asked for again.
- **MongoDB replica sets:** the members are found from any one of them, writes follow the
  primary, and reads go where the read preference says. Writes of one statement and reads are
  tried a second time after a connection fails or the primary changes, writes in a way that never makes them twice
  (`retryWrites` and `retryReads`, on unless the URI says otherwise).
- **MongoDB change streams:** `watch()` on a collection, a database or the client gives a
  `MongoChangeStream`, which goes on by itself after a lost connection or a new primary, and from a
  `resumeToken()` after the program was stopped.
- **MongoDB sign-in** with a client certificate (`MONGODB-X509`), AWS credentials (`MONGODB-AWS`), an
  access token (`MONGODB-OIDC`) and LDAP passwords (`PLAIN`), besides SCRAM; TLS client certificates
  (`tlsCertificateKeyFile`, with an encrypted key too).
- **MongoDB load balancers** (`loadBalanced=true`): one address with several `mongos` behind it. Cursors and
  transactions keep the connection they began on, and a connection that fails takes only those to its own
  `mongos` along.
- **MongoDB explicit encryption:** `ClientEncryption` encrypts and decrypts single values with a local master key
  (`createDataKey`, `encrypt`, `decrypt`, `rewrapManyDataKey`), through the system's `libmongocrypt`, which is
  needed for this only.
- **MongoDB Kerberos sign-in** (`authMechanism=GSSAPI`) through the system's `libgssapi_krb5`, with `SERVICE_NAME`,
  `SERVICE_HOST`, `SERVICE_REALM` and `CANONICALIZE_HOST_NAME`. Tested without a real KDC or MongoDB Enterprise.
- Signing in to MongoDB with SCRAM takes about a sixth of the time: the key is derived by OpenSSL (`Crypto.pbkdf2`).
- **MongoDB compression** with zstd, snappy and zlib (`compressors` in the URI; off without it).
- **`mongodb+srv://`** URIs, through the std library's `DnsResolver`.
- **MongoDB:** `bulkWrite`, `findOneAndUpdate`, `findOneAndReplace` and `findOneAndDelete`;
  `within(ctx)` for deadlines and cancelling; commands are client spans when tracing.
- **BSON** and Extended JSON v2: `BsonDocument` (which keeps its fields' order), `bson(...)` or `BsonDocument.of(...)`,
  `doc.add(...)`, `Bson.array(...)`, `Bson.encode`, `decode` and `parse`, `ObjectId`, `Decimal128` and the other types.
- **Arguments one after the other:** `db.query(sql, 18, "Ada")` beside `db.query(sql, [18, "Ada"])`, for `query`,
  `queryOne`, `queryValue`, `execute`, `insert` and `each(sql, f, args...)`, and for a statement's `run`, `query`,
  `queryOne` and `each(f, args...)`. `db.query(sql, null)`, which crashed, passes one NULL.
  `ClientEncryption.createDataKey("name", "another")` takes names that way.
  Two calls change: an `Array<int>` (or any but `Array<any>`) as the arguments, which did not compile, is now a
  `DbError` when it runs, and a list chosen in place, `query(sql, c ? [1] : [2])`, has to be an `Array<any>`
  variable first.
- **Without a client library** the error says why it could not be loaded (`libpq.so.5: cannot open shared object
  file: ...`, or the function it lacks). The five libraries are loaded through the standard library's `DynLib`.
- **Fixed:** `BsonDocument.setAll` and `add` copy fields as they are. They decoded and encoded each, so
  `doc.add("n", new BsonLong(5))` stored an int32, and a symbol became a string.
- **Fixed:** a float in a SQLite column declared DECIMAL or NUMERIC that no `Decimal` can hold (`1e300`) ended the
  query with a `ValueError`; it comes out as a float.
- `ClientEncryption.DETERMINISTIC` and `RANDOM` are constants (they could be assigned).
- **Faster:** fewer instructions in the client for building BSON (26% for a small document, 76% for an array of 1,000
  numbers), checking it (21%) and `getInt`, `getFloat` and the like (24%); for `executeMany` in MySQL and PostgreSQL
  (38% and 42%); and for floats in SQLite's DECIMAL columns (23%). Against a local MongoDB, `insertMany` took 15%
  and reading a collection 31% less time.
- It needs Grav 1.24.0-beta.8 (it was 1.17.0).

## 0.4.1 (2026-12-18)

- `withSession(change, body, undo)`: a session change that is put back (a lock, foreign
  key checks off) does not stop the connection from reconnecting afterwards, as it did
  in 0.4.0; while `body` runs the connection is not replaced.
- PostgreSQL: `SET LOCAL`, `SET CONSTRAINTS` and `set_config(..., true)`, which end with
  the transaction, do not count as changes to the session.

## 0.4.0 (2026-12-18)

### Security and correctness

Issues #1 to #7, reported by @Steiner-254.

- **`insert`** returns the id of the row it inserted, or 0 when it inserted none (`INSERT
  OR IGNORE`, `ON CONFLICT DO NOTHING`, an upsert that updated): in SQLite it returned an
  earlier row's, which could be another user's. In SQLite it also reads a `RETURNING`
  clause, as in PostgreSQL. (#1)
- **PostgreSQL:** `commit()` throws when a statement in the transaction failed and was
  caught: the server rolls such a transaction back, and this reported success. A
  savepoint (`transaction` inside another) loses only its own changes. (#2)
- **A `COMMIT` that fails** (SQLite's "database is locked") rolls the transaction back, so
  a pool does not lend the connection on with it open. `Pool.release` asks the database
  itself, and so also ends a transaction begun with `exec("BEGIN")`. (#3)
- **Breaking: reconnecting** in place no longer drops what SQL had set on the session
  (`SET ROLE`, a read-only mode, a temporary table) without a word: the next use throws,
  unless `onConnect` is set, which sets the new session up. A pool replaces the
  connection with one from its factory. (#4)
- **PostgreSQL `executeMany`** checks each row's number of arguments; rows of unequal
  width could move values into the next row's columns. (#5)
- **After the database has ended a transaction on its own** (a deadlock), the statements
  that follow in it throw that error instead of running on their own, each saved at
  once. (#6)
- **MySQL and MariaDB:** error 1020 (a row changed since the snapshot), which ends the
  transaction in MariaDB 11.6.2 and later, is seen as doing so; for lock wait timeouts
  and the like the server is asked. (#7)

### Connections

- `onConnect` (MySQL, PostgreSQL), `transactionOpen()`, `abandon()` and `usable()`.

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
