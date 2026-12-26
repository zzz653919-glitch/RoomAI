"""TEST-ONLY minimal stand-in for FastAPI on top of Starlette.
Used only when the real package is not installed. Never used by the app."""
import inspect

from pydantic import BaseModel, ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as _StarletteHTTP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

UploadFile = object


class HTTPException(_StarletteHTTP):
    pass


class Depends:
    def __init__(self, fn):
        self.fn = fn


def File(default):
    return _FileMarker


_FileMarker = object()


async def _solve(fn, request, response):
    kwargs = {}
    for name, p in inspect.signature(fn).parameters.items():
        if p.annotation is Request:
            kwargs[name] = request
        elif p.annotation is Response:
            kwargs[name] = response
        elif isinstance(p.default, Depends):
            kwargs[name] = await _call(p.default.fn, request, response)
        elif p.default is _FileMarker:
            upload = (await request.form())[name]

            class _Upload:
                async def read(self, n=-1, _u=upload):
                    return await _u.read(n)

            kwargs[name] = _Upload()
        elif inspect.isclass(p.annotation) and issubclass(p.annotation, BaseModel):
            try:
                kwargs[name] = p.annotation.model_validate(await request.json())
            except (ValidationError, ValueError) as exc:
                raise HTTPException(422, str(exc))
        elif name in request.path_params:
            kwargs[name] = request.path_params[name]
        elif name in request.query_params:
            kwargs[name] = p.annotation(request.query_params[name])
    return kwargs


async def _call(fn, request, response):
    kwargs = await _solve(fn, request, response)
    if inspect.iscoroutinefunction(fn):
        return await fn(**kwargs)
    return await run_in_threadpool(fn, **kwargs)


class FastAPI(Starlette):
    def __init__(self, title="", lifespan=None):
        super().__init__(lifespan=lifespan)

    def middleware(self, _kind):
        def deco(fn):
            self.add_middleware(BaseHTTPMiddleware, dispatch=fn)
            return fn
        return deco

    def _add(self, method, path):
        def deco(fn):
            async def endpoint(request):
                sub = Response()
                result = await _call(fn, request, sub)
                out = result if isinstance(result, Response) else JSONResponse(result)
                for key, value in sub.raw_headers:
                    if key == b"set-cookie":
                        out.raw_headers.append((key, value))
                return out
            self.router.routes.append(Route(path, endpoint, methods=[method]))
            return fn
        return deco

    def get(self, p): return self._add("GET", p)
    def post(self, p): return self._add("POST", p)
    def put(self, p): return self._add("PUT", p)
    def patch(self, p): return self._add("PATCH", p)
    def delete(self, p): return self._add("DELETE", p)
