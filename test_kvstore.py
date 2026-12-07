import subprocess
import sys
import time
from pathlib import Path
from engine import KVEngine


def test_basic_and_persistence(tmp_path):
    db_file = str(tmp_path / "data.db")
    db = KVEngine(db_file)
    assert db.execute_line("SET name Ayush")[0] == "OK"
    assert db.execute_line("GET name")[0] == "Ayush"
    assert db.execute_line("EXISTS name")[0] == "1"
    assert db.execute_line("SET name DevAyu")[0] == "OK"

    # Restart simulation
    restarted = KVEngine(db_file)
    assert restarted.execute_line("GET name")[0] == "DevAyu"
    assert restarted.execute_line("DEL name")[0] == "1"
    assert restarted.execute_line("GET name")[0] == "(nil)"


def test_multi_range_and_counters(tmp_path):
    db_file = str(tmp_path / "data.db")
    db = KVEngine(db_file)
    assert db.execute_line("MSET b 2 a 1 c 3")[0] == "OK"
    assert db.execute_line("MGET a c z")[0] == "1\n3\n(nil)"
    assert db.execute_line("RANGE a b")[0] == "a: 1\nb: 2"

    assert db.execute_line("INCR views")[0] == "1"
    assert db.execute_line("INCR views")[0] == "2"
    assert db.execute_line("DECR views")[0] == "1"


def test_ttl_and_transactions(tmp_path):
    db_file = str(tmp_path / "data.db")
    db = KVEngine(db_file)
    db.execute_line("SET temp 123")
    assert db.execute_line("TTL temp")[0] == "-1"
    assert db.execute_line("EXPIRE temp 1")[0] == "1"
    assert int(db.execute_line("TTL temp")[0]) >= 0
    time.sleep(1.05)
    assert db.execute_line("GET temp")[0] == "(nil)"
    assert db.execute_line("TTL temp")[0] == "-2"

    db.execute_line("SET x 10")
    db.execute_line("BEGIN")
    db.execute_line("SET x 99")
    db.execute_line("ABORT")
    assert db.execute_line("GET x")[0] == "10"

    db.execute_line("BEGIN")
    db.execute_line("SET x 42")
    db.execute_line("COMMIT")
    restarted = KVEngine(db_file)
    assert restarted.execute_line("GET x")[0] == "42"


def test_hashes_lists_and_flushdb(tmp_path):
    db_file = str(tmp_path / "data.db")
    db = KVEngine(db_file)
    assert db.execute_line("HSET user role admin")[0] == "1"
    assert db.execute_line("HGET user role")[0] == "admin"
    assert db.execute_line("HGETALL user")[0] == "role\nadmin"

    assert db.execute_line("RPUSH tasks b")[0] == "1"
    assert db.execute_line("LPUSH tasks a")[0] == "2"
    assert db.execute_line("RPUSH tasks c")[0] == "3"
    assert db.execute_line("LRANGE tasks 0 -1")[0] == "a\nb\nc"

    assert db.execute_line("FLUSHDB")[0] == "OK"
    restarted = KVEngine(db_file)
    assert restarted.execute_line("EXISTS user")[0] == "0"


def test_subprocess_cli_persistence_and_lpop(tmp_path):
    repo_root = Path(__file__).resolve().parent
    work_dir = tmp_path / "run"
    work_dir.mkdir()
    for py_file in ["main.py", "engine.py", "index.py", "storage.py"]:
        (work_dir / py_file).write_text(
            (repo_root / py_file).read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    out1 = subprocess.run(
        [sys.executable, "main.py"],
        cwd=work_dir,
        input=(
            "SET alpha one\nSET alpha two\nGET missing\nEXISTS alpha\n"
            "RPUSH q b\nLPUSH q a\nLPOP q\nEXIT\n"
        ),
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    assert (work_dir / "data.db").exists()
    assert out1.splitlines() == ["OK", "OK", "(nil)", "1", "1", "2", "a", "OK"]

    out2 = subprocess.run(
        [sys.executable, "main.py"],
        cwd=work_dir,
        input="GET alpha\nDEL alpha\nEXISTS alpha\nEXIT\n",
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    assert out2.splitlines() == ["two", "1", "0", "OK"]
