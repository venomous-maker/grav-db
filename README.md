# grav-db

Databases for [Grav](https://github.com/venomous-maker/grav): connections,
prepared statements with `?` placeholders, results, transactions with
savepoints, batched inserts, and a connection pool for threads. The drivers
are **SQLite**, **MySQL/MariaDB** and **PostgreSQL**, behind the same API, so
code written against one moves to the others. It is the base for an ORM: rows fill
objects through Grav's reflection (`reflect(User).fields()`). **MongoDB** has an API
of its own, for documents rather than rows: see [MongoDB](#mongodb).

## Install

grav-db needs Grav 1.24.0-beta.8 or later (for variadic methods, `DynLib` and
`Crypto.pbkdf2`).

From GitHub:

```bash
grav add github.com/venomous-maker/grav-db          # the newest tag, or the default branch
grav add github.com/venomous-maker/grav-db@v1.0.0   # a given tag
```

From a checkout on your machine (used as it is, so edits show at once):

```bash
grav add ../grav-db
```

which writes `grav-db = { path = "../grav-db" }` to your `grav.toml`. Then:

```typescript
import "std"
import "grav-db"

fn main() {
    let db = Sqlite.open("app.db")
    db.exec("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, age INTEGER)")
    let id = db.insert("INSERT INTO users (email, age) VALUES (?, ?)", "ada@example.com", 36)
    for (row in db.query("SELECT email, age FROM users WHERE age > ?", 18)) {
        print(row.getString("email") + " " + "${row.getInt("age")}")
    }
    db.transaction(fn() { db.execute("UPDATE users SET age = age + 1 WHERE id = ?", id) })
}
```

For a server, open a URL instead; the rest is the same:

```typescript
let my = MySql.open("mysql://app:secret@localhost/shop")
let pg = Postgres.open("postgresql://app:secret@localhost/shop")
```

SQLite needs the system's `libsqlite3`, MySQL a client library (`libmariadb`,
as in Debian's `libmariadb3`, or `libmysqlclient`) and PostgreSQL `libpq`
(`libpq5`). Each is loaded when the first connection is made;
`Sqlite.available()`, `MySql.available()` and `Postgres.available()` say
whether it could be, and opening one that could not is a `StateError` with the
system's reason. MongoDB needs no library: grav-db speaks its protocol itself. (Two of its extras
do: [explicit encryption](#explicit-encryption) `libmongocrypt`, and [Kerberos](#kerberos) `libgssapi_krb5`.)

## The API

**Opening.** `Sqlite.open(path)` (created if missing; `":memory:"` for a
private in-memory database), `Sqlite.openReadOnly(path)`, `Sqlite.version()`.
A connection waits up to 5 s for another connection's lock before failing
(`setBusyTimeout(ms)`); for several writers on one file, use WAL mode
(`PRAGMA journal_mode=WAL`) and a `Pool`.

**Connecting to MySQL or MariaDB.** `MySql.open(url)` takes
`mysql://user:password@host:port/database` (`mariadb://` too; the port is 3306
unless given), with `?socket=/run/mysqld/mysqld.sock` and `?timeout=seconds`.
Escape any of `:@/?#` in the password as `%XX`. `localhost` means the local
Unix socket. `MySql.connect(options)` takes a `MySqlOptions` (`host`, `port`,
`user`, `password`, `database`, `socket`, `connectTimeout`) instead. A
connection talks utf8mb4, has `ping()`, `serverVersion()` and `changes()`, and
refuses `LOAD DATA LOCAL`.

**Connecting to PostgreSQL.** `Postgres.open(url)` takes
`postgresql://user:password@host:5432/database` (`postgres://` too), with
libpq's options in the query (`?sslmode=require`, `?connect_timeout=5`), or
libpq's `host=... dbname=...` form. It waits 10 s at most for the server unless
told otherwise, and talks UTF-8. A connection has `ping()`, `serverVersion()`
and `changes()`; the server's NOTICEs are not printed.

**Arguments** go one after the other or in a list, one per `?`:
`query(sql, 18, "Ada")` or `query(sql, [18, "Ada"])`. An `Array<any>` is always
the list, also a variable; an array of another type, such as an
`Array<int>`, would be one argument, and SQL takes no arrays (`DbError`).
They are numbers, bools, strings, `Bytes`,
`DateTime`s, `Decimal`s, `JsonValue`s, `null` and `T?` values (an enum goes in
as its number; a `DateTime` as its local time, `2024-02-28 09:30:15.250000`,
with its zone for PostgreSQL so a `timestamptz` gets the exact moment; a
`Decimal` as its digits, so it compares exactly; a `JsonValue` as its JSON
text). The count must match
the placeholders (`DbError` otherwise). PostgreSQL also takes `$1`, `$2`, ...
written out (not mixed with `?`), and `??` for a literal `?` (jsonb's `?|`);
it sends the arguments apart from the SQL, untyped so the server infers each
from where it goes (`Bytes` as bytea), so `SELECT ?` gives text back: write
`?::int8` when there is nothing to infer from.

**Reading.**

| Call | Gives |
|------|-------|
| `query(sql, args...)` | a `ResultSet` of every row (`for (row in ...)`, `size()`, `get(i)`, `first()`) |
| `queryOne(sql, args...)` | the first row or `null` (reads no further) |
| `queryValue(sql, args...)` | the first column of the first row, or `null` |
| `each(sql, fn(row), args...)`, `each(sql, [args], fn(row))` | each row as it is read, nothing kept (for big results) |

A `Row` gives `get(name)` (an `any`; `null` for SQL NULL), `at(i)`,
`isNull(name)`, `getString`, `getInt` (a `long`), `getFloat`, `getBool`,
`getBytes`, `getDateTime`, `getDecimal`, `getJson`, `has(name)`, `columns()`
and `toMap()`. A column that is not there is a `ValueError`.

**Dates and times** come out as Grav's `DateTime`, to the microsecond: MySQL's
DATE, DATETIME and TIMESTAMP, PostgreSQL's date, timestamp and timestamptz,
and SQLite's text in a column declared DATE, DATETIME or TIMESTAMP. A date is
its local midnight, a time without a zone is local time, and a timestamptz is
the exact moment whatever the session's zone. What a `DateTime` cannot hold
stays a string: MySQL's `0000-00-00`, PostgreSQL's `infinity` and BC dates, and
times of day (TIME) and intervals, which are not moments. `getDateTime(name)`
also parses a date held as text (`"2024-02-28 09:30"`).

**Exact decimals** come out as Grav's `Decimal` (up to 38 digits, keeping the
column's scale: `19.90` stays `19.90`): MySQL's DECIMAL, PostgreSQL's numeric,
and what SQLite holds in a column declared DECIMAL or NUMERIC. A number a
`Decimal` cannot hold (PostgreSQL's NaN, or more than 38 digits) stays a
string (in SQLite, a float stays a float). `getDecimal(name)` also converts whole numbers, floats and numeric
text; `getFloat` gives the nearest float, and `getInt` the value when it is a
whole number (a `ValueError` for `19.99`).

**JSON** comes out parsed, as a `JsonValue`: PostgreSQL's json and jsonb,
MySQL's JSON, MariaDB's JSON (a LONGTEXT the server marks as JSON), and what
SQLite holds in a column declared JSON. `getJson(name)` also parses text.

SQLite values come out as `long` (INTEGER), `float` (REAL), `string` (TEXT),
`Bytes` (BLOB), `DateTime`, `Decimal` and `JsonValue` (by the column's declared
type, see above) and `null`. MySQL values come out as `long` (the integer
types, YEAR and BIT; a `BIGINT UNSIGNED` above the `long` range as a `ulong`),
`float` (FLOAT, DOUBLE), `Bytes` (BINARY, VARBINARY and the BLOBs),
`DateTime`, `Decimal` (DECIMAL), `JsonValue` (JSON), `null`, and `string` for
the rest (text, TIME, ENUM, SET). PostgreSQL values come out as `long`
(smallint, integer, bigint, oid), `float` (real, double precision, including
NaN and infinities), `bool` (boolean), `Bytes` (bytea), `DateTime`, `Decimal`
(numeric), `JsonValue` (json, jsonb), `null`, and `string` for the rest (text,
time, interval, uuid, arrays in their text form).

**Into objects.** Grav's reflection fills a model from a row:
`reflect(User).create()` makes one and `field.set(user, row.get(col))` stores
each value, converting where it fits (a DECIMAL's `"42"` into an `int`, MySQL's
`1` into a `bool`), so a column's type need not match the field's exactly. Inside
a generic `Repository<T>`, `reflect(T)` is the model class.

**Writing.** `execute(sql, args...)` returns the rows changed, `insert(sql, args...)`
the new row's id (0 when it inserted none, as with `ON CONFLICT DO NOTHING`), `exec(sql)` runs a script of statements without arguments.
With a `RETURNING` clause (`... RETURNING id`; SQLite and PostgreSQL) `insert`
returns the first column of the first row: use one for an upsert that may update
a row. PostgreSQL has no last insert id: without the clause it is `lastval()` (the last value this session took from a sequence: a
SERIAL or IDENTITY column).

**Many rows.** `executeMany(sql, rows)` runs `sql` once for each list of
arguments in `rows`, all in one transaction (a savepoint inside one), so
either every row goes in or none does; it returns the rows changed. MySQL
sends an INSERT whose `?`s are in the one tuple after VALUES as multi-row
INSERTs of up to 512 KiB each; PostgreSQL pipelines the runs, 256 to a round
trip; SQLite runs its prepared statement in a loop.

**Prepared statements.** `prepare(sql)` parses once; `run(args...)`,
`query(args...)`, `queryOne(args...)` and `each(f, args...)` reuse it (each takes a list too); `close()` frees
it. Connections also keep the statements they run prepared, so repeating the
same SQL through `query` or `execute` costs no parsing (a call with the very
same string, such as a literal, finds its statement without hashing the SQL).
A PostgreSQL statement is prepared on the server when it first runs, and
deallocated there when it is closed or drops out of the cache. A MySQL statement finds
its `?`s once (not those in quotes, backticks or comments) and writes each
run's arguments into the SQL as escaped literals: strings through the server's
own escaping for the connection's character set, `Bytes` as hex. A query is
one round trip, and the server keeps nothing between runs. MySQL and
PostgreSQL read a query's rows whole before `each()` hands them out, so
another query can run inside it.

**Transactions.** `transaction(fn)` commits when the function returns and rolls
back when it throws (the exception goes on). A transaction inside another is a
savepoint: only its own changes are undone. `begin()`, `commit()`,
`rollback()` and `inTransaction()` do it by hand. A transaction that cannot be
saved throws, even when the error that spoiled it was caught: in PostgreSQL after
any failed statement (put one that may fail in a `transaction` of its own), and
anywhere once the database has rolled it back itself (a deadlock), when its
further statements throw that error too. A `COMMIT` that fails rolls back.

**Reconnecting.** A MySQL or PostgreSQL connection idle for `checkIdleMs` checks
that the server is still there, and connects again if not. When SQL has changed
its session (`SET ROLE`, a read-only mode, a temporary table), the new one would
lack that, so its next use throws a `DbError` instead, unless `onConnect` says how
to set it up: `db.onConnect = fn(c: Connection) { c.exec("SET ROLE app") }`. For a
change that you put back, `db.withSession(change, body, undo)` keeps the connection
for as long as `body` runs, and lets it reconnect afterwards. A pool makes a new
connection with its factory. Changes made inside a function or a
procedure are not noticed.

**Errors** are `DbError`s with the database's message, its `code` (SQLite's
extended code: 2067 for UNIQUE, 787 for a foreign key, 5 for "database is
locked"; MySQL's error number: 1062 for a duplicate key, 1452 for a foreign
key, 1213 for a deadlock, 2002 and 2003 for a server it cannot reach; 0 from
PostgreSQL), its SQLSTATE in `state` when the database gives one ("23505" for
a unique violation in PostgreSQL, "23000" in MySQL; "" from SQLite) and the
`sql`. Using a closed connection is a `StateError`.

**Threads.** A connection is for one thread at a time. `new Pool(max, factory)`
lends connections: `pool.with(fn(c) { ... })` takes one (opening it if none is
free, waiting while `max` are out) and gives it back afterwards, rolling back a
transaction left open, also one begun in SQL. `acquire()` / `release(c)` do the same by hand.

**Deadlines and cancellation.** A `Context` (grav 1.17's `std/concurrency`)
says when work should stop. `pool.with(ctx, fn(c) { ... })` waits for a
connection no longer than the context allows, then checks it before every
statement the function runs: once it has ended, the next statement throws its
error (`CancelledError`, or `TimeoutError("deadline exceeded")`) instead of
running, and the transaction left open is rolled back when the connection goes
back to the pool. `c.within(ctx, fn(c) { ... })` does the same on a connection
of your own. A statement already running is not cut short: the MySQL and
PostgreSQL client libraries wait for their answers themselves.

```grav
// an HTTP handler: stop when the client's request has ended
pool.with(req.context(), fn(c: Connection) {
    for (id in ids) { c.execute("UPDATE orders SET seen = 1 WHERE id = ?", id) }
})
```

**Tracing.** Inside a span of `Tracer.global()` (grav 1.17's `std/sys/trace`),
each statement run through `query`, `queryOne`, `queryValue`, `execute`,
`insert`, `each` and `executeMany` is a client span named by its first word and
driver (`SELECT postgres`), with `db.system.name`, `db.operation.name`,
`db.query.text` (the SQL as written: arguments are never recorded), the rows a
query returned, and the batch size of `executeMany`. A statement that fails marks
its span failed, with the database's error code. Untraced statements cost about
3 ns more than before.

## MongoDB

```typescript
let client = MongoClient.open("mongodb://app:secret@localhost/shop?authSource=admin")
let users = client.database("shop").collection("users")
let id = users.insertOne(bson("email", "ada@example.com", "age", 36))
for (u in users.find(bson("age", bson("$gt", 18)), sort: bson("age", -1), limit: 10)) {
    print(u.getString("email") + " " + "${u.getInt("age")}")
}
users.updateOne(bson("_id", id), bson("$inc", bson("age", 1)))
```

It works with MongoDB 3.6 and later, and is tested against 8.0. A whole program is in
[`examples/mongo.grav`](examples/mongo.grav).

**Connecting.** `MongoClient.open(uri)` takes
`mongodb://user:password@host1:27017,host2/database?option=value&...` (or
[`mongodb+srv://`](#mongodbsrv)) and uses the first host that answers; when that is a member of a
[replica set](#replica-sets), the others are found through it. Escape any of `:/?#[]@%` in the user and password as `%XX`; an IPv6
address goes in brackets, and a Unix socket is its path escaped (`%2Ftmp%2Fmongodb-27017.sock`).
The options it knows are `authSource`, `authMechanism` and
`authMechanismProperties` ([below](#signing-in)), `tls`, `tlsCAFile`, `tlsCertificateKeyFile`,
`tlsCertificateKeyFilePassword`, `tlsInsecure`, `tlsAllowInvalidCertificates`, `compressors`,
`zlibCompressionLevel` ([below](#compression)), `connectTimeoutMS` (10 s unless given), `socketTimeoutMS`,
`maxPoolSize` (100), `waitQueueTimeoutMS`, `w`, `wtimeoutMS`, `journal`, `readPreference`,
`readPreferenceTags`, `maxStalenessSeconds`, `readConcernLevel`, `replicaSet`,
`directConnection`, `serverSelectionTimeoutMS` (30 s), `heartbeatFrequencyMS` (10 s),
`localThresholdMS` (15), `loadBalanced` ([below](#load-balancers)), `retryWrites`, `retryReads` (both on), `srvServiceName`, `srvMaxHosts` and
`appName`. `MongoClient.connect(options)` takes a `MongoOptions`
instead; its `ignored` lists the options of a URI that did nothing.

**Documents.** `bson("name", value, ...)` makes a `BsonDocument`, `bsonArray(...)` an array for
one; `BsonDocument.of(...)` and `Bson.array(...)` are the same as methods, and `doc.add("name", value, ...)`
sets several fields of a document that is there. A document keeps the order of its fields and is a value: putting it in another copies it.
It has `get(name)` or `doc[name]` (an `any`), `path("address.city")`, `getString`, `getInt` (a
`long`), `getFloat`, `getBool`, `getBytes`, `getDateTime`, `getDecimal`, `getObjectId`,
`getDocument`, `getArray`, `typeOf`, `has`, `isNull`, `set`, `remove`, `keys` and `toMap`, and
`for ((name, value) in doc)` walks it.

| BSON | In Grav |
|------|---------|
| double, string, bool, null | `float`, `string`, `bool`, `null` |
| int32, int64 | `long` (goes in as an int32 when it fits; `setLong` or `BsonLong` for an int64) |
| document, array | `BsonDocument`, `Array<any>` (a `HashMap` or `JsonValue` goes in too) |
| UTC datetime | `DateTime` (to the millisecond) |
| ObjectId | `ObjectId` (`new ObjectId()`, `ObjectId.parse(hex)`, `timestamp()`) |
| binary | `Bytes`; `BsonBinary` for a subtype other than 0 (`BsonBinary.uuid(text)`) |
| decimal128 | `Decimal128`, exact (`toDecimal()`; a `Decimal` goes in) |
| regex, timestamp, JavaScript | `BsonRegex`, `BsonTimestamp`, `BsonCode` |
| min key, max key | `BsonMinKey`, `BsonMaxKey` |

`Bson.encode(doc)` and `Bson.decode(bytes)` go to and from BSON, `Bson.parse(text)`,
`doc.toText(canonical)` and `doc.toJson(canonical)` to and from Extended JSON v2 (relaxed unless
canonical, which keeps every type). Decoding checks everything (lengths, UTF-8, nesting to 200)
and throws a `ValueError` for what is wrong; so it does for a string with a NUL inside, which
BSON allows and Grav's strings cannot hold.

**A collection** has:

| Call | Gives |
|------|-------|
| `insertOne(doc)` | its `_id` (a new `ObjectId` unless it has one) |
| `insertMany(docs, ordered: true)` | their `_id`s; in as few messages as the server allows |
| `find(filter, projection:, sort:, skip:, limit:, batchSize:, maxTimeMs:)` | a `MongoCursor` |
| `findOne(filter, ...)`, `findById(id)` | a document or `null` |
| `updateOne`, `updateMany(filter, change, upsert: false)` | `matched`, `modified`, `upsertedId` |
| `replaceOne(filter, doc, upsert: false)` | the same |
| `deleteOne(filter)`, `deleteMany(filter)` | how many it deleted |
| `bulkWrite(writes, ordered: true)` | a `MongoBulkResult`: see [bulkWrite](#bulkwrite) |
| `findOneAndUpdate`, `findOneAndReplace(filter, change, returnNew: false)`, `findOneAndDelete(filter)` | the document, or `null`: see [below](#finding-and-changing-at-once) |
| `countDocuments(filter)`, `estimatedCount()` | a count |
| `distinct(field, filter)` | an `Array<any>` |
| `aggregate(stages, batchSize:)` | a `MongoCursor` |
| `watch(stages, options:, maxAwaitMs:)` | a `MongoChangeStream`: see [change streams](#change-streams) |
| `createIndex(keys, unique: false, name:)` | the index's name |
| `listIndexes()`, `drop()` | |
| `dropIndex(which)` | the index by its name, `dropIndex("age_1")`, or by its keys, `dropIndex(bson("age", 1))` |

A filter of `null` is every document. What has no argument here goes in `options`, whose fields
are added to the command as they are: `options: bson("hint", "age_1")`. Every call takes a
`session:`. A database has
`collection(name)`, `createCollection`, `listCollections`, `collectionNames`, `aggregate`, `drop`
and `runCommand(bson("collStats", "users"))` for any command at all (it goes to the primary unless
given a `readPreference:`, and is sent once); a client has `database(name)`, `listDatabases`,
`databaseNames`, `ping`, `serverVersion`, `startSession` and `servers()` (what each server is now).

**A cursor** is walked with `for`, or `hasNext()` and `next()`, `first()`, `toArray()` and
`each(f)`. It holds one batch at a time, asks for the next when it needs it, and is closed on the
server when it is dropped before its end.

**Write concern, read preference, read concern** come from the URI, or for one collection or
database from `withWriteConcern(new WriteConcern("majority", timeoutMs: 500))`,
`withReadPreference(new ReadPreference("secondaryPreferred"))` and `withReadConcern("majority")`.
With `w: 0` nothing is waited for, and counts are -1.

**Errors** are `MongoError`s, which are `DbError`s: the server's message, `code` and `codeName`,
`isDuplicateKey()` for 11000, `writeErrors` (`index`, `code`, `message`, `details` of each write that
failed), `writeConcernError` (the write was made but not confirmed as asked), `inserted` for
an `insertMany` that stopped, and the server's whole answer in `response`. A connection that fails
gives one too (`isNetwork()`; 6, 89, 9001 or 17): the command may have run then. `hasLabel(name)`
tells the labels that the server or the driver gave it.

**Trying again.** A write of one statement (`insertOne`, `insertMany`, `updateOne`, `replaceOne`,
`deleteOne`, `findOneAnd...`, and a `bulkWrite` command without an `updateMany` or `deleteMany`) is sent a second
time when the connection fails or the server stops being the primary. It carries a number by which
the server knows it, so it is never made twice. That needs a replica set or `mongos`: a
server alone cannot do it, and there the error is thrown. Reads are sent a second time everywhere (not the
later batches of a cursor). `retryWrites=false` and `retryReads=false` turn it off.

**Threads** share one client. It has its own pool for each server: each command borrows a
connection, opening one when none is free, and waits when `maxPoolSize` are out. `client.close()`
closes them.

### Signing in

A user and password in the URI sign in with SCRAM (SCRAM-SHA-256 or SCRAM-SHA-1, the better one the
user has). `authMechanism` asks for another way:

| `authMechanism` | Who signs in |
|---|---|
| `SCRAM-SHA-256`, `SCRAM-SHA-1` | the user and password, that way only |
| `MONGODB-X509` | the subject of the [client certificate](#client-certificates); no user or password |
| `MONGODB-AWS` | an AWS access key: the user is its id and the password its secret, and a temporary one's token goes in `authMechanismProperties=AWS_SESSION_TOKEN:...` |
| `MONGODB-OIDC` | whoever the access token names that `MongoOptions.oidcToken` gives |
| `GSSAPI` | a Kerberos principal: see [Kerberos](#kerberos) |
| `PLAIN` | the user and password as they are (LDAP): use it over TLS only |

Without a user, `MONGODB-AWS` takes `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and
`AWS_SESSION_TOKEN` from the environment, or asks `MongoOptions.awsCredentials` for each new
connection. The two functions are set on the options:

```typescript
let o = MongoOptions.parse("mongodb+srv://cluster.example.com/shop?authMechanism=MONGODB-OIDC")
o.oidcToken = fn() -> string { return new File("/var/run/secrets/token").read() }
let client = MongoClient.connect(o)
```

A token is used for all connections until the server refuses it, and then asked for again. Threads
may call either function at the same time.

### Kerberos

```typescript
// after `kinit ada@EXAMPLE.COM`; the @ of the principal is written %40
MongoClient.open("mongodb://ada%40EXAMPLE.COM@db1.example.com/shop?authMechanism=GSSAPI")
```

The user is a principal, whose ticket is taken from the credential cache (`KRB5CCNAME` names another
than the usual one); with a password in the URI, a ticket is asked for with that. When there is none,
the `MongoError` says so in the library's words. MongoDB Enterprise and Atlas have this, the community
server has not. `authMechanismProperties` are `NAME:value`, with commas between them:

| Property | What |
|---|---|
| `SERVICE_NAME` | the server's service, `mongodb` unless given |
| `SERVICE_HOST` | its host's name, when that is not the one connected to |
| `SERVICE_REALM` | its realm, when Kerberos would not find it out |
| `CANONICALIZE_HOST_NAME` | `none` (as it is), `forward` (the CNAME in DNS) or `forwardAndReverse` (the name of its address; `true` is the same) |

Kerberos may look names up by itself too, as `dns_canonicalize_hostname` in `krb5.conf` says. It needs the
system's `libgssapi_krb5` (`libgssapi-krb5-2` in Debian), loaded when the first such client is made; without
it that is a `StateError`, and `MongoKerberos.available()` is false. Its servers are asked by the library itself, which a
`Context` or `connectTimeoutMS` does not cut short. This was tested with the real library and tickets the
tests make themselves, against a fake server: not with a real KDC or MongoDB Enterprise.

### Client certificates

`tlsCertificateKeyFile` is a PEM file with the client's certificate and its private key (and any
certificates between it and its authority); `tlsCertificateKeyFilePassword` opens an encrypted key:

```typescript
MongoClient.open("mongodb://db.example.com/shop?tls=true&tlsCAFile=/etc/ca.pem" +
                 "&tlsCertificateKeyFile=/etc/me.pem&authMechanism=MONGODB-X509")
```

A server may want a certificate without signing in by it: then leave `authMechanism` out. To add one to
a `TlsContext` of your own, call `MongoAuth.showCertificate(ctx, path, password)`.

### Compression

`compressors=zstd,snappy,zlib` compresses messages both ways, with the first of these that the server
has too; without it nothing is compressed. It costs time on both sides, so it is for slow or metered
networks, not for a server next door: there 20,000 `findOne`s took a quarter longer with snappy, and
about 60% to 80% longer with zstd and zlib (one run each). `zlibCompressionLevel` is 0 to 9. snappy is always there;
zstd and zlib need the system's `libzstd` and `libz`, and are passed over without them. Messages that sign in or carry a
user's password are never compressed.

### Change streams

```typescript
for (change in orders.watch([bson("$match", bson("operationType", "insert"))])) {
    print("a new order: " + change.getDocument("fullDocument").toString())
}
```

`watch` tells of every change from now on, to a collection, a database (`database.watch()`) or all of
them (`client.watch()`). It needs a replica set or `mongos`. `hasNext()` and `next()` wait for the next
change; `tryNext()` gives `null` when none comes within `maxAwaitMs` (a second unless given). The stages
pick and shape the changes, but must keep their `_id`. `options:` are those of `$changeStream`:
`bson("fullDocument", "updateLookup")` gives the whole document for updates too.

When the connection fails or another server becomes the primary, the stream goes on by itself after
the last change it gave: none is lost and none comes twice. After five failures in a row it
throws. To go on after the *program* has stopped, keep `resumeToken()` and start from it:

```typescript
let stream = orders.watch(options: bson("startAfter", saved))
while (stream.hasNext()) {
    handle(stream.next())
    save(stream.resumeToken())
}
```

The server can do that for as long as its oplog reaches back. `startAtOperationTime` starts from a
`BsonTimestamp`. A stream ends after an `invalidate` change (its collection was dropped); `close()` it when done
with it before that. `within(ctx)` bounds the waiting. A stream is for one thread at a time.

### Transactions

```typescript
let s = client.startSession()
s.withTransaction(fn() {
    accounts.updateOne(bson("_id", "ada"), bson("$inc", bson("n", -5)), session: s)
    accounts.updateOne(bson("_id", "bob"), bson("$inc", bson("n", 5)), session: s)
})
s.close()
```

`withTransaction` commits when the function returns and aborts when it throws. When the server says
that the failure was only bad luck (`TransientTransactionError`: another transaction was in the way, a
new primary was elected) it runs the function again from the start, and when it is not known whether
the commit was made (`UnknownTransactionCommitResult`) it commits again, for up to 120 s. So the
function should do nothing outside of the transaction that must not happen twice, and every
operation in it needs the `session:`: one without is not a part of the transaction.

`startTransaction()`, `commitTransaction()` and `abortTransaction()` do it by hand; a commit whose
error has the label `UnknownTransactionCommitResult` can be called again safely. A
`MongoTransactionOptions(readConcern: "snapshot", writeConcern: WriteConcern.majority(), maxCommitTimeMs: 5000)`
goes to `startTransaction`, `withTransaction` or, for all of a session's, `startSession(transactions:)`. In a
transaction the concerns are its own, not the collection's, and reads go to the primary.
Transactions need a replica set (one member is enough) or `mongos`; a server alone refuses them.

### Sessions

`client.startSession()` gives a `MongoSession`, for one thread at a time. Besides transactions it makes
operations *causally consistent*: a read in it sees the writes made in it before, also when a
secondary answers. `startSession(causalConsistency: false)` turns that off, and
`other.advanceOperationTime(s.operationTime)` makes another session see what `s` had seen. Close it when
done (one that is dropped is closed too, and its transaction aborted).

### Replica sets

Name any of the members, or several: the client finds the others and follows the set.
Writes go to the primary, wherever that is. Reads go where the read preference says: `primary`,
`primaryPreferred`, `secondary`, `secondaryPreferred` or `nearest`, with tags and `maxStalenessSeconds`, and
turns are taken among the members that are at most `localThresholdMS` slower than the quickest.

When the primary steps down or crashes, operations wait for the new one, `serverSelectionTimeoutMS` at most
(then it is a `MongoError` with code 133), and those that can be are tried again: a
program that writes with `w=majority` through an election loses nothing and sees no error. While the client
is in use its members are asked every `heartbeatFrequencyMS` how they are, by short-lived threads; an
idle client asks nothing.

The members are reached by the names in the set's own configuration. Where those mean nothing (a
tunnel, a container's port), `directConnection=true` stays with the one server that was named.

### Load balancers

```typescript
let client = MongoClient.open("mongodb://lb.example.com/shop?loadBalanced=true")
```

says that the one host named is a TCP load balancer with several `mongos` behind it, each listening for it on its
`loadBalancerPort`. (That port takes only connections that begin with a PROXY protocol header, which the balancer has to
send.) It does not go with several hosts, `replicaSet`, `directConnection=true` or `srvMaxHosts`, and may also be in the
TXT record of a [`mongodb+srv`](#mongodbsrv) name. A server that is not set up for it is refused (code 354).

Any new connection may be to another `mongos`, so the client does not look for servers or watch them, and a cursor or a
transaction keeps the connection that it began on:

- A cursor gives it back when it has no more documents, is closed or is dropped. So does a change stream.
- A transaction gives it back when it is aborted or its connection fails. After a commit the session has it still, as the commit
  may be asked for again, until it is used for something else or closed: `close()` sessions when done.

Those connections count towards `maxPoolSize`: with many cursors open, make it larger. When a thread has waited for
`waitQueueTimeoutMS`, the error says how many are held by cursors and by transactions. When a connection fails, the others to
the same `mongos` are closed too, and those to the others stay.

### mongodb+srv

`mongodb+srv://user:password@cluster.example.com/shop` names a cluster: its servers are in the DNS SRV
records of `_mongodb._tcp.cluster.example.com`, and `authSource`, `replicaSet` and `loadBalanced` may be in its TXT record (the
URI's own go first). TLS is on unless the URI says `tls=false`. A server outside of the name's domain
(`example.com` here) is refused, since whoever can forge DNS could send the client anywhere.
`srvMaxHosts` uses only that many of them, chosen at random, and `srvServiceName` asks for another service.

The system's name servers are asked. For others, set `dns` on a `MongoOptions` before
`MongoClient.connect`: `o.dns = new DnsResolver(["10.0.0.2"])`. DNS is asked once, on connecting: servers that are
added to the records of a sharded cluster later are not noticed.

### bulkWrite

```typescript
let r = users.bulkWrite([
    MongoWrite.insertOne(bson("_id", 1, "n", 1)),
    MongoWrite.updateOne(bson("_id", 2), bson("$inc", bson("n", 1)), upsert: true),
    MongoWrite.deleteMany(bson("old", true)),
])
print("${r.inserted} in, ${r.modified} changed, ${r.deleted} out")
```

There are `insertOne`, `updateOne`, `updateMany`, `replaceOne`, `deleteOne` and `deleteMany`, taking what the
collection's own do. Neighbours of a kind go in one command, split at the server's limits. With
`ordered: false` all of a kind go together, in any order, and a failure does not stop the others. The
result also has `matched`, `upserted`, `insertedIds` and `upsertedIds` (by the write's index). When writes
fail, the `MongoError` has `writeErrors`, with their indexes in the array, and what was done in `bulk`.

### Finding and changing at once

`findOneAndUpdate(filter, change)`, `findOneAndReplace(filter, doc)` and `findOneAndDelete(filter)` give the
document as it was before, or with `returnNew: true` as it is after; `null` when none matched. They
take `sort:` (which of those that match), `projection:` and `upsert:`. Nothing comes between the
finding and the changing, so it is the way to take a job from a queue or a number from a counter:

```typescript
let job = jobs.findOneAndUpdate(bson("state", "new"), bson("$set", bson("state", "taken")), sort: bson("at", 1))
```

### Explicit encryption

Fields can be encrypted before they leave the program, so that the server, its administrators and its backups hold what
they cannot read:

```typescript
let master = new File("/etc/shop/master.key").readBytes()              // 96 bytes: ClientEncryption.generateMasterKey()
let crypt = new ClientEncryption(client, "encryption.__keyVault", master)
let key = crypt.createDataKey("people")                                // once

let ssn = crypt.encrypt("123-45-6789", ClientEncryption.DETERMINISTIC, keyAltName: "people")
people.insertOne(bson("name", "Ada", "ssn", ssn))
let ada = people.findOne(bson("ssn", ssn))
print(crypt.decrypt(ada.get("ssn") as BsonBinary) as string)
```

Values are encrypted with *data keys*. Those are in the *key vault*, a collection, encrypted with the *master
key*, which only the program has: keep it out of the database, and keep a copy, for without it everything
encrypted is lost.

| Call | Gives |
|------|-------|
| `createDataKey(names...)`, `createDataKey([names], material:, provider:)` | the new key's id, a UUID. Its names are its own: the key vault gets a unique index on them |
| `encrypt(value, algorithm, keyId:)` or `(..., keyAltName:)` | a `BsonBinary` of subtype 6, for a document or a filter |
| `decrypt(binary)` | the value, with its type |
| `rewrapManyDataKey(filter, provider:)` | a `MongoBulkResult`: the data keys, encrypted anew with another master key |

`DETERMINISTIC` gives the same bytes for the same value, so a field can be found by it (by equality only), and anyone
can see which documents have the same. `RANDOM` gives others each time. Floats, decimals, bools, documents and
arrays can only be `RANDOM`. A number of another BSON type is another value: `5` goes in as an int32 and is not
found as `new BsonLong(5)`.

To change the master key, give the new one a name, and use that from then on:

```typescript
let named = new HashMap<string, Bytes>()
named.put("2027", fresh)
let both = new ClientEncryption(client, "encryption.__keyVault", old, named)
both.rewrapManyDataKey(provider: "local:2027")
```

A wrong master key, a value that was changed or a key that is not there is a `MongoCryptError` (a `DbError`). Threads may
share a `ClientEncryption`. The format is that of MongoDB's own drivers, which can read these values with the same keys. It needs the system's `libmongocrypt` (`libmongocrypt0` in Debian), loaded when it is
first used; without it, making a `ClientEncryption` is a `StateError`, and `ClientEncryption.available()` is false.

There is no *automatic* encryption, where the driver encrypts by a schema and the program does nothing. For that
it would have to hand every command to `libmongocrypt`, which has it analysed by `crypt_shared` (or a `mongocryptd`
process), a library that comes with MongoDB Enterprise only, and send what comes back. Master keys in AWS, Azure, GCP or KMIP,
and Queryable Encryption, are not there either.

### Deadlines and tracing

`users.within(ctx)` (or a database's) is the collection with its operations bounded by a `Context`: they throw its
`TimeoutError` or `CancelledError` when it ends, whether they were waiting for a connection, a primary or
an answer, and the server is told the time that is left (`maxTimeMS`). `withTransaction(body, ctx: ctx)`
bounds a whole transaction, its retries included. Making a new connection stops at the deadline, but
not at once when it is cancelled. An operation that is cut short closes its connection.

Inside a span of `Tracer.global()` each command is a client span named by it and its collection
(`find users`), with `db.system.name`, `db.namespace`, `db.collection.name`, `db.operation.name`, the server, the
size of a batch and the rows returned. Filters and documents are not recorded; an error's message is, and
for a duplicate key that holds the key's value.

### What it does not do

AWS credentials from an ECS or EC2 machine's own service (give them through `awsCredentials`), snapshot sessions
outside of transactions, automatic client-side encryption and Queryable Encryption ([explicit encryption](#explicit-encryption)
is there), master keys in a cloud's key service, and `proxyHost` and `tlsAllowInvalidHostnames`: a URI that asks for one of
these two is refused.

## Speed and memory

On a 4-core laptop (i5-8350U), against Python's fastest C-based clients doing
the same work, best of three. The machine was busy with other builds while
these ran, so the times are high for both; client CPU time (what each client
spends itself, server time aside) is the steadier comparison.

SQLite (Python's `sqlite3`), an in-memory database:

| | grav-db | Python |
|---|---|---|
| insert 100,000 rows one at a time, in a transaction | 0.27 s | 0.98 s |
| `executeMany` of 100,000 rows | 0.25 s | 0.34 s |
| read 100,000 rows of 4 columns | 0.08 s | 0.41 s |
| 20,000 lookups by primary key | 0.07 s | 0.13 s |
| client CPU, all of it | 0.80 s | 1.64 s |

MariaDB 11.8 (Python's `MySQLdb`, mysqlclient), over its Unix socket, InnoDB:

| | grav-db | Python |
|---|---|---|
| `executeMany` of 100,000 rows | 1.15 s | 2.14 s |
| read 100,000 rows of 4 columns | 0.17 s | 0.16 s |
| 20,000 lookups by primary key | 1.9 s | 2.3 s |
| 20,000 single inserts in a transaction | 2.2 s | 2.5 s |
| client CPU, all of it | 1.36 s | 3.46 s |

PostgreSQL 17 (Python's `psycopg` 3, which pipelines its `executemany`), over
its Unix socket:

| | grav-db | Python |
|---|---|---|
| `executeMany` of 100,000 rows | 1.66 s | 2.30 s |
| read 100,000 rows of 4 columns | 0.09 s | 0.12 s |
| 20,000 lookups by primary key | 1.25 s | 3.87 s |
| 20,000 single inserts in a transaction | 1.39 s | 4.44 s |
| client CPU, all of it | 1.55 s | 9.32 s |

grav-db prepares each statement on the server once and sends only its
arguments after that; psycopg sends the SQL with each call.

Memory, reading 100,000 rows of 4 columns and holding them (peak resident
size; in brackets, the same program that only opens the connection):

| | grav-db | Python |
|---|---|---|
| SQLite | 25 MiB (12) | 39 MiB (17) |
| MariaDB | 26 MiB (12) | 47 MiB (18) |

so the rows take 13–14 MiB in grav-db and 22–29 MiB in Python.

MongoDB 8.0 (Python's `pymongo` 4.20 with its C extensions), over TCP on the same machine, a
4-core i7-1185G7 that was busy with other builds; best of five rounds, the two taking turns:

| | grav-db | Python |
|---|---|---|
| 20,000 `insertOne` | 1.75 s | 4.07 s |
| `insertMany` of 100,000 documents | 0.63 s | 0.80 s |
| `find` of all 100,000, 1,000 to a batch | 0.11 s | 0.26 s |
| 20,000 `findOne` by `_id` | 1.58 s | 4.54 s |
| client CPU, all of it | 1.2 s | 6.7 s |
| peak memory | 69 MiB | 180 MiB |
| 2,000 transactions of 5 `insertOne` each (replica set of one) | 5.22 s | 7.52 s |
| client CPU, the transactions | 0.4 s | 2.6 s |
| peak memory, the transactions | 15 MiB | 57 MiB |

The documents have 8 fields, one an array and one a document. [`bench/mongo.grav`](bench/mongo.grav)
and [`bench/mongo.py`](bench/mongo.py) are the programs. A document is its BSON, so reading one is
checking it once and copying it, and a field is decoded when it is asked for; a command goes out in
one write.

[`bench/bson.grav`](bench/bson.grav) times BSON alone, with no server, and [`bench/sql.grav`](bench/sql.grav)
the SQL drivers: SQLite in memory, or the server whose URL it is given.

A result keeps its values in one array, row after row (a `Row` is a view of its
part), each row is filled in C, and arguments are bound in C. SQLite's
`each()` streams rows in constant memory; MySQL reads rows straight off the
connection into the result. Single-row statements against a server wait on
it, one round trip each, for any client: `executeMany` is the way to go
faster.

## Tests

```bash
grav test tests/sqlite.grav
GRAV_DB_MYSQL='mysql://user:password@localhost/grav_test' grav test tests/mysql.grav
GRAV_DB_POSTGRES='postgresql://user:password@localhost/grav_test' grav test tests/postgres.grav
grav test tests/mongo.grav
```

The MongoDB tests start `mongod`s of their own (with `mongosh` for the ones that sign in), on free
ports of 127.0.0.1 with their files in `/var/tmp/gravdbg`, and stop them at the end; without those
programs only BSON, URIs and the tests with a fake server run. The tests of client certificates and of
`mongodb+srv` also need `openssl`, and the latter `dnsmasq` as its name server. Signing in with
`MONGODB-AWS`, `MONGODB-OIDC`, `PLAIN` and `GSSAPI` is tested against a fake server only (`GSSAPI` with the real
library, which needs `krb5.h` and `gssapi.h` to build that test's side of it). The load balancer is a small proxy in the
tests, in front of two real `mongos`. The others cover values in and out, NULLs and blobs, errors, transactions and
savepoints, the statement cache, streaming, a pool shared by threads, and rows
into objects through reflection, and `executeMany`. The server tests make and
drop their own `gdb_*` tables in the database the URL names. Without
`GRAV_DB_MYSQL` or `GRAV_DB_POSTGRES`, only the tests that need no server run
(URLs and connection errors). A throwaway PostgreSQL for them needs no setup
beyond the server's own programs:

```bash
initdb -D /tmp/pg -U grav --auth=trust && pg_ctl -D /tmp/pg -o "-k /tmp -p 54329" -w start
createdb -h /tmp -p 54329 -U grav grav_test
GRAV_DB_POSTGRES='postgresql://grav@/grav_test?host=/tmp&port=54329' grav test tests/postgres.grav
```

## License

MIT: see [LICENSE](LICENSE).
