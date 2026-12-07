import os


def _escape(token):
    return (
        str(token)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


def _unescape(token):
    out = []
    i = 0
    while i < len(token):
        if token[i] == "\\" and i + 1 < len(token):
            nxt = token[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(token[i])
            i += 1
    return "".join(out)


class AppendOnlyStorage:
    """Manages append-only writes and startup replay for data.db."""

    def __init__(self, filepath="data.db"):
        self.filepath = filepath

    def append_record(self, parts):
        encoded = "\t".join(_escape(p) for p in parts) + "\n"
        with open(self.filepath, "a", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())

    def append_many(self, records):
        if not records:
            return
        payload = "".join(
            "\t".join(_escape(p) for p in rec) + "\n" for rec in records
        )
        with open(self.filepath, "a", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

    def load_records(self):
        if not os.path.exists(self.filepath):
            return []
        records = []
        with open(self.filepath, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.rstrip("\r\n")
                if not line:
                    continue
                records.append([_unescape(part) for part in line.split("\t")])
        return records
