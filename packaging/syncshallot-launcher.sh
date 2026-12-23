#!/bin/sh
export PYTHONPATH=/usr/share/syncshallot
export PYTHONDONTWRITEBYTECODE=1
# -P keeps the working directory off the module path; it may be a foreign drive.
exec /usr/bin/python3 -P -m syncshallot "$@"
