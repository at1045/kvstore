import shlex
import time
from index import CustomIndex, Entry
from storage import AppendOnlyStorage


class KVEngine:
    """Core command execution engine backed by CustomIndex and AppendOnlyStorage."""

    def __init__(self, db_path="data.db"):
        self.storage = AppendOnlyStorage(db_path)
        self.index = CustomIndex()
        self.in_tx = False
        self.tx_index = None
        self.tx_records = []
        self._replay()

    def _active_index(self):
        return self.tx_index if self.in_tx else self.index

    def _record_mutation(self, record):
        if self.in_tx:
            self.tx_records.append(record)
        else:
            self.storage.append_record(record)

    def _apply_record(self, target_index, parts, now=None):
        op = parts[0]
        if op == "SET":
            target_index.put_entry(Entry(parts[1], "string", parts[2], None))
        elif op == "DEL":
            target_index.delete(parts[1])
        elif op == "EXPIREAT":
            entry = target_index.get_entry(parts[1], now)
            if entry is not None:
                exp = float(parts[2])
                if now is not None and exp <= now:
                    target_index.delete(parts[1])
                else:
                    entry.expires_at = exp
        elif op == "HSET":
            entry = target_index.get_entry(parts[1], now)
            if entry is None or entry.kind != "hash":
                entry = Entry(parts[1], "hash", [], None)
                target_index.put_entry(entry)
            updated = False
            for pair in entry.value:
                if pair[0] == parts[2]:
                    pair[1] = parts[3]
                    updated = True
                    break
            if not updated:
                entry.value.append([parts[2], parts[3]])
        elif op == "LPUSH":
            entry = target_index.get_entry(parts[1], now)
            if entry is None or entry.kind != "list":
                entry = Entry(parts[1], "list", [], None)
                target_index.put_entry(entry)
            entry.value.insert(0, parts[2])
        elif op == "RPUSH":
            entry = target_index.get_entry(parts[1], now)
            if entry is None or entry.kind != "list":
                entry = Entry(parts[1], "list", [], None)
                target_index.put_entry(entry)
            entry.value.append(parts[2])
        elif op == "FLUSHDB":
            target_index.clear()

    def _replay(self):
        now = time.time()
        for parts in self.storage.load_records():
            self._apply_record(self.index, parts, now)

    def execute_line(self, line):
        stripped = line.strip()
        if not stripped:
            return None, False
        try:
            tokens = shlex.split(stripped)
        except ValueError:
            tokens = stripped.split()

        cmd = tokens[0].upper()
        args = tokens[1:]
        idx = self._active_index()

        if cmd == "EXIT":
            return "OK", True

        if cmd == "SET":
            if len(args) < 2:
                return "ERR wrong number of arguments for 'SET'", False
            key, val = args[0], " ".join(args[1:])
            rec = ["SET", key, val]
            self._apply_record(idx, rec)
            self._record_mutation(rec)
            return "OK", False

        if cmd == "GET":
            if len(args) != 1:
                return "ERR wrong number of arguments for 'GET'", False
            entry = idx.get_entry(args[0])
            if entry is None:
                return "", False
            if entry.kind != "string":
                return "ERR wrong type", False
            return entry.value, False

        if cmd == "DEL":
            if len(args) < 1:
                return "ERR wrong number of arguments for 'DEL'", False
            removed = 0
            for key in args:
                if idx.delete(key):
                    removed += 1
                    self._record_mutation(["DEL", key])
            return str(removed), False

        if cmd == "EXISTS":
            if len(args) != 1:
                return "ERR wrong number of arguments for 'EXISTS'", False
            return ("1" if idx.get_entry(args[0]) is not None else "0"), False

        if cmd == "MSET":
            if len(args) < 2 or len(args) % 2 != 0:
                return "ERR wrong number of arguments for 'MSET'", False
            for i in range(0, len(args), 2):
                rec = ["SET", args[i], args[i + 1]]
                self._apply_record(idx, rec)
                self._record_mutation(rec)
            return "OK", False

        if cmd == "MGET":
            if len(args) < 1:
                return "ERR wrong number of arguments for 'MGET'", False
            out = []
            for key in args:
                entry = idx.get_entry(key)
                if entry is None or entry.kind != "string":
                    out.append("(nil)")
                else:
                    out.append(entry.value)
            return "\n".join(out), False

        if cmd == "EXPIRE":
            if len(args) != 2:
                return "ERR wrong number of arguments for 'EXPIRE'", False
            try:
                seconds = int(args[1])
            except ValueError:
                return "ERR value is not an integer", False
            entry = idx.get_entry(args[0])
            if entry is None:
                return "0", False
            if seconds <= 0:
                idx.delete(args[0])
                self._record_mutation(["DEL", args[0]])
                return "1", False
            exp_at = time.time() + seconds
            entry.expires_at = exp_at
            self._record_mutation(["EXPIREAT", args[0], str(exp_at)])
            return "1", False

        if cmd == "TTL":
            if len(args) != 1:
                return "ERR wrong number of arguments for 'TTL'", False
            entry = idx.get_entry(args[0])
            if entry is None:
                return "-2", False
            if entry.expires_at is None:
                return "-1", False
            remaining = int(entry.expires_at - time.time())
            return str(max(0, remaining)), False

        if cmd == "RANGE":
            if len(args) != 2:
                return "ERR wrong number of arguments for 'RANGE'", False
            start_key = args[0].strip("\"")
            end_key = args[1].strip("\"")
            entries = []
            for entry in idx._entries:
                if idx._is_expired(entry):
                    continue
                if entry.key >= start_key and (
                    end_key == "" or entry.key <= end_key
                ):
                    entries.append(entry)
            lines = [entry.key for entry in entries]
            lines.append("END")
            return "\n".join(lines), False

        if cmd == "BEGIN":
            if self.in_tx:
                return "ERR nested transactions not supported", False
            self.in_tx = True
            self.tx_index = self.index.clone()
            self.tx_records = []
            return "OK", False

        if cmd == "COMMIT":
            if not self.in_tx:
                return "ERR COMMIT without BEGIN", False
            self.storage.append_many(self.tx_records)
            self.index = self.tx_index
            self.tx_index = None
            self.tx_records = []
            self.in_tx = False
            return "OK", False

        if cmd == "ABORT":
            if not self.in_tx:
                return "ERR ABORT without BEGIN", False
            self.tx_index = None
            self.tx_records = []
            self.in_tx = False
            return "OK", False

        if cmd == "HSET":
            if len(args) < 3:
                return "ERR wrong number of arguments for 'HSET'", False
            hkey, field, val = args[0], args[1], " ".join(args[2:])
            existing = idx.get_entry(hkey)
            if existing is not None and existing.kind != "hash":
                return "ERR wrong type", False
            is_new = True
            if existing is not None:
                for pair in existing.value:
                    if pair[0] == field:
                        is_new = False
                        break
            rec = ["HSET", hkey, field, val]
            self._apply_record(idx, rec)
            self._record_mutation(rec)
            return ("1" if is_new else "0"), False

        if cmd == "HGET":
            if len(args) != 2:
                return "ERR wrong number of arguments for 'HGET'", False
            entry = idx.get_entry(args[0])
            if entry is None:
                return "(nil)", False
            if entry.kind != "hash":
                return "ERR wrong type", False
            for pair in entry.value:
                if pair[0] == args[1]:
                    return pair[1], False
            return "(nil)", False

        if cmd == "HGETALL":
            if len(args) != 1:
                return "ERR wrong number of arguments for 'HGETALL'", False
            entry = idx.get_entry(args[0])
            if entry is None or not entry.value:
                return "(empty)", False
            if entry.kind != "hash":
                return "ERR wrong type", False
            lines = []
            for pair in entry.value:
                lines.append(pair[0])
                lines.append(pair[1])
            return "\n".join(lines), False

        if cmd == "LPUSH":
            if len(args) < 2:
                return "ERR wrong number of arguments for 'LPUSH'", False
            lkey = args[0]
            existing = idx.get_entry(lkey)
            if existing is not None and existing.kind != "list":
                return "ERR wrong type", False
            for item in args[1:]:
                rec = ["LPUSH", lkey, item]
                self._apply_record(idx, rec)
                self._record_mutation(rec)
            updated = idx.get_entry(lkey)
            return str(len(updated.value)), False

        if cmd == "RPUSH":
            if len(args) < 2:
                return "ERR wrong number of arguments for 'RPUSH'", False
            lkey = args[0]
            existing = idx.get_entry(lkey)
            if existing is not None and existing.kind != "list":
                return "ERR wrong type", False
            for item in args[1:]:
                rec = ["RPUSH", lkey, item]
                self._apply_record(idx, rec)
                self._record_mutation(rec)
            updated = idx.get_entry(lkey)
            return str(len(updated.value)), False

        if cmd == "LPOP":
            if len(args) != 1:
                return "ERR wrong number of arguments for 'LPOP'", False
            entry = idx.get_entry(args[0])
            if entry is None or not entry.value:
                return "(nil)", False
            if entry.kind != "list":
                return "ERR wrong type", False
            popped = entry.value.pop(0)
            rec = ["DEL", args[0]] if not entry.value else None
            if not entry.value:
                idx.delete(args[0])
                self._record_mutation(rec)
            else:
                # Rewrite list state cleanly on replay if needed
                self._record_mutation(["DEL", args[0]])
                for item in entry.value:
                    self._record_mutation(["RPUSH", args[0], item])
            return popped, False

        if cmd == "LRANGE":
            if len(args) != 3:
                return "ERR wrong number of arguments for 'LRANGE'", False
            try:
                start = int(args[1])
                stop = int(args[2])
            except ValueError:
                return "ERR value is not an integer", False
            entry = idx.get_entry(args[0])
            if entry is None:
                return "(empty)", False
            if entry.kind != "list":
                return "ERR wrong type", False
            items = entry.value
            length = len(items)
            if start < 0:
                start = max(0, length + start)
            if stop < 0:
                stop = length + stop
            if start >= length or stop < start:
                return "(empty)", False
            sliced = items[start:min(length, stop + 1)]
            return ("\n".join(sliced) if sliced else "(empty)"), False

        if cmd in ("INCR", "DECR"):
            if len(args) != 1:
                return f"ERR wrong number of arguments for '{cmd}'", False
            delta = 1 if cmd == "INCR" else -1
            entry = idx.get_entry(args[0])
            if entry is None:
                new_val = delta
                exp = None
            elif entry.kind != "string":
                return "ERR wrong type", False
            else:
                try:
                    new_val = int(entry.value) + delta
                except ValueError:
                    return "ERR value is not an integer", False
                exp = entry.expires_at
            new_entry = Entry(args[0], "string", str(new_val), exp)
            idx.put_entry(new_entry)
            self._record_mutation(["SET", args[0], str(new_val)])
            if exp is not None:
                self._record_mutation(["EXPIREAT", args[0], str(exp)])
            return str(new_val), False

        if cmd == "FLUSHDB":
            self._apply_record(idx, ["FLUSHDB"])
            self._record_mutation(["FLUSHDB"])
            return "OK", False

        return f"ERR unknown command '{cmd}'", False
