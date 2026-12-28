"""What bench/mongo.grav does, with pymongo: see there."""
import os
import resource
import sys
import time

import bson
import pymongo


def person(i):
    return {"_id": i, "name": f"user {i}", "email": f"user{i}@example.com", "age": i % 90, "score": i * 0.5, "active": i % 2 == 0,
            "tags": ["a", "b", "c"], "address": {"city": "Nairobi", "zip": i % 1000}}


def best(rounds, before, body):
    least = 1e9
    for _ in range(rounds):
        before()
        t = time.perf_counter()
        body()
        least = min(least, (time.perf_counter() - t) * 1e3)
    return least


rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
client = pymongo.MongoClient(os.environ.get("GRAV_DB_MONGO") or "mongodb://localhost")
db = client["gravdb_bench"]
c = db["people"]


def none():
    pass


def empty():
    c.drop()
    db.create_collection("people")


def insert_one():
    for i in range(20000):
        c.insert_one(person(i))


def insert_many():
    c.insert_many([person(i) for i in range(100000)])


def find_all():
    n = ages = 0
    for d in c.find(batch_size=1000):
        n += 1
        ages += d["age"]
    assert n == 100000 and ages == 4449600, (n, ages)


def find_one():
    for i in range(20000):
        assert c.find_one({"_id": i * 5})["age"] == i * 5 % 90


def report(what, ms):
    print(f"{what:<28}{ms:.1f} ms")


def transactions():
    with client.start_session() as s:
        for t in range(2000):
            def work(s, t=t):
                for i in range(5):
                    c.insert_one(person(t * 5 + i), session=s)
            s.with_transaction(work)


def end():
    print(f"{'peak memory':<28}{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.1f} MiB")
    print(f"(pymongo {pymongo.version}, C extensions: {bson.has_c()}, Python {sys.version.split()[0]})")
    client.drop_database("gravdb_bench")


if sys.argv[2:] == ["tx"]:
    report("2,000 transactions of 5", best(rounds, empty, transactions))
    assert c.count_documents({}) == 10000
    end()
    sys.exit()

if sys.argv[2:] == ["enc"]:
    try:
        from pymongo.encryption import Algorithm, ClientEncryption
        crypt = ClientEncryption({"local": {"key": os.urandom(96)}}, "gravdb_bench.vault", client, c.codec_options)
    except pymongo.errors.ConfigurationError as e:
        sys.exit(f"no explicit encryption here: {e}")
    key = crypt.create_data_key("local")

    def insert_encrypted():
        for i in range(2000):
            c.insert_one({**person(i), "ssn": crypt.encrypt(f"ssn {i}", Algorithm.AEAD_AES_256_CBC_HMAC_SHA_512_Deterministic, key_id=key),
                          "note": crypt.encrypt(f"a note on {i}", Algorithm.AEAD_AES_256_CBC_HMAC_SHA_512_Random, key_id=key)})

    def find_decrypted():
        n = 0
        for d in c.find(batch_size=1000):
            i = d["_id"]
            assert crypt.decrypt(d["ssn"]) == f"ssn {i}" and crypt.decrypt(d["note"]) == f"a note on {i}"
            n += 1
        assert n == 2000, n

    def insert_plain():
        for i in range(2000):
            c.insert_one({**person(i), "ssn": f"ssn {i}", "note": f"a note on {i}"})

    report("encrypt, insertOne, 2,000", best(rounds, empty, insert_encrypted))
    report("find, decrypt, 2,000", best(rounds, none, find_decrypted))
    report("insertOne, 2,000, plain", best(rounds, empty, insert_plain))
    end()
    sys.exit()

report("20,000 insertOne", best(rounds, empty, insert_one))
report("insertMany of 100,000", best(rounds, empty, insert_many))
report("find all 100,000", best(rounds, none, find_all))
report("20,000 findOne by _id", best(rounds, none, find_one))
end()
