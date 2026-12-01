"""Short-lived, authenticated user decisions for Drive Find on loopback."""

import asyncio
import time
from secrets import token_hex
from threading import Condition, Thread

from slack_operator_callback import PreviewUnavailableError

_TIMEOUT = 180
_REQUEST_TIMEOUT = 70
_MAX_SEARCHES = 4
_MAX_PROMPTS = 8
_UNANSWERED = object()


class _Search:
    def __init__(self):
        self.condition = Condition()
        self.deadline = time.monotonic() + _TIMEOUT
        self.prompt = None
        self.choice = _UNANSWERED
        self.result = None
        self.error = None
        self.cancelled = False
        self.count = 0

    def _ask(self, prompt):
        with self.condition:
            if self.cancelled or self.count >= _MAX_PROMPTS:
                return None
            self.count += 1
            self.choice = _UNANSWERED
            self.prompt = {**prompt, 'id': token_hex(16)}
            self.condition.notify_all()
            decided = self.condition.wait_for(
                lambda: self.cancelled or self.choice is not _UNANSWERED,
                timeout=max(0, self.deadline - time.monotonic()),
            )
            self.prompt = None
            return self.choice if decided and not self.cancelled else None

    async def ask(self, prompt):
        return await asyncio.to_thread(self._ask, prompt)

    def resolve(self, approval_id, choice):
        with self.condition:
            if self.cancelled or self.prompt is None or self.prompt['id'] != approval_id:
                raise PermissionError('Drive approval is unavailable.')
            options = {item['value'] for item in self.prompt['options']}
            if choice not in options and choice != 'DENY_ONCE':
                raise ValueError('Invalid Drive approval decision.')
            self.choice = choice if choice in options else None
            self.prompt = None
            self.condition.notify_all()

    def run(self, work):
        result = error = None
        try:
            result = work(self.ask)
        except PermissionError:
            error = PermissionError('Search access changed while waiting for Drive.')
        except Exception:
            error = PreviewUnavailableError('Drive search could not be completed.')
        with self.condition:
            self.result, self.error = result, error
            self.condition.notify_all()

    def response(self):
        with self.condition:
            ready = self.condition.wait_for(
                lambda: self.result is not None or self.error is not None or self.prompt is not None,
                timeout=min(_REQUEST_TIMEOUT, max(0, self.deadline - time.monotonic())),
            )
            if not ready:
                raise PreviewUnavailableError('Drive search took too long.')
            if self.error:
                raise self.error
            if self.prompt:
                return {'results': [], 'unavailable': [], 'approval': self.prompt}
            return self.result

    def cancel(self):
        with self.condition:
            self.cancelled = True
            self.condition.notify_all()


class DriveSearchApprovals:
    """The listener stores pending requests only while the signed-in viewer responds."""

    def __init__(self):
        self._searches = {}

    def _prune(self):
        for actor, search in tuple(self._searches.items()):
            if time.monotonic() >= search.deadline:
                self._searches.pop(actor).cancel()

    def _response(self, actor, search):
        try:
            response = search.response()
        except Exception:
            self._searches.pop(actor, None)
            search.cancel()
            raise
        if 'approval' not in response:
            self._searches.pop(actor, None)
        return response

    def start(self, actor, work):
        self._prune()
        if previous := self._searches.pop(actor, None):
            previous.cancel()
        if len(self._searches) >= _MAX_SEARCHES:
            raise PreviewUnavailableError('Too many Drive searches are waiting for approval.')
        self._searches[actor] = search = _Search()
        Thread(target=search.run, args=(work,), daemon=True).start()
        return self._response(actor, search)

    def resolve(self, actor, approval_id, choice):
        self._prune()
        search = self._searches.get(actor)
        if search is None:
            raise PermissionError('Drive approval is unavailable.')
        search.resolve(approval_id, choice)
        return self._response(actor, search)
