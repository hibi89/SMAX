"""Offline contract example. Only use synthetic or already public data."""
import json
from datetime import datetime
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

HERE = Path(__file__).parent
SCHEMA = json.loads((HERE / "record.schema.json").read_text(encoding="utf8"))
Draft202012Validator.check_schema(SCHEMA)
CHECK = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate field")
        out[k] = v
    return out


def read(data):
    if len(data) > 1024 * 1024:
        raise ValueError("size")
    return [json.loads(line, object_pairs_hook=unique)
            for line in data.decode("utf8").splitlines()]


def select(rows, member, scope, topic, now, approved, previous=()):
    """One pre-authorized source, one member. 'approved' comes from outside the log."""
    if not rows or list(previous) != rows[:len(previous)] or now.tzinfo is None:
        raise ValueError("missing history or time zone")
    head = {}
    for row in rows:
        CHECK.validate(row)
        if row["member"] != member or ".." in row["evidence"].split("/"):
            raise ValueError("source mismatch")
        old = head.get(row["key"])
        at = datetime.fromisoformat(row["at"])
        if at > now or datetime.fromisoformat(row["expires"]) <= at:
            raise ValueError("time")
        if row["revision"] != (old["revision"] + 1 if old else 1):
            raise ValueError("revision")
        if old and (old["state"] == "withdrawn" or at <= datetime.fromisoformat(old["at"])
                    or any(old[x] != row[x] for x in ("scope", "topic", "kind"))):
            raise ValueError("invalid successor")
        head[row["key"]] = row
    hits = []
    for row in head.values():
        if (row["scope"], row["topic"], row["kind"]) != (scope, topic, "decision"):
            continue
        if row["state"] == "withdrawn":
            continue
        if (row["state"] != "verified" or datetime.fromisoformat(row["expires"]) <= now
                or row not in approved):
            return "hold", []
        hits.append(row)
    if len(hits) > 1:
        return "conflict", []
    return ("candidate", hits) if hits else ("none", [])


if __name__ == "__main__":
    # Fixtures stand in for a separately reviewed, pinned snapshot.
    r = read((HERE / "sample.jsonl").read_bytes())[0]
    when = datetime.fromisoformat("2026-12-28T00:00:00Z")
    def check(items, allow=(r,), member="zimmer", scope=r["scope"], previous=()):
        return select(items, member, scope, r["topic"], when, allow, previous)[0]
    def expect(result, *args, **kwargs):
        try:
            actual = check(*args, **kwargs)
        except (ValueError, ValidationError):
            actual = "invalid"
        if result != actual:
            raise AssertionError((result, actual))
    update = dict(r, revision=2, at="2026-12-27T11:00:00Z", choice="revised")
    stop = dict(update, state="withdrawn")
    extra = dict(r, key="other")
    expect("candidate", [r])
    expect("none", [r], scope="other")
    expect("hold", [r], allow=())
    expect("none", [r, stop])
    expect("candidate", [r, update], allow=(update,), previous=(r,))
    expect("hold", [r, update])
    expect("hold", [r, dict(update, state="draft")])
    expired = dict(update, expires="2026-12-27T12:00:00Z")
    expect("hold", [r, expired], allow=(expired,))
    expect("conflict", [r, extra], allow=(r, extra))
    expect("invalid", [r, r])
    expect("invalid", [update])
    expect("invalid", [r], member="peter")
    expect("invalid", [dict(r, visibility="private")])
    expect("invalid", [dict(r, token="example")])
    expect("invalid", [dict(r, evidence=r["evidence"].replace("d985718", "HEAD"))])
    expect("invalid", [r], previous=(r, stop))
    expect("invalid", [r, stop, dict(update, revision=3, at="2026-12-27T12:00:00Z")])
    print("17 offline contract checks passed")
