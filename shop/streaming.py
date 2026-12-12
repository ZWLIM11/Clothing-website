"""Avoid Django buffering entire synchronous files in memory under ASGI."""

from asgiref.sync import sync_to_async
from django.http import FileResponse


async def _chunks(iterator):
    read = sync_to_async(next)
    while True:
        chunk = await read(iterator, None)
        if chunk is None:
            return
        yield chunk


def async_files(get_response):
    def middleware(request):
        response = get_response(request)
        if (
            hasattr(request, "scope")
            and isinstance(response, FileResponse)
            and not response.is_async
        ):
            response.block_size = 65536
            response.streaming_content = _chunks(iter(response.streaming_content))
        return response

    return middleware
