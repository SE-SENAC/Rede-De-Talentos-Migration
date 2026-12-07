"""
Mapeamento dos valores reais do banco legado (levantados em 2026-12-07 por SELECT DISTINCT).
Se o legado ganhar valores novos, inclua-os aqui.
"""
from datetime import datetime

import pytest

from src.application.dtos.legacy_dtos import LegacyCompanyDTO, LegacyStudentDTO, LegacyVagaDTO, LegacyQualificationDTO
from src.application.factories.entity_factory import EntityFactory, JOB_DESCRIPTION_MAX_CHARS
from src.application.factories.uuid_factory import UUIDFactory
from src.domain.enums.application_enums import ApplicationStatus
from src.domain.enums.approval_status import ApprovalStatus
from src.domain.enums.job_enums import JobEducation, JobStatus
from src.domain.enums.student_enums import StudentEducation, StudentTypePCD
from src.domain.legacy_parsing import parse_legacy_bool
from src.infrastructure.id_mapping.in_memory_id_mapper import InMemoryIdMapper


@pytest.mark.parametrize("value, expected", [
    ("SIM", True), ("NÃO", False), ("Não", False), ("nao", False), (None, None),
    (True, True), (False, False), (1, True), (0, False), ("", False), ("talvez", None),
])
def test_parse_legacy_bool(value, expected):
    assert parse_legacy_bool(value) is expected


@pytest.mark.parametrize("legacy, expected", [
    ("inscrito", ApplicationStatus.APPLIED),
    ("aprovado_para_entrevista", ApplicationStatus.INTERVIEW),
    ("contratado", ApplicationStatus.HIRED),
    ("reprovado", ApplicationStatus.REJECTED),
    ("desistente", ApplicationStatus.WITHDRAWN),
    (None, ApplicationStatus.APPLIED),
])
def test_application_status_from_legacy(legacy, expected):
    assert ApplicationStatus.from_legacy(legacy) == expected


@pytest.mark.parametrize("legacy, expected", [
    ("aprovada", JobStatus.OPEN),
    ("finalizada", JobStatus.CLOSED),
    ("reprovada", JobStatus.REPROVED),
    ("Rejeitada", JobStatus.REPROVED),
    ("status_desconhecido", JobStatus.UNDER_REVIEW),
])
def test_job_status_from_legacy(legacy, expected):
    assert JobStatus.from_legacy(legacy) == expected


@pytest.mark.parametrize("legacy, expected", [
    ("aprovada", ApprovalStatus.APPROVED),
    ("reprovada", ApprovalStatus.REPROVED),
    ("Recusada", ApprovalStatus.REPROVED),
    (None, ApprovalStatus.UNDER_REVIEW),
])
def test_company_approval_status_from_legacy(legacy, expected):
    assert ApprovalStatus.from_legacy(legacy) == expected


EDUCATION_CASES = [
    ("Ensino Fundamental Incompleto", "FUNDAMENTAL_INCOMPLETO"),
    ("Ensino Fundamental Cursando", "FUNDAMENTAL_INCOMPLETO"),
    ("Ensino Fundamental Completo", "FUNDAMENTAL_COMPLETO"),
    ("Ensino Médio Incompleto", "MEDIO_INCOMPLETO"),
    ("Ensino Médio Cursando", "MEDIO_INCOMPLETO"),
    ("Ensino Médio Completo", "MEDIO_COMPLETO"),
    ("Técnico de Nível Médio Incompleto", "TECNICO_INCOMPLETO"),
    ("Técnico de  Nível Médio Completo", "TECNICO_COMPLETO"),
    ("Graduação Incompleto", "SUPERIOR_INCOMPLETO"),
    ("Graduação Cursando", "SUPERIOR_INCOMPLETO"),
    ("Graduação Completo", "SUPERIOR_COMPLETO"),
    ("Especialização Cursando", "SUPERIOR_COMPLETO"),
    ("Especialização Completo", "POS_GRADUACAO"),
    ("Especialização Técnica Cursando", "TECNICO_COMPLETO"),
    ("Mestrado Cursando", "SUPERIOR_COMPLETO"),
    ("Doutorado Cursando", "MESTRADO"),
    ("Doutorado Completo", "DOUTORADO"),
    ("Pós-Graduação", "POS_GRADUACAO"),
    (None, "NAO_INFORMADO"),
    ("", "NAO_INFORMADO"),
    # valores canônicos e aliases antigos continuam válidos
    ("MEDIO_COMPLETO", "MEDIO_COMPLETO"),
    ("MÉDIO_COMPLETO", "MEDIO_COMPLETO"),
    ("ENSINO_SUPERIOR_COMPLETO", "SUPERIOR_COMPLETO"),
    ("COMPLETE_HIGH_SCHOOL", "MEDIO_COMPLETO"),
    ("POS_GRADUACAO", "POS_GRADUACAO"),
]


@pytest.mark.parametrize("legacy, expected", EDUCATION_CASES)
def test_education_from_legacy_for_student_and_job(legacy, expected):
    assert StudentEducation.from_legacy(legacy).value == expected
    assert JobEducation.from_legacy(legacy).value == expected


@pytest.mark.parametrize("legacy, expected", [
    ("Transtorno do Espectro Autista", StudentTypePCD.AUTISM_ESPECTRUM_DISORDER),
    ("Motora", StudentTypePCD.PHYSICAL),
    ("Intelectual", StudentTypePCD.INTELLECTUAL),
    ("Visual", StudentTypePCD.VISUAL),
    ("Auditiva", StudentTypePCD.AUDITVE),
    ("Baixa visão", StudentTypePCD.VISUAL),
    ("Mental", StudentTypePCD.MENTAL),
    ("Motora, Intelectual", StudentTypePCD.MULTIPLE),
    ("Neurodivergentes TDAH (Transtorno de Déficit de Atenção e Hiperatividade)", StudentTypePCD.OTHER),
    ("Visão monocular, Visual", StudentTypePCD.VISUAL),
    (None, StudentTypePCD.NON),
])
def test_type_pcd_from_legacy(legacy, expected):
    assert StudentTypePCD.from_legacy(legacy) == expected


def _student(pcd, tipo_pcd):
    return LegacyStudentDTO(
        id=1, nome="Aluno", cpf="123.456.789-01", usuario_id=1, pcd=pcd, tipo_pcd=tipo_pcd,
        escolaridade="Ensino Médio Cursando", aluno_id_sig=123, data_criacao=None,
        data_atualizacao=None, linkedin_url=None, portfolio=None,
    )


@pytest.mark.parametrize("pcd, tipo, expected_pcd, expected_type", [
    ("NÃO", None, False, StudentTypePCD.NON),
    ("SIM", "Motora", True, StudentTypePCD.PHYSICAL),
    ("SIM", None, True, StudentTypePCD.OTHER),
    ("NÃO", "Visual", False, StudentTypePCD.NON),
])
def test_student_pcd_text_flag(pcd, tipo, expected_pcd, expected_type):
    _, student = EntityFactory.create_student_bundle(_student(pcd, tipo), InMemoryIdMapper())
    assert student.pcd is expected_pcd
    assert student.type_pcd == expected_type
    assert student.education == StudentEducation.MEDIO_INCOMPLETO


def _vaga(pcd="NÃO", status="aprovada", descricao="Descrição da vaga legada"):
    return LegacyVagaDTO(
        id=7, empresa_id=99, titulo="Auxiliar Administrativo", descricao=descricao,
        data_publicacao=datetime(2026, 11, 1), data_atualizacao=None, data_encerramento=None,
        segmento=None, modalidade="presencial", tipo="clt", pcd=pcd,
        escolaridade_minima="Graduação Incompleto", idade_minima=None, status=status,
        salario=None, salario_maximo=None, beneficios=None, recrutador_id=None,
        mostrar_email_contato=True, mostrar_salario=True, mostrar_telefone_contato=True,
        quantidade_vagas=1,
    )


def _mapper_with_company():
    mapper = InMemoryIdMapper()
    mapper.set_mapping("company", 99, UUIDFactory.create_deterministic("company", 99))
    return mapper


@pytest.mark.parametrize("pcd, expected", [("NÃO", False), ("SIM", True)])
def test_job_pcd_text_flag(pcd, expected):
    job = EntityFactory.create_job_from_legacy(_vaga(pcd=pcd), _mapper_with_company())
    assert job.pcd is expected
    assert job.minimum_education == JobEducation.SUPERIOR_INCOMPLETO


def test_reproved_job_is_not_published():
    job = EntityFactory.create_job_from_legacy(_vaga(status="reprovada"), _mapper_with_company())
    assert job.status == JobStatus.REPROVED


def test_job_description_keeps_up_to_1000_chars():
    # 1000 caracteres acentuados (> 1000 bytes em UTF-8) cabem inteiros; o excedente é cortado.
    long_description = "ã" * 1000
    job = EntityFactory.create_job_from_legacy(_vaga(descricao=long_description), _mapper_with_company())
    assert JOB_DESCRIPTION_MAX_CHARS == 1000
    assert job.description == long_description
    longer = EntityFactory.create_job_from_legacy(_vaga(descricao="b" * 1200), _mapper_with_company())
    assert len(longer.description) == 1000


def test_qualification_without_institution_is_not_senac():
    mapper = InMemoryIdMapper()
    mapper.set_mapping("student_to_user", 3, UUIDFactory.create_deterministic("user", 30))
    dto = LegacyQualificationDTO(
        id=1, aluno_id=3, curso="Excel Avançado", instituicao="  ", data_inicio=None,
        data_fim=datetime(2025, 1, 1), atual=False, descricao=None, data_criacao=None, data_atualizacao=None,
    )
    qualification = EntityFactory.create_qualification_from_legacy(dto, mapper)
    assert "senac" not in qualification.instituicao.lower()
    assert qualification.categoria == "FORMACAO"


def _company(email_contato):
    return LegacyCompanyDTO(
        id=20, nome_fantasia="Loja", razao_social="Loja Ltda", cnpj="12.345.678/0001-99",
        telefone="79988776655", logradouro="Rua A", numero="1", complemento=None, bairro="Centro",
        cidade="Aracaju", estado="SE", cep="49000-000", parceira_senac=False, logo_url=None,
        website_url=None, usuario_id=5, descricao=None, status_aprovacao="aprovada",
        data_criacao=None, data_atualizacao=None, email_contato=email_contato,
        mostrar_email_contato=True, mostrar_telefone_contato=True,
    )


def test_company_without_contact_email_uses_login_email():
    mapper = InMemoryIdMapper()
    mapper.set_mapping("user_email", 5, "rh@loja.com.br")
    _, contact, _, company = EntityFactory.create_company_bundle(_company(None), mapper)
    assert str(contact.email) == "rh@loja.com.br"
    assert company.approval_status == ApprovalStatus.APPROVED


def test_company_contact_email_from_legacy_has_priority():
    mapper = InMemoryIdMapper()
    mapper.set_mapping("user_email", 5, "rh@loja.com.br")
    _, contact, _, _ = EntityFactory.create_company_bundle(_company("contato@loja.com.br"), mapper)
    assert str(contact.email) == "contato@loja.com.br"


@pytest.mark.parametrize("institution, expected", [
    ("Senac", "QUALIFICACAO"),
    ("Senac Sergipe", "QUALIFICACAO"),
    ("SENAC - SE", "QUALIFICACAO"),
    ("Senac (Serviço Nacional de Aprendizagem Comercial)", "QUALIFICACAO"),
    ("Universidade Federal de Sergipe", "FORMACAO"),
    ("SENAI", "FORMACAO"),
    ("Fundação Bradesco", "FORMACAO"),
])
def test_qualification_category_by_institution(institution, expected):
    mapper = InMemoryIdMapper()
    mapper.set_mapping("student_to_user", 3, UUIDFactory.create_deterministic("user", 30))
    dto = LegacyQualificationDTO(
        id=2, aluno_id=3, curso="Ensino Médio Completo", instituicao=institution, data_inicio=None,
        data_fim=None, atual=False, descricao=None, data_criacao=None, data_atualizacao=None,
    )
    assert EntityFactory.create_qualification_from_legacy(dto, mapper).categoria == expected


@pytest.mark.parametrize("login, expected", [
    ("maria.santos", "Maria Santos"),
    ("joao.da.silva", "Joao Da Silva"),
    ("ana_paula-souza", "Ana Paula Souza"),
    ("carlos.lima@se.senac.br", "Carlos Lima"),
    ("  ", "Administrador"),
])
def test_admin_name_from_login(login, expected):
    from src.application.dtos.legacy_dtos import LegacyAdminDTO
    dto = LegacyAdminDTO(id=1, login=login, senha="x", email="adm@se.senac.br", tipo_admin="admin")
    assert EntityFactory.create_user_from_admin(dto, InMemoryIdMapper()).name == expected


@pytest.mark.parametrize("legacy_status, expected_status", [
    ("SENT", "READ"),
    ("FAILED", "FAILED"),
    (None, "READ"),
])
def test_notifications_are_migrated_as_read(legacy_status, expected_status):
    from src.application.dtos.legacy_dtos import LegacyNotificationDTO
    mapper = InMemoryIdMapper()
    mapper.set_mapping("user", 8, UUIDFactory.create_deterministic("user", 8))
    dto = LegacyNotificationDTO(
        id="n1", usuario_id=8, titulo="Nova Inscrição em Vaga", conteudo="...", tipo="EMAIL",
        is_read=False, status=legacy_status, data_criacao=None, updated_at=None,
    )
    notification = EntityFactory.create_notification_from_legacy(dto, mapper)
    assert notification.is_read is True
    assert notification.status == expected_status
