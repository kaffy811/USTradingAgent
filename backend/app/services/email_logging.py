"""Dedicated visible delivery logs without enabling HTTP/SQL debug logging."""
import logging

log = logging.getLogger('app.email_delivery')
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
    log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False
