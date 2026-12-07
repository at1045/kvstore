import time


class Entry:
    """Represents a single key-value entry in the custom index."""

    def __init__(self, key, kind, value, expires_at=None):
        self.key = key
        self.kind = kind  # "string", "hash", or "list"
        self.value = value
        self.expires_at = expires_at  # Unix timestamp float or None


class CustomIndex:
    """Sorted array-backed key-value index without using built-in dicts."""

    def __init__(self):
        self._entries = []

    def _find_pos(self, key):
        lo, hi = 0, len(self._entries) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            mid_key = self._entries[mid].key
            if mid_key == key:
                return mid, True
            if mid_key < key:
                lo = mid + 1
            else:
                hi = mid - 1
        return lo, False

    def _is_expired(self, entry, now=None):
        if entry.expires_at is None:
            return False
        current = time.time() if now is None else now
        return current >= entry.expires_at

    def get_entry(self, key, now=None):
        pos, found = self._find_pos(key)
        if not found:
            return None
        entry = self._entries[pos]
        if self._is_expired(entry, now):
            self._entries.pop(pos)
            return None
        return entry

    def put_entry(self, entry):
        pos, found = self._find_pos(entry.key)
        if found:
            self._entries[pos] = entry
        else:
            self._entries.insert(pos, entry)

    def delete(self, key):
        pos, found = self._find_pos(key)
        if not found:
            return False
        entry = self._entries[pos]
        expired = self._is_expired(entry)
        self._entries.pop(pos)
        return not expired

    def range_entries(self, start_key, end_key, now=None):
        current = time.time() if now is None else now
        results = []
        i = 0
        while i < len(self._entries):
            entry = self._entries[i]
            if self._is_expired(entry, current):
                self._entries.pop(i)
                continue
            if start_key <= entry.key <= end_key:
                results.append(entry)
            elif entry.key > end_key:
                break
            i += 1
        return results

    def clear(self):
        self._entries = []

    def clone(self):
        copied = CustomIndex()
        for entry in self._entries:
            if self._is_expired(entry):
                continue
            if entry.kind == "string":
                val_copy = entry.value
            elif entry.kind == "list":
                val_copy = list(entry.value)
            else:
                val_copy = [[pair[0], pair[1]] for pair in entry.value]
            copied._entries.append(
                Entry(entry.key, entry.kind, val_copy, entry.expires_at)
            )
        return copied
