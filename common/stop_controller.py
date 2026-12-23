from threading import Event


stop_event = Event()


class ScriptStopped(Exception):
    """点击停止"""
    pass


def checkStop() -> None:
    """检查停止请求，收到请求时抛出 ScriptStopped。"""
    if stop_event.is_set():
        raise ScriptStopped()


def sleep(seconds: float) -> None:
    """等待指定秒数，期间收到停止请求时立即抛出 ScriptStopped。"""
    if stop_event.wait(seconds):
        raise ScriptStopped()
