"""gunicorn WSGI server configuration."""

from multiprocessing import cpu_count


def max_workers():
    return 2 * cpu_count()


max_requests = 1000
max_requests_jitter = 30
worker_class = "gevent"
workers = max_workers()
forwarded_allow_ips = "*"
# The longest URL gunicorn accepts (its default is 4094), to match nginx's 8k buffer:
# polling_places/search/ can carry a long list of polling place names.
limit_request_line = 8190
loglevel = "info"
pythonpath = "/env/lib/python3.6/site-packages"
timeout = 120  # This could maybe be 30s like the nginx-level conf, but would that break the RQ queue?
