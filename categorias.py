"""Definição das categorias financeiras usadas pelo bot.

Cada comando (/pix, /cartao, /salario) tem seu próprio conjunto de opções.
A "natureza" indica se o lançamento é Receita (entra dinheiro) ou
Despesa (sai dinheiro).
"""

PIX_OPCOES = [
    ("compra", "Compra"),
    ("lanchonete", "Lanchonete/Restaurante"),
    ("pix_recebido", "PIX recebido"),
    ("contas", "Contas/Boleto"),
    ("transferencia", "Transferência enviada"),
    ("outros", "Outros"),
]

CARTAO_OPCOES = [
    ("avista", "À vista"),
    ("parcelado", "Parcelado"),
]

SALARIO_OPCOES = [
    ("salario", "Salário"),
    ("bonus", "Bônus"),
    ("reembolso", "Reembolso"),
    ("outro_recebimento", "Outro recebimento"),
]

# Opções rápidas de parcelamento oferecidas no cartão.
PARCELA_OPCOES = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]


def natureza_do_pix(chave: str) -> str:
    return "Receita" if chave == "pix_recebido" else "Despesa"


def natureza_do_cartao(chave: str) -> str:
    return "Despesa"


def natureza_do_salario(chave: str) -> str:
    return "Receita"


def label(opcoes, chave: str) -> str:
    for k, nome in opcoes:
        if k == chave:
            return nome
    return chave
