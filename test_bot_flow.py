"""Teste de ponta a ponta dos fluxos do bot (sem Telegram real).

Usa mocks para simular Update/Context e valida:
  - parse_valor (formato BR)
  - fluxo /pix (com e sem args, categoria despesa/receita)
  - fluxo /cartao (à vista e parcelado)
  - fluxo /salario
  - valor inválido reiniciando o estado
  - planilha e Resumo batem
"""

import asyncio
import os
import tempfile

tmp = tempfile.mkdtemp()
os.environ["TELEGRAM_LOG_FILE"] = os.path.join(tmp, "hist.txt")
os.environ["TELEGRAM_EXCEL_FILE"] = os.path.join(tmp, "fin.xlsx")

import bot
from openpyxl import load_workbook


class FakeMessage:
    def __init__(self, text=None):
        self.text = text
        self.sent = []
        self.markup = []

    async def reply_text(self, text, reply_markup=None, **kw):
        self.sent.append(text)
        self.markup.append(reply_markup)

    async def edit_message_text(self, text, reply_markup=None, **kw):
        self.sent.append(text)
        self.markup.append(reply_markup)


class FakeQuery:
    def __init__(self, data):
        self.data = data
        self.message = FakeMessage()

    async def answer(self):
        pass

    async def edit_message_text(self, text, reply_markup=None, **kw):
        self.message.sent.append(text)
        self.message.markup.append(reply_markup)


class FakeUser:
    first_name = "Regis"


class FakeUpdate:
    def __init__(self, text=None, args=None, query_data=None):
        self.message = FakeMessage(text)
        self.effective_user = FakeUser()
        self.callback_query = FakeQuery(query_data) if query_data else None
        self.args = args or []


class FakeContext:
    def __init__(self):
        self.user_data = {}
        self.args = []

    @property
    def bot(self):
        class B:
            first_name = "Bot"
        return B()


def linhas_registros():
    wb = load_workbook(os.environ["TELEGRAM_EXCEL_FILE"])
    return [r for r in wb["Registros"].iter_rows(values_only=True)]


def resumo():
    wb = load_workbook(os.environ["TELEGRAM_EXCEL_FILE"])
    return {r[0]: r[1] for r in wb["Resumo"].iter_rows(values_only=True) if r[0]}


ok = True


def checar(cond, msg):
    global ok
    print(("PASS" if cond else "FAIL"), "-", msg)
    if not cond:
        ok = False


async def main():
    checar(bot.parse_valor("100,36") == 100.36, "parse_valor 100,36 -> 100.36")
    checar(bot.parse_valor("R$ 50") == 50.0, "parse_valor 'R$ 50' -> 50")
    checar(bot.parse_valor("abc") is None, "parse_valor 'abc' -> None")
    checar(bot.parse_valor("-5") is None, "parse_valor '-5' -> None")
    checar(bot.parse_valor("0") is None, "parse_valor '0' -> None")

    # /pix com args
    c = FakeContext()
    c.args = ["100,36"]
    st = await bot.pix_inicio(FakeUpdate(args=["100,36"]), c)
    checar(st == bot.PIX_CAT, "/pix 100,36 -> PIX_CAT")
    st = await bot.pix_cat(FakeUpdate(query_data="pix:lanchonete"), c)
    checar(st == bot.ConversationHandler.END, "/pix categoria encerra")
    rows = linhas_registros()
    checar(len(rows) == 2 and rows[1][2] == "Lanchonete/Restaurante", "pix lanchonete registrado")
    checar(rows[1][3] == "Despesa", "pix lanchonete é Despesa")

    # /pix sem args
    c = FakeContext()
    st = await bot.pix_inicio(FakeUpdate(), c)
    checar(st == bot.PIX_VALOR, "/pix sem args pede valor")
    st = await bot.pix_valor(FakeUpdate(text="50,00"), c)
    checar(st == bot.PIX_CAT, "/pix valor digitado -> PIX_CAT")
    st = await bot.pix_cat(FakeUpdate(query_data="pix:pix_recebido"), c)
    checar(st == bot.ConversationHandler.END, "/pix recebido encerra")
    checar(linhas_registros()[-1][3] == "Receita", "pix_recebido é Receita")

    # /cartao à vista
    c = FakeContext()
    c.args = ["214,00"]
    await bot.cartao_inicio(FakeUpdate(args=["214,00"]), c)
    st = await bot.cartao_tipo(FakeUpdate(query_data="cartao:avista"), c)
    checar(st == bot.ConversationHandler.END, "/cartao à vista encerra")
    checar(linhas_registros()[-1][2] == "À vista" and linhas_registros()[-1][1] == "Cartão", "cartao à vista ok")

    # /cartao parcelado
    c = FakeContext()
    c.args = ["300"]
    await bot.cartao_inicio(FakeUpdate(args=["300"]), c)
    st = await bot.cartao_tipo(FakeUpdate(query_data="cartao:parcelado"), c)
    checar(st == bot.CARTAO_PARCELAS, "/cartao parcelado pede nº de parcelas")
    st = await bot.cartao_parcelas(FakeUpdate(query_data="parcelas:3"), c)
    checar(st == bot.ConversationHandler.END, "/cartao 3x encerra")
    checar(linhas_registros()[-1][5] == "3x R$ 100.00", "cartao 3x guarda '3x R$ 100.00'")

    # /salario
    c = FakeContext()
    c.args = ["3500,00"]
    await bot.salario_inicio(FakeUpdate(args=["3500,00"]), c)
    st = await bot.salario_cat(FakeUpdate(query_data="salario:salario"), c)
    checar(st == bot.ConversationHandler.END, "/salario encerra")
    checar(linhas_registros()[-1][3] == "Receita" and linhas_registros()[-1][1] == "Salário", "salario receita ok")

    # valor inválido
    c = FakeContext()
    st = await bot.pix_valor(FakeUpdate(text="xyz"), c)
    checar(st == bot.PIX_VALOR, "valor inválido reinicia o estado")

    # resumo
    r = resumo()
    receitas = r.get("Total de Receitas")
    despesas = r.get("Total de Despesas")
    saldo = r.get("Saldo")
    checar(receitas is not None and despesas is not None, "Resumo tem totais")
    checar(abs((receitas - despesas) - saldo) < 0.01, "Saldo = Receitas - Despesas")

    print("\nTodos os testes passaram!" if ok else "\nHouve falhas.")


if __name__ == "__main__":
    asyncio.run(main())
