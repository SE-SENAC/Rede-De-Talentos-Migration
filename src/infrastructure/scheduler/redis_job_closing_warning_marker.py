from datetime import date, timedelta
from uuid import UUID

from src.domain.ports.outbound.job_closing_warning_marker_port import JobClosingWarningMarkerPort
from src.infrastructure.config.settings import RedisSettings


class RedisJobClosingWarningMarker(JobClosingWarningMarkerPort):
    """
    Grava no Redis do backend a mesma marcação que o JobLifecycleScheduler grava ao enviar
    o aviso de encerramento (DistributedJobLock.markOnceOrSkip):

        scheduler:once:job-closing-warning:<jobId>:<data de encerramento ISO> = "1"

    O TTL é o mesmo do backend (CLOSING_WARNING_DAYS + 1 = 8 dias). Se o formato da chave
    mudar no backend, esta classe precisa acompanhar.
    """

    KEY_PREFIX = "scheduler:once:job-closing-warning:"
    TTL = timedelta(days=8)

    def __init__(self, settings: RedisSettings | None):
        self.settings = settings
        self._client = None

    def is_configured(self) -> bool:
        return self.settings is not None

    @classmethod
    def build_key(cls, job_id: UUID, closing_date: date) -> str:
        return f"{cls.KEY_PREFIX}{str(job_id).lower()}:{closing_date.isoformat()}"

    def _get_client(self):
        if self._client is None:
            import redis

            self._client = redis.Redis(
                host=self.settings.host,
                port=self.settings.port,
                password=self.settings.password or None,
                db=self.settings.db,
                socket_timeout=self.settings.timeout,
                socket_connect_timeout=self.settings.timeout,
                decode_responses=True,
            )
        return self._client

    def mark_closing_warning_sent(self, job_id: UUID, closing_date: date) -> None:
        if not self.is_configured():
            raise RuntimeError("Redis do backend não configurado para marcar avisos de encerramento.")
        # nx=True: igual ao setIfAbsent do backend; se a marca já existe, o aviso já está registrado.
        self._get_client().set(self.build_key(job_id, closing_date), "1", ex=self.TTL, nx=True)
