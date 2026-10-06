import itertools
import json
from typing import Iterator

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from feynman.session.outer import SessionError


def sse_response(events: Iterator[dict]) -> StreamingResponse:
    """Stream events as Server-Sent Events.

    The first event is pulled eagerly so validation errors (SessionError) become a
    proper 400 instead of a broken stream.
    """
    try:
        first = next(events)
    except StopIteration:
        first = None
    except (SessionError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    head = [first] if first is not None else []

    def gen():
        try:
            for event in itertools.chain(head, events):
                yield f"data: {json.dumps(event)}\n\n"
        except (SessionError, ValueError) as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
        yield f"data: {json.dumps({'type': 'end'})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
