"""Sistema de RH simulado da TechNova.

Numa empresa real, estes dados viriam de uma API interna (ex.: GET /colaboradores/{matricula}).
Aqui ficam num dicionário para o projeto rodar sem servidor, mas o agente usa
do mesmo jeito: chama uma função e recebe um dicionário.
"""

COLABORADORES = {
    "1001": {
        "nome": "Ana Souza",
        "cargo": "Analista de Dados",
        "data_admissao": "2023-03-15",
        "ferias": {
            "dias_disponiveis": 18,
            "periodo_aquisitivo": "2025-03-15 a 2026-03-14",
            "fim_periodo_aquisitivo": "2026-03-14",
            "data_limite_para_tirar": "2027-03-14",
            "ferias_agendadas": None,
        },
    },
    "1002": {
        "nome": "Bruno Lima",
        "cargo": "Desenvolvedor Back-end",
        "data_admissao": "2026-02-10",
        "ferias": {
            "dias_disponiveis": 0,
            "periodo_aquisitivo": "2026-02-10 a 2027-02-09 (em andamento)",
            "fim_periodo_aquisitivo": "2027-02-09",
            "data_limite_para_tirar": None,
            "ferias_agendadas": None,
            "observacao": "Primeiro período aquisitivo ainda não completo. "
            "As férias ficam disponíveis a partir de 2027-02-10.",
        },
    },
    "1003": {
        "nome": "Carla Mendes",
        "cargo": "Gerente de Produto",
        "data_admissao": "2019-08-01",
        "ferias": {
            "dias_disponiveis": 15,  # 30 dias do período, menos os 15 já agendados
            "periodo_aquisitivo": "2025-08-01 a 2026-07-31",
            "fim_periodo_aquisitivo": "2026-07-31",
            "data_limite_para_tirar": "2027-07-31",
            "ferias_agendadas": "2026-12-21 a 2027-01-04 (15 dias, aprovadas)",
        },
    },
}


def buscar_colaborador(matricula: str) -> dict | None:
    """Retorna os dados do colaborador ou None se a matrícula não existir."""
    return COLABORADORES.get(matricula.strip())
