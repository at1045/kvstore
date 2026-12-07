# Simple Persistent Key-Value Store

A command-line persistent key-value database implemented in Python 3 using append-only disk logging (`data.db`) and a custom binary-searched sorted array index (without standard library dictionaries/maps).

## Features

- **Basic Operations:** `SET`, `GET`, `DEL`, `EXISTS`, `MSET`, `MGET`, `FLUSHDB`, `EXIT`
- **Lexicographical Range Queries:** `RANGE <start> <end>`
- **Key Expiration (TTL):** `EXPIRE <key> <seconds>`, `TTL <key>` with lazy expiration and restart persistence
- **Transactions:** `BEGIN`, `COMMIT`, `ABORT` with isolated staging and atomic persistence
- **Data Structures & Counters:** `HSET`, `HGET`, `HGETALL`, `LPUSH`, `RPUSH`, `LPOP`, `LRANGE`, `INCR`, `DECR`
- **Persistence:** Immediate append-only writes to `data.db` with full log replay on startup

## Project Structure

- `main.py` - CLI entry point reading commands from `STDIN` and writing results to `STDOUT`
- `engine.py` - Command parser, transaction manager, TTL handling, and operation execution
- `index.py` - Custom sorted array index (`CustomIndex`) using binary search
- `storage.py` - Append-only file persistence and startup log replay (`AppendOnlyStorage`)
- `test_kvstore.py` - Automated test suite

## Running the Database

```bash
python3 main.py
```

## Running Tests & Linter

```bash
flake8 . --max-line-length=88
pytest -v
```
