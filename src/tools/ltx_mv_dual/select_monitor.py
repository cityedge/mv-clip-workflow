"""Observe an accepted ComfyUI job. Never enqueue, cancel or restart here."""
from concurrent.futures import ThreadPoolExecutor, wait
from http.client import IncompleteRead
import time
from urllib.error import HTTPError


class StatusTimeout(TimeoutError):
    """An accepted prompt stopped responding to status requests."""


class PromptMonitor:
    RETRY_DELAY = 5

    def __init__(self, app, url, **options):
        import websocket
        self.ws = websocket
        self.app = app
        self.url, self.options = url, options
        settings = app.settings_info()['current']
        self.timeout = settings['history_timeout']
        self.connection = websocket.create_connection(url, **options)
        self.reconnect_at = 0
        # One read at a time. A long HTTP read must not delay a user stop
        # or prevent the parent from noticing a dead Colab child.
        self.reader = ThreadPoolExecutor(max_workers=1)

    def disconnect(self):
        if self.connection is not None:
            try:
                self.connection.close()
            except (OSError, self.ws.WebSocketException):
                pass
            self.connection = None

    def close(self):
        self.reader.shutdown(wait=False, cancel_futures=True)
        self.disconnect()

    def recv(self):
        # The socket carries progress only. History is authoritative, even
        # if the socket cannot be restored with the same client ID.
        try:
            if self.connection is None:
                if self.app.cancel.is_set():
                    time.sleep(.2)
                    return
                if time.monotonic() < self.reconnect_at:
                    self.app.cancel.wait(2)
                    return
                self.connection = self.ws.create_connection(self.url, **self.options)
                self.app.update(message='進捗接続が戻りました / Progress reconnected')
            data = self.connection.recv()
            if data:
                return data
        except self.ws.WebSocketTimeoutException:
            if self.connection is not None:
                return  # Normal silence between nodes.
        except (OSError, self.ws.WebSocketException):
            pass
        self.disconnect()
        self.reconnect_at = time.monotonic() + self.RETRY_DELAY
        if not self.app.cancel.is_set():
            self.app.update(message='進捗接続が切れました。生成結果を確認中 / Progress disconnected. Checking results')

    def check(self, deadline):
        self.app.check_cancel()
        if self.app.engine_exited():
            raise RuntimeError('実行エンジンが停止しました / Engine stopped')
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError('生成が時間切れになりました / Generation timed out')

    def history(self, prompt_id, deadline=None):
        # A successful reply (including an empty history) ends this wait.
        # Short disconnects share one time budget, never a fresh timeout per attempt.
        end = time.monotonic() + self.timeout
        remaining = self.timeout
        message = 'ComfyUIの応答待ち時間を超えました / ComfyUI status check timed out'
        while True:
            self.check(deadline)
            request = self.reader.submit(self.app.api, '/history/' + prompt_id, timeout=remaining)
            while not wait([request], timeout=min(.25, remaining)).done:
                self.check(deadline)
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise StatusTimeout(message)
            self.check(deadline)
            try:
                return request.result().get(prompt_id)
            except (HTTPError, InterruptedError):
                raise
            except (OSError, IncompleteRead) as exc:
                if isinstance(getattr(exc, 'reason', exc), TimeoutError):
                    raise StatusTimeout(message) from exc
                # A reset/refusal can return immediately. Avoid a busy loop.
                self.app.cancel.wait(min(1, max(0, end - time.monotonic())))
                self.check(deadline)
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise StatusTimeout(message) from exc
                self.app.update(history_retries_used=self.app.state.get('history_retries_used', 0)+1)
