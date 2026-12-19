"""Read only the named SecureString. Lambda environments cache briefly for rotation."""

import os
from time import monotonic

import boto3

_cache = {}


def secret(name):
    path = os.environ.get(name + "_PARAMETER")
    if not path:
        return os.environ.get(name, "")
    cached = _cache.get(path)
    if not cached or cached[0] < monotonic():
        result = boto3.client("ssm").get_parameter(Name=path, WithDecryption=True)
        if result["Parameter"]["Type"] != "SecureString":
            raise ValueError("Expected SecureString")
        cached = (monotonic() + 60, result["Parameter"]["Value"])
        _cache[path] = cached
    return cached[1]
