from celery import shared_task


@shared_task
def ping() -> str:
    """Tugas contoh untuk memastikan worker berjalan: ``ping.delay().get()``."""
    return "pong"
