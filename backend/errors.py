"""
A single exception type for "the request can't be done, tell the user why".

Anywhere in the code we can write   raise ApiError(409, "That slot was just taken")
and the error handler in __init__.py turns it into JSON:
    {"error": "That slot was just taken"}   with HTTP status 409.
"""


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def bad_request(msg):  return ApiError(400, msg)
def unauthorised(msg="Log in to continue."):  return ApiError(401, msg)
def forbidden(msg="You don't have access to this."):  return ApiError(403, msg)
def not_found(msg="Not found."):  return ApiError(404, msg)
def conflict(msg):  return ApiError(409, msg)
