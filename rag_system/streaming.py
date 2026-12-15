"""Bridge a synchronous provider stream to cancellable HTTP SSE."""
import asyncio
import json
import logging
import threading

import anyio

logger = logging.getLogger(__name__)


def event(name, payload):
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def stream_answer(store, session, turn, question, generate):
    queue: asyncio.Queue = asyncio.Queue()
    cancel_event = threading.Event()
    worker_done = threading.Event()
    persisted = False
    loop = asyncio.get_running_loop()

    def enqueue(item):
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:
            cancel_event.set()

    def worker():
        try:
            for item in generate(cancel_event):
                if cancel_event.is_set():
                    break
                enqueue(item)
        except BaseException as error:
            enqueue({"type": "error", "error": error})
        finally:
            worker_done.set()
            enqueue({"type": "end"})

    async def watch_stop():
        while not worker_done.is_set():
            if not await asyncio.to_thread(store.running, session, turn):
                cancel_event.set()
                return
            await asyncio.sleep(0.05)

    thread = threading.Thread(target=worker, name=f"rag-generation-{turn[:8]}", daemon=True)
    monitor = asyncio.create_task(watch_stop())
    thread.start()
    try:
        yield event("start", {"id": turn, "question": question})
        while True:
            item = await queue.get()
            kind = item.get("type")
            if kind == "delta":
                if not await asyncio.to_thread(store.running, session, turn):
                    cancel_event.set()
                    yield event("interrupted", {"id": turn})
                    return
                yield event("delta", {"text": item.get("text", "")})
            elif kind == "final":
                if not await asyncio.to_thread(store.running, session, turn):
                    cancel_event.set()
                    yield event("interrupted", {"id": turn})
                    return
                result = item["result"]
                with anyio.CancelScope(shield=True):
                    persisted = await asyncio.to_thread(store.finish, session, turn, "completed", result)
                yield event("complete", result) if persisted else event("interrupted", {"id": turn})
                return
            elif kind == "error":
                error = item.get("error")
                if getattr(error, "code", None) == "cancelled" or not await asyncio.to_thread(store.running, session, turn):
                    yield event("interrupted", {"id": turn})
                else:
                    logger.error("stream_failed error_type=%s", type(error).__name__)
                    with anyio.CancelScope(shield=True):
                        persisted = await asyncio.to_thread(store.finish, session, turn, "failed")
                    yield event("error" if persisted else "interrupted", {"message": "回答生成失败，请重试。"})
                return
            elif kind == "end":
                if not await asyncio.to_thread(store.running, session, turn):
                    yield event("interrupted", {"id": turn})
                else:
                    with anyio.CancelScope(shield=True):
                        persisted = await asyncio.to_thread(store.finish, session, turn, "failed")
                    yield event("error" if persisted else "interrupted", {"message": "回答流提前结束，请重试。"})
                return
    except (asyncio.CancelledError, GeneratorExit):
        cancel_event.set()
        raise
    finally:
        cancel_event.set()
        monitor.cancel()
        if not persisted:
            with anyio.CancelScope(shield=True):
                await asyncio.to_thread(store.finish, session, turn, "interrupted")
