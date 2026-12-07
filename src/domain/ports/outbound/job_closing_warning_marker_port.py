from abc import ABC, abstractmethod
from datetime import date
from uuid import UUID


class JobClosingWarningMarkerPort(ABC):
    """
    Porta de saída para registrar, no backend, que o aviso de encerramento de uma vaga
    já foi enviado. Evita que a rotina diária do backend dispare e-mails em massa para as
    empresas logo após a migração.
    """

    @abstractmethod
    def is_configured(self) -> bool:
        """Indica se há destino configurado para gravar as marcações."""
        pass

    @abstractmethod
    def mark_closing_warning_sent(self, job_id: UUID, closing_date: date) -> None:
        """Marca o aviso da vaga para a data de encerramento informada como já enviado."""
        pass
