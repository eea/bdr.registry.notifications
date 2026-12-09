import os
import socket
import sys
import urllib.request

role = open("/tmp/.role").read().strip() if os.path.exists("/tmp/.role") else "web"
if role == "qcluster":
    host = os.environ.get("REDIS_HOST", "redis")
    port = int(os.environ.get("REDIS_PORT", 6379))
    socket.create_connection((host, port), timeout=4).close()
else:
    port = os.environ.get("UWSGI_PORT") or os.environ.get("APP_PORT", "12301")
    urllib.request.urlopen("http://127.0.0.1:%s/healthz" % port, timeout=4)
sys.exit(0)
