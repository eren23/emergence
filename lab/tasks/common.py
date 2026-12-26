"""Enforce the JSON rules of the answers and the tasks."""
import hashlib
import json
import math


class ScorerFault(Exception):
    """The hidden scorer failed, not the answer. The trial gets the class platform, not quality 0."""


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else encode(value)).hexdigest()


def finite(value):
    if type(value) not in (int, float):
        raise ValueError('finite JSON number required')
    if not math.isfinite(value):
        raise ValueError('nonfinite number')
    return value


def decode(text, limit=16384):
    if not isinstance(text, str):
        raise ValueError('JSON text required')
    if len(text.encode('utf-8')) > limit:
        raise ValueError('byte bound exceeded')

    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError('duplicate key')
            out[key] = value
        return out

    def reject(_):
        raise ValueError('nonfinite JSON')

    def walk(value):
        if isinstance(value, float):
            finite(value)
        elif isinstance(value, dict):
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    answer = json.loads(text, object_pairs_hook=pairs, parse_constant=reject)
    walk(answer)
    return answer

