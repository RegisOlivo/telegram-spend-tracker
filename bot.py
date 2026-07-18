import os
from datetime import datetime

from dotenv import load_dotenv

from telegram import Update, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

import categorias
import planilha

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
BOT_NAME = os.getenv("TELEGRAM_BOT_NAME", "")
LOG_FILE = os.getenv("TELEGRAM_LOG_FILE", "historico.txt")
EXCEL_FILE = os.getenv("TELEGRAM_EXCEL_FILE", "financas.xlsx")

# Estados da conversa
PIX_VALOR, PIX_CAT = range(2)
CARTAO_VALOR, CARTAO_TIPO, CARTAO_PARCELAS = range(2, 5)
SALARIO_VALOR, SALARIO_CAT = range(5, 7)


def append_log(entry: str) -> None:
    timestamp = datetime.now().strftime("%d/%m/%Y - %H:%M")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] - {entry}\n")


def parse_valor(texto: str):
    t = texto.strip().upper().replace("R$", "").replace(" ", "").replace(",", ".")
    try:
        v = float(t)
        return v if v > 0 else None
    except ValueError:
        return None


def teclado(opcoes, prefixo) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(nome, callback_data=f"{prefixo}:{chave}")] for chave, nome in opcoes]
    )


def teclado_parcelas() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(f"{n}x", callback_data=f"parcelas:{n}")] for n in categorias.PARCELA_OPCOES]
    )


async def enviar_escolha(update: Update, context: ContextTypes.DEFAULT_TYPE,
                         texto: str, opcoes, prefixo: str, estado: int) -> int:
    """Mostra um teclado de opções, seja vindo de mensagem ou de callback."""
    kb = teclado(opcoes, prefixo)
    if update.callback_query:
        await update.callback_query.edit_message_text(texto, reply_markup=kb)
    else:
        await update.message.reply_text(texto, reply_markup=kb)
    return estado


async def obter_valor(update: Update, context: ContextTypes.DEFAULT_TYPE,
                      chave: str, estado_atual: int) -> bool:
    """Lê o valor digitado; retorna True se válido (e já salva no user_data)."""
    valor = parse_valor(update.message.text)
    if not valor:
        await update.message.reply_text("Valor inválido. Tente algo como 100,36")
        return False
    context.user_data[chave] = valor
    return True


async def iniciar(update: Update, context: ContextTypes.DEFAULT_TYPE, chave: str,
                  estado_valor: int, pergunta_valor: str,
                  texto_escolha: str, opcoes, prefixo: str, estado_escolha: int) -> int:
    """Entrada de um comando: usa o valor dos args ou pergunta."""
    if context.args:
        valor = parse_valor(context.args[0])
        if valor:
            context.user_data[chave] = valor
            return await enviar_escolha(update, context, texto_escolha, opcoes, prefixo, estado_escolha)
    await update.message.reply_text(pergunta_valor)
    return estado_valor


# ---------- /start ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    nome = update.effective_user.first_name or "Usuario"
    append_log(f"{nome}: /start")
    bot_name = BOT_NAME or context.bot.first_name or "Bot"
    await update.message.reply_text(
        f"Olá! Eu sou {bot_name}.\n"
        "Comandos financeiros:\n"
        "/pix <valor>  ->  registra um PIX (pergunto a categoria)\n"
        "/cartao <valor>  ->  registra no cartão (à vista ou parcelado)\n"
        "/salario <valor>  ->  registra um recebimento\n"
        "Tudo é salvo na planilha e no histórico."
    )


# ---------- /pix ----------
async def pix_inicio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await iniciar(
        update, context, "pix_valor", PIX_VALOR,
        "Qual o valor do PIX? (ex: 100,36)",
        "Em qual categoria entra este PIX?", categorias.PIX_OPCOES, "pix", PIX_CAT,
    )


async def pix_valor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await obter_valor(update, context, "pix_valor", PIX_VALOR):
        return PIX_VALOR
    return await enviar_escolha(update, context, "Em qual categoria entra este PIX?",
                                categorias.PIX_OPCOES, "pix", PIX_CAT)


async def pix_cat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chave = query.data.split(":", 1)[1]
    valor = context.user_data["pix_valor"]
    categoria = categorias.label(categorias.PIX_OPCOES, chave)
    planilha.registrar(EXCEL_FILE, {
        "tipo": "PIX", "categoria": categoria,
        "natureza": categorias.natureza_do_pix(chave),
        "valor": valor, "forma": "PIX",
    })
    append_log(f"{update.effective_user.first_name}: /pix {valor:.2f} -> {categoria}")
    await query.edit_message_text(f"PIX salvo: {categoria} | R$ {valor:.2f} ({categorias.natureza_do_pix(chave)})")
    return ConversationHandler.END


# ---------- /cartao ----------
async def cartao_inicio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await iniciar(
        update, context, "cartao_valor", CARTAO_VALOR,
        "Qual o valor da compra no cartão? (ex: 214,00)",
        "Esta compra foi:", categorias.CARTAO_OPCOES, "cartao", CARTAO_TIPO,
    )


async def cartao_valor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await obter_valor(update, context, "cartao_valor", CARTAO_VALOR):
        return CARTAO_VALOR
    return await enviar_escolha(update, context, "Esta compra foi:",
                                categorias.CARTAO_OPCOES, "cartao", CARTAO_TIPO)


async def cartao_tipo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chave = query.data.split(":", 1)[1]
    if chave == "avista":
        valor = context.user_data["cartao_valor"]
        planilha.registrar(EXCEL_FILE, {
            "tipo": "Cartão", "categoria": "À vista", "natureza": "Despesa",
            "valor": valor, "forma": "Cartão à vista",
        })
        append_log(f"{update.effective_user.first_name}: /cartao {valor:.2f} à vista")
        await query.edit_message_text(f"Cartão à vista salvo: R$ {valor:.2f}")
        return ConversationHandler.END
    await query.edit_message_text("Em quantas parcelas?", reply_markup=teclado_parcelas())
    return CARTAO_PARCELAS


async def cartao_parcelas(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    n = int(query.data.split(":", 1)[1])
    total = context.user_data["cartao_valor"]
    parcela = total / n
    planilha.registrar(EXCEL_FILE, {
        "tipo": "Cartão", "categoria": "Parcelado", "natureza": "Despesa",
        "valor": total, "parcelamento": f"{n}x R$ {parcela:.2f}",
        "forma": "Cartão parcelado",
    })
    append_log(f"{update.effective_user.first_name}: /cartao {total:.2f} em {n}x")
    await query.edit_message_text(
        f"Cartão parcelado salvo: {n}x R$ {parcela:.2f} (total R$ {total:.2f})"
    )
    return ConversationHandler.END


# ---------- /salario ----------
async def salario_inicio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await iniciar(
        update, context, "salario_valor", SALARIO_VALOR,
        "Qual o valor do recebimento? (ex: 3500,00)",
        "Que tipo de recebimento é?", categorias.SALARIO_OPCOES, "salario", SALARIO_CAT,
    )


async def salario_valor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not await obter_valor(update, context, "salario_valor", SALARIO_VALOR):
        return SALARIO_VALOR
    return await enviar_escolha(update, context, "Que tipo de recebimento é?",
                                categorias.SALARIO_OPCOES, "salario", SALARIO_CAT)


async def salario_cat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chave = query.data.split(":", 1)[1]
    valor = context.user_data["salario_valor"]
    categoria = categorias.label(categorias.SALARIO_OPCOES, chave)
    planilha.registrar(EXCEL_FILE, {
        "tipo": "Salário", "categoria": categoria, "natureza": "Receita",
        "valor": valor, "forma": "Recebimento",
    })
    append_log(f"{update.effective_user.first_name}: /salario {valor:.2f} -> {categoria}")
    await query.edit_message_text(f"Recebimento salvo: {categoria} | R$ {valor:.2f}")
    return ConversationHandler.END


# ---------- /cancelar ----------
async def cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.edit_message_text("Operação cancelada.")
    else:
        await update.message.reply_text("Operação cancelada.")
    return ConversationHandler.END


# ---------- texto livre (continua salvando no .txt) ----------
async def echo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    nome = user.first_name or user.username or "Usuario"
    texto = update.message.text or ""
    append_log(f"{nome}: {texto}")
    await update.message.reply_text("Mensagem salva no histórico.")


MENU_COMANDOS = [
    BotCommand("pix", "Registrar PIX (ex: /pix 100,36)"),
    BotCommand("cartao", "Registrar no cartão (ex: /cartao 214,00)"),
    BotCommand("salario", "Registrar recebimento (ex: /salario 3500,00)"),
    BotCommand("cancelar", "Cancela o registro em andamento"),
]


async def registrar_comandos(application: Application) -> None:
    await application.bot.set_my_commands(MENU_COMANDOS)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Defina TELEGRAM_BOT_TOKEN no .env")

    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("pix", pix_inicio),
            CommandHandler("cartao", cartao_inicio),
            CommandHandler("salario", salario_inicio),
        ],
        states={
            PIX_VALOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, pix_valor)],
            PIX_CAT: [CallbackQueryHandler(pix_cat, pattern="^pix:")],
            CARTAO_VALOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, cartao_valor)],
            CARTAO_TIPO: [CallbackQueryHandler(cartao_tipo, pattern="^cartao:")],
            CARTAO_PARCELAS: [CallbackQueryHandler(cartao_parcelas, pattern="^parcelas:")],
            SALARIO_VALOR: [MessageHandler(filters.TEXT & ~filters.COMMAND, salario_valor)],
            SALARIO_CAT: [CallbackQueryHandler(salario_cat, pattern="^salario:")],
        },
        fallbacks=[CommandHandler("cancelar", cancelar)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))
    app.post_init = registrar_comandos
    app.run_polling()


if __name__ == "__main__":
    main()
