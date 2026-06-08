import os
from slowapi import Limiter
from slowapi.util import get_remote_address

def get_global_key(request):
    return "global"

key_type = os.getenv("RATE_LIMIT_KEY_TYPE", "ip")
if key_type == "global":
    limiter = Limiter(key_func=get_global_key)
else:
    limiter = Limiter(key_func=get_remote_address)